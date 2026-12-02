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


if __name__ == '__main__':
    unittest.main()
