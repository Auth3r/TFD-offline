"""Explicit selection receipts stay distinct from password-verified imports."""
from contextlib import closing
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
sys.path.insert(0,str(ROOT))
from world_compat_773919 import FreshWorldProfile773919,CLIENT_SHA256
from world_compat_782063 import FreshWorldProfile782063,CLIENT_SHA256 as CLIENT_SHA256_782063,prepare_fresh_account as prepare_782063
from world_compat_785335 import FreshWorldProfile785335,CLIENT_SHA256 as CLIENT_SHA256_785335,prepare_fresh_account as prepare_785335
from world_compat_786341 import FreshWorldProfile786341,CLIENT_SHA256 as CLIENT_SHA256_786341,prepare_fresh_account as prepare_786341
from protocol import ProtocolError
if 'offline_entry' not in sys.modules:
    with patch.object(sys, 'addaudithook'):
        import offline_entry  # noqa: F401


class SelectedImportTests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='selected-',dir=parent);self.addCleanup(temp.cleanup)
        self.data=Path(temp.name);self.aid='b'*32
        self.save=self.data/'saves'/self.aid/'characters.sqlite3';self.save.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.save)) as db:
            db.execute('CREATE TABLE accounts(uid INTEGER PRIMARY KEY,name TEXT,created_at TEXT)')
            db.execute("INSERT INTO accounts VALUES(1,'ChosenName','created-once')")
            db.execute('PRAGMA user_version=23');db.commit()
        self.receipt=dict(schema='tfd.v71-selected-import-receipt.v2',password_verified=False,password_recorded=False,
            selection_confirmed=True,selection_method='explicit-local-save',selected_account_id=self.aid,
            source_account_sha256='a'*64,source_game_sha256='c'*64,original_rows_preserved=True,
            account_id=self.aid,game_uid=1,initial_character_count=22,confirmed_game_name='ChosenName')
        self.record=dict(schema='tfd.imported-world-profile773919.v1',purpose='v71-selected-save-import',
            path_format='relative-to-manifest-parent-v1',data_root='.',protocol_revision=773919,
            client_sha256=CLIENT_SHA256,prepared_by='V71.explicit-selection/sqlite-backup',
            account_id=self.aid,username='OriginalLogin',game_username='ChosenName',game_uid=1,
            account_created_at='created-once',store_path='saves/'+self.aid+'/characters.sqlite3',
            initial_character_count=22,initial_schema_user_version=23,original_account_imported=True,
            password_or_ticket_recorded=False)
        self.write()

    def write(self):
        raw=json.dumps(self.receipt).encode()
        (self.data/'migration-receipt.json').write_bytes(raw)
        self.record['migration_receipt_sha256']=hashlib.sha256(raw).hexdigest()
        (self.data/'world-profile-773919.json').write_text(json.dumps(self.record),encoding='utf8')

    def read(self):
        return FreshWorldProfile773919(SimpleNamespace(path=self.save),self.data/'world-profile-773919.json',verified_game_sha256=CLIENT_SHA256)

    def test_selected_save_reads_without_claiming_password_verification(self):
        self.read()
        with closing(sqlite3.connect(self.save)) as db:
            db.execute("UPDATE accounts SET name='RenamedAfterImport'");db.commit()
        self.read()

    def test_old_password_verified_receipt_still_reads(self):
        self.record.update(purpose='v71-password-verified-import',prepared_by='V71.password-verified/sqlite-backup')
        self.receipt.update(schema='tfd.v71-import-receipt.v1',password_verified=True)
        self.write();self.read()

    def test_selection_identity_and_truthful_receipt_are_required(self):
        for key,bad in (('selected_account_id','d'*32),('selection_confirmed',False),
                        ('selection_method','guessed-default'),('password_verified',True),
                        ('schema','tfd.v71-import-receipt.v1'),('source_game_sha256','')):
            with self.subTest(key=key):
                original=self.receipt[key];self.receipt[key]=bad;self.write()
                with self.assertRaises(ProtocolError):self.read()
                self.receipt[key]=original;self.write()

    def test_uid_creation_schema_and_receipt_tampering_stay_rejected(self):
        for query in ("UPDATE accounts SET uid=2","UPDATE accounts SET created_at='changed'",'PRAGMA user_version=22'):
            with self.subTest(query=query):
                with closing(sqlite3.connect(self.save)) as db:
                    db.execute(query);db.commit()
                with self.assertRaises(ProtocolError):self.read()
                with closing(sqlite3.connect(self.save)) as db:
                    db.execute("UPDATE accounts SET uid=1,created_at='created-once'")
                    db.execute('PRAGMA user_version=23');db.commit()
        receipt=self.data/'migration-receipt.json';receipt.write_bytes(receipt.read_bytes()+b' ')
        with self.assertRaises(ProtocolError):self.read()

    def single_file_receipt(self):
        self.record.update(purpose='v71-single-file-import',prepared_by='V71.single-file-selection/sqlite-backup')
        self.receipt.update(schema='tfd.single-file-import-receipt.v3',selection_method='explicit-character-file',
                            source_launcher_account_imported=False,local_launcher_account_created=True)
        del self.receipt['source_account_sha256']
        self.write()

    def test_single_file_copy_reads_and_nickname_can_change(self):
        self.single_file_receipt();self.read()
        with closing(sqlite3.connect(self.save)) as db:
            db.execute("UPDATE accounts SET name='只改昵称 !'");db.commit()
        self.read()

    def test_single_file_copy_keeps_identity_and_receipt_boundaries(self):
        self.single_file_receipt()
        self.test_uid_creation_schema_and_receipt_tampering_stay_rejected()

    def test_single_file_receipt_cannot_claim_recovered_old_credentials(self):
        self.single_file_receipt()
        for key,bad in (('password_verified',True),('source_launcher_account_imported',True),
                        ('local_launcher_account_created',False),('selection_confirmed',False),
                        ('selected_account_id','e'*32),('selection_method','explicit-local-save'),
                        ('source_game_sha256','')):
            with self.subTest(key=key):
                original=self.receipt[key];self.receipt[key]=bad;self.write()
                with self.assertRaises(ProtocolError):self.read()
                self.receipt[key]=original;self.write()
        self.receipt['source_account_sha256']='a'*64;self.write()
        with self.assertRaises(ProtocolError):self.read()


@unittest.skipUnless(os.name=='nt','The profile copy uses Windows sharing semantics.')
class PreviousProfileCopyTests(unittest.TestCase):
    source_revision=785335
    source_profile=FreshWorldProfile785335
    source_sha=CLIENT_SHA256_785335
    prepare_source=staticmethod(prepare_785335)

    def setUp(self):
        import legacy_import
        import offline_entry
        import test_profile_copy as copies
        self.entry=offline_entry
        self.copies=copies
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='previous-profile-',dir=parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.source=self.root/'old';self.source.mkdir()
        self.target=self.root/'data/test-launcher'
        self.manifest=self.source/self.source_profile.manifest_name
        self.record=self.prepare_source(ROOT/'backend',self.source,self.manifest,
                                        verified_game_sha256=self.source_sha,purpose='tester-local')
        self.prefs=dict(save=self.source,game=self.root/'no-game.exe')
        self.enterContext(patch.object(legacy_import,'ROOT',self.root))
        self.enterContext(patch.object(self.entry,'preferences',return_value=self.prefs))

    def original(self):
        return {p.relative_to(self.source):(p.stat().st_mtime_ns,hashlib.sha256(p.read_bytes()).digest())
                for p in self.source.rglob('*') if p.is_file()}

    def copy(self):
        with patch.object(self.entry,'verified_game',return_value=CLIENT_SHA256_786341):
            return self.copies.prepare_test_profile(self.root,self.source,local_path=self.entry.local_path,
                preferences=self.entry.preferences,inspect_profile=self.entry.inspect_profile)

    def test_source_layout_reports_the_matching_source_profile(self):
        directory,record,files,relative,profile=self.copies.source_layout(self.source,self.entry.local_path)
        self.assertEqual(self.source,directory)
        self.assertEqual(self.record,record)
        self.assertIs(self.source_profile,profile)
        self.assertEqual(self.source_profile.manifest_name,files[0])
        self.assertEqual(self.record['store_path'],relative)

    def test_explicit_copy_preserves_source_credentials_and_uid(self):
        import legacy_import
        from client_state import rename_profile
        before=self.original()
        selection=self.entry.prepare_profile(self.source)
        self.assertTrue(selection['requires_test_copy'])
        self.assertFalse(self.target.exists())
        with self.assertRaisesRegex(ValueError,str(self.source_revision)):
            self.entry.inspect_profile(self.source)
        with self.assertRaises(ValueError):self.entry.launch_config()
        request=dict(directory=str(self.source),expected_uid=self.record['game_uid'],expected_name='old',new_name='new')
        with self.assertRaises(ValueError):
            rename_profile(self.root,request,local_path=self.entry.local_path,inspect_profile=self.entry.inspect_profile)
        self.assertEqual(before,self.original())
        result=self.copy()
        self.assertEqual(self.record['game_uid'],result['uid'])
        self.assertEqual(self.record['account_id'],result['account_id'])
        self.assertEqual(str(self.target),result['directory'])
        for name in (self.manifest.name,'licensing/local-device.json','licensing/local-session.json'):
            self.assertEqual((self.source/name).read_bytes(),(self.target/name).read_bytes())
        for name in ('launcher-accounts.sqlite3',self.record['store_path']):
            with legacy_import.source_snapshot(self.source/name) as (snap,_):
                self.assertEqual(legacy_import.rows(snap),legacy_import.rows(self.target/name))
        self.assertEqual(result['uid'],self.entry.inspect_profile(self.target)['uid'])
        new=json.loads((self.target/self.copies.PROFILE).read_bytes())
        self.assertEqual('tfd.fresh-world-profile786341.v1',new['schema'])
        self.assertEqual(786341,new['protocol_revision'])
        self.assertEqual(CLIENT_SHA256_786341,new['client_sha256'])
        self.assertEqual(self.record['account_id'],new['account_id'])
        marker=json.loads((self.target/self.copies.MARKER).read_bytes())
        self.assertEqual(self.source_profile.manifest_name,marker['source_profile'])
        self.assertEqual(hashlib.sha256(self.manifest.read_bytes()).hexdigest(),marker['source_profile_sha256'])
        self.copies._marker(self.target,self.entry.local_path)
        used=self.copies.use_test_profile(self.root,self.source,local_path=self.entry.local_path,
            preferences=self.entry.preferences,inspect_profile=self.entry.inspect_profile)
        self.assertEqual(str(self.target),used['directory'])
        self.assertTrue(used['independent_test'])
        self.assertEqual(result['uid'],used['uid'])
        with self.assertRaises(ValueError):self.copy()
        self.assertEqual(before,self.original())

    def test_previous_import_receipt_remains_bound_without_password_claim(self):
        aid=self.record['account_id']
        receipt=dict(schema='tfd.v71-selected-import-receipt.v2',password_verified=False,password_recorded=False,
            selection_confirmed=True,selection_method='explicit-local-save',selected_account_id=aid,
            source_account_sha256='a'*64,source_game_sha256='b'*64,original_rows_preserved=True,
            account_id=aid,game_uid=self.record['game_uid'],initial_character_count=0,confirmed_game_name='Imported')
        raw=json.dumps(receipt).encode()
        record=dict(self.record,schema=self.source_profile.imported_record_schema,purpose='v71-selected-save-import',
                    prepared_by='V71.explicit-selection/sqlite-backup',original_account_imported=True,
                    game_username='Imported',migration_receipt_sha256=hashlib.sha256(raw).hexdigest())
        self.manifest.write_text(json.dumps(record),encoding='utf8')
        path=self.source/'migration-receipt.json'
        path.write_bytes(raw+b' ')
        with self.assertRaises(ProtocolError):self.copy()
        self.assertFalse(self.target.exists())
        path.write_bytes(raw)
        before=self.original()
        self.copy()
        self.assertEqual(raw,(self.target/path.name).read_bytes())
        new=json.loads((self.target/self.copies.PROFILE).read_bytes())
        self.assertEqual('tfd.imported-world-profile786341.v1',new['schema'])
        self.assertEqual(786341,new['protocol_revision'])
        self.assertEqual(CLIENT_SHA256_786341,new['client_sha256'])
        self.assertEqual(record['migration_receipt_sha256'],new['migration_receipt_sha256'])
        self.assertEqual(before,self.original())

    def test_mismatched_previous_owner_and_current_client_are_rejected(self):
        with self.assertRaises(ValueError):
            self.copies.prepare_test_profile(self.root,self.source,local_path=self.entry.local_path,
                preferences=self.entry.preferences,inspect_profile=self.entry.inspect_profile)
        self.assertFalse(self.target.exists())
        for key,bad in (('game_uid',self.record['game_uid']+1),('account_created_at','different'),
                        ('client_sha256',CLIENT_SHA256_786341),('username','wrong-owner')):
            with self.subTest(key=key):
                self.manifest.write_text(json.dumps(dict(self.record,**{key:bad})),encoding='utf8')
                before=self.original()
                with self.assertRaises((ProtocolError,ValueError)):self.copy()
                self.assertFalse(self.target.exists())
                self.assertEqual(before,self.original())


class Previous782063ProfileCopyTests(PreviousProfileCopyTests):
    source_revision=782063
    source_profile=FreshWorldProfile782063
    source_sha=CLIENT_SHA256_782063
    prepare_source=staticmethod(prepare_782063)


@unittest.skipUnless(os.name=='nt','The profile copy uses Windows sharing semantics.')
class CurrentProfileCopyTests(unittest.TestCase):
    def setUp(self):
        import legacy_import
        import offline_entry
        import test_profile_copy as copies
        self.entry=offline_entry
        self.copies=copies
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='current-profile-',dir=parent)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.source=self.root/'current';self.source.mkdir()
        self.target=self.root/'data/test-launcher'
        self.manifest=self.source/'world-profile-786341.json'
        self.record=prepare_786341(ROOT/'backend',self.source,self.manifest,
                                   verified_game_sha256=CLIENT_SHA256_786341,purpose='tester-local')
        self.prefs=dict(save=self.source,game=self.root/'no-game.exe')
        self.enterContext(patch.object(legacy_import,'ROOT',self.root))
        self.enterContext(patch.object(self.entry,'preferences',return_value=self.prefs))

    def test_current_profile_copies_without_legacy_rewrite(self):
        *_,profile=self.copies.source_layout(self.source,self.entry.local_path)
        self.assertIs(FreshWorldProfile786341,profile)
        original=self.manifest.read_bytes()
        result=self.copies.prepare_test_profile(self.root,self.source,local_path=self.entry.local_path,
            preferences=self.entry.preferences,inspect_profile=self.entry.inspect_profile)
        self.assertEqual(str(self.target),result['directory'])
        self.assertEqual(self.record,json.loads((self.target/self.copies.PROFILE).read_bytes()))
        self.assertEqual(original,self.manifest.read_bytes())
        marker=json.loads((self.target/self.copies.MARKER).read_bytes())
        self.assertNotIn('source_profile',marker)
        self.assertEqual(original,(self.target/self.copies.PROFILE).read_bytes())
        self.copies._marker(self.target,self.entry.local_path)
        with self.assertRaises(ValueError):
            self.copies.prepare_test_profile(self.root,self.source,local_path=self.entry.local_path,
                preferences=self.entry.preferences,inspect_profile=self.entry.inspect_profile)


@unittest.skipUnless(os.name=='nt','Source-file protection uses Windows sharing semantics.')
class StandaloneFileSelection(unittest.TestCase):
    def test_one_file_without_launcher_directory_previews_and_stays_unchanged(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('standalone_import',ROOT/'legacy_import.py')
        importer=importlib.util.module_from_spec(spec);spec.loader.exec_module(importer)
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='orphan-',dir=parent) as folder:
            base=Path(folder);source=base/'只有一个档';source.mkdir()
            path=source/'characters.sqlite3';importer.ROOT=base/'installation'
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE accounts(uid INTEGER PRIMARY KEY,name TEXT,created_at TEXT);
                    CREATE TABLE characters(uid INTEGER PRIMARY KEY,account_uid INTEGER,level INTEGER);
                    CREATE TABLE account_character_selection(account_uid INTEGER,character_uid INTEGER);
                    CREATE TABLE account_currencies(account_uid INTEGER,currency_type INTEGER,amount INTEGER);
                    INSERT INTO accounts VALUES(17,'昵称 !','original-created');
                    INSERT INTO characters VALUES(23,17,37);
                    INSERT INTO account_character_selection VALUES(17,23);
                    INSERT INTO account_currencies VALUES(17,1,98765);
                    PRAGMA user_version=23;
                """)
            original=(path.read_bytes(),path.stat().st_mtime_ns)
            result=importer.candidates(path)
            self.assertEqual(1,len(result))
            self.assertEqual(('昵称 !',1,37,98765),
                tuple(result[0][key] for key in ('game_name','character_count','selected_level','gold')))
            self.assertEqual({'characters.sqlite3'},{p.name for p in source.iterdir()})
            self.assertEqual(original,(path.read_bytes(),path.stat().st_mtime_ns))
            self.assertEqual(result,importer.candidates(path))


class PreviousSchemaImportTests(unittest.TestCase):
    """Upgrade only the selected copy; retain every old business row verbatim."""
    def setUp(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('previous_schema_import',ROOT/'legacy_import.py')
        self.importer=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.importer)
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='previous-schema-',dir=parent);self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.source=self.base/'旧档 中文';self.source.mkdir()
        self.path=self.source/'characters.sqlite3';self.importer.ROOT=self.base/'installation'
        # Reconstruct the actual previous collection schema from its checked-in
        # migration, rather than pretending the current schema has version 22.
        old=(ROOT/'backend/migration_022.sql').read_text(encoding='utf8')
        create='CREATE TABLE account_collections ('+old.split('CREATE TABLE account_collections (',1)[1].split('INSERT INTO account_collections SELECT',1)[0]
        quest=dict(QuestGroups=[dict(QuestType=7,QuestInfos=[dict(
            QuestId=639900022,CompleteState=0,QuestParams=[dict(Count=1,Complete=False)])])])
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript((ROOT/'backend/schema.sql').read_text(encoding='utf8'))
            db.execute('DROP TABLE account_collections');db.executescript(create)
            db.execute("INSERT INTO accounts(uid,name,created_at) VALUES(17,'V15改过名 !','original-created')")
            db.execute('INSERT INTO characters(uid,account_uid,template_id,level,exp,max_level) VALUES(23,17,106100003,37,1234,40)')
            db.execute('INSERT INTO account_character_selection VALUES(17,23)')
            db.execute('INSERT INTO account_currencies VALUES(17,1,98765)')
            db.execute('INSERT INTO account_collections VALUES(?,?,?,?,?)',
                       (17,'quest_info',json.dumps(quest,ensure_ascii=False),7,'old-quest-time'))
            db.execute('INSERT INTO account_collections VALUES(?,?,?,?,?)',
                       (17,'customize_inventory','{"GainItems":[]}',4,'old-customize-time'))
            db.execute('INSERT INTO account_world_state VALUES(?,?,?,?)',(17,'{"map":610000001}',3,'old-world-time'))
            # Duplicate rows make preservation include multiplicity, not a set.
            db.execute('CREATE TABLE retained_history(message TEXT,payload BLOB)')
            db.executemany('INSERT INTO retained_history VALUES(?,?)',[('same',b'\x00\xff'),('same',b'\x00\xff')])
            db.execute('PRAGMA user_version=22');db.commit()

    def state(self):
        with closing(sqlite3.connect(self.path)) as db:
            tables=[name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            rows={name:Counter(db.execute('SELECT * FROM "'+name.replace('"','""')+'"').fetchall()) for name in tables}
            schema=db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
            version=db.execute('PRAGMA user_version').fetchone()[0]
        return version,rows,schema

    @unittest.skipUnless(os.name=='nt','Source-file protection uses Windows sharing semantics.')
    def test_schema22_single_file_preview_preserves_source_bytes_mtime_and_rows(self):
        before=self.state();original=(self.path.read_bytes(),self.path.stat().st_mtime_ns)
        selected=self.importer.candidates(self.path)
        self.assertEqual(1,len(selected))
        self.assertEqual(('V15改过名 !',1,37,98765),
                         tuple(selected[0][key] for key in ('game_name','character_count','selected_level','gold')))
        self.assertEqual(selected,self.importer.candidates(self.path))
        self.assertEqual(before,self.state())
        self.assertEqual(original,(self.path.read_bytes(),self.path.stat().st_mtime_ns))
        self.assertEqual({'characters.sqlite3'},{path.name for path in self.source.iterdir()})

    def test_schema22_upgrade_retains_every_row_without_runtime_preparation(self):
        before=self.state()
        self.assertEqual(22,self.importer.prepare_progress_copy(self.path))
        after=self.state();self.assertEqual(23,after[0]);self.assertEqual(before[1],after[1])
        self.assertNotEqual(before[2],after[2])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(('ok',),db.execute('PRAGMA quick_check').fetchone())
            self.assertIsNone(db.execute('PRAGMA foreign_key_check').fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM account_collections WHERE collection_key='grappling_hook'").fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='local_feature_state'").fetchone())
        self.assertEqual(23,self.importer.prepare_progress_copy(self.path))
        self.assertEqual(after,self.state())

    def test_unsupported_schema_reports_actual_version_without_claiming_corruption(self):
        for version in (21,24):
            with self.subTest(version=version):
                with closing(sqlite3.connect(self.path)) as db:db.execute('PRAGMA user_version='+str(version))
                before=self.state()
                with self.assertRaises(ValueError) as raised:self.importer.prepare_progress_copy(self.path)
                message=str(raised.exception)
                self.assertIn(str(version),message)
                self.assertNotIn('损坏',message);self.assertNotIn('完整性',message)
                self.assertEqual(before,self.state())

    def test_falsely_labelled_schema22_rejects_and_rolls_back(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('ALTER TABLE account_collections RENAME COLUMN value_json TO unknown_value');db.commit()
        before=self.state()
        with self.assertRaises((ValueError,sqlite3.DatabaseError)):
            self.importer.prepare_progress_copy(self.path)
        self.assertEqual(before,self.state())

    def test_migration_that_changes_business_rows_rejects_and_rolls_back(self):
        import app_paths
        original=app_paths.resource_text
        def changing_sql(relative):
            sql=original(relative)
            if relative=='migration_023.sql':sql+='\nUPDATE account_currencies SET amount=amount+1;\n'
            return sql
        before=self.state()
        with patch.object(app_paths,'resource_text',side_effect=changing_sql):
            with self.assertRaises(ValueError):self.importer.prepare_progress_copy(self.path)
        self.assertEqual(before,self.state())


CONTENT_ROOT = Path(os.environ.get('TFD_OFFLINE_RESOURCE_ROOT',ROOT/'backend'))


@unittest.skipUnless((CONTENT_ROOT/'evidence/client-update-20261117/content-catalog.sqlite3').is_file(),
                     'Reviewed external content required; real world-copy checks not executed.')
class WorldCopyValidationTests(unittest.TestCase):
    def setUp(self):
        import legacy_import
        from storage import Store
        self.importer=legacy_import
        parent=ROOT/'.repo-review/temp';parent.mkdir(parents=True,exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='world-copy-',dir=parent);self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.stage=self.root/'pending';self.aid='d'*32
        self.save=self.stage/'saves'/self.aid/'characters.sqlite3'
        store=Store(self.save);account=store.create_account('LegacyWorldQA')
        self.uid=account['AccountUid'];self.name=account['Name']
        store.create_default_player_set(self.uid,106100003)
        with store.connection() as db:
            created=db.execute('SELECT created_at FROM accounts WHERE uid=?',(self.uid,)).fetchone()[0]
            # A valid older save predates the lazily added feature table and
            # grappling collection; runtime preparation supplies both normally.
            db.execute('DROP TABLE IF EXISTS local_feature_state')
            db.execute("DELETE FROM account_collections WHERE collection_key='grappling_hook'")
        receipt=dict(schema='tfd.single-file-import-receipt.v3',password_verified=False,password_recorded=False,
            selection_confirmed=True,selection_method='explicit-character-file',selected_account_id=self.aid,
            source_game_sha256=hashlib.sha256(self.save.read_bytes()).hexdigest(),original_rows_preserved=True,
            account_id=self.aid,game_uid=self.uid,initial_character_count=1,confirmed_game_name=self.name,
            source_launcher_account_imported=False,local_launcher_account_created=True)
        raw=json.dumps(receipt).encode();(self.stage/'migration-receipt.json').write_bytes(raw)
        record=dict(schema='tfd.imported-world-profile786341.v1',purpose='v71-single-file-import',
            path_format='relative-to-manifest-parent-v1',data_root='.',protocol_revision=786341,
            client_sha256=CLIENT_SHA256_786341,prepared_by='V71.single-file-selection/sqlite-backup',
            account_id=self.aid,username='ImportedSynthetic',game_username=self.name,game_uid=self.uid,
            account_created_at=created,store_path='saves/'+self.aid+'/characters.sqlite3',
            initial_character_count=1,initial_schema_user_version=23,original_account_imported=True,
            password_or_ticket_recorded=False,migration_receipt_sha256=hashlib.sha256(raw).hexdigest())
        (self.stage/'world-profile-786341.json').write_text(json.dumps(record),encoding='utf8')

    def state(self):
        return (self.importer.rows(self.save),
                {name:(self.stage/name).read_bytes() for name in ('migration-receipt.json','world-profile-786341.json')})

    def test_lazy_world_preparation_preserves_promoted_rows_and_evidence(self):
        before=self.state();siblings=set(self.root.iterdir())
        self.assertNotIn('local_feature_state',before[0])
        self.importer.verify_world_copy(self.stage,self.save,self.uid,self.name)
        self.assertEqual(before,self.state());self.assertEqual(siblings,set(self.root.iterdir()))
        # Prove this fixture exposes the old implementation: running the same
        # real Store/snapshot/project chain on the promoted save changes rows.
        from storage import Store
        from world_snapshot import build_world_snapshot
        store=Store(self.save)
        profile=FreshWorldProfile786341(store,self.stage/'world-profile-786341.json',verified_game_sha256=CLIENT_SHA256_786341)
        snapshot=build_world_snapshot(store,{'AccountUid':self.uid,'Name':self.name},610000001,entered=False)
        profile.project(snapshot,{'AccountUid':self.uid,'Name':self.name})
        after=self.importer.rows(self.save)
        self.assertNotEqual(before[0],after)
        self.assertIn('local_feature_state',after)
        self.assertTrue(any(row[1]=='grappling_hook' for row in after['account_collections']))

    def test_wrong_uid_is_rejected_without_changing_stage_or_leaking_copy(self):
        path=self.stage/'world-profile-786341.json';record=json.loads(path.read_bytes())
        receipt_path=self.stage/'migration-receipt.json';receipt=json.loads(receipt_path.read_bytes())
        record['game_uid']=receipt['game_uid']=self.uid+1
        raw=json.dumps(receipt).encode();receipt_path.write_bytes(raw)
        record['migration_receipt_sha256']=hashlib.sha256(raw).hexdigest();path.write_text(json.dumps(record),encoding='utf8')
        before=self.state();siblings=set(self.root.iterdir())
        with self.assertRaisesRegex(ProtocolError,'identity or schema changed'):
            self.importer.verify_world_copy(self.stage,self.save,self.uid,self.name)
        self.assertEqual(before,self.state());self.assertEqual(siblings,set(self.root.iterdir()))

    def test_changed_receipt_is_rejected_without_changing_stage_or_leaking_copy(self):
        path=self.stage/'migration-receipt.json';path.write_bytes(path.read_bytes()+b' ')
        before=self.state();siblings=set(self.root.iterdir())
        with self.assertRaisesRegex(ProtocolError,'matching migration receipt'):
            self.importer.verify_world_copy(self.stage,self.save,self.uid,self.name)
        self.assertEqual(before,self.state());self.assertEqual(siblings,set(self.root.iterdir()))


if __name__=='__main__':unittest.main()
