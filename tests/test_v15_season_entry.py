"""Preserve implicit V15 season progress and exercise the actual startup handler.

The optional converted-QA integration uses only a consistency backup under the
case's probes directory. No original user database, game, or socket is opened.
Set TFD_V15_TEST_PROFILE to an explicitly selected converted QA profile. Without
it the integration check skips; no maintainer save is used as a default source.
Set TFD_SEASON_BACKEND to run this unchanged test against the frozen P3 module.
"""
import asyncio
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import traceback
import unittest
from unittest.mock import patch

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
BACKEND=Path(os.environ.get('TFD_SEASON_BACKEND',ROOT/'backend')).resolve()
sys.path.insert(0,str(BACKEND))
sys.path.append(str(ROOT))
from client_state_migration import migrate
from session_state import read,write


def decode_773919_season(body):
    # This fixture is pinned to 773919, including on frozen backends.
    from network_expansion_schemas import schema
    from wire_schemas import parse
    return parse(schema('M1SeasonInfo'), body)


class SeasonMigrationTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE accounts(uid INTEGER PRIMARY KEY)')
        self.db.execute('INSERT INTO accounts VALUES(7)')
        self.old={'Level':4,'Exp':73}

    def migrated(self,value,season):
        with patch('instance_completion.season_at',return_value=season):
            return migrate('season_info',value,db=self.db,uid=7)

    def test_startup_reader_preserves_progress_and_rejects_extra_tail(self):
        from network_expansion_schemas import schema
        from protocol import ProtocolError, Reader
        from wire_schemas import encode
        state=self.migrated(self.old,{'TemplateId':673000009})
        wire=encode(schema('M1SeasonInfo'),state)
        self.assertEqual(decode_773919_season(Reader(wire)),state)
        with self.assertRaisesRegex(ProtocolError,'1 trailing bytes'):
            decode_773919_season(Reader(wire+b'\x00'))

    def test_exact_old_progress_binds_without_reset_or_input_mutation(self):
        original=deepcopy(self.old)
        new=self.migrated(self.old,{'TemplateId':673000009})
        self.assertEqual(new,dict(self.old,SeasonId=673000009,SeasonReinforceLoadoutBaseInfos=[]))
        self.assertEqual(self.old,original)
        self.assertEqual(read(self.db,7,'legacy-season-before-20261117',0,None),original)
        self.assertEqual(self.migrated(new,{'TemplateId':673000009}),new)

    def test_no_active_then_persisted_cold_read_binds_without_reset(self):
        pending=self.migrated(self.old,None)
        self.db.execute('CREATE TABLE saved(value_json TEXT)')
        self.db.execute('INSERT INTO saved VALUES(?)',(json.dumps(pending),));self.db.commit()
        cold=json.loads(self.db.execute('SELECT value_json FROM saved').fetchone()[0])
        new=self.migrated(cold,{'TemplateId':673000009})
        self.assertEqual((new['Level'],new['Exp']),(4,73))
        self.assertEqual(new['SeasonId'],673000009)
        self.assertEqual(read(self.db,7,'legacy-season-before-20261117',0,None),self.old)

    def test_complete_explicit_zero_without_archive_keeps_existing_rollover_path(self):
        full=dict(self.old,SeasonId=0,SeasonReinforceLoadoutBaseInfos=[])
        self.assertEqual(self.migrated(full,{'TemplateId':673000009}),full)
        self.assertIsNone(read(self.db,7,'legacy-season-before-20261117',0,None))

    def test_known_old_season_is_not_reassigned_by_additive_migration(self):
        full=dict(self.old,SeasonId=673000001,SeasonReinforceLoadoutBaseInfos=[])
        self.assertEqual(self.migrated(full,{'TemplateId':673000009}),full)

    def test_old_board_archive_and_names_remain_preserved(self):
        value=dict(self.old,SeasonId=673000001,SeasonReinforceLoadoutBaseInfos=[dict(
            PlayerTid={'Id':101000034},SelectedLoadoutIndex=0,BuyLoadoutSlotCount=0,
            SeasonReinforceLoadoutInfos=[dict(LoadoutIndex=0,LoadoutName='saved-slot',
                UnlockedSeasonReinforceList=[1],EquippedSeasonReinforceList=[1])])])
        new=self.migrated(value,{'TemplateId':673000009})
        self.assertEqual(read(self.db,7,'legacy-season-before-20261117',673000001,None),value)
        self.assertEqual(new['SeasonId'],673000001)
        self.assertEqual(new['SeasonReinforceLoadoutBaseInfos'][0]['SeasonReinforceLoadoutInfos'],[
            dict(LoadoutIndex=0,LoadoutName='saved-slot',EquippedNodeList=[])])

    def test_unknown_shapes_and_invalid_old_numbers_are_rejected_without_archive(self):
        bad=[{},dict(Level=4),dict(Level=4,Exp=73,Extra=0),dict(Level=4,Exp=73,SeasonId=1),
             dict(Level=True,Exp=0),dict(Level=4,Exp=False),dict(Level=-1,Exp=0),dict(Level=1,Exp=-1),
             dict(Level='4',Exp=0),dict(Level=1,Exp=1.5)]
        for value in bad:
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.migrated(value,{'TemplateId':673000009})
        self.assertIsNone(read(self.db,7,'legacy-season-before-20261117',0,None))

class Writer:
    def __init__(self):self.packets=[];self.closed=False
    def write(self,data):self.packets.append(data)
    async def drain(self):pass
    def close(self):self.closed=True
    async def wait_closed(self):pass
    def is_closing(self):return self.closed

class ConvertedV15StartupTests(unittest.TestCase):
    def test_actual_login_world_and_startup_queries_through_season_and_followups(self):
        selected=os.environ.get('TFD_V15_TEST_PROFILE')
        if not selected:
            self.skipTest('TFD_V15_TEST_PROFILE not selected; actual V15 startup handler was not tested')
        prior=Path(selected).resolve(strict=True)
        asyncio.run(self.run_owned_startup(prior))

    async def run_owned_startup(self,prior):
        from launcher_runtime import LauncherService
        import login_server as login
        from storage import Store
        from protocol import Framer,frame,rpc,read_rpc,signed
        from network_expansion_schemas import NAMES,ONEWAY,request_schema
        import session_rpc_schemas as session_schemas
        import observed_rpc_schemas as observed_schemas
        import instance_query_schemas as instance_schemas
        from progression_schemas import PROGRESSION_REQUESTS
        from inventory_schemas import INITIALIZATION_REQUEST
        from wire_schemas import CLIENT_LOGIN,HANDSHAKE,JOIN_DEDICATED,JOIN_DEDICATED_RESULT,DEDI_OID,GAME_ACCOUNT_REQUEST,INVENTORY_SLOT_REQUEST,ACCOUNT_SIMPLE,defaults,encode,parse
        from world_compat_773919 import FreshWorldProfile773919,CLIENT_SHA256
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        owned=ROOT.parent/'probes'/('v15-startup-'+stamp);owned.mkdir(parents=True,exist_ok=False)
        record=json.loads((prior/'world-profile-773919.json').read_bytes());aid=record['account_id']
        original=prior/'saves'/aid/'characters.sqlite3';target=owned/'saves'/aid/'characters.sqlite3'
        digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        def source_fingerprint():
            files={}
            for kind,suffix in (('main',''),('wal','-wal'),('shm','-shm')):
                path=Path(str(original)+suffix)
                if not path.exists():files[kind]=None;continue
                stat=path.stat();files[kind]=dict(bytes=stat.st_size,mtime_ns=stat.st_mtime_ns,sha256=digest(path))
            return files
        before_files=source_fingerprint();target.parent.mkdir(parents=True,exist_ok=False)
        import legacy_import
        backup_files={}
        with patch.object(legacy_import,'ROOT',owned):
            legacy_import.backup(original,target,source_files=backup_files)
        for name in ('world-profile-773919.json','migration-receipt.json'):shutil.copyfile(prior/name,owned/name)
        store=Store(target);profile=FreshWorldProfile773919(store,owned/'world-profile-773919.json',verified_game_sha256=CLIENT_SHA256)
        events=[];service=LauncherService(store,'owned-test-ticket',log=events.append,world_profile=profile)
        uid=service.account_uid
        with store.connection() as db:
            old=json.loads(db.execute("SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key='season_info'",(uid,)).fetchone()[0])
            account_name=db.execute('SELECT name FROM accounts WHERE uid=?',(uid,)).fetchone()[0]
        token=store.issue_session(uid);reader=asyncio.StreamReader();writer=Writer()
        join=defaults(JOIN_DEDICATED);join.update(MapTemplateId=610001001,PrivateField=True,CheckUnlock=True)
        for req,proc,schema,value in ((1,1003,CLIENT_LOGIN,dict(Token=token,AccountLinkInfo='')),
            (2,30001,HANDSHAKE,dict(Signature='owned-test',Value=1)),(3,1004,[],{}),
            (4,1110,JOIN_DEDICATED,join),(5,1401,[],{}),(6,1400,DEDI_OID,defaults(DEDI_OID))):
            reader.feed_data(frame(rpc(req,proc,encode(schema,value))))
        # Observed procedure order: runs12 stops at2900; normal P3 runs11 then
        # continues through2107. Inputs use declared schemas and known defaults,
        # not unavailable captured raw request bytes. No quest starts/rewards.
        sequence=[117,2201,123,3100,3400,1558,124,3201,1702,1705,1708,3651,3801,1901,2800,
            1004,1010,701,710,2900,11405,3905,3907,3914,3920,1328,3600,3601,801,2501,2504,
            121,121,411,2101,604,608,1603,1701,1410,1401,3803,2107,1327,1327,1323]
        issued=[]
        for index,proc in enumerate(sequence):
            schema=next((provider.request_schema(proc) for provider in (session_schemas,observed_schemas,instance_schemas)
                if proc in provider.NAMES),None)
            if schema is None:
                schema=request_schema(proc) if proc in NAMES else PROGRESSION_REQUESTS.get(proc,
                    INVENTORY_SLOT_REQUEST if proc==117 else INITIALIZATION_REQUEST if proc==121 else [] if proc==608 else GAME_ACCOUNT_REQUEST)
            value=defaults(schema)
            if 'AccountUid' in value:value['AccountUid']=uid
            if proc==1004:value['GetTypes']['Types']=[{'Type':100}]
            if proc==1010:value['QuestTypes']['Types']=[{'Type':0},{'Type':1},{'Type':2}]
            if proc==3907:value['CountType']=1
            if proc==3914:value['RegisterName']=account_name
            if proc==3803:
                from runtime_content import by_id
                value['Tid']['Id']=max(r['TemplateId'] for r in by_id('M1JumpingData').values() if r['Type']==2 and r['BeginnerPassChallengeList'])
            if proc==121:value['ItemType']=2 if sequence[index-1]!=121 else 5
            if proc==1327:value['Difficulty']=1 if sequence[index-1]!=1327 else 2
            req=100+index;issued.append((req,proc))
            reader.feed_data(frame(rpc(req,20000,signed(proc,16)+encode(schema,value))))
        reader.feed_eof();error=None
        try:await service.handle('ClientService',reader,writer)
        except Exception as exc:error=dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
        answers={};framer=Framer();season_response=None;lobby=None;world=None
        for packet in writer.packets:
            for payload in framer.feed(packet):
                req,proc,body=read_rpc(payload)
                if proc==20000:
                    nested=body.signed(16)
                    if req>=0:answers[req]=nested
                    if nested==2900:season_response=decode_773919_season(body)
                elif req==3:lobby=parse(ACCOUNT_SIMPLE,body)
                elif req==6:world=parse(profile.schema,body)
        with store.connection() as db:
            saved=json.loads(db.execute("SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key='season_info'",(uid,)).fetchone()[0])
            archive=read(db,uid,'legacy-season-before-20261117',0,None)
        expected=[(req,proc) for req,proc in issued if proc not in ONEWAY]
        missing=[proc for req,proc in expected if answers.get(req)!=proc]
        report=dict(actual_handler='LauncherService.handle',backend=str(BACKEND),owned_probe=str(owned),
            login_lobby_characters=len(lobby['CharacterList']) if lobby else None,
            world_characters=len(world['Account']['Inventory']['Characters']) if world else None,
            startup_procedures=sequence,startup_ack_count=len(answers),startup_missing_acks=missing,
            connection_rejections=[{k:e[k] for k in ('event','procedure','request_id','reason') if k in e}
                for e in events if e.get('event')=='connection_rejected'],
            season_response_strict_decode=season_response is not None,
            legacy_progress_preserved=all(saved.get(k)==old[k] for k in ('Level','Exp')),
            archive_exact=archive==old,converted_QA_unchanged=source_fingerprint()==before_files,
            source_file_set_before=before_files,backup_source_files=backup_files,source_file_set_after=source_fingerprint(),error=error,
            request_inputs='Declared schemas with known defaults/valid template choices; captured raw bodies unavailable',
            game_started=False,listeners_started=False,native_client_consumption=False,user_original_database_opened=False)
        report_path=ROOT.parent/'evidence'/('v15-startup-handler-'+stamp+'.json')
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
        self.assertIsNone(error,repr(error));self.assertFalse(missing,repr(missing))
        self.assertEqual(report['login_lobby_characters'],36);self.assertEqual(report['world_characters'],36)
        self.assertTrue(report['legacy_progress_preserved']);self.assertTrue(report['archive_exact'])
        self.assertTrue(report['season_response_strict_decode']);self.assertTrue(report['converted_QA_unchanged'])

if __name__=='__main__':unittest.main()
