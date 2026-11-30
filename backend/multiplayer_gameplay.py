"""Room-specific account routing over the same standalone gameplay handlers."""
import asyncio
from collections import OrderedDict
from copy import deepcopy
import hashlib

from multiplayer_game_client import GameRelayClient
from multiplayer_rpc import MATCHING, merge, require_owner, split
from protocol import ProtocolError, Reader, signed
from multiplayer_owned import STATE_QUERY, decode as decode_state, export as export_state
from world_progress import GameReply


class RoomGameplay:
    def __init__(self, service, client, *, failure=None, post=None, departure=None):
        self.service,self.client=service,client
        self.failure=failure or (lambda:None)
        self.departure=departure or (lambda room:None)
        self.pending_leaves=set()
        self.draining=set()
        self.relay=GameRelayClient(client,self.execute,failure=self.failure)
        self.room=None
        self.context=None
        self.bindings=set()
        self.lock=asyncio.Lock()
        self.receipt_sequence=0
        self.journal={}
        self.replies=OrderedDict()
        self.reply_bytes=0
        self.post=post or (lambda message:None)
        self.state_jobs={}
        self.dirty_task=None
        self.relay_ready=False
        self.dirty_generation=0
        self.native_missions={}
        self.native_vessels={}
        self.native_mission_lock=asyncio.Lock()
        self.loot=None
        self.loot_deliveries={}

    def _remember(self, key, reply):
        size=(len(reply)+sum(len(b) for _,b in getattr(reply,'notices',()))) if reply is not None else 1
        self.replies[key]=(reply,size);self.reply_bytes+=size
        while self.reply_bytes>16*1024*1024:
            _,(_,old_size)=self.replies.popitem(last=False);self.reply_bytes-=old_size

    def _replayed(self, key):
        if key not in self.replies:raise ProtocolError('An earlier game operation cannot safely be repeated')
        value,_=self.replies[key]
        if value is None:return None
        reply=GameReply(bytes(value))
        for name in ('notices_before_reply','mission_id','mission_receipt','member_metadata'):
            if hasattr(value,name):setattr(reply,name,getattr(value,name))
        # Inventory deltas were delivered with the first callback. Replaying
        # the same request must not re-add an item or announce rewards twice.
        return reply

    @property
    def uid(self):return self.service.account_uid

    def start(self):self.relay.start()

    def configure(self, event):
        if self.room is not None:raise ProtocolError('Previous gameplay room is still active')
        travel=self.service.multiplayer_travel
        key=event['key'];uid=self.uid
        if travel.room!=event['room'] or travel.key!=key or uid not in event['members']:
            raise ProtocolError('Gameplay room differs from the owned native reservation')
        self.room=deepcopy(event)
        self.context=dict(account_uid=uid,world_id=event['room'],map_template_id=key[0],
            map_sub_data=dict(Id=key[2],Type=key[1],FieldDifficulty=key[3],BattleZoneId=0),
            instance_attributes=deepcopy(travel.attributes or {}),mission_receipts={})
        from multiplayer_loot import RoomLoot
        self.loot=RoomLoot(self)

    def _allocation(self, account, info):
        if self.room is None or account['AccountUid']!=self.uid:return False
        ctx=self.context
        return info['MapTemplateId']==ctx['map_template_id'] and info['MapSubData']==ctx['map_sub_data']

    def remote_reserved(self, account, info, writer):
        if self.room is None or account['AccountUid']!=self.uid:return
        if not self._allocation(account,info):
            self.depart(writer)
            return
        if info['Standalone']:
            # A private re-entry can target the same map as the old room.
            assignment=self.service.instance_assignments.get(self.uid)
            if not assignment or assignment.get('room')!=self.room['room']:self.depart(writer)
            return
        pending=self.service.multiplayer_travel.pending
        if (pending is None or pending['room']!=self.room['room']
                or pending['allocation']['SelectedDedicatedServerInfo']!=info):
            raise ProtocolError('Guest world reservation is not owned by this room')
        self.bindings.add(writer)
        self.pending_leaves.add(writer)

    def host_entered(self, account, info, assignment, writer):
        if (not self._allocation(account,info) or not info['Standalone']
                or not assignment or assignment.get('room')!=self.room['room']):return None
        if self.room['host']!=self.uid:raise ProtocolError('Guest cannot install the host world context')
        self.bindings.add(writer)
        return self.context

    def context_for(self, account, writer, mode):
        if (self.room is None or writer not in self.bindings
                or account['AccountUid']!=self.uid):return None
        self.service.world_contexts[writer]=self.context
        self.service.game_channels[writer]=(self.uid,mode)
        return self.context

    async def route(self, account, procedure, body, *, request_id=None, receipt=None):
        room=self.room
        if room is None or account['AccountUid']!=self.uid:raise ProtocolError('Game socket is not owned by the active room')
        if procedure in MATCHING:
            return await self.service.dispatch_game_request(account,procedure,body,request_id)
        members=room['members'] if room['host']==self.uid else [self.uid]
        plan=split(procedure,body,self.uid,members)
        try:
            async with self.lock:
                if self.room is not room:raise ProtocolError('Game room closed before request execution')
                journal_key=(procedure,receipt) if receipt and request_id is not None and request_id>=0 else None
                if journal_key is not None:
                    digest=hashlib.sha256(b''.join(u.to_bytes(8,'little')+len(raw).to_bytes(4,'little')+raw for u,raw in plan)).digest()
                    if journal_key in self.journal:
                        if self.journal[journal_key]!=digest:raise ProtocolError('A game receipt was reused for different request data')
                        reply=self._replayed(journal_key)
                        if isinstance(body,Reader):body.pos=len(body.data)
                        return reply
                    if len(self.journal)>=65536:raise ProtocolError('Room request journal capacity is exhausted')
                    self.journal[journal_key]=digest
                results=[]
                for owner,raw in plan:
                    if owner==self.uid:
                        self.receipt_sequence+=1
                        local_receipt=receipt or 'mp-local:'+room['room']+':'+str(self.receipt_sequence)
                        reply=await self._local(procedure,raw,local_receipt,request_id=request_id)
                    else:
                        reply=await self.relay.call(room['room'],owner,procedure,raw)
                    if self.room is not room:raise ProtocolError('Game room closed before response delivery')
                    results.append((owner,reply))
                reply=merge(procedure,results)
                if journal_key is not None:self._remember(journal_key,reply)
                if isinstance(body,Reader):body.pos=len(body.data)
                return reply
        except BaseException:
            # Do not retry a partially committed cross-machine operation under
            # another receipt. Closing the room prevents duplicate rewards.
            self.failure()
            raise

    async def _local(self, procedure, body, receipt, *, request_id=None):
        require_owner(procedure,body,self.uid)
        reader=Reader(body)
        reply=await self.service.dispatch_world_request(dict(AccountUid=self.uid),procedure,reader,
            self.context,request_id=request_id,receipt=receipt)
        reader.finish()
        return reply

    async def execute(self, room_id, host, procedure, body, receipt):
        async with self.lock:
            room=self.room
            if room is None or room['room']!=room_id or room['host']!=host or host==self.uid:
                raise ProtocolError('Relayed operation does not belong to this guest room')
            from multiplayer_vessel import VESSEL_REQUEST, execute as vessel_offer
            if procedure==VESSEL_REQUEST:return vessel_offer(self,body)
            from multiplayer_loot import LOOT_REQUEST
            if procedure==LOOT_REQUEST:return await self.loot.execute(body)
            if procedure==STATE_QUERY:
                reader=Reader(body)
                if reader.signed(64)!=self.uid:raise ProtocolError('State query is not owned by this guest')
                reader.finish()
                return GameReply(await asyncio.to_thread(export_state,self.service.store,self.uid))
            return await self._local(procedure,body,receipt)

    async def field_event(self, event):
        from multiplayer_loot import LOOT_REQUEST, encode_event, decode_event, decode_reply
        room=self.room;request=event.get('request',{})
        if (room is None or room['host']!=self.uid or request.get('room')!=room['room']):
            raise ProtocolError('Native loot is outside the assigned host room')
        raw_uid=request.get('account_uid')
        if not isinstance(raw_uid,str) or not raw_uid.isdecimal() or not 1<=len(raw_uid)<=19:
            raise ProtocolError('Invalid loot member')
        uid=int(raw_uid)
        if uid not in room['members']:raise ProtocolError('Loot member is not in the active room')
        # Frida diagnostic envelopes can have elapsed timing. The save-side
        # protocol intentionally carries only the three operation fields.
        event={k:event[k] for k in ('event','receipt','request')}
        raw=encode_event(event);decode_event(raw,room['room'],uid)
        try:
            async with self.lock:
                if self.room is not room:raise ProtocolError('Loot room closed before request')
                key=(uid,event['event'],event['receipt'])
                pending=self.loot_deliveries.get(key)
                if pending is not None:
                    if pending[0]!=raw:raise ProtocolError('Pending loot receipt was reused with different data')
                    reply=pending[1]
                else:
                    if len(self.loot_deliveries)>=256:raise ProtocolError('Too many pending loot deliveries')
                    reply=await self.loot.execute(raw) if uid==self.uid else await self.relay.call(room['room'],uid,LOOT_REQUEST,raw)
                response=decode_reply(reply,event,uid)
                if self.room is not room:raise ProtocolError('Loot room closed before delivery')
                if reply.notices:
                    self.loot_deliveries[key]=(raw,reply)
                    if not await self.service.push_game_notices(self.uid,reply.notices):
                        self.post(dict(type='field-loot',payload=dict(response,ok=False,retry=True,
                            reason='Shared-world notification connection is not ready')))
                        return
                    self.loot_deliveries.pop(key,None)
                self.post(dict(type='field-loot',payload=response))
        except BaseException:
            self.failure();raise

    async def settle_vessel(self, event):
        from multiplayer_vessel import VESSEL_REQUEST, request, response, execute
        room=self.room
        if (room is None or room['host']!=self.uid or event.get('room')!=room['room']
                or event.get('account_uid')!=str(self.uid)):raise ProtocolError('Vessel callback is outside this host room')
        members=event.get('players')
        if (not isinstance(members,list) or not 1<=len(members)<=4 or len(set(members))!=len(members)
                or any(not isinstance(uid,str) or uid not in {str(u) for u in room['members']} for uid in members)):
            raise ProtocolError('Invalid vessel participants')
        receipt=event['receipt'];remain=event['remain_seconds']
        requests={int(uid):request(room['room'],int(uid),receipt,remain) for uid in members}
        async with self.lock:
            if self.room is not room:raise ProtocolError('Vessel room closed before offer')
            cached=self.native_vessels.get(receipt)
            if cached is None:
                if len(self.native_vessels)>=256:raise ProtocolError('Too many vessel callbacks')
                cached=dict(requests=requests,results={},delivered=False);self.native_vessels[receipt]=cached
            elif cached['requests']!=requests:raise ProtocolError('Vessel receipt was reused')
            result=dict(account_uid=str(self.uid),room=room['room'],receipt=receipt,ok=False,retry=False)
            for uid,raw in requests.items():
                if uid in cached['results']:continue
                reply=execute(self,raw) if uid==self.uid else await self.relay.call(room['room'],uid,VESSEL_REQUEST,raw)
                if self.room is not room:raise ProtocolError('Vessel room closed before callback')
                value=response(reply,room['room'],uid,receipt)
                if not value['ok']:
                    self.post(dict(type='vessel-completion',payload=dict(result,retry=value.get('retry',False),reason=value.get('reason',''))))
                    return
                cached['results'][uid]=(reply,value['result'])
            if not cached['delivered']:
                notices=[notice for reply,_ in cached['results'].values() for notice in reply.notices]
                if not await self.service.push_game_notices(self.uid,notices):
                    self.post(dict(type='vessel-completion',payload=dict(result,retry=True,reason='Vessel notification channel is not ready')))
                    return
                cached['delivered']=True
            self.post(dict(type='vessel-completion',payload=dict(result,ok=True,
                members=[dict(account_uid=str(uid),result=cached['results'][uid][1]) for uid in requests])))

    async def settle_native_mission(self, event):
        """Resume an absent-backend callback only after every member commits."""
        from mission_protocol import SUCCESS_REQUEST, SUCCESS_RESPONSE
        from wire_schemas import defaults, encode, parse
        from mission_settlement import UnsupportedMission
        room=self.room;request=event['request'];receipt=event['receipt']
        if (room is None or room['host']!=self.uid or request.get('room')!=room['room']
                or request.get('account_uid')!=str(self.uid) or not isinstance(receipt,str)
                or not 1<=len(receipt)<=192):raise ProtocolError('Native mission is outside this host room')
        players=request.get('players')
        if not isinstance(players,list) or not 1<=len(players)<=4:raise ProtocolError('Invalid native mission participants')
        value=defaults(SUCCESS_REQUEST)
        value.update(MissionId=request['mission_id'],ClearTimeMs=request['clear_time_ms'],ClearScore=request['clear_score'],
            UniqueEntryCount=request['unique_entry_count'],ControllerType='MouseAndKeyboard')
        value['AccountMissionGradePairs']=[]
        for player in players:
            raw=player.get('account_uid')
            if not isinstance(raw,str) or not raw.isdecimal() or not 1<=len(raw)<=19:raise ProtocolError('Invalid mission participant')
            uid=int(raw)
            if uid not in room['members']:raise ProtocolError('Mission participant is not in this room')
            value['AccountMissionGradePairs'].append(dict(AccountUid=uid,MissionGrade=player['grade'],
                ProficiencySlotType=2,ClearScore=request['clear_score'],ClearTimeMs=request['clear_time_ms']))
        body=encode(SUCCESS_REQUEST,value)
        async with self.native_mission_lock:
            if self.room is not room:raise ProtocolError('Mission room closed before settlement')
            cached=self.native_missions.get(receipt)
            if cached is not None and cached['body']!=body:raise ProtocolError('Native mission receipt was reused')
            if cached is None:
                if len(self.native_missions)>=256:raise ProtocolError('Too many pending native missions')
                reply=await self.route(dict(AccountUid=self.uid),10802,Reader(body),request_id=0,receipt=receipt)
                cached=dict(body=body,reply=reply,delivered=False);self.native_missions[receipt]=cached
            if not cached['delivered']:
                if not await self.service.push_game_notices(self.uid,cached['reply'].notices):
                    raise UnsupportedMission('Shared-world notification connection is not ready')
                cached['delivered']=True
            if self.room is not room:raise ProtocolError('Mission room closed before native callback')
            result=parse(SUCCESS_RESPONSE,cached['reply'])
            self.post(dict(type='mission-settlement',payload=dict(account_uid=str(self.uid),room=room['room'],
                receipt=receipt,ok=True,members=[str(p['AccountUid']) for p in result['AccountList']])))

    def changed(self):
        """Called on the asyncio loop after an owned SQL update, not before."""
        if self.room is None or self.room['host']==self.uid or not self.relay_ready:return
        self.dirty_generation+=1
        if self.dirty_task is None:self.dirty_task=asyncio.create_task(self._changed(self.room))

    async def _changed(self, room):
        try:
            while self.room is room:
                await asyncio.sleep(.1)
                generation=self.dirty_generation
                if self.room is room:await self.client.request('game.state_changed',room_id=room['room'])
                if generation==self.dirty_generation:return
        except asyncio.CancelledError:raise
        except Exception:self.failure()
        finally:
            if self.dirty_task is asyncio.current_task():self.dirty_task=None

    def state_event(self, event):
        room=self.room
        if room is None or room['host']!=self.uid or event.get('room')!=room['room']:return
        raw=event.get('account_uid');kind=event.get('kind');token=event.get('sync_token')
        if not isinstance(raw,str) or not raw.isdecimal() or len(raw)>19:return
        uid=int(raw)
        if uid==self.uid or uid not in room['members'] or kind not in ('selection','progress'):return
        if type(token) is not int or not 0<token<2**53:return
        key=(uid,kind)
        previous=self.state_jobs.get(key)
        if previous is not None and token<=previous[0]:return
        if previous is not None:
            self.state_jobs[key]=(token,previous[1])
            return
        task=asyncio.create_task(self._state(room,uid,kind,token))
        self.state_jobs[key]=(token,task)

    async def _state(self, room, uid, kind, token):
        try:
            # Serialize with native RPC forwarding. A later snapshot must not
            # overtake an earlier equipment mutation on this guest's save.
            async with self.lock:
                if self.room is not room:return
                # A new token replaces a pending query without cancelling an
                # already published relay call, whose acknowledgement is needed.
                token=self.state_jobs[(uid,kind)][0]
                reply=await self.relay.call(room['room'],uid,STATE_QUERY,signed(uid,64))
                value=decode_state(reply,uid)
                if self.room is not room:return
                current=self.state_jobs.get((uid,kind))
                if current is None or current[0]!=token:return
                payload=dict(account_uid=str(uid),room=room['room'],sync_token=token)
                if kind=='selection':payload.update(value['selection'])
                else:payload['characters']=value['characters']
                self.post(dict(type='equipment-selection' if kind=='selection' else 'character-progress',payload=payload))
        except asyncio.CancelledError:raise
        except Exception:self.failure()
        finally:
            current=self.state_jobs.get((uid,kind))
            if current is not None and current[1] is asyncio.current_task():
                self.state_jobs.pop((uid,kind),None)
                if current[0]>token and self.room is room:
                    self.state_event(dict(room=room['room'],account_uid=str(uid),kind=kind,sync_token=current[0]))

    def handle(self, event):
        if (event['type'] in ('room.connect','room.running') and self.room is not None
                and event.get('room')==self.room['room']):self.relay_ready=True
        if event['type']=='game.state_changed':
            room=self.room;uid=event.get('member')
            if (room is not None and room['host']==self.uid and event.get('room')==room['room']
                    and uid in room['members'] and uid!=self.uid):
                # The native lanes issue fresh tokens. Do not replay an older
                # query after a newer ACK or across a room transition.
                for kind in ('equipment-selection','character-progress'):
                    self.post(dict(type=kind,payload=dict(account_uid=str(uid),room=room['room'],changed=True)))
            return True

        if event['type']=='room.closed':self.clear(event['room'])
        return self.relay.handle(event)

    def clear(self, room):
        if self.room is None or self.room['room']!=room:return
        for _,task in self.state_jobs.values():
            task.cancel();self.draining.add(task);task.add_done_callback(self.draining.discard)
        self.state_jobs.clear()
        if self.dirty_task is not None:
            task=self.dirty_task;task.cancel();self.draining.add(task);task.add_done_callback(self.draining.discard)
            self.dirty_task=None
        self.relay.close_room(room)
        for writer in self.bindings:
            if self.service.world_contexts.get(writer) is self.context:
                self.service.world_contexts.pop(writer,None)
                self.service.game_channels.pop(writer,None)
        self.bindings.clear();self.pending_leaves.clear();self.context=self.room=None;self.relay_ready=False;self.loot=None
        self.journal.clear();self.replies.clear();self.reply_bytes=0;self.native_missions.clear();self.native_vessels.clear();self.loot_deliveries.clear()

    def depart(self, writer):
        if self.room is None:return
        room=self.room['room']
        self.clear(room)
        self.departure(room)

    def world_left(self, writer):
        # The first 1401 follows a newly accepted remote reservation and leaves
        # the previous standalone world. Later leaves revoke the current room.
        if writer in self.pending_leaves:self.pending_leaves.discard(writer)
        elif writer in self.bindings:self.depart(writer)

    def logged_out(self, writer):
        if writer in self.bindings:self.depart(writer)

    def detached(self, writer):
        if writer in self.bindings:
            self.bindings.discard(writer)
            if self.room is not None:self.failure()

    async def close(self):
        if self.room is not None:self.clear(self.room['room'])
        if self.draining:await asyncio.gather(*tuple(self.draining),return_exceptions=True)
        await self.relay.close()
