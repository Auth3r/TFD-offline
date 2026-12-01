"""Explicit selection receipts stay distinct from password-verified imports."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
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


if __name__=='__main__':unittest.main()
