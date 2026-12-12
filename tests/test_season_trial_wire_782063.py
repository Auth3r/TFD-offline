"""Wire-exact 782063 regression tests for proc 2900 (GetSeasonInfo) and proc 1328 (GetTrialModeEntranceInfo)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import runtime_content as rc
from client_state_migration import migrate
from collection_schemas import COLLECTION_SCHEMAS
from content_database import ContentDatabase
from login_server import LocalService
from network_expansion_schemas import SEASON_TRACK_INFO, request_schema, response_schema, schema
from protocol import Reader
from storage import Store
from wire_schemas import encode, parse

DATABASE = BACKEND / 'evidence/client-update-20261117/content-catalog.sqlite3'
PROVIDER = ContentDatabase(DATABASE, assets=BACKEND)
rc.local_database = lambda ignored: PROVIDER

ACTIVE_TICK = 639330000000000000  # 2026-12-12 inside active season


class SeasonTrialWire782063Tests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix='season-trial-782063-', dir=parent)
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / 'synthetic.sqlite3')
        self.account = self.store.local_account('Wire782063QA')
        self.uid = self.account['AccountUid']
        self.service = LocalService(self.store, log=lambda _: None)

    def test_schemas_preserve_sqlite_collections_and_append_782063_wire_fields(self):
        self.assertEqual(
            [name for name, _ in COLLECTION_SCHEMAS['season_info']],
            ['SeasonId', 'Level', 'Exp', 'SeasonReinforceLoadoutBaseInfos'],
        )
        self.assertEqual(
            [name for name, _ in COLLECTION_SCHEMAS['trial_entrance']],
            ['EntranceInfos', 'RotationRemainTimeSec', 'RotationSteps'],
        )
        notif_2900 = response_schema(2900)[0][1]
        self.assertEqual(
            [name for name, _ in notif_2900],
            ['SeasonId', 'Level', 'Exp', 'SeasonReinforceLoadoutBaseInfos', 'SeasonTrackInfos'],
        )
        self.assertEqual(notif_2900[-1], ('SeasonTrackInfos', ('array', SEASON_TRACK_INFO)))
        self.assertEqual(
            SEASON_TRACK_INFO,
            [('ContentsId', 'i32'), ('Category', 'u8'), ('Score', 'i32'), ('RewardedId', 'i64')],
        )
        notif_1328 = response_schema(1328)[0][1]
        self.assertEqual(
            [name for name, _ in notif_1328],
            ['EntranceInfos', 'RotationRemainTimeSec', 'RotationSteps', 'TrialPresetRemainTimeSec', 'TrialPrestGroupTid'],
        )
        self.assertEqual(notif_1328[-2], ('TrialPresetRemainTimeSec', 'i32'))
        self.assertEqual(notif_1328[-1], ('TrialPrestGroupTid', [('Id', 'raw32')]))

    def test_2900_wire_bytes_and_sqlite_backwards_compatibility(self):
        body = encode(request_schema(2900), {'AccountUid': self.uid})
        with patch('network_expansion.ticks', return_value=ACTIVE_TICK):
            reply = bytes(self.service.game_request(self.account, 2900, Reader(body)))

        parsed = parse(response_schema(2900), reply)['Notification']
        self.assertEqual(parsed['SeasonTrackInfos'], [])
        self.assertGreater(parsed['SeasonId'], 0)

        legacy_payload = {
            'Notification': {
                'SeasonId': parsed['SeasonId'],
                'Level': parsed['Level'],
                'Exp': parsed['Exp'],
                'SeasonReinforceLoadoutBaseInfos': parsed['SeasonReinforceLoadoutBaseInfos'],
            }
        }
        legacy_wire = encode([('Notification', schema('M1SeasonInfo'))], legacy_payload)
        self.assertEqual(len(reply), len(legacy_wire) + 1)
        self.assertEqual(reply[:-1], legacy_wire)
        self.assertEqual(reply[-1], 0)

        loaded = self.store.load_collection(self.uid, 'season_info')['Value']
        self.assertEqual(set(loaded), {'SeasonId', 'Level', 'Exp', 'SeasonReinforceLoadoutBaseInfos'})
        self.assertEqual(set(migrate('season_info', loaded)), {'SeasonId', 'Level', 'Exp', 'SeasonReinforceLoadoutBaseInfos'})

    def test_nonempty_season_track_info_exact_wire_encoding(self):
        sample = {
            'Notification': {
                'SeasonId': 673000010,
                'Level': 5,
                'Exp': 120,
                'SeasonReinforceLoadoutBaseInfos': [],
                'SeasonTrackInfos': [
                    {'ContentsId': 12, 'Category': 3, 'Score': 50, 'RewardedId': 77},
                ],
            }
        }
        wire = encode(response_schema(2900), sample)
        legacy_wire = encode(
            [('Notification', schema('M1SeasonInfo'))],
            {'Notification': {k: v for k, v in sample['Notification'].items() if k != 'SeasonTrackInfos'}},
        )
        # count=1 zigzag(2=0x02) + ContentsId=12 zigzag(24=0x18) + Category=3 raw(0x03) + Score=50 zigzag(100=0x64) + RewardedId=77 zigzag(154=0x9a 0x01)
        self.assertEqual(wire[len(legacy_wire):], bytes([0x02, 0x18, 0x03, 0x64, 0x9A, 0x01]))
        decoded = parse(response_schema(2900), wire)['Notification']
        self.assertEqual(decoded['SeasonTrackInfos'], sample['Notification']['SeasonTrackInfos'])

    def test_1328_wire_bytes_and_sqlite_backwards_compatibility(self):
        body = encode(request_schema(1328), {'AccountUid': self.uid})
        with patch('network_expansion.ticks', return_value=ACTIVE_TICK):
            reply = bytes(self.service.game_request(self.account, 1328, Reader(body)))

        parsed = parse(response_schema(1328), reply)['Notification']
        self.assertEqual(parsed['TrialPresetRemainTimeSec'], 0)
        self.assertEqual(parsed['TrialPrestGroupTid'], {'Id': 0})

        legacy_payload = {
            'Notification': {
                'EntranceInfos': parsed['EntranceInfos'],
                'RotationRemainTimeSec': parsed['RotationRemainTimeSec'],
                'RotationSteps': parsed['RotationSteps'],
            }
        }
        legacy_wire = encode([('Notification', schema('M1TrialModeEntranceInfoList'))], legacy_payload)
        self.assertEqual(len(reply), len(legacy_wire) + 5)
        self.assertEqual(reply[:-5], legacy_wire)
        self.assertEqual(reply[-5:], b'\x00\x00\x00\x00\x00')

        loaded = self.store.load_collection(self.uid, 'trial_entrance')['Value']
        self.assertEqual(set(loaded), {'EntranceInfos', 'RotationRemainTimeSec', 'RotationSteps'})
        with self.store.connection() as db:
            row = db.execute(
                "SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key='season_info'",
                (self.uid,),
            ).fetchone()
            if row is not None:
                self.assertNotIn('SeasonTrackInfos', json.loads(row[0]))


if __name__ == '__main__':
    unittest.main()
