"""Offline 782063 protocol, settlement, module lookup and diagnostic regressions."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = Path(os.environ.get('TFD_TEST_BACKEND', str(ROOT / 'backend'))).resolve()
if not (BACKEND / 'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; 782063 offline checks not executed')
sys.path.insert(0, str(BACKEND))

from build_info import M1_XOR_KEY
from initial_profile import ensure_owner
from inventory_transactions import InventoryTransaction
from login_server import LocalService
import mission_protocol
import multiplayer_rpc
import network_expansion
import observed_rpc
import observed_rpc_schemas
from protocol import Framer, ProtocolError, Reader, frame, read_rpc, rpc, signed
from runtime_content import by_id
from storage import Store
from support_schemas import SUPPORT_MUTATIONS
from wire_schemas import HANDSHAKE, LOGIN_REQUEST, defaults, encode, parse


class Protocol782063Tests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix='p782063-', dir=parent)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'synthetic.sqlite3')
        self.account = self.store.local_account('Synthetic782063')
        self.uid = self.account['AccountUid']
        created = self.store.create_default_player_set(self.uid, 106100003)
        self.char = created['Character']['Uid']
        self.player_tid = created['Character']['Tid']['Id']
        self.events = []

    def _service(self, revision=None):
        svc = types.SimpleNamespace(
            store=self.store,
            world_profile=None if revision is None else types.SimpleNamespace(protocol_revision=revision),
            progress_bridge_ready=True,
            on_character_progress=lambda uid, changes: None,
            world_contexts={},
            event=lambda service, action, **kw: self.events.append((service, action, kw)),
        )
        return svc

    def _snapshot(self):
        with self.store.connection() as db:
            return {
                t: [tuple(r) for r in db.execute('SELECT * FROM ' + t)]
                for t in (
                    'characters',
                    'account_mastery',
                    'account_currencies',
                    'account_collections',
                    'local_mission_receipts',
                    'account_item_sequence',
                )
            }

    def _build_10802(self, *, revision=782063, mission_id=620800105, board_score=None):
        schema = mission_protocol.request_schema(protocol_revision=revision)
        req = defaults(schema)
        req.update(
            MissionId=mission_id,
            AccountMissionGradePairs=[
                dict(
                    AccountUid=self.uid,
                    MissionGrade=-1,
                    ProficiencySlotType=0,
                    ClearScore=0,
                    ClearTimeMs=180000,
                )
            ],
            ControllerType='MouseAndKeyboard',
            ClearScore=0,
            ClearTimeMs=180000,
            UniqueEntryCount=1,
        )
        if board_score is not None:
            req['BoardScore'] = board_score
        return encode(schema, req)

    def test_10802_782063_empty_board_score_is_exact_5_zero_bytes_and_settles_idempotently(self):
        legacy_body = self._build_10802(revision=773919)
        body_782063 = self._build_10802(revision=782063)
        self.assertEqual(body_782063, legacy_body + b'\x00\x00\x00\x00\x00')

        svc = self._service(revision=782063)
        exp_before = self.store.read(self.char)['Exp']
        receipt = 'mission-rpc:synth:1:133'
        reply = mission_protocol.handle(svc, self.account, body_782063, receipt, map_id=610001006)
        parsed_resp = parse(mission_protocol.SUCCESS_RESPONSE, reply)
        self.assertEqual(parsed_resp['PlayerCount'], 1)
        self.assertEqual(parsed_resp['AccountList'][0]['AccountUid'], self.uid)
        self.assertGreater(self.store.read(self.char)['Exp'], exp_before)

        committed = [kw for _, act, kw in self.events if act == 'mission_rpc_committed']
        self.assertEqual(len(committed), 1)
        self.assertEqual(committed[0]['mission_id'], 620800105)
        self.assertEqual(committed[0]['complete_count'], 1)
        self.assertFalse(committed[0]['replayed'])
        self.assertEqual(
            committed[0]['board_score'],
            {
                'clear_score': 0,
                'clear_time_ms': 0,
                'unique_entry_count': 0,
                'personal_score_count': 0,
                'meta_data_count': 0,
            },
        )

        # Verify rewards persisted and duplicate 10802 is strictly idempotent.
        snap = self._snapshot()
        materials = self.store.load_collection(self.uid, 'material_inventory')['Value']['Consumables']
        counts = {r['Tid']: r['Count'] for r in materials}
        self.assertGreaterEqual(counts.get(263080002, 0), 36)
        self.assertGreaterEqual(counts.get(262070003, 0), 8)

        replay = mission_protocol.handle(svc, self.account, body_782063, receipt, map_id=610001006)
        self.assertEqual(replay.notices, ())
        self.assertEqual(self._snapshot(), snap)
        self.assertTrue([kw for _, act, kw in self.events if act == 'mission_rpc_committed'][-1]['replayed'])

    def test_10802_nonempty_board_score_parses_strictly_and_cross_revisions_reject(self):
        rich_board = {
            'ClearScore': 9876543210,
            'ClearTimeMs': 179456,
            'UniqueEntryCount': 1,
            'PersonalScore': [
                {'AccountUid': self.uid, 'ClearScore': 9876543210, 'ClearTimeMs': 179456},
            ],
            'Meta': {
                'MetaData': [
                    {
                        'Id': 42,
                        'Value1': 7,
                        'Array1': [{'Value': 10}, {'Value': -3}],
                        'Score': 123456,
                        'ClearTime': 179456,
                    }
                ]
            },
        }
        body_rich = self._build_10802(revision=782063, board_score=rich_board)
        svc_782063 = self._service(revision=782063)
        mission_protocol.handle(svc_782063, self.account, body_rich, 'mission-rpc:synth:rich:1', map_id=610001006)
        committed = [kw for _, act, kw in self.events if act == 'mission_rpc_committed'][-1]
        self.assertEqual(
            committed['board_score'],
            {
                'clear_score': 9876543210,
                'clear_time_ms': 179456,
                'unique_entry_count': 1,
                'personal_score_count': 1,
                'meta_data_count': 1,
            },
        )

        # Cross-revision strict rejections and trailing-byte rejection.
        legacy_body = self._build_10802(revision=773919)
        body_782063 = self._build_10802(revision=782063)
        with self.assertRaises(ProtocolError):
            mission_protocol.handle(self._service(revision=782063), self.account, legacy_body, 'r:1', map_id=610001006)
        for old_rev in (None, 773919):
            with self.assertRaisesRegex(ProtocolError, '5 trailing bytes'):
                mission_protocol.handle(self._service(revision=old_rev), self.account, body_782063, 'r:2', map_id=610001006)
        with self.assertRaisesRegex(ProtocolError, '1 trailing bytes'):
            mission_protocol.handle(
                self._service(revision=782063), self.account, body_782063 + b'\x00', 'r:3', map_id=610001006
            )
        with self.assertRaises(ValueError):
            mission_protocol.request_schema(protocol_revision=999999)

    def test_multiplayer_rpc_stays_synced_with_10802_and_11313_revisions(self):
        self.assertEqual(
            multiplayer_rpc.layout(10802, protocol_revision=782063),
            mission_protocol.request_schema(protocol_revision=782063),
        )
        self.assertEqual(
            multiplayer_rpc.layout(10802, protocol_revision=773919),
            mission_protocol.request_schema(protocol_revision=773919),
        )
        body_782063 = self._build_10802(revision=782063)
        legacy_body = self._build_10802(revision=773919)
        plan = multiplayer_rpc.split(10802, body_782063, self.uid, [self.uid], protocol_revision=782063)
        self.assertEqual(plan, [(self.uid, body_782063)])
        multiplayer_rpc.require_owner(10802, body_782063, self.uid, protocol_revision=782063)
        with self.assertRaises(ProtocolError):
            multiplayer_rpc.split(10802, legacy_body, self.uid, [self.uid], protocol_revision=782063)
        with self.assertRaises(ProtocolError):
            multiplayer_rpc.split(10802, body_782063, self.uid, [self.uid], protocol_revision=773919)

    def test_11313_782063_real_log_payload_and_enum_bounds(self):
        # Exact 16-byte payload from user log events (2).jsonl at elapsed 3675.138.
        real_hex = '0202080effffffff0ffe080000000000'
        real_bytes = bytes.fromhex(real_hex)
        decoded = parse(observed_rpc_schemas.request_schema(11313, protocol_revision=782063), real_bytes)
        self.assertEqual(decoded['AccountList']['accounts'], [{'Value': 1}])
        self.assertEqual(decoded['EndType'], 4)
        self.assertEqual(decoded['Req_2']['matchRecordDeath'], 7)
        self.assertEqual(decoded['Req_2']['matchRecordDamagegive'], -2147483648)
        self.assertEqual(decoded['Req_2']['matchElapsedtime'], 575)
        self.assertEqual(decoded['Req_2']['playerAttributes'], [])
        self.assertEqual(decoded['Req_2']['teamRankAttributes'], [])

        # Legacy 773919 rejects 16-byte 782063 payload with 1 trailing byte; 782063 rejects 15-byte legacy payload.
        with self.assertRaisesRegex(ProtocolError, '1 trailing bytes'):
            parse(observed_rpc_schemas.request_schema(11313, protocol_revision=773919), real_bytes)
        with self.assertRaises(ProtocolError):
            parse(observed_rpc_schemas.request_schema(11313, protocol_revision=782063), real_bytes[:-1])

        # Nonempty teamRankAttributes parses strictly.
        schema_782063 = observed_rpc_schemas.request_schema(11313, protocol_revision=782063)
        with_ranks = defaults(schema_782063)
        with_ranks['AccountList']['accounts'] = [{'Value': self.uid}]
        with_ranks['EndType'] = 1
        with_ranks['Req_2']['teamRankAttributes'] = [
            {'teamNo': 1, 'victory': True},
            {'teamNo': 2, 'victory': False},
        ]
        encoded_ranks = encode(schema_782063, with_ranks)
        self.assertEqual(parse(schema_782063, encoded_ranks)['Req_2']['teamRankAttributes'], with_ranks['Req_2']['teamRankAttributes'])
        multiplayer_rpc.require_owner(11313, encoded_ranks, self.uid, protocol_revision=782063)

        # Full 11312 -> 11313 observed_rpc.handle flow and EM1MatchedGameEndType 0..4 enforcement.
        svc = self._service(revision=782063)
        context = {
            'account_uid': self.uid,
            'world_id': 'w-782063',
            'map_template_id': 610001006,
            'map_sub_data': {'Type': 11, 'Id': 620800105},
            'mission_receipts': {},
        }
        start_req = encode(
            observed_rpc_schemas.request_schema(11312, protocol_revision=782063),
            {'AccountList': {'accounts': [{'Value': self.uid}]}},
        )
        self.assertIsNone(observed_rpc.handle(svc, self.account, 11312, start_req, context))

        # Out-of-enum EndType=5 (peer erroneously allowed 0..8) must still be rejected.
        bad_end = defaults(schema_782063)
        bad_end['AccountList']['accounts'] = [{'Value': self.uid}]
        bad_end['EndType'] = 5
        with self.assertRaisesRegex(ProtocolError, 'Invalid match end type'):
            observed_rpc.handle(svc, self.account, 11313, encode(schema_782063, bad_end), context)

        # Real 16-byte payload succeeds (account uid 1 matches first local_account).
        self.assertEqual(self.uid, 1)
        self.assertIsNone(observed_rpc.handle(svc, self.account, 11313, real_bytes, context))

    def test_trigger_and_ancestor_three_table_lookup_and_winter_catalog_entries(self):
        # Winter additions exist in content-catalog.sqlite3.
        self.assertIn(221134001, by_id('M1EquipmentData'))
        self.assertIn(221134001, by_id('M1WeaponData'))
        self.assertIn(254029004, by_id('M1RuneData'))
        self.assertIn(255000049, by_id('M1TriggerRuneData'))
        ancestor_tid = next(iter(by_id('M1AncestorRuneData')))

        # Grant ordinary, trigger (winter 255000049), and ancestor runes without Missing reward template.
        player_tid = self.player_tid
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('UPDATE account_mastery SET level=20 WHERE account_uid=?', (self.uid,))
            tx = InventoryTransaction(db, self.uid)
            owner = ensure_owner(tx, 5, player_tid)
            owner['bOpenTriggerSlot'] = True
            trigger_socket = next(r['SocketIndex'] for r in owner['RuneSockets'] if r['SubClassType'] == 3)
            tx.grant(4, 254029004, 1)
            tx.grant(4, 255000049, 1)
            tx.grant(4, ancestor_tid, 1)
            tx.flush(notify=False)

        inv = self.store.load_collection(self.uid, 'support_inventory')['Value']
        trigger_uid = next(r['Uid'] for g in inv['Runes'] if g['Tid'] == 255000049 for r in g['Items'])

        # Equip trigger module via 401 (exercises support_items.set_rune_positions 3-table lookup).
        local_service = LocalService(self.store, log=lambda _: None)
        equip_req = dict(
            AccountUid=self.uid,
            OwnerTidBox=dict(Type=5, TemplateId=player_tid),
            LoadoutSlotIndex=0,
            PositionBundle=dict(
                RunePositionList=[dict(RuneUid=trigger_uid, RuneSubClassType=3, SocketIndex=trigger_socket)]
            ),
        )
        equip_reply = local_service.game_request(self.account, 401, Reader(encode(SUPPORT_MUTATIONS[401][0], equip_req)))
        self.assertEqual(parse(SUPPORT_MUTATIONS[401][1], equip_reply)['Notification'], 1)

        # Unequip then sell trigger module (exercises network_expansion.sell 3-table lookup).
        unequip_req = dict(
            AccountUid=self.uid,
            OwnerTidBox=dict(Type=5, TemplateId=player_tid),
            LoadoutSlotIndex=0,
            PositionBundle=dict(RunePositionList=[]),
        )
        unequip_reply = local_service.game_request(
            self.account, 401, Reader(encode(SUPPORT_MUTATIONS[401][0], unequip_req))
        )
        self.assertEqual(parse(SUPPORT_MUTATIONS[401][1], unequip_reply)['Notification'], 1)

        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            network_expansion.sell(tx, dict(ItemUid=dict(Type=4, Uid=trigger_uid), Count=1))
            tx.flush(notify=False)
        inv_after = self.store.load_collection(self.uid, 'support_inventory')['Value']
        self.assertFalse(any(r['Uid'] == trigger_uid for g in inv_after['Runes'] for r in g['Items']))

    def test_login_server_connection_rejected_logs_bounded_diagnostics_and_still_closes(self):
        events = []

        async def scenario():
            service = await LocalService(self.store, log=events.append).start(0, 0)
            try:
                # 1. Non-auth malformed handshake with >96 trailing bytes: must close and bound remaining_hex to 96 bytes.
                reader, writer = await asyncio.open_connection('127.0.0.1', service.game_port)
                bad_handshake = encode(HANDSHAKE, {'Signature': 'ok', 'Value': 1}) + (b'\xab' * 120)
                writer.write(frame(rpc(1, 30001, bad_handshake), M1_XOR_KEY))
                await writer.drain()
                self.assertEqual(await asyncio.wait_for(reader.read(), timeout=2.0), b'')
                writer.close()
                await writer.wait_closed()

                # 2. Auth procedure (LoginService 1) rejection: must close and must NOT leak remaining_hex.
                reader2, writer2 = await asyncio.open_connection('127.0.0.1', service.login_port)
                writer2.write(frame(rpc(1, 30001, encode(HANDSHAKE, {'Signature': 'ok', 'Value': 1})), M1_XOR_KEY))
                bad_login = encode(LOGIN_REQUEST, defaults(LOGIN_REQUEST)) + b'\xcd\xef'
                writer2.write(frame(rpc(2, 1, bad_login), M1_XOR_KEY))
                await writer2.drain()
                self.assertEqual(await asyncio.wait_for(reader2.read(), timeout=2.0), b'')
                writer2.close()
                await writer2.wait_closed()
            finally:
                await service.close()

        asyncio.run(scenario())
        rejected = [e for e in events if e.get('event') == 'connection_rejected']
        self.assertEqual(len(rejected), 2)
        first, second = rejected
        self.assertEqual(first['procedure'], 30001)
        self.assertEqual(len(bytes.fromhex(first['remaining_hex'])), 96)
        self.assertEqual(first['reader_len'] - first['reader_pos'], 120)
        self.assertEqual(second['service'], 'LoginService')
        self.assertEqual(second['procedure'], 1)
        self.assertNotIn('remaining_hex', second)
        self.assertIn('reader_pos', second)


if __name__ == '__main__':
    unittest.main()
