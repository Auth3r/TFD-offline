"""Run the actual nested runtime handler with SQLite and a substitute transport."""
import ast
import os
from contextlib import closing
import asyncio
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BACKEND = Path(os.environ.get('TFD_TEST_BACKEND',str(HERE.parent/'backend')))
if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; real mission SQLite checks not executed')
sys.path.insert(0,str(BACKEND))
from storage import Store


class MissionAckTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name)/'fixture.sqlite3')
        self.uid = self.store.local_account()['AccountUid']
        self.char = self.store.create_default_player_set(self.uid,106100003)['Character']['Uid']
        self.request = dict(account_uid=str(self.uid),mission_id=620210101,
            clear_time_ms=150000,unique_entry_count=1,clear_score=0,grade=-1)
        self.event = dict(receipt='fixture:actor:1',request=self.request)
        self.actions = []
        self.replies = []
        self.delivery = True
        self.service = types.SimpleNamespace(account_uid=self.uid,
            game_channels={1:(self.uid,object())},world_contexts={},
            progress_bridge_ready=True,on_character_progress=lambda *a:None)

        async def notices(uid,rows):
            self.assertEqual(self.receipts(),1)
            self.actions.append('notices')
            if isinstance(self.delivery,Exception):
                raise self.delivery
            return self.delivery

        def post(message):
            if message['payload']['ok']:
                self.assertEqual(self.receipts(),1)
                self.assertEqual(self.store.read(self.char)['Exp'],1000)
                self.assertIn('notices',self.actions)
            self.actions.append('ack' if message['payload']['ok'] else 'reject')
            self.replies.append(message)

        self.service.push_game_notices = notices
        tree = ast.parse((BACKEND/'launcher_runtime.py').read_text(encoding='utf8'))
        handler = next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='settle_mission')
        ns = dict(asyncio=asyncio,run_id='fixture',store=self.store,service=self.service,
            settlements=types.SimpleNamespace(accepting=True),script=types.SimpleNamespace(post=post),
            multiplayer=None,record=lambda event:None,
            send_character_progress=lambda *args:self.actions.append('progress'))
        exec(compile(ast.Module(body=[handler],type_ignores=[]),str(BACKEND/'launcher_runtime.py'),'exec'),ns)
        self.settle = ns['settle_mission']

    def receipts(self):
        # A fresh connection proves the handler's transaction has actually committed.
        with closing(sqlite3.connect(self.store.path)) as db:
            return db.execute('SELECT COUNT(*) FROM local_mission_receipts').fetchone()[0]

    async def test_success_ack_is_after_independently_visible_commit_and_notice_delivery(self):
        await self.settle(self.event)
        self.assertTrue(self.replies[-1]['payload']['ok'])
        self.assertEqual(self.actions,['progress','notices','ack'])

    async def test_sql_failure_has_no_success_ack_and_no_receipt(self):
        with patch('inventory_transactions.InventoryTransaction.flush',side_effect=ValueError('fixture write failed')):
            await self.settle(self.event)
        self.assertFalse(self.replies[-1]['payload']['ok'])
        self.assertEqual(self.receipts(),0)
        self.assertEqual(self.actions,['reject'])

    async def test_transport_failure_then_retry_never_grants_twice(self):
        self.delivery=OSError('fixture transport closed')
        await self.settle(self.event)
        self.assertFalse(self.replies[-1]['payload']['ok'])
        self.assertTrue(self.replies[-1]['payload']['retry'])
        self.assertEqual(self.receipts(),1)
        self.delivery=True
        await self.settle(self.event)
        self.assertTrue(self.replies[-1]['payload']['ok'])
        self.assertEqual(self.receipts(),1)
        self.assertEqual(self.store.read(self.char)['Exp'],1000)

    async def test_absent_private_world_channel_never_commits(self):
        self.service.game_channels.clear()
        await self.settle(self.event)
        self.assertFalse(self.replies[-1]['payload']['ok'])
        self.assertTrue(self.replies[-1]['payload']['retry'])
        self.assertEqual(self.receipts(),0)
        self.assertEqual(self.actions,['reject'])


class AxiumClaimTransportTests(unittest.IsolatedAsyncioTestCase):
    async def exercise_claim(self, mission_id=621500115, *, break_drain=False, change_world=False,
                             observer_raises=False):
        from global_event_rewards import MAP_ID, REQUEST, RESPONSE
        from inventory_transactions import InventoryTransaction
        from launcher_runtime import LauncherService
        from mission_settlement import settle
        from protocol import Framer, frame, read_rpc, rpc, signed
        from quest_catalog import initial_quest
        from runtime_content import by_id
        from wire_schemas import CLIENT_LOGIN, DEDI_OID, JOIN_DEDICATED, defaults, encode, parse
        from world_catalog import initial_access
        from world_progress import save

        temporary = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(temporary.cleanup)
        store = Store(Path(temporary.name)/'axium.sqlite3')
        uid = store.local_account()['AccountUid']
        character = store.create_default_player_set(uid,106100003)['Character']['Uid']
        store.select_character(uid,character)
        unlock = by_id('M1FieldDifficultyInfoData')[2]['UnlockQuest']['TemplateId']
        with store.connection() as db:
            tx = InventoryTransaction(db,uid)
            kind, quest = initial_quest(unlock)
            quest.update(CompleteState=2,PlayCount=1)
            groups = tx.read('quest_info')['QuestGroups']
            group = next((row for row in groups if row['QuestType']==kind),None)
            if group is None:
                group = dict(QuestType=kind,QuestInfos=[])
                groups.append(group)
            group['QuestInfos'] = [row for row in group['QuestInfos'] if row['QuestId']!=unlock]+[quest]
            tx.flush(notify=False)
            save(db,uid,dict(UnlockedFields=[dict(MapTemplateId=MAP_ID,HasEntered=False,
                MapSubData=[],**initial_access(MAP_ID))]),1)
        completion = 'fixture:axium:1'
        result = settle(store,uid,completion,dict(account_uid=str(uid),mission_id=mission_id,
            clear_time_ms=1000,unique_entry_count=1,clear_score=0,grade=1),
            map_id=MAP_ID,progress_ready=True)
        self.assertEqual(result['CompleteCnt'],1)

        events, actions, replies = [], [], {}
        service = LauncherService(store,'synthetic-axium-session',log=events.append)
        token = store.issue_session(uid)
        reader = asyncio.StreamReader()
        join = defaults(JOIN_DEDICATED)
        join.update(MapTemplateId=MAP_ID,PrivateField=True)
        join['MapSubData']['FieldDifficulty'] = 2
        claim = signed(160,16)+encode(REQUEST,dict(AccountUid=uid,RewardTid=1000001))
        requests = [(3,1003,encode(CLIENT_LOGIN,dict(Token=token,AccountLinkInfo=''))),
                    (4,1110,encode(JOIN_DEDICATED,join)),(5,1400,encode(DEDI_OID,defaults(DEDI_OID))),
                    (30,20000,claim),(31,20000,claim)]
        reader.feed_data(b''.join(frame(rpc(*request)) for request in requests))
        reader.feed_eof()

        class Writer:
            closed = False
            last_request = None

            def write(self, data):
                request, procedure, body = read_rpc(Framer().feed(data)[0])
                self.last_request = request
                if request >= 0 and procedure == 20000:
                    if body.signed(16) != 160:
                        raise AssertionError('Wrong reply procedure')
                    replies[request] = parse(RESPONSE,body)

            async def drain(self):
                if self.last_request == 5:
                    service.world_contexts[self]['mission_receipts'][mission_id] = completion
                if self.last_request == 30:
                    actions.append('drain')
                    if break_drain:
                        raise OSError('Disconnected while delivering reward')
                    if change_world:
                        service.world_contexts[self] = dict(service.world_contexts[self])

            def is_closing(self):
                return self.closed

            def close(self):
                self.closed = True

            async def wait_closed(self):
                pass

        def claim_observer(account_uid,world,request_id):
            self.assertEqual((account_uid,request_id),(uid,30))
            self.assertIs(service.world_contexts[writer],world)
            self.assertTrue(world['native_loot_entry'].startswith('5:'))
            with closing(sqlite3.connect(store.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM local_global_event_claims').fetchone()[0],1)
            actions.append('notify')
            if observer_raises:
                raise ValueError('Simulated unavailable native observation')

        writer = Writer()
        service.on_axium_drop_zone_c_claimed = claim_observer
        await service.handle('ClientService',reader,writer)
        self.assertTrue(writer.closed)
        self.assertIn(30,replies,events[-4:])
        self.assertTrue(replies[30]['Notification']['ItemPacks'])
        if not break_drain:
            self.assertEqual(replies[31],replies[30])
        with closing(sqlite3.connect(store.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM local_global_event_claims').fetchone()[0],1)
        return actions,events

    async def test_notify_only_after_first_committed_c_claim_reply_drains(self):
        actions, _ = await self.exercise_claim()
        self.assertEqual(actions,['drain','notify'])

    async def test_same_group_other_mission_never_notifies(self):
        actions, _ = await self.exercise_claim(621500110)
        self.assertEqual(actions,['drain'])

    async def test_reply_failure_or_world_replacement_never_notifies(self):
        for options in (dict(break_drain=True),dict(change_world=True)):
            with self.subTest(**options):
                actions, _ = await self.exercise_claim(**options)
                self.assertEqual(actions,['drain'])

    async def test_optional_notification_failure_preserves_wire_reply_and_replay(self):
        actions, events = await self.exercise_claim(observer_raises=True)
        self.assertEqual(actions,['drain','notify'])
        self.assertTrue(any(event['event']=='native_axium_drop_zone_c_cleanup_unavailable' for event in events))


if __name__ == '__main__':
    unittest.main()
