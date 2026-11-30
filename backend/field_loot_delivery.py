"""Bind local box/pickup callbacks to the authenticated private-world socket."""
import asyncio

from field_loot import FieldLoot
from runtime_content import by_id


class DeliveryPending(Exception):
    pass


class FieldLootDelivery:
    def __init__(self,store,service,run_id,post,record):
        self.service=service;self.post=post;self.record=record
        self.loot=FieldLoot(store,service.account_uid,run_id)
        self.lock=asyncio.Lock();self.worlds={};self.delivered=set();self.experience_delivered=set()

    def current_context(self):
        contexts=[self.service.world_contexts[w] for w,(uid,_) in self.service.game_channels.items()
            if uid==self.loot.uid and not w.is_closing() and w in self.service.world_contexts]
        if len(contexts)!=1:raise DeliveryPending('Private-world connection is not ready')
        context=contexts[0]
        if by_id('M1MapData').get(context['map_template_id'],{}).get('Type')!=1:
            from instance_catalog import entries
            sub=context.get('map_sub_data',{})
            instance=entries().get((sub.get('Type'),sub.get('Id')))
            if not instance or instance['map_id']!=context['map_template_id']:
                raise ValueError('Box rewards require an active field or registered instance')
        return context

    def check_context(self, context, entry, reason):
        # Shared contexts can survive a fresh 1400; identity alone is insufficient.
        if (self.current_context() is not context or
                (entry is not None and context.get('native_loot_entry')!=entry)):
            raise ValueError(reason)

    async def push_notices(self, notices):
        # The SQL receipt is already committed here. A socket reset must keep
        # the same native request retryable, just like a temporarily absent socket.
        try:
            delivered = await self.service.push_game_notices(self.loot.uid, notices)
        except OSError as exc:
            raise DeliveryPending('Private-world notice transport interrupted') from exc
        if not delivered:
            raise DeliveryPending('Private-world connection is not ready')

    async def handle(self,event):
        action='drop' if event['event'] in ('native_field_drop_requested','native_monster_drop_requested') else 'pickup'
        receipt=event['receipt'];request=event['request']
        reply=dict(action=action,receipt=receipt,account_uid=str(self.loot.uid),ok=False)
        entry=request.get('entry')
        if 'entry' in request:reply['entry']=entry
        try:
            async with self.lock:
                if request.get('account_uid')!=str(self.loot.uid):raise ValueError('Drop account mismatch')
                context=self.current_context();world=request.get('world')
                if not isinstance(world,str) or not world:raise ValueError('Missing native world identity')
                if 'entry' in request:
                    if not isinstance(entry,str) or not entry or entry!=context.get('native_loot_entry'):
                        raise ValueError('Stale native entry callback')
                    # Keep prior bindings intact, including the untagged legacy key.
                    world=world+'@'+entry
                if action=='drop':
                    bound=self.worlds.setdefault(world,context)
                    if bound is not context:raise ValueError('Stale native world callback')
                    if event['event']=='native_monster_drop_requested':
                        rows=await asyncio.to_thread(self.loot.issue_monster,receipt,request,world,context=context)
                        if request.get('kill_event') is True and receipt not in self.experience_delivered:
                            from monster_experience import settle as settle_experience
                            try:
                                if not self.service.progress_bridge_ready or self.service.on_character_progress is None:
                                    raise DeliveryPending('Private-world character progress is not ready')
                                progress=await asyncio.to_thread(settle_experience,self.loot.store,self.loot.uid,receipt,request,world,
                                    drops=rows,death=self.loot.death_context(receipt))
                                self.check_context(context,entry,'World changed during monster experience')
                                if progress['changes']:self.service.on_character_progress(self.loot.uid,progress['changes'])
                                if progress['notices']:await self.push_notices(progress['notices'])
                                self.experience_delivered.add(receipt)
                            except Exception as exc:
                                # Drop issuance is independent of XP/focus settlement.
                                # The bridge spawns once and retries this same durable
                                # receipt until progress delivery becomes available.
                                reply['experience_pending']=True
                                self.record(dict(event='monster_experience_delivery_pending',receipt=receipt,reason=str(exc)))
                        if request.get('boss_kill'):
                            equipment=by_id('M1EquipmentData')
                            categories=[equipment[r['tid']]['CategoryType'] for r in rows if r['kind']==2]
                            self.record(dict(event='boss_loot_issued',receipt=receipt,
                                monster_tid=request['monster_tid'],monster_level=request['monster_level'],
                                count=len(rows),weapons=sum(c in (1,2) for c in categories),
                                reactors=categories.count(3),external_components=sum(c in (4,5,6,7) for c in categories)))
                    else:
                        field_tid=request['field_tid'];data=by_id('M1FieldObjectData').get(field_tid,{})
                        sub=context['map_sub_data']
                        if data.get('ObjectType')==3:
                            from instance_catalog import entries
                            instance=entries().get((sub.get('Type'),sub.get('Id')))
                            if not instance or instance['table']!='M1VoidVesselData':raise ValueError('Vessel vault outside its instance')
                            difficulty=instance['row']['Difficulty']
                        else:
                            difficulty=sub['FieldDifficulty']
                        result=await asyncio.to_thread(self.loot.open_box,receipt,field_tid,difficulty,world)
                        rows=result['rows']
                        self.check_context(context,entry,'World changed during field drop')
                        if result['notices']:await self.push_notices(result['notices'])
                        self.record(dict(event='field_box_opened',field_tid=field_tid,difficulty=difficulty,
                            count=len(rows),reward_tids=[r['tid'] for r in rows]))
                    reply['rows']=rows
                else:
                    if self.worlds.get(world) is not context:raise ValueError('Pickup is from another world')
                    if receipt in self.delivered and self.loot.objects.get(receipt,{}).get('world')!=world:
                        raise ValueError('Drop was not issued in this world')
                    if receipt not in self.delivered:
                        result=await asyncio.to_thread(self.loot.acquire,receipt,world)
                        # SQL may finish while the player leaves. Keep the award,
                        # but never resume a native actor in a different world.
                        self.check_context(context,entry,'World changed during pickup')
                        await self.push_notices(result['notices'])
                        self.delivered.add(receipt)
                        self.record(dict(event='field_pickup_committed',oid=receipt,tid=result['tid'],
                            count=result['count'],replayed=result['replayed']))
                    reply['oid']=receipt
                self.check_context(context,entry,'World changed during field drop')
                reply['ok']=True
        except Exception as exc:
            reply.update(reason=str(exc),retry=isinstance(exc,DeliveryPending))
            self.record(dict(event='field_loot_delivery_failed',action=action,receipt=receipt,
                reason=str(exc),retry=reply['retry']))
        self.post({'type':'field-loot','payload':reply})
