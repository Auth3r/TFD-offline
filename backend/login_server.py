"""Experimental M1 loopback transport. Original client gameplay is unverified.

Login/account, filter and option-preset procedures are implemented locally.
Account snapshots contain saved characters, outfits, companions and vehicles.
Unknown requests close the connection with a compact diagnostic.
"""
import argparse
import asyncio
import json
import secrets
from pathlib import Path
import time
from experience_rewards import notify_character_progress
from protocol import Framer, ProtocolError, frame, rpc, read_rpc, login_response, signed, XOR
from build_info import M1_XOR_KEY
from storage import Store, Missing
from collection_schemas import GAME_COLLECTIONS, GAME_MUTATIONS,GAME_ONEWAY
from progression_schemas import PROGRESSION_REQUESTS, project_response
from wire_schemas import (HANDSHAKE, LOGIN_REQUEST, CLIENT_LOGIN, ACCOUNT_SIMPLE,
                          JUNK_ITEM_FILTER, JUNK_ANCESTOR_FILTER, OPTION_PRESET,
                          JOIN_DEDICATED, JOIN_DEDICATED_RESULT, DEDI_OID, PRIVATE_WORLD_RESPONSE,
                          GAME_ACCOUNT_REQUEST, INVENTORY_SLOT_REQUEST, INVENTORY_SLOTS, BOOST_EFFECTS, TITLE_INVENTORY,
                          defaults, parse, encode, account_snapshot, private_world_snapshot)

ROOT = Path(__file__).resolve().parent


class LocalService:
    IDLE_TIMEOUT = 60
    WORLD_LOAD_TIMEOUT = 300

    def __init__(self, store, game_port=17002, account_name='LocalPlayer',
                 server_version='', log=None, *, world_profile=None):
        self.store = store
        self.game_port = game_port
        self.account_name = account_name
        self.server_version = server_version
        self.world_profile = world_profile
        self.private_world_response_schema = PRIVATE_WORLD_RESPONSE
        if world_profile is not None:
            from world_compat_773919 import FreshWorldProfile773919
            from world_compat_782063 import FreshWorldProfile782063
            from world_compat_785335 import FreshWorldProfile785335
            from world_compat_786341 import FreshWorldProfile786341
            if type(world_profile) not in (FreshWorldProfile773919, FreshWorldProfile782063, FreshWorldProfile785335, FreshWorldProfile786341):
                raise ProtocolError('Unsupported explicit world profile')
            world_profile.bind(store)
            self.private_world_response_schema = world_profile.schema
        self.log = log or (lambda event: print(json.dumps(event, ensure_ascii=False), flush=True))
        self.listeners = []
        self.connections = set()
        self.game_channels = {}
        self.dormant_sessions = {}
        self.world_contexts = {}
        self.progress_bridge_ready = False
        self.field_vault_bridge_ready = False
        self.on_character_progress = None
        self.on_equipment_selection = None
        self.on_axium_drop_zone_c_claimed = None
        self.instance_entry_enabled = False
        self.instance_risk_enabled = False
        self.instance_assignments = {}
        self.peer_profiles = None
        self.multiplayer_travel = None
        self.multiplayer_matching = None
        self.multiplayer_game = None
        self.challenges_enabled = False
        self._save_keeper = None
        self._inventory_jobs = set()
        self._closing = False

    async def dispatch_game_request(self, account, procedure, body, request_id=None):
        if self.multiplayer_matching is not None and procedure in (1310, 1311, 3300):
            reply = await self.multiplayer_matching.request(account, procedure, body)
            if reply is not None:
                return reply
        # These handlers only mutate transaction-local inventory. Keep world,
        # travel and quest state on the event loop. The caller awaits each reply,
        # preserving wire order on a connection.
        if procedure not in (104,106,401,402,413):
            return self.game_request(account, procedure, body)
        if self._closing:
            raise ProtocolError('Local service is closing')
        submitted = time.perf_counter()

        def work():
            from request_performance import collect
            started = time.perf_counter()
            outcome = 'failed'
            with collect() as metrics:
                try:
                    result = self.game_request(account, procedure, body)
                    outcome = 'handled'
                    return result
                finally:
                    finished = time.perf_counter()
                    duration = (finished - submitted) * 1000
                    self.event('GameService', 'inventory_request_slow' if duration >= 500 else 'inventory_request_timing',
                        procedure=procedure, request_id=request_id, result=outcome,
                        duration_ms=round(duration,3), handler_ms=round((finished-started)*1000,3),
                        worker_queue_ms=round((started-submitted)*1000,3),
                        **{key:round(value,3) for key,value in metrics.items()})

        job = asyncio.create_task(asyncio.to_thread(work))
        self._inventory_jobs.add(job)
        def finished(task):
            self._inventory_jobs.discard(task)
            # A disconnected client can cancel its waiter, but never its commit.
            # Retrieve any eventual exception while retaining it for normal await.
            if not task.cancelled():task.exception()
        job.add_done_callback(finished)
        return await asyncio.shield(job)

    async def push_game_notices(self, account_uid, notices):
        """Send committed deltas on this account's active private-world socket."""
        channels=[(writer,mode) for writer,(uid,mode) in self.game_channels.items()
                  if uid==account_uid and not writer.is_closing()]
        if not channels:return False
        for writer,mode in channels:
            for procedure,body in notices:
                writer.write(frame(rpc(-1,20000,signed(procedure,16)+body),M1_XOR_KEY if mode==XOR else None))
            await writer.drain()
        return True

    async def dispatch_world_request(self, account, procedure, body, context, *,
                                     pending=False, request_id=None, receipt=None):
        """Execute one account's world operation with an explicit world context.

        Standalone sockets and room relay receivers share the same handlers and
        their existing ownership checks. A shared packet is split before here.
        """
        if procedure in (10803,10807,10808,11401,11402,11403):
            if pending or context is None:raise ProtocolError('Mission wave outside an entered world')
            from feedback_actions import handle
            return handle(self,account,procedure,body,context)
        if procedure==160:
            if request_id is None or request_id<0 or pending or context is None or not receipt:
                raise ProtocolError('Global event reward outside an entered private world')
            from global_event_rewards import handle
            return handle(self,account,body,context,receipt=receipt)
        if procedure==10802:
            if request_id is not None and request_id<0 or pending or context is None or not receipt:
                raise ProtocolError('Mission success outside an entered private world')
            from mission_protocol import handle
            reply=handle(self,account,body,receipt,map_id=context['map_template_id'])
            context['mission_receipts'][reply.mission_id]=reply.mission_receipt
            return reply
        if procedure in (11304,1329):
            if pending:raise ProtocolError('Instance event during travel')
            from session_rpc import handle
            return handle(self,account,procedure,body,context)
        if procedure == 10903:
            from gameplay_actions import handle
            return handle(self, account, procedure, body, None if pending else context)
        if procedure in (3303,10800,11326):
            if pending:raise ProtocolError('Container event during travel')
            from gameplay_actions import handle
            return handle(self,account,procedure,body,context)
        if procedure in (10133,11332,11333):
            if pending:raise ProtocolError('Trial event during travel')
            from trial_cycles import handle
            return handle(self,account,procedure,body,context)
        if procedure in (11312,11313,11322):
            if pending:raise ProtocolError('Instance event during travel')
            from observed_rpc import handle
            return handle(self,account,procedure,body,context)
        return await self.dispatch_game_request(account,procedure,body,request_id)

    def advance_quests(self, account_uid, requests, *, force_complete=False):
        if self.challenges_enabled:
            from challenge_progress import initialize
            initialize(self.store,account_uid,include_events=False)
        saved=self.store.advance_quests(account_uid,requests,play_samples=self.dormant_samples(account_uid),
            rewards_enabled=self.progress_bridge_ready and self.on_character_progress is not None,force_complete=force_complete)
        rejected=[{'quest_id':r['questTid'],'parameter':r['paramIndex'],'reason':v['reason']}
                  for r,v in zip(requests,saved['Responses']) if v['reason'] not in (1,3)]
        if rejected:
            self.event('GameService','quest_progress_rejected',count=len(rejected),
                requests=rejected[:128],reward_delivery_ready=bool(self.progress_bridge_ready and self.on_character_progress is not None))
        if saved['Completed'] and self.on_equipment_selection is not None:
            from gameplay_catalog import quests
            from quest_advanced_rewards import reward_rows
            if any(row['AutoEquip'] for tid in saved['Completed'] if quests()[tid]['RewardAdvanced'] for row in reward_rows(tid)):
                try:self.on_equipment_selection(account_uid)
                except Exception as exc:self.event('GameService','equipment_selection_sync_failed',error=str(exc))
        if saved['CharacterChanges']:
            notify_character_progress(self, account_uid, saved['CharacterChanges'])
            self.event('GameService','quest_experience_committed',account_uid=account_uid,
                characters=len(saved['CharacterChanges']))
        return saved

    def event(self, service, action, **values):
        # No request bodies, account/platform names, tickets or session tokens.
        self.log({'time': int(time.time()), 'service': service, 'event': action, **values})

    def authenticate_login(self, request):
        """Legacy diagnostic identity. The launcher overrides this with a ticket."""
        return self.store.local_account(self.account_name)

    def simple_account_snapshot(self, account):
        from field_location import city_start, restore_field_difficulty
        from inventory_transactions import InventoryTransaction
        from profile_progress import medal_snapshot
        from quest_flags import completed_flags

        uid = account['AccountUid']
        snapshot = account_snapshot(
            account, self.store.list_characters(uid), self.store.selected_character(uid), self.store.load_mastery(uid),
            cosmetics=self.store.load_collection(uid, 'customize_inventory')['Value'],
            equipment=self.store.load_collection(uid, 'equipment_inventory')['Value'],
            support=self.store.load_collection(uid, 'support_inventory')['Value'],
            eigenfactor=self.store.load_collection(uid, 'eigenfactor_progress')['Value'],
            city_start=city_start(self.store, uid))
        snapshot['CompletedQuestFlags'] = completed_flags(self.store.load_collection(uid, 'quest_info')['Value'])
        with self.store.connection() as db:
            snapshot.update(medal_snapshot(InventoryTransaction(db, uid)))
            restore_field_difficulty(db, uid, snapshot)
        return snapshot

    def reserve_world(self, account, request):
        # A valid notice is useful for diagnostics, but there is no world runtime
        # yet. Native enum 148fa6e50: 2 = DediNotReady; never advertise success.
        result = defaults(JOIN_DEDICATED_RESULT)
        result['Reason'] = 2
        return result

    def game_request(self, account, procedure, body):
        self.event('GameService','game_request',procedure=procedure)
        if procedure in (2250,3101,3102):
            from profile_progress import handle
            return handle(self,account,procedure,body)
        if procedure==2110:
            from battle_pass_rewards import handle
            return handle(self,account,body)
        from trial_cycle_schemas import NAMES as TRIAL_CYCLES
        if procedure in TRIAL_CYCLES:
            from trial_cycles import handle
            return handle(self,account,procedure,body)
        from player_feedback_schemas import NAMES as FEEDBACK
        from feedback_schemas import NAMES as NEW_FEEDBACK
        if procedure in NEW_FEEDBACK:
            from feedback_actions import handle
            return handle(self,account,procedure,body)
        if procedure in FEEDBACK:
            from player_feedback_actions import handle
            return handle(self,account,procedure,body)
        from housing import handle as handle_housing
        from housing_schemas import NAMES as HOUSING
        if procedure in HOUSING:return handle_housing(self,account,procedure,body)
        if procedure==3415:
            from home_exit import handle
            return handle(self,account,body)
        from gameplay_actions import PROCEDURES as GAMEPLAY_ACTIONS,handle as handle_action
        if procedure in GAMEPLAY_ACTIONS:return handle_action(self,account,procedure,body)
        from session_rpc import handle as handle_session
        from session_rpc_schemas import NAMES as SESSION
        if procedure in SESSION:return handle_session(self,account,procedure,body)
        from observed_rpc import handle as handle_observed
        from observed_rpc_schemas import NAMES as OBSERVED
        if procedure in OBSERVED:return handle_observed(self,account,procedure,body)
        from instance_queries import handle as handle_instance_query
        from instance_query_schemas import NAMES as INSTANCE_QUERIES
        if procedure in INSTANCE_QUERIES:return handle_instance_query(self,account,procedure,body)
        from instance_matching import handle as handle_matching
        if procedure in (1310,1311,3300):return handle_matching(self,account,procedure,body)
        from interactions import PROCEDURES,handle as handle_interaction
        if procedure in PROCEDURES:return handle_interaction(self,account,procedure,body)
        from network_expansion import handle as handle_expansion
        from network_expansion_schemas import NAMES as EXPANSION
        if procedure in EXPANSION:return handle_expansion(self,account,procedure,body)
        from support_schemas import SUPPORT_MUTATIONS
        from support_items import handle as handle_support
        if procedure in SUPPORT_MUTATIONS:return handle_support(self,account,procedure,body)
        from switching_schemas import SWITCH_MUTATIONS
        from switching import handle as handle_switch
        if procedure in SWITCH_MUTATIONS:return handle_switch(self,account,procedure,body)
        if procedure in GAME_ONEWAY:
            request=parse(GAME_ONEWAY[procedure],body)
            if request['AccountUid']!=account['AccountUid']:raise ProtocolError('nested request account mismatch')
            try:
                saved=self.store.track_quest(account['AccountUid'],request['QuestTid'],request['TrackingType'],procedure==1006)
            except ValueError as exc:
                if isinstance(exc,ProtocolError):raise
                self.event('GameService','quest_tracker_rejected',procedure=procedure,quest_id=request['QuestTid'],reason=str(exc))
                return None
            self.event('GameService','quest_tracker_saved',procedure=procedure,revision=saved['Revision'],changed=saved['Changed'])
            return None  # Native sender registers no callback; no fabricated ACK.
        from quest_actions import handle as handle_quest_action
        from quest_action_schemas import QUEST_ACTIONS
        if procedure in QUEST_ACTIONS:return handle_quest_action(self,account,procedure,body)
        if procedure in GAME_MUTATIONS:
            request_schema,response_schema=GAME_MUTATIONS[procedure]
            request=parse(request_schema,body)
            if request['AccountUid']!=account['AccountUid']:
                raise ProtocolError('nested request account mismatch')
            requested_ids=[x['Id'] for x in request['QuestTids']['Ids']] if procedure==11002 else None
            try:
                if procedure==3407:
                    saved=self.store.update_agit(account['AccountUid'],option=request['Request']['Option'])
                    response={'Result':True,'Option':saved['Value']['Option']}
                elif procedure==3412:
                    saved=self.store.update_agit(account['AccountUid'],public_setting=request['Request']['Value'])
                    response={'Result':True}
                elif procedure==11002:
                    saved=self.store.start_quests(account['AccountUid'],requested_ids)
                    response={'StartRequestQuestIds':[{'Id':tid} for tid in saved['Accepted']]}
                elif procedure==11005:
                    saved=self.advance_quests(account['AccountUid'],request['RequestList']['requests'])
                    response={'responses':saved['Responses']}
            except ValueError as exc:
                if procedure==11005 or isinstance(exc,ProtocolError):raise  # Invalid batches cannot receive an incorrectly sized success array.
                # A valid packet with an invalid setting gets the native failure
                # result. Parsing errors are rejected before any database write.
                response=defaults(response_schema)
                if procedure==11002:
                    from quest_catalog import catalog
                    known=catalog()
                    unknown_ids=[tid for tid in dict.fromkeys(requested_ids) if type(tid) is int and tid not in known][:16]
                    self.event('GameService','quest_start_rejected',procedure=procedure,reason=str(exc),
                               requested_count=len(requested_ids),unknown_quest_ids=unknown_ids)
                else:
                    self.event('GameService','agit_update_rejected',procedure=procedure)
            else:
                extra={}
                if procedure==11002:
                    extra={'accepted':len(saved['Accepted']),'created':len(saved['Created'])}
                    if saved.get('Unknown'):
                        extra['unknown_quest_ids']=saved['Unknown'][:16]
                elif procedure==11005:
                    extra={'accepted':sum(r['reason']==1 for r in saved['Responses']),'completed':len(saved['Completed'])}
                self.event('GameService',{11002:'quests_started',11005:'quests_progressed'}.get(procedure,'agit_updated'),procedure=procedure,
                           revision=saved['Revision'],changed=saved['Changed'],**extra)
            from world_progress import GameReply
            return GameReply(encode(response_schema,response),saved.get('Notices',()) if procedure==11005 else ())
        if procedure in GAME_COLLECTIONS:
            from inventory_schemas import INITIALIZATION_REQUEST,ITEM_TYPES
            request_schema=PROGRESSION_REQUESTS.get(procedure,
                INVENTORY_SLOT_REQUEST if procedure==117 else INITIALIZATION_REQUEST if procedure==121 else
                [] if procedure==608 else GAME_ACCOUNT_REQUEST)
            request=parse(request_schema,body)
            # 608 carries no body; the authenticated outer session selects its account.
            if procedure!=608 and request['AccountUid']!=account['AccountUid']:
                raise ProtocolError('nested request account mismatch')
            key,schema=GAME_COLLECTIONS[procedure]
            if procedure==1708 and self.challenges_enabled:
                from inventory_transactions import InventoryTransaction
                from offline_calendar import participable_events
                from protocol import utc_ticks
                with self.store.connection() as db:
                    db.execute('BEGIN')
                    if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account['AccountUid'],)).fetchone():
                        raise Missing('Account not found')
                    value=participable_events(InventoryTransaction(db, account['AccountUid']), utc_ticks())
                return encode(schema,value)
            active_events = None
            if procedure==1004 and self.challenges_enabled:
                from challenge_progress import initialize
                active_events = initialize(self.store,account['AccountUid'])
            if procedure==1702:
                from attendance_progress import initialize
                initialize(self.store,account['AccountUid'])
            if procedure==117:
                from battle_pass_benefits import refresh_slots
                refresh_slots(self.store,account['AccountUid'])
            saved=self.store.load_collection(account['AccountUid'],key)
            notices = []
            if procedure == 1004 and any(r['Type'] in (0, 100) for r in request['GetTypes']['Types']):
                # A quest-only import may precede character selection, after the store opened.
                from quest_catalog import pending_battlefield_updates
                pending = pending_battlefield_updates(saved['Value'])
                if pending:
                    result = self.advance_quests(account['AccountUid'], pending)
                    notices.extend(result['Notices'])
                    if result['Changed']:
                        saved = self.store.load_collection(account['AccountUid'], key)
            if procedure == 1004 and any(r['Type'] in (21, 100) for r in request['GetTypes']['Types']):
                pending = [q['QuestId'] for group in saved['Value']['QuestGroups'] if group['QuestType'] == 21
                           for q in group['QuestInfos'] if q['CompleteState'] == 0]
                if pending:
                    from dormant_quests import refresh
                    uid = account['AccountUid']
                    result = refresh(self.store, uid, self.dormant_samples(uid), pending)
                    notices.extend(result['Notices'])
                    if result['Changed']:
                        saved = self.store.load_collection(uid, key)
            self.event('GameService','account_collection',procedure=procedure,
                       collection=key,revision=saved['Revision'])
            source = saved['Value']
            if procedure == 1010 and any(r['Type'] == 1 for r in request['QuestTypes']['Types']):
                from command_orders import preview
                source = preview(source)
            elif procedure == 1004 and any(r['Type'] in (18, 100) for r in request['GetTypes']['Types']):
                if any(g['QuestType'] == 18 and g['QuestInfos'] for g in source['QuestGroups']):
                    from command_orders import sync
                    def refresh(value, db):
                        sync(db, account['AccountUid'], value)
                        return {'Value': value}
                    source = self.store._change_quests(account['AccountUid'], refresh)['Value']
            value=project_response(procedure,source,request,active_event_quests=active_events)
            if procedure==1558:
                from interaction_cosmetics import owned_cosmetic_snapshot
                value=owned_cosmetic_snapshot(value)
            if procedure==1702:
                from attendance_progress import client_counts
                value=client_counts(value)
            if procedure==1708:
                from offline_calendar import enabled
                if enabled():value={'ChallengeEventTids':[],'BoostingEventTids':[]}
            if procedure==121:
                if request['ItemType'] not in ITEM_TYPES:raise ProtocolError('unknown initialization item type')
                value={'InitializationDataList':[row for row in value['InitializationDataList'] if row['ItemType']==request['ItemType']]}
            if notices:
                from world_progress import GameReply
                return GameReply(encode(schema, value), notices)
            return encode(schema,value)
        return self.unknown_game_request(procedure, body)

    def unknown_game_request(self, procedure, body):
        self.event('GameService','unsupported_procedure',procedure=procedure,
                   body_bytes=len(body.data)-body.pos)
        raise ProtocolError('unsupported nested GameService procedure')

    async def start(self, login_port=17001, game_port=None):
        if game_port is not None: self.game_port = game_port
        self._closing = False
        try:
            self._save_keeper = self.store.keep_open()
            self._save_keeper.__enter__()
            for service, port in [('ClientService', self.game_port), ('LoginService', login_port)]:
                listener = await asyncio.start_server(
                    lambda r, w, s=service: self.handle(s, r, w), '127.0.0.1', port)
                self.listeners.append(listener)
                actual = listener.sockets[0].getsockname()[1]
                if service == 'ClientService': self.game_port = actual
                else: self.login_port = actual
        except BaseException:
            await self.close()
            raise
        return self

    async def close(self):
        self._closing = True
        if self.peer_profiles is not None:
            self.peer_profiles.close()
        for listener in self.listeners: listener.close()
        # Recent asyncio waits for active transports in Server.wait_closed().
        # Close accepted connections first, so shutdown does not wait for the
        # 60-second request timeout while a client is still connected.
        for writer in tuple(self.connections): writer.close()
        for writer in tuple(self.connections):
            try: await writer.wait_closed()
            except OSError: pass
        for listener in self.listeners: await listener.wait_closed()
        self.listeners.clear()
        if self._inventory_jobs:
            await asyncio.gather(*tuple(self._inventory_jobs), return_exceptions=True)
        if self._save_keeper is not None:
            keeper,self._save_keeper = self._save_keeper,None
            keeper.__exit__(None,None,None)

    def dormant_samples(self, uid):
        return (s.sample() for s in self.dormant_sessions.values() if s.uid == uid)

    def end_dormant_session(self, writer):
        session = self.dormant_sessions.get(writer)
        if session is not None:
            from dormant_quests import milestones, refresh
            refresh(self.store, session.uid, [session.sample()], milestones())
            del self.dormant_sessions[writer]

    async def handle(self, service, reader, writer):
        self.connections.add(writer)
        framer = Framer(M1_XOR_KEY)
        ready = False
        handshake_seen = False
        login_done = False
        account = None
        request_id = procedure = body = None
        client_state_2010 = None
        private_world = None
        private_world_pending = False
        world_load_deadline = None
        logged_out = False
        mission_session = secrets.token_hex(12)
        self.event(service, 'connected')
        try:
            while True:
                # The game thread can pause socket traffic while loading a map.
                # Only a successful local reservation gets this bounded grace;
                # heartbeats and rejected joins never extend its deadline.
                loading = private_world_pending and world_load_deadline is not None
                timeout = (max(0, world_load_deadline - time.monotonic())
                           if loading else self.IDLE_TIMEOUT)
                try:
                    chunk = await asyncio.wait_for(reader.read(65536), timeout=timeout)
                except TimeoutError:
                    self.event(service, 'connection_timeout',
                               reason='world_load_timeout' if loading else 'idle_timeout',
                               timeout_seconds=self.WORLD_LOAD_TIMEOUT if loading else self.IDLE_TIMEOUT,
                               procedure=procedure, request_id=request_id)
                    return
                if not chunk:
                    break
                for payload, mode in framer.feed_packets(chunk):
                    request_started = time.perf_counter()
                    body = None
                    notifications=[]
                    notices_before_reply=False
                    axium_claim_world = None
                    request_id, procedure, body = read_rpc(payload)
                    self.event(service, 'request', request_id=request_id, procedure=procedure,
                               body_bytes=len(payload)-body.pos,frame_mode=hex(mode),
                               dictionary_entries=len(body.dictionary or ()))
                    if procedure == 30001:
                        if handshake_seen: raise ProtocolError('duplicate handshake')
                        handshake = parse(HANDSHAKE, body)
                        if not handshake['Signature']: raise ProtocolError('empty handshake signature')
                        # 30001 is directional: client -> server carries the
                        # transport signature; server -> client signals VERSION
                        # FAILURE (14352e260 / 14342aec0 -> 143bd9b60).
                        # Successful acceptance has no ACK. Echoing 30001 opens
                        # the game's "server version too low" dialog.
                        ready = True
                        handshake_seen = True
                        self.event(service, 'handshake_accepted', request_id=request_id)
                        continue
                    elif not ready and not (service == 'ClientService' and procedure == 1003):
                        raise ProtocolError('request before transport handshake')
                    elif service == 'LoginService' and procedure == 1:
                        if login_done: raise ProtocolError('duplicate login on connection')
                        request = parse(LOGIN_REQUEST, body)
                        account = self.authenticate_login(request)
                        token = self.store.issue_session(account['AccountUid'])
                        if not 1 <= self.game_port <= 65535: raise ProtocolError('invalid game port')
                        # Native port storage is int16; preserve its 16-bit representation.
                        signed_port = self.game_port if self.game_port < 32768 else self.game_port-65536
                        answer = rpc(request_id, 1, login_response({
                            'LoginResultType': 1, 'GameServerAddr': '127.0.0.1', 'Port': signed_port,
                            'GameServerIndex': 1, 'GameServerVersion': self.server_version,
                            'SessionToken': token, 'AccountUid': account['AccountUid'],
                            'AccountName': account['Name'], 'ForcedCrossPlayOff': True, 'QueueNumber': 0,
                        }))
                        login_done = True
                        account = None  # Authentication on ClientService is a separate connection.
                    elif service == 'ClientService' and procedure == 1003:
                        if account is not None: raise ProtocolError('duplicate client login')
                        credentials = parse(CLIENT_LOGIN,body)
                        # Original flow sends 1003 first, then 30001 (probes 18/19).
                        # The codec fixture sends 30001 first. Both orders require
                        # a valid SQL session; handshake_seen tracks the later signature.
                        if not ready:
                            self.event(service, 'implicit_session_handshake')
                            ready = True
                        try:
                            account, session = self.store.open_game_session(
                                credentials['Token'], record_event_login=self.challenges_enabled)
                            if session is not None:
                                self.dormant_sessions[writer] = session
                            logged_out = False
                            result = 1
                        except Missing:
                            result = 8
                        answer = rpc(request_id,procedure,signed(result))
                    elif service == 'ClientService' and procedure in (1010,1011,1012,1013):
                        if account is None: raise ProtocolError('filter settings before authentication')
                        key,schema = ('junk_item_filter',JUNK_ITEM_FILTER) if procedure < 1012 else ('junk_ancestor_filter',JUNK_ANCESTOR_FILTER)
                        if procedure in (1010,1012):
                            body.finish()
                            answer = rpc(request_id,procedure,encode(schema,self.store.load_filter(account['AccountUid'],key)))
                        else:
                            self.store.save_filter(account['AccountUid'],key,parse(schema,body))
                            answer = rpc(request_id,procedure,b'\x01')
                    elif service == 'ClientService' and procedure == 2010:
                        if account is None: raise ProtocolError('client state before authentication')
                        # 1443c3df0 sends exactly one byte with no response callback.
                        # Semantic name is still under investigation; connection-local only.
                        client_state_2010=body.take(1)[0];body.finish()
                        self.event(service,'client_state_2010',value=client_state_2010)
                        continue
                    elif service == 'ClientService' and procedure in (3451,3452,3454,3455):
                        if account is None: raise ProtocolError('option preset before authentication')
                        category=body.signed()
                        if procedure in (3451,3452):
                            index=body.signed() if procedure==3451 else None
                            body.finish()
                            preset=self.store.load_option_preset(account['AccountUid'],category,index)
                            answer=rpc(request_id,procedure,encode(OPTION_PRESET,preset))
                        else:
                            # Native 144dd83c0/144dd8550 send one-way updates, with no response functor.
                            if procedure==3454:
                                self.store.save_option_preset(account['AccountUid'],category,parse(OPTION_PRESET,body))
                            else:
                                index=body.signed();body.finish()
                                self.store.select_option_preset(account['AccountUid'],category,index)
                            self.event(service,'one_way_persisted',request_id=request_id,procedure=procedure)
                            continue
                    elif service == 'ClientService' and procedure == 30004:
                        if account is None: raise ProtocolError('keepalive before authentication')
                        # Timer 143bfaea0 uses request -1 and empty 30004. There is
                        # no response callback/receive branch for this notification.
                        if request_id != -1: raise ProtocolError('invalid keepalive request id')
                        body.finish()
                        self.event(service,'keepalive_received',procedure=procedure)
                        continue
                    elif service == 'ClientService' and procedure == 3400:
                        if account is None:raise ProtocolError('ClientService 3400 before authentication')
                        if request_id<0:raise ProtocolError('invalid ClientService 3400 request id')
                        # 144dc5ba0 writes i32 then i16, increments the counter,
                        # registers no callback and has no receive branch.
                        # This is unrelated to nested GameService 3400 (Agit).
                        field0,field1=body.signed(32),body.signed(16);body.finish()
                        self.event(service,'client_notification_3400',field0=field0,field1=field1)
                        continue
                    elif service == 'ClientService' and procedure == 2012:
                        if account is None:raise ProtocolError('2012 before authentication')
                        if request_id<0:raise ProtocolError('invalid 2012 request id')
                        # 1443c3f10 emits four i32 values, getter key order 2,3,0,4.
                        # Unlike 3550 it increments the request counter, but does
                        # not register a response callback; no 2012 receive branch.
                        values=[body.signed(32) for _ in range(4)];body.finish()
                        if any(v not in (0,1,2) for v in values):raise ProtocolError('invalid 2012 state value')
                        self.event(service,'client_state_2012',values=values)
                        continue
                    elif service == 'ClientService' and procedure in (2400,3111,3112):
                        if account is None:raise ProtocolError('social notification before authentication')
                        # Social opens with 2400 (in-game friend refresh), then
                        # 3111 (block-list refresh), observed in the launcher run.
                        # Original senders 144dd64a0/144dd6970/144dd69e0 use
                        # 143be15f0: request -1, empty body, no ACK callback.
                        # 3112's wire shape is verified; its UI role is not.
                        # This transport support does not implement list updates.
                        if request_id!=-1:raise ProtocolError('invalid social notification request id')
                        body.finish()
                        self.event(service,f'client_notification_{procedure}',procedure=procedure)
                        continue
                    elif service == 'ClientService' and procedure in (2100,2101):
                        if account is None:raise ProtocolError('chat before authentication')
                        if request_id<0:raise ProtocolError('invalid chat request id')
                        # Target 59784: top-level ClientService, no GameService tag.
                        # 4eb74f0: UI, Type:u8, Language, Message, LinkType:u8, LinkId:i64.
                        # 4eb7640: UI, Language, ReceiverName, Message, LinkType:u8, LinkId:i64.
                        # Both bytes are raw enums; LinkId uses plain zigzag, even
                        # when the RPC envelope carries an object dictionary.
                        body.string()
                        if procedure==2100:body.take(1)
                        else:body.string()
                        body.string();body.string();body.take(1);body.signed(64);body.finish()
                        # Solo mode has no remote chat delivery. The native shared
                        # 2100/2101 receive branch reads exactly one signed i32.
                        # Offline=10 reaches the normal chat error UI; never send
                        # Success=1, ServerDown=-1 or a fabricated chat notice.
                        answer=rpc(request_id,procedure,signed(10,32))
                        self.event(service,'solo_chat_unavailable',procedure=procedure,result=10)
                    elif service == 'ClientService' and procedure == 3504:
                        if account is None:raise ProtocolError('field-void score before authentication')
                        if request_id<0:raise ProtocolError('invalid field-void score request id')
                        from world_progress_schemas import FIELD_VOID_SCORE_REQUEST,FIELD_VOID_SCORE_RESPONSE
                        from world_progress import field_void_score
                        request=parse(FIELD_VOID_SCORE_REQUEST,body)
                        value=field_void_score(self.store,account['AccountUid'],request)
                        if value is None:
                            # Participation without a saved rank is missing evidence,
                            # not a zero-score success or a reason to end this session.
                            self.event(service,'field_void_score_unavailable',procedure=procedure,
                                       board_type=request['BoardType'],contents_tid=request['ContentsTid'])
                            continue
                        answer=rpc(request_id,procedure,encode(FIELD_VOID_SCORE_RESPONSE,value))
                        self.event(service,'field_void_score_unranked',procedure=procedure,
                                   board_type=request['BoardType'],contents_tid=request['ContentsTid'])
                    elif service == 'ClientService' and procedure in (2015,3550):
                        if account is None:raise ProtocolError('notification before authentication')
                        # Both 3550 and 2015 arrive during the native prologue,
                        # before any 1110 reservation (launcher traces 2026-10-27).
                        # Neither carries a world identity or allocates a world.
                        # Original senders 144dd5e10 / 144dd9a20 -> 143be15f0:
                        # request -1, no fields and no response callback.
                        # Exact business name remains unverified.
                        if request_id!=-1:raise ProtocolError('invalid notification request id')
                        body.finish()
                        self.event(service,f'client_notification_{procedure}',procedure=procedure)
                        continue
                    elif service == 'ClientService' and procedure == 10000:
                        if account is None: raise ProtocolError('10000 before authentication')
                        # 144dd9a90 -> 144dc6940 sends an empty request. The native
                        # 144dc3e60 receive branch reads one bool (semantic name pending).
                        body.finish()
                        answer = rpc(request_id,procedure,b'\x01')
                    elif service == 'ClientService' and procedure == 1004:
                        if account is None: raise ProtocolError('account snapshot before authentication')
                        body.finish()
                        snapshot = self.simple_account_snapshot(account)
                        answer = rpc(request_id,procedure,encode(ACCOUNT_SIMPLE,snapshot,context='account_snapshot'))
                    elif service == 'ClientService' and procedure == 2006:
                        if account is None: raise ProtocolError('character creation before authentication')
                        if request_id < 0: raise ProtocolError('invalid character creation request id')
                        from character_creation import CREATE_DEFAULT_PLAYER_SET
                        # ServerCreateDefautPlayerSet -> 1443f6f50 -> 144dd58e0
                        # -> 144dc73f0. The body is a raw little-endian int32;
                        # the receive dispatcher decodes ACCOUNT_SIMPLE.
                        request = parse(CREATE_DEFAULT_PLAYER_SET, body)
                        saved = self.store.create_default_player_set(account['AccountUid'], request['DefaultPlayerSetId'])
                        snapshot = self.simple_account_snapshot(account)
                        answer = rpc(request_id, procedure, encode(ACCOUNT_SIMPLE, snapshot))
                        self.event(service, 'initial_descendant_saved', default_set_id=request['DefaultPlayerSetId'],
                                   character_tid=saved['Character']['Tid']['Id'], created=saved['Created'])
                    elif service == 'ClientService' and procedure == 10100:
                        if account is None: raise ProtocolError('shop click record before authentication')
                        from client_notifications import read_cash_shop_click_records
                        records=read_cash_shop_click_records(body)
                        self.event(service,'cash_shop_click_records_received',procedure=procedure,
                                   category_records=len(records['CategoryClickRecords']),
                                   subcategory_records=len(records['SubCategoryClickRecords']),
                                   product_records=len(records['ProductClickRecords']))
                        # Analytics notification only: the native sender has no
                        # response callback and makes no purchase or currency change.
                        continue
                    elif service == 'ClientService' and procedure == 1110:
                        if account is None: raise ProtocolError('world request before authentication')
                        request = parse(JOIN_DEDICATED,body)
                        from instance_matching import claim_world
                        result = (self.multiplayer_travel.claim(account,request)
                                  if self.multiplayer_travel is not None else None)
                        if result is None:result = claim_world(self,account,request)
                        if result is None:result = self.reserve_world(account,request)
                        info = result['SelectedDedicatedServerInfo']
                        # A rejected destination must not erase the entered
                        # world or an earlier valid pending reservation.
                        if result['Reason']==1:
                            private_world = info if info['Standalone'] else None
                            if self.multiplayer_game is not None:
                                self.multiplayer_game.remote_reserved(account,info,writer)
                            # Native order: reserve destination, leave old world,
                            # then enter. Keep the pending destination over 1401.
                            private_world_pending = private_world is not None
                            world_load_deadline = (time.monotonic() + self.WORLD_LOAD_TIMEOUT
                                                   if private_world_pending else None)
                        # The original sender has no response functor. Notify the
                        # 1120 multicast delegate; do not echo procedure 1110.
                        answer = rpc(-1,1120,encode(JOIN_DEDICATED_RESULT,result))
                        self.event(service,'world_reservation',map_template_id=request['MapTemplateId'],
                                   map_sub_data=request['MapSubData'],private=request['PrivateField'],
                                   check_unlock=request['CheckUnlock'],modifiers=request['Modifiers'],
                                   result=result['Reason'])
                        writer.write(frame(answer,M1_XOR_KEY if mode==XOR else None))
                        await writer.drain()
                        self.event(service,'notification',request_id=-1,procedure=1120,
                                   cause_request_id=request_id)
                        continue
                    elif service == 'ClientService' and procedure == 1400:
                        if account is None: raise ProtocolError('private world before authentication')
                        oid = parse(DEDI_OID,body)
                        peer_body = (self.peer_profiles.resolve(account['AccountUid'], oid)
                                     if self.peer_profiles is not None else None)
                        if peer_body is not None:
                            if self.world_profile is not None:
                                raise ProtocolError('Remote profile has no verified773919 world schema')
                            # A remote component's profile request shares the host's
                            # authenticated socket. It must not consume the host's
                            # reservation, replace its world context or read its save.
                            answer = rpc(request_id, procedure, peer_body)
                            writer.write(frame(answer, M1_XOR_KEY if mode == XOR else None))
                            await writer.drain()
                            self.event(service, 'multiplayer_profile_served')
                            continue
                        if private_world is None: raise ProtocolError('private world without local reservation')
                        # In the original Standalone path the request uses an empty Oid
                        # (probe 36); a nonempty Oid must match this connection's allocation.
                        if oid not in (defaults(DEDI_OID),private_world['Oid']):
                            raise ProtocolError('private world reservation mismatch')
                        from world_snapshot import build_world_snapshot
                        snapshot=build_world_snapshot(self.store,account,private_world['MapTemplateId'],
                                                      entered=True,map_sub_data=private_world['MapSubData'])
                        if self.world_profile is not None:
                            snapshot=self.world_profile.project(snapshot,account)
                        answer=rpc(request_id,procedure,encode(self.private_world_response_schema,snapshot))
                        private_world_pending = False
                        world_load_deadline = None
                        assignment=self.instance_assignments.pop(account['AccountUid'],None)
                        self.world_contexts[writer]={'map_template_id':private_world['MapTemplateId'],
                            'map_sub_data':dict(private_world['MapSubData']),
                            'account_uid':account['AccountUid'],'world_id':secrets.token_hex(16),
                            'instance_attributes':assignment['attributes'] if assignment else {},
                            'native_risk':assignment.get('native_risk', {}) if assignment else {},
                            'mission_receipts':{}}
                        if self.multiplayer_game is not None:
                            shared=self.multiplayer_game.host_entered(account,private_world,assignment,writer)
                            if shared is not None:self.world_contexts[writer]=shared
                        # Match the exact native 1400 callback without changing wire time.
                        self.world_contexts[writer]['native_loot_entry']=f'{request_id}:{snapshot["ServerTimeSync"]}'
                        self.event(service,'private_world_account',character_count=len(snapshot['Account']['Inventory']['Characters']),
                                   map_template_id=private_world['MapTemplateId'],map_sub_data=private_world['MapSubData'],
                                   account_entry_zone=snapshot['Account']['LastBattleZoneId'],
                                   mastery_level=snapshot['Account']['MasteryLevel'],
                                   mastery_exp=snapshot['Account']['MasteryExp'])
                    elif service == 'ClientService' and procedure == 1401:
                        if account is None and not logged_out:raise ProtocolError('world leave before authentication')
                        if request_id<0:raise ProtocolError('invalid world leave request id')
                        body.finish()
                        # 144dd5660 -> 144dc6940 registers a bool callback for
                        # empty LeavePrivateWorld. Repeated leave is idempotent.
                        # An already reserved destination is not the old world.
                        if self.multiplayer_game is not None:self.multiplayer_game.world_left(writer)
                        if not private_world_pending:private_world = None
                        self.game_channels.pop(writer,None)
                        self.world_contexts.pop(writer,None)
                        answer = rpc(request_id,procedure,b'\x01')
                        self.event(service,'private_world_left',pending_destination=private_world_pending,after_logout=logged_out)
                    elif service == 'ClientService' and procedure == 20000:
                        if account is None: raise ProtocolError('game request before authentication')
                        shared=(self.multiplayer_game.context_for(account,writer,mode)
                                if self.multiplayer_game is not None else None)
                        if private_world is None and shared is None: raise ProtocolError('game request without local reservation')
                        nested = body.signed(16)
                        self.event('GameService','request',request_id=request_id,procedure=nested)
                        receipt=f'mission-rpc:{mission_session}:{account["AccountUid"]}:{request_id}'
                        if shared is not None:
                            result=await self.multiplayer_game.route(account,nested,body,request_id=request_id,receipt=receipt)
                        elif nested == 111:
                            from gameplay_actions import handle_field_vault_debit
                            context = None if private_world_pending else self.world_contexts.get(writer)
                            result = handle_field_vault_debit(self, account, body, context, request_id)
                        else:
                            result = await self.dispatch_world_request(account,nested,body,
                                self.world_contexts.get(writer), pending=private_world_pending,
                                request_id=request_id,receipt=receipt)
                        body.finish()
                        if result is None:
                            # Reserved for diagnostic subclasses collecting missing
                            # procedures. This sends no fabricated success response.
                            from observed_rpc_schemas import ONEWAY as OBSERVED_ONEWAY
                            from network_expansion_schemas import ONEWAY as EXPANSION_ONEWAY
                            event='oneway_request_handled' if nested in set(GAME_ONEWAY)|OBSERVED_ONEWAY|EXPANSION_ONEWAY|{3415,10133,11333,10807,10808,11401,11403} else 'response_deferred'
                            self.event('GameService',event,request_id=request_id,procedure=nested)
                            continue
                        notifications=getattr(result,'notices',())
                        notices_before_reply=getattr(result,'notices_before_reply',False)
                        if (nested == 160 and shared is None and not private_world_pending
                                and getattr(result, 'axium_drop_zone_c_claimed', False)):
                            axium_claim_world = self.world_contexts.get(writer)
                        # A matching success reserves a destination only. The
                        # client's native join controller must send 1110 before
                        # 1120 can be delivered and the old world suspended.
                        answer = rpc(request_id,procedure,signed(nested,16)+result)
                    elif service == 'ClientService' and procedure == 1002:
                        if account is None: raise ProtocolError('logout before authentication')
                        body.string();body.finish()
                        answer = rpc(request_id,procedure,b'\x01')
                        if self.multiplayer_game is not None:self.multiplayer_game.logged_out(writer)
                        self.instance_assignments.pop(account['AccountUid'],None)
                        self.end_dormant_session(writer)
                        account = None
                        logged_out = True
                        private_world = None
                        private_world_pending = False
                        world_load_deadline = None
                    else:
                        self.event(service, 'unsupported_procedure', procedure=procedure)
                        return
                    if service=='ClientService':
                        if account is not None and private_world is not None and not private_world_pending:
                            self.game_channels[writer]=(account['AccountUid'],mode)
                        elif (account is not None and self.multiplayer_game is not None
                                and self.multiplayer_game.context_for(account,writer,mode) is not None):
                            pass
                        else:
                            self.game_channels.pop(writer,None)
                            self.world_contexts.pop(writer,None)
                    if notices_before_reply:
                        for notice_proc,notice_body in notifications:
                            writer.write(frame(rpc(-1,20000,signed(notice_proc,16)+notice_body),M1_XOR_KEY if mode==XOR else None))
                            self.event('GameService','notification',procedure=notice_proc)
                        notifications=[]
                    writer.write(frame(answer,M1_XOR_KEY if mode==XOR else None))
                    for notice_proc,notice_body in notifications:
                        writer.write(frame(rpc(-1,20000,signed(notice_proc,16)+notice_body),M1_XOR_KEY if mode==XOR else None))
                        self.event('GameService','notification',procedure=notice_proc)
                    await writer.drain()
                    if (axium_claim_world is not None and self.on_axium_drop_zone_c_claimed is not None
                            and self.world_contexts.get(writer) is axium_claim_world
                            and self.game_channels.get(writer) == (account['AccountUid'], mode)
                            and not writer.is_closing()):
                        try:
                            self.on_axium_drop_zone_c_claimed(account['AccountUid'], axium_claim_world, request_id)
                        except Exception as exc:
                            # The optional client cleanup must not change the
                            # committed claim or the original connection.
                            try:
                                self.event('GameService', 'native_axium_drop_zone_c_cleanup_unavailable', reason=str(exc))
                            except Exception:
                                pass
                    self.event(service, 'response', request_id=request_id, procedure=procedure,
                               duration_ms=round((time.perf_counter()-request_started)*1000,3))
            if framer.pending: self.event(service, 'truncated_frame_at_eof')
        except OSError as exc:
            self.event(service, 'connection_closed', reason=str(exc))
        except (ProtocolError, ValueError, Missing) as exc:
            # Record bounded decoder cursor diagnostics without altering rejection
            # behavior or leaking login/session credential payloads.
            detail = {}
            if body is not None and getattr(body, 'pos', None) is not None and getattr(body, 'data', None) is not None:
                detail = {'reader_pos': body.pos, 'reader_len': len(body.data)}
                if not ((service == 'LoginService' and procedure == 1)
                        or (service == 'ClientService' and procedure == 1003)):
                    detail['remaining_hex'] = bytes(body.data[body.pos:body.pos + 96]).hex()
            self.event(service, 'connection_rejected', reason=str(exc), procedure=procedure,
                       request_id=request_id, **detail)
        finally:
            if self.multiplayer_game is not None:self.multiplayer_game.detached(writer)
            if service=='ClientService' and account is not None:self.instance_assignments.pop(account['AccountUid'],None)
            self.game_channels.pop(writer,None)
            self.world_contexts.pop(writer,None)
            self.connections.discard(writer)
            writer.close()
            try:
                self.end_dormant_session(writer)
            finally:
                self.dormant_sessions.pop(writer, None)
                try: await writer.wait_closed()
                except OSError: pass


async def serve(args):
    store = Store(args.db)
    service = await LocalService(store, account_name=args.account,
                                 server_version=args.server_version).start(args.login_port,args.game_port)
    print(json.dumps({'login': f'127.0.0.1:{service.login_port}',
                      'client_service': f'127.0.0.1:{service.game_port}',
                      'offline_play_verified': False}), flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        await service.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=ROOT/'data/characters.sqlite3')
    parser.add_argument('--login-port', type=int, default=17001)
    parser.add_argument('--game-port', type=int, default=17002)
    parser.add_argument('--account', default='LocalPlayer')
    parser.add_argument('--server-version', default='')
    args = parser.parse_args()
    if not all(1 <= p <= 65535 for p in [args.login_port,args.game_port]): parser.error('port range: 1..65535')
    if args.login_port == args.game_port: parser.error('login and game ports must differ')
    try: asyncio.run(serve(args))
    except KeyboardInterrupt: pass


if __name__ == '__main__': main()
