"""Native ClientService 3504, with the real handler and an owned SQLite save.

No game, socket listener, user save, or remote leaderboard is used. Set
TFD_TEST_BACKEND to compare the same control-flow regression with a frozen build.
"""
import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BACKEND = Path(os.environ.get('TFD_TEST_BACKEND', HERE.parent)).resolve()
sys.path.insert(0, str(BACKEND))
from login_server import LocalService
from protocol import Framer, frame, read_rpc, rpc
from storage import Store
from wire_schemas import CLIENT_LOGIN, encode

TID = 676102001
REQUEST = [('BoardType', 'u8'), ('ContentsTid', 'i32')]
# The response's reflected RequestId is closure metadata. The native 4eb29d5
# dispatcher decodes exactly these four fields, then uses the RPC header ID.
SCORE = [('NextResetTime', 'ticks'), ('Rank', 'i32'), ('Score', 'i64'), ('ClearTimeMs', 'i32')]


class Writer:
    def __init__(self):
        self.packets = []
        self.queued = asyncio.Queue()
        self.closed = False

    def write(self, packet):
        self.packets.append(packet)
        self.queued.put_nowait(packet)

    async def drain(self):
        pass

    def close(self):
        self.closed = True

    async def wait_closed(self):
        pass

    def is_closing(self):
        return self.closed


class FieldVoidDetailTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'owned.sqlite3')
        self.account = self.store.create_account('Owned Field Void QA')
        self.uid = self.account['AccountUid']
        self.events = []
        self.service = LocalService(self.store, log=self.events.append)

    async def open(self, authenticated=True):
        reader, writer = asyncio.StreamReader(), Writer()
        task = asyncio.create_task(self.service.handle('ClientService', reader, writer))
        if authenticated:
            token = self.store.issue_session(self.uid)
            login = encode(CLIENT_LOGIN, dict(Token=token, AccountLinkInfo=''))
            reader.feed_data(frame(rpc(1, 1003, login)))
            packet = await asyncio.wait_for(writer.queued.get(), 3)
            reply = list(Framer().feed(packet))[0]
            rid, proc, body = read_rpc(reply)
            self.assertEqual((rid, proc, body.signed()), (1, 1003, 1))
            body.finish()
        return reader, writer, task

    async def query(self, body, *, authenticated=True, request_id=8):
        reader, writer, task = await self.open(authenticated)
        reader.feed_data(frame(rpc(request_id, 3504, body)))
        # An original following query proves that support keeps the same
        # authenticated transport alive; closing at test EOF is expected.
        reader.feed_data(frame(rpc(9, 10000, b'')))
        reader.feed_eof()
        await asyncio.wait_for(task, 3)
        answers = {}
        for packet in writer.packets:
            for payload in Framer().feed(packet):
                rid, proc, result = read_rpc(payload)
                answers[rid] = (proc, result)
        return answers

    def progress(self):
        with Store(self.store.path).connection() as db:
            return tuple((table, tuple(tuple(row) for row in db.execute('SELECT * FROM ' + table)))
                         for table in ('account_collections', 'account_world_state'))

    def world_quest(self, *, joined=False, point=0):
        value = dict(ForwardDataList=[dict(PointData=dict(WorldQuestTid=TID, ContentsTids=[],
            PointValue=point, UpdatedValue=point, IsComplete=False, EndTime=638877294000000000),
            IsJoined=joined)])
        self.store.save_collection(self.uid, 'world_quests', 0, value)
        return value

    async def test_unrecorded_detail_returns_complete_native_shape_and_continues(self):
        before = self.progress()
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)))
        self.assertIn(8, answers, 'native 3504 received no response')
        proc, body = answers[8]
        self.assertEqual(proc, 3504)
        self.assertEqual((body.signed(64), body.signed(32), body.signed(64), body.signed(32)), (0, 0, 0, 0))
        body.finish()  # No callback-only RequestId appended to the wire.
        self.assertIn(9, answers, '3504 ended the connection before the following query')
        self.assertEqual(answers[9][0], 10000)
        self.assertEqual(self.progress(), before)

    async def test_saved_unjoined_points_are_not_fabricated_as_personal_rank(self):
        self.world_quest(point=137)
        before = self.progress()
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)))
        self.assertIn(8, answers)
        body=answers[8][1]
        self.assertEqual(body.take(4), b'\0\0\0\0')
        body.finish()
        self.assertIn(9, answers)
        self.assertEqual(self.progress(), before)

    async def test_joined_without_rank_evidence_stays_pending_and_connection_continues(self):
        self.world_quest(joined=True, point=137)
        before = self.progress()
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)))
        self.assertNotIn(8, answers, 'missing rank evidence must not produce a success or empty ACK')
        self.assertIn(9, answers, 'an observation gap must not end the connection')
        self.assertTrue(any(e.get('event') == 'field_void_score_unavailable' for e in self.events))
        self.assertEqual(self.progress(), before)

    async def test_other_accounts_participation_does_not_change_authenticated_query(self):
        other = self.store.create_account('Another Field Void QA')['AccountUid']
        value = self.world_quest(joined=True)
        with self.store.connection() as db:
            db.execute('UPDATE account_collections SET account_uid=? WHERE account_uid=? AND collection_key=?',
                       (other, self.uid, 'world_quests'))
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)))
        self.assertIn(8, answers)
        self.assertEqual(Store(self.store.path).load_collection(other, 'world_quests')['Value'], value)

    async def test_ambiguous_saved_world_rows_do_not_fabricate_rank_or_end_connection(self):
        value=self.world_quest()
        value['ForwardDataList'].append(dict(value['ForwardDataList'][0]))
        self.store.save_collection(self.uid, 'world_quests', 1, value)
        before=self.progress()
        answers=await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)))
        self.assertNotIn(8, answers)
        self.assertIn(9, answers)
        self.assertEqual(self.progress(), before)

    async def test_no_authentication_no_response(self):
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)), authenticated=False)
        self.assertNotIn(8, answers)
        self.assertNotIn(9, answers)

    async def test_unproved_board_or_tid_and_malformed_body_do_not_become_success(self):
        for body in (encode(REQUEST, dict(BoardType=6, ContentsTid=TID)),
                     encode(REQUEST, dict(BoardType=7, ContentsTid=676101002)),
                     encode(REQUEST, dict(BoardType=7, ContentsTid=1)),
                     encode(REQUEST, dict(BoardType=7, ContentsTid=TID)) + b'\0', b'\7'):
            with self.subTest(body=body.hex()):
                answers = await self.query(body)
                self.assertNotIn(8, answers)

    async def test_negative_request_id_is_not_a_valid_score_query(self):
        answers = await self.query(encode(REQUEST, dict(BoardType=7, ContentsTid=TID)), request_id=-1)
        self.assertNotIn(-1, answers)


if __name__ == '__main__':
    unittest.main()
