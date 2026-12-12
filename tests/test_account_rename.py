"""Actual selected-profile nickname writes, with isolated synthetic SQLite saves."""
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'backend'))
with patch.object(sys, 'addaudithook'):
    import offline_entry as entry
from client_state import rename_profile, _nickname_existing_store
from local_licensing import LocalLicenseClient
from launcher_accounts import InstanceLock
from storage import Store
from world_compat_782063 import prepare_fresh_account, FreshWorldProfile782063, CLIENT_SHA256
from protocol import Reader, string
from wire_schemas import ACCOUNT_SIMPLE, account_snapshot, encode, parse


def state(path):
    with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro', uri=True)) as db:
        schema = db.execute('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name').fetchall()
        tables = [name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        rows = {name: Counter(db.execute('SELECT * FROM "'+name.replace('"', '""')+'"').fetchall()) for name in tables}
        return schema, rows


class AccountRenameTests(unittest.TestCase):
    def setUp(self):
        parent = ROOT/'.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='account-rename-', dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.directory = self.base/'中文进度'
        self.directory.mkdir()
        prepare_fresh_account(ROOT/'backend', self.directory, self.directory/'world-profile-782063.json',
                              verified_game_sha256=CLIENT_SHA256, purpose='tester-local')
        self.profile = entry.inspect_profile(self.directory)
        self.save = Path(self.profile['save'])
        self.uid = self.profile['uid']

    def rename(self, name, **changes):
        current = entry.inspect_profile(self.directory)
        request = dict(directory=str(self.directory), expected_uid=current['uid'],
                       expected_name=current['game_name'], new_name=name)
        request.update(changes)
        return rename_profile(ROOT, request, local_path=entry.local_path, inspect_profile=entry.inspect_profile)

    def evidence(self):
        return {str(path.relative_to(self.directory)): path.read_bytes()
                for path in (self.directory/'world-profile-782063.json', self.directory/'migration-receipt.json',
                             self.directory/'licensing/local-session.json', self.directory/'licensing/local-device.json')
                if path.is_file()}

    def add_character(self):
        store = Store(self.save)
        store.create_default_player_set(self.uid, 106100003)
        return store

    def only_name(self, before, old, new):
        expected = dict(before[1])
        expected['accounts'] = Counter(tuple(new if i == 1 else value for i, value in enumerate(row))
                                       for row in before[1]['accounts'].elements())
        after = state(self.save)
        self.assertEqual(before[0], after[0])
        self.assertEqual(expected, after[1])
        self.assertEqual(new, entry.inspect_profile(self.directory)['game_name'])

    def test_zero_character_chinese_and_same_name_preserve_identity(self):
        evidence = self.evidence()
        launcher = state(self.directory/'launcher-accounts.sqlite3')
        before = state(self.save)
        result = self.rename('  中文昵称  ')
        self.assertEqual(('中文昵称', 0, True), (result['game_name'], result['characters'], result['changed']))
        self.assertTrue(Path(result['backup']).is_file())
        self.assertEqual(before, state(result['backup']))
        self.only_name(before, result['old_game_name'], '中文昵称')
        same = self.rename('中文昵称')
        self.assertFalse(same['changed'])
        self.assertEqual(evidence, self.evidence())
        self.assertEqual(launcher, state(self.directory/'launcher-accounts.sqlite3'))

    def test_continuous_chinese_emoji_cold_session_and_native_wire(self):
        store = self.add_character()
        token = store.issue_session(self.uid)
        evidence = self.evidence()
        with patch.dict(sys.modules):
            sys.modules.pop('gm_service', None)
            sys.modules.pop('gm_tool', None)
            for name in ('星空测试', '再次改名🌟', '中'*64):
                current = entry.inspect_profile(self.directory)
                before = state(self.save)
                self.rename(name)
                self.only_name(before, current['game_name'], name)
                cold = LocalLicenseClient(ROOT/'backend', self.directory)
                try:
                    self.assertTrue(cold.restore())
                    self.assertEqual(self.profile['username'], cold.account.username)
                    current_store = _nickname_existing_store(Path(cold.accounts.save_path(cold.account)))
                    account = current_store.resolve_session(token)
                    self.assertEqual((self.uid, name), (account['AccountUid'], account['Name']))
                    profile = FreshWorldProfile782063(current_store, self.directory/'world-profile-782063.json',
                                                      verified_game_sha256=CLIENT_SHA256)
                    lobby = account_snapshot(account, current_store.list_characters(self.uid), current_store.selected_character(self.uid))
                    self.assertEqual(name, parse(ACCOUNT_SIMPLE, encode(ACCOUNT_SIMPLE, lobby))['Name'])
                    self.assertEqual(name, Reader(string(name)).string())
                    self.assertEqual(self.uid, profile.record['game_uid'])
                finally:
                    cold.close()
            self.assertEqual(evidence, self.evidence())
            self.assertNotIn('gm_service', sys.modules)
            self.assertNotIn('gm_tool', sys.modules)

    def test_invalid_unicode_and_length_roll_back(self):
        self.add_character()
        for name in ('', '  ', '中'*65, 'bad\0name', 'bad\nname', '\u200b', '\ud800', 123):
            with self.subTest(name=repr(name)):
                before = state(self.save)
                with self.assertRaises(ValueError):
                    self.rename(name)
                self.assertEqual(before, state(self.save))

    def test_stale_name_wrong_uid_bool_uid_and_extra_fields_are_rejected(self):
        for values in (dict(expected_name='不是当前名字'), dict(expected_uid=self.uid+1),
                       dict(expected_uid=True), dict(extra='not permitted')):
            before = state(self.save)
            with self.assertRaises(ValueError):
                self.rename('拒绝修改', **values)
            self.assertEqual(before, state(self.save))

    def test_both_existing_process_locks_refuse_without_stopping_owner(self):
        for folder in (self.directory, self.save.parent):
            held = InstanceLock(folder)
            try:
                before = state(self.save)
                with self.assertRaisesRegex(ValueError, '正在使用'):
                    self.rename('不能改')
                self.assertFalse(held.file.closed)
                self.assertEqual(before, state(self.save))
            finally:
                held.close()

    def test_changed_creation_or_receipt_binding_remains_rejected(self):
        manifest = self.directory/'world-profile-782063.json'
        raw = manifest.read_bytes()
        changed = json.loads(raw)
        changed['account_created_at'] = 'not-the-account'
        manifest.write_text(json.dumps(changed), encoding='utf8')
        before = state(self.save)
        with self.assertRaises(ValueError):
            self.rename('不能改')
        self.assertEqual(before, state(self.save))
        manifest.write_bytes(raw)

    def test_missing_selected_database_is_not_recreated(self):
        self.save.unlink()
        with self.assertRaises((ValueError, OSError)):
            self.rename('不能改')
        self.assertFalse(self.save.exists())
        with self.assertRaises(sqlite3.OperationalError):
            with _nickname_existing_store(self.save).connection():
                pass
        self.assertFalse(self.save.exists())

    def test_projection_failure_rolls_back_nickname(self):
        self.add_character()
        before = state(self.save)
        with patch('gm_safety.validate_login', side_effect=ValueError('invalid snapshot')):
            with self.assertRaisesRegex(ValueError, 'invalid snapshot'):
                self.rename('不能改')
        self.assertEqual(before, state(self.save))

    def test_account_info_and_rename_actions_emit_actual_utf8_receipts(self):
        install = self.base/'installation'
        request = dict(directory=str(self.directory), expected_uid=self.uid,
                       expected_name=self.profile['game_name'], new_name='界面中文昵称')
        with patch.object(entry, 'ROOT', install), patch.object(entry, 'validate_components'), \
                patch.object(entry, 'preferences', side_effect=AssertionError('must not require a game selection')):
            info_run = install/'logs/runs/info'
            self.assertEqual(0, entry.main('account-info', str(info_run), str(self.directory)))
            info = ET.parse(info_run/'offline-result.xml').getroot()
            self.assertEqual(str(self.uid), info.findtext('uid'))
            self.assertEqual(self.profile['game_name'], info.findtext('game_name'))
            rename_run = install/'logs/runs/rename'
            self.assertEqual(0, entry.main('rename-profile', str(rename_run), json.dumps(request, ensure_ascii=False)))
            result = ET.parse(rename_run/'offline-result.xml').getroot()
            self.assertEqual('界面中文昵称', result.findtext('game_name'))
            self.assertEqual('false', result.get('gameStarted'))
        self.assertEqual('界面中文昵称', entry.inspect_profile(self.directory)['game_name'])

    @unittest.skipUnless(sys.platform == 'win32', 'Import source protection uses Windows sharing semantics.')
    def test_actual_schema22_import_then_rename_preserves_v15_progress_and_evidence(self):
        import legacy_import as importer
        source = self.base/'独立V15输入/characters.sqlite3'
        store = Store(source)
        account = store.create_account('旧昵称 中文')
        uid = account['AccountUid']
        store.create_default_player_set(uid, 106100003)
        with store.connection() as db:
            db.execute("""INSERT INTO account_collections(account_uid,collection_key,value_json,revision)
                VALUES(?,'season_info',?,1) ON CONFLICT(account_uid,collection_key)
                DO UPDATE SET value_json=excluded.value_json""", (uid, json.dumps(dict(Level=4, Exp=73))))
            db.execute("DELETE FROM account_collections WHERE collection_key='grappling_hook'")
            db.execute('DROP TABLE IF EXISTS local_feature_state')
            old_create = (ROOT/'backend/migration_022.sql').read_text(encoding='utf8')
            old_create = 'CREATE TABLE account_collections ('+old_create.split('CREATE TABLE account_collections (', 1)[1].split('INSERT INTO account_collections SELECT', 1)[0]
            db.execute('ALTER TABLE account_collections RENAME TO held_collections')
            db.executescript(old_create)
            db.execute('INSERT INTO account_collections SELECT * FROM held_collections')
            db.execute('DROP TABLE held_collections')
            db.execute('PRAGMA user_version=22')
        source_before = (source.read_bytes(), source.stat().st_mtime_ns, set(source.parent.iterdir()))
        install = self.base/'import-installation'
        # This is an isolated environment admission, not a substitute for import,
        # backup, schema upgrade, ownership checks, nickname writes or codecs.
        with patch.object(importer, 'ROOT', install), \
                patch.object(entry, 'preferences', return_value={'game': Path('verified-client-not-launched')}), \
                patch.object(entry, 'verified_game', return_value=CLIENT_SHA256):
            selected = importer.candidates(source)[0]
            result = importer.migrate(source, selected['game_name'], selected['source_fingerprint'])
        self.directory = Path(result['directory'])
        self.save = Path(result['save'])
        self.uid = result['uid']
        evidence = self.evidence()
        before = state(self.save)
        self.rename('导入后 中文🌟')
        self.only_name(before, selected['game_name'], '导入后 中文🌟')
        self.assertEqual(evidence, self.evidence())
        self.assertEqual(source_before, (source.read_bytes(), source.stat().st_mtime_ns, set(source.parent.iterdir())))
        with _nickname_existing_store(self.save).connection() as db:
            self.assertEqual(23, db.execute('PRAGMA user_version').fetchone()[0])
            old = json.loads(db.execute("SELECT value_json FROM account_collections WHERE collection_key='season_info'").fetchone()[0])
            self.assertEqual(dict(Level=4, Exp=73), old)
        receipt = self.directory/'migration-receipt.json'
        raw = receipt.read_bytes()
        receipt.write_bytes(raw+b' ')
        with self.assertRaises(ValueError):
            self.rename('不能改')
        receipt.write_bytes(raw)


if __name__ == '__main__':
    unittest.main()
