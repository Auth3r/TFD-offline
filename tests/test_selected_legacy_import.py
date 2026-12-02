"""Explicit selection receipts stay distinct from password-verified imports."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
sys.path.insert(0,str(ROOT))
from world_compat_773919 import FreshWorldProfile773919,CLIENT_SHA256
from protocol import ProtocolError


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


@unittest.skipUnless((ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file(),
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
        record=dict(schema='tfd.imported-world-profile773919.v1',purpose='v71-single-file-import',
            path_format='relative-to-manifest-parent-v1',data_root='.',protocol_revision=773919,
            client_sha256=CLIENT_SHA256,prepared_by='V71.single-file-selection/sqlite-backup',
            account_id=self.aid,username='ImportedSynthetic',game_username=self.name,game_uid=self.uid,
            account_created_at=created,store_path='saves/'+self.aid+'/characters.sqlite3',
            initial_character_count=1,initial_schema_user_version=23,original_account_imported=True,
            password_or_ticket_recorded=False,migration_receipt_sha256=hashlib.sha256(raw).hexdigest())
        (self.stage/'world-profile-773919.json').write_text(json.dumps(record),encoding='utf8')

    def state(self):
        return (self.importer.rows(self.save),
                {name:(self.stage/name).read_bytes() for name in ('migration-receipt.json','world-profile-773919.json')})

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
        profile=FreshWorldProfile773919(store,self.stage/'world-profile-773919.json',verified_game_sha256=CLIENT_SHA256)
        snapshot=build_world_snapshot(store,{'AccountUid':self.uid,'Name':self.name},610000001,entered=False)
        profile.project(snapshot,{'AccountUid':self.uid,'Name':self.name})
        after=self.importer.rows(self.save)
        self.assertNotEqual(before[0],after)
        self.assertIn('local_feature_state',after)
        self.assertTrue(any(row[1]=='grappling_hook' for row in after['account_collections']))

    def test_wrong_uid_is_rejected_without_changing_stage_or_leaking_copy(self):
        path=self.stage/'world-profile-773919.json';record=json.loads(path.read_bytes())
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
