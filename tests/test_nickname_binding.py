"""A mutable game nickname must not change the bound local account identity."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from world_compat_773919 import FreshWorldProfile773919
from world_compat_786341 import FreshWorldProfile786341
from protocol import ProtocolError


class NicknameBindingTests(unittest.TestCase):
    profile = FreshWorldProfile773919

    def setUp(self):
        temporary_root = ROOT / '.repo-review/temp'
        temporary_root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='nickname-', dir=temporary_root)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.aid = 'a' * 32
        self.save = self.root / 'saves' / self.aid / 'characters.sqlite3'
        self.save.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.save)) as db:
            with db:
                db.execute('CREATE TABLE accounts(uid INTEGER PRIMARY KEY,name TEXT,created_at TEXT)')
                db.execute("INSERT INTO accounts VALUES(7,'OriginalName','2026-12-01T00:00:00Z')")
                db.execute('PRAGMA user_version=23')
        record = dict(schema=self.profile.fresh_record_schema, purpose='tester-local',
                      path_format='relative-to-manifest-parent-v1', data_root='.',
                      protocol_revision=self.profile.protocol_revision, client_sha256=self.profile.client_sha256,
                      prepared_by='LocalLicenseClient.login/new-account', account_id=self.aid,
                      username='OriginalName', game_uid=7, account_created_at='2026-12-01T00:00:00Z',
                      store_path='saves/' + self.aid + '/characters.sqlite3',
                      initial_character_count=0, initial_schema_user_version=23,
                      original_account_imported=False, password_or_ticket_recorded=False)
        self.manifest = self.root / self.profile.manifest_name
        self.manifest.write_text(json.dumps(record), encoding='utf-8')

    def read(self):
        return self.profile(SimpleNamespace(path=self.save), self.manifest,
                            verified_game_sha256=self.profile.client_sha256)

    def update(self, sql, values=()):
        with closing(sqlite3.connect(self.save)) as db:
            with db:
                db.execute(sql, values)

    def test_renames_remain_readable_and_original_evidence_stays_unchanged(self):
        self.read()
        original = self.manifest.read_bytes()
        for name in ('ChangedName', '再次改名'):
            self.update('UPDATE accounts SET name=?', (name,))
            self.read()
            self.assertEqual(original, self.manifest.read_bytes())
            with closing(sqlite3.connect(self.save)) as db:
                self.assertEqual(name, db.execute('SELECT name FROM accounts').fetchone()[0])

    def test_different_game_uid_is_still_rejected(self):
        self.update('UPDATE accounts SET uid=8')
        with self.assertRaisesRegex(ProtocolError, 'identity or schema changed'):
            self.read()

    def test_different_creation_record_is_still_rejected(self):
        self.update('UPDATE accounts SET created_at=?', ('different-account',))
        with self.assertRaisesRegex(ProtocolError, 'identity or schema changed'):
            self.read()

    def test_different_database_schema_is_still_rejected(self):
        self.update('PRAGMA user_version=22')
        with self.assertRaisesRegex(ProtocolError, 'identity or schema changed'):
            self.read()


class CurrentNicknameBindingTests(NicknameBindingTests):
    profile = FreshWorldProfile786341


if __name__ == '__main__':
    unittest.main()
