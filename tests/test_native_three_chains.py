"""Execute actual shipped JS; native APIs are inert substitutes, never gameplay."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class NativeThreeChains(unittest.TestCase):
    def test_bulk_equipment_sale_uses_only_carried_unprotected_junk(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required for inventory sale')
        sys.path.insert(0,str(ROOT/'backend'))
        from inventory_transactions import InventoryTransaction
        from item_box_schemas import notice_schema
        from login_server import LocalService
        from protocol import ProtocolError, Reader
        from runtime_content import by_id
        from storage import Store
        from wire_schemas import encode, parse

        request = [('AccountUid','i64'),('ItemType','u8')]
        response = [('Notification','i32')]
        directory=ROOT/'.repo-review/temp';directory.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            path=Path(work)/'bulk-sale.sqlite3'
            store=Store(path);account=store.local_account();uid=account['AccountUid']
            tid=211062004
            weapon=by_id('M1EquipmentData')[tid]
            price=next(row['SellingPrice'] for row in weapon['Lv'] if row['Level']==1)
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
                tx.grant(2,tid,7,level=1,initialize_equipment=False)
                inventory=tx.read('equipment_inventory')
                first,second,worn,preset,warehouse,favorite,unmarked=inventory['Equipments']
                for row in (first,second,worn,preset,warehouse):row['TagStatus']=1
                inventory['WearingList'].append(dict(SocketIndex=0,EquipmentUid=worn['Uid']))
                warehouse['WareHouseType']=1
                favorite['TagStatus']=2
                tx.read('equipment_presets')['Presets'].append(dict(AccountUid=uid,PresetIndex=0,PresetName='Bulk sale QA',
                    WearingList=[dict(SlotIndex=0,ItemUid=preset['Uid'],ItemTid=dict(Type=2,TemplateId=tid),
                        Level=1,Quality=0,RuneLoadoutSlotIndex=0,CustomizeLoadoutSlotIndex=0,
                        TuningBoardLoadoutIndex=0,SeasonReinforceLoadoutIndex=0,VehiclePartsLoadoutIndex=0,GrapplingHookLoadoutIndex=0)]))
                tx.flush(notify=False)
            service=LocalService(store,log=lambda _:None)

            def sell(account_uid=uid,item_type=2):
                return service.game_request(account,603,Reader(encode(request,dict(AccountUid=account_uid,ItemType=item_type))))

            with self.assertRaises(ProtocolError):sell(account_uid=uid+1)
            wrong_type=sell(item_type=4)
            self.assertEqual(dict(Notification=4),parse(response,Reader(wrong_type)))
            self.assertEqual((),wrong_type.notices)

            def second_weapon_level(level):
                with store.connection() as db:
                    db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
                    row=next(row for row in tx.read('equipment_inventory')['Equipments'] if row['Uid']==second['Uid'])
                    row['Level']=level
                    tx.flush(notify=False)

            second_weapon_level(32767)
            rejected=sell()
            self.assertEqual(dict(Notification=5),parse(response,Reader(rejected)))
            self.assertEqual((),rejected.notices)
            with store.connection() as db:
                tx=InventoryTransaction(db,uid)
                self.assertEqual(7,len(tx.read('equipment_inventory')['Equipments']))
                self.assertEqual(0,tx.currency_balance(weapon['SellingType']))
            second_weapon_level(1)
            result=sell()
            self.assertEqual(dict(Notification=1),parse(response,Reader(result)))
            self.assertTrue(result.notices_before_reply)
            (procedure,payload),=result.notices
            self.assertEqual(150,procedure)
            notice=parse(notice_schema(),Reader(payload))
            self.assertEqual([dict(Type=2,Uid=row['Uid']) for row in (first,second)],notice['DeletedItems'])
            duplicate=sell()
            self.assertEqual(dict(Notification=3),parse(response,Reader(duplicate)))
            self.assertEqual((),duplicate.notices)
            with Store(path).connection() as db:
                tx=InventoryTransaction(db,uid)
                self.assertEqual([row['Uid'] for row in (worn,preset,warehouse,favorite,unmarked)],
                                 [row['Uid'] for row in tx.read('equipment_inventory')['Equipments']])
                self.assertEqual(price*2,tx.currency_balance(weapon['SellingType']))

    def test_module_decomposition_commits_one_or_many_eligible_stacks(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required for module decomposition')
        sys.path.insert(0,str(ROOT/'backend'))
        from inventory_transactions import InventoryTransaction
        from item_box_schemas import notice_schema
        from login_server import LocalService
        from network_expansion_schemas import request_schema, response_schema
        from protocol import Reader
        from runtime_content import by_id
        from storage import Store
        from wire_schemas import encode, parse

        directory=ROOT/'.repo-review/temp';directory.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            path=Path(work)/'module-decompose.sqlite3'
            store=Store(path);account=store.local_account();uid=account['AccountUid']
            ordinary_tid,trigger_tid,favorite_tid=251001001,255000001,251001002
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
                tx.grant(4,ordinary_tid,3);tx.grant(4,trigger_tid);tx.grant(4,favorite_tid)
                inventory=tx.read('support_inventory')
                ordinary,trigger,favorite=(group['Items'][0]['Uid'] for group in inventory['Runes'])
                next(row for row in inventory['RuneAdditionalInfos'] if row['RuneUid']==favorite)['TagStatus']=2
                tx.flush(notify=False)
            service=LocalService(store,log=lambda _:None)

            def decompose(*stacks):
                payload=dict(AccountUid=uid,Runes=dict(Runes=[dict(RuneUid=key,Count=count) for key,count in stacks]))
                result=service.game_request(account,409,Reader(encode(request_schema(409),payload)))
                self.assertTrue(result.notices_before_reply)
                return parse(response_schema(409),Reader(result))['Notification'],result.notices

            reason,notices=decompose((ordinary,1),(favorite,1))
            self.assertEqual(15,reason)
            self.assertEqual((),notices)
            reason,notices=decompose((trigger,1),(ordinary,1),(ordinary,1))
            self.assertEqual(1,reason)
            (procedure,payload),=notices
            self.assertEqual(150,procedure)
            notice=parse(notice_schema(),Reader(payload))
            self.assertEqual([dict(Type=4,Uid=trigger)],notice['DeletedItems'])
            self.assertEqual(ordinary,notice['UpdatedItems'][0]['Box']['Value']['Uid'])
            self.assertEqual(1,notice['UpdatedItems'][0]['Box']['Value']['StackCount'])
            self.assertEqual(1,decompose((ordinary,1))[0])

            definitions=by_id('M1RuneData')
            reward=sum(count*next(row['Value'] for row in definitions[tid]['DetailDataList'][0]['DecomposeRewardCurrencies']
                                  if row['Type']==4) for tid,count in ((ordinary_tid,3),(trigger_tid,1)))
            with Store(path).connection() as db:
                tx=InventoryTransaction(db,uid)
                inventory=tx.read('support_inventory')
                self.assertEqual([favorite_tid],[group['Tid'] for group in inventory['Runes']])
                self.assertEqual([dict(RuneUid=favorite,TagStatus=2)],inventory['RuneAdditionalInfos'])
                self.assertEqual([],inventory['TriggerRuneOptionInfos'])
                self.assertEqual(reward,tx.currency_balance(4))

    def test_vehicle_parts_keep_saved_loadouts_on_cold_world_entry(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required for vehicle loadout')
        sys.path.insert(0, str(ROOT/'backend'))
        from inventory_transactions import InventoryTransaction
        from login_server import LocalService
        from protocol import ProtocolError, Reader
        from storage import Store
        from support_schemas import SUPPORT_MUTATIONS
        from wire_schemas import encode, parse
        from world_compat_773919 import CLIENT_SHA256, FreshWorldProfile773919
        from world_snapshot import build_world_snapshot

        directory = ROOT/'.repo-review/temp'
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='vehicle-relog-', dir=directory) as work:
            root = Path(work)
            account_id = 'a' * 32
            relative = f'saves/{account_id}/characters.sqlite3'
            save = root/relative
            save.parent.mkdir(parents=True)
            store = Store(save)
            account = store.local_account('Vehicle QA')
            uid = account['AccountUid']
            store.create_default_player_set(uid, 106100003)
            vehicle, double_jump, alternate_part = 107300002, 107302101, 107302102
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                tx = InventoryTransaction(db, uid)
                inventory = tx.read('support_inventory')
                inventory['Vehicles'].append(dict(Tid=vehicle, Level=17))
                tx.flush(notify=False)
                created = db.execute('SELECT created_at FROM accounts WHERE uid=?', (uid,)).fetchone()[0]

            manifest = root/'world-profile-773919.json'
            manifest.write_text(json.dumps(dict(
                schema='tfd.fresh-world-profile773919.v1', purpose='tester-local',
                path_format='relative-to-manifest-parent-v1', data_root='.',
                protocol_revision=773919, client_sha256=CLIENT_SHA256,
                prepared_by='LocalLicenseClient.login/new-account', account_id=account_id,
                username=account['Name'], game_uid=uid, account_created_at=created, store_path=relative,
                initial_character_count=0, initial_schema_user_version=23,
                original_account_imported=False, password_or_ticket_recorded=False)), encoding='utf-8')
            service = LocalService(store, log=lambda _: None)

            def change(procedure, **kwargs):
                request, response = SUPPORT_MUTATIONS[procedure]
                payload = dict(AccountUid=uid, Tid=vehicle, **kwargs)
                reply = service.game_request(account, procedure, Reader(encode(request, payload)))
                return parse(response, Reader(reply))['Notification']

            self.assertTrue(change(3502))
            self.assertTrue(change(3505, LoadoutIndex=0, SlotType=1, TemplateId=double_jump))
            self.assertTrue(change(3505, LoadoutIndex=1, SlotType=1, TemplateId=alternate_part))
            self.assertEqual(1, change(3507, LoadoutIndex=1, Language='zh-CN', Name='备用框'))
            self.assertTrue(change(3506, LoadoutIndex=1))
            self.assertFalse(change(3505, LoadoutIndex=1, SlotType=3, TemplateId=double_jump))

            def cold_entry():
                reloaded = Store(save)
                profile = FreshWorldProfile773919(reloaded, manifest, verified_game_sha256=CLIENT_SHA256)
                snapshot = build_world_snapshot(reloaded, account, 610001001)
                rows = snapshot['Account']['Inventory']['VehiclePartsInfos']
                self.assertEqual([vehicle], [row['VehicleId'] for row in rows])
                original = dict(rows[0])
                with self.assertRaises(ProtocolError):
                    profile.project(snapshot, dict(AccountUid=uid+1))
                projected = profile.project(snapshot, account)
                self.assertEqual(original, rows[0])
                self.assertNotIn('Native18Groups', rows[0])
                self.assertEqual(original, reloaded.load_collection(uid, 'support_inventory')['Value']['VehiclePartsInfos'][0])
                native = parse(profile.schema, Reader(encode(profile.schema, projected)))
                self.assertEqual(vehicle, native['Account']['SelectedVehicleTid'])
                row = native['Account']['Inventory']['VehiclePartsInfos'][0]
                self.assertEqual(1, row['SelectedLoadoutIndex'])
                self.assertEqual(original['Infos'], row['Infos'])
                return {group['Native00']: group for group in row['Native18Groups']}

            groups = cold_entry()
            self.assertEqual({0, 1, 2}, set(groups))
            self.assertEqual('', groups[0]['Native08'])
            self.assertEqual('备用框', groups[1]['Native08'])
            self.assertEqual([double_jump, 0, 0, 0], [part['TemplateId'] for part in groups[0]['Native18Parts']])
            self.assertEqual([alternate_part, 0, 0, 0], [part['TemplateId'] for part in groups[1]['Native18Parts']])
            self.assertTrue(change(3505, LoadoutIndex=1, SlotType=1, TemplateId=0))
            groups = cold_entry()
            self.assertEqual(0, groups[1]['Native18Parts'][0]['TemplateId'])
            self.assertEqual(double_jump, groups[0]['Native18Parts'][0]['TemplateId'])

    def test_field_zone_change_returns_native_success_and_saves_the_zone(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required for field zones')
        sys.path.insert(0, str(ROOT/'backend'))
        from asyncio import run
        from field_location import restore_zone
        from gameplay_action_schemas import request_schema
        from login_server import LocalService
        from protocol import ProtocolError, Reader
        from storage import Store
        from wire_schemas import encode
        from world_catalog import initial_access
        from world_progress import save as save_fields

        directory = ROOT/'.repo-review/temp'
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            path = Path(work)/'field-zone.sqlite3'
            store = Store(path)
            account = store.local_account()
            uid = account['AccountUid']
            service = LocalService(store, log=lambda _: None)

            active = dict(account_uid=uid, world_id='entered-field',
                          map_template_id=610002002,
                          map_sub_data=dict(Type=0, Id=0, FieldDifficulty=2))
            instance = dict(active, map_sub_data=dict(Type=7, Id=621010903))
            city = dict(active, map_template_id=610001001)

            def change(map_id, zone, *, context=active, pending=False, account_uid=uid):
                request = dict(AccountUid=account_uid, MapTemplateId=dict(Id=map_id),
                               BattleZoneId=dict(Id=zone))
                body = Reader(encode(request_schema(10903), request))
                return run(service.dispatch_world_request(account, 10903, body, context,
                                                          pending=pending))

            field = dict(MapTemplateId=610002002, HasEntered=True, MapSubData=[],
                         **initial_access(610002002))
            fields = dict(UnlockedFields=[field])
            with store.connection() as db:
                save_fields(db, uid, fields, 1)
            reply = change(610002002, 301)
            self.assertEqual(b'\x0a', reply)  # Native signed varint for Success=5.
            self.assertEqual((), reply.notices)
            self.assertEqual(b'\x08', change(610002002, 302))  # Native NotUnlock=4.
            field['BattleZoneId'].append(dict(Id=302))
            with store.connection() as db:
                save_fields(db, uid, fields, 2)
            reply = change(610002002, 302)
            self.assertEqual(b'\x0a', reply)
            self.assertEqual((), reply.notices)
            for context in (None, instance, city, dict(active, account_uid=uid+1)):
                self.assertEqual(b'\x02', change(610002002, 301, context=context))
            self.assertEqual(b'\x02', change(610002002, 301, pending=True))
            self.assertEqual(b'\x02', change(610002003, 501))
            self.assertEqual(b'\x04', change(610002002, 501))
            with self.assertRaises(ProtocolError):
                change(610002002, 301, account_uid=uid+1)

            with Store(path).connection() as db:
                selected = dict(LastMapTemplateId=610002002, LastBattleZoneId=0)
                other = dict(LastMapTemplateId=610002003, LastBattleZoneId=0)
                restore_zone(db, uid, selected)
                restore_zone(db, uid, other)
            self.assertEqual(302, selected['LastBattleZoneId'])
            self.assertEqual(0, other['LastBattleZoneId'])

    def test_real_sqlite_slot_bundles(self):
        if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
            raise unittest.SkipTest('Reviewed external content required; actual purchase cases not executed')
        directory=ROOT/'.repo-review/temp';directory.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            report=Path(work)/'purchase-results.json'
            result=subprocess.run([sys.executable,'-B','-X','utf8',str(ROOT/'tests/verify_shop_slots_sqlite.py'),
                                   '--backend',str(ROOT/'backend'),'--assets',str(ROOT/'backend'),'--out',str(report)],
                                  cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=90)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            actual=json.loads(report.read_bytes());self.assertTrue(actual['passed'])
            self.assertEqual(actual['failures'],0);self.assertEqual(actual['errors'],0)
            self.assertTrue(actual['actual_sqlite']);self.assertFalse(actual['native_game_started'])

    def test_actual_js_control_flow(self):
        node=shutil.which('node')
        if not node: raise unittest.SkipTest('node unavailable; native JS checks not executed')
        scripts={
            'verify_mission_bridge.js':'launcher_mission_bridge.js',
            'verify_inventory_bridge.js':'launcher_inventory_bridge.js',
            'verify_cosmetic_bridge.js':'launcher_inventory_bridge.js',
            'verify_v61_inventory_bridge.js':'launcher_inventory_bridge.js',
            'verify_vehicle_and_guard.js':'launcher_inventory_bridge.js',
            'verify_fortress_bridge.js':'launcher_fortress_bridge.js',
            'verify_fortress_core_bridge.js':'launcher_fortress_core_bridge.js',
            'verify_native_entry_gate.js':'launcher_bridge.js',
            'verify_shop_owned_gate.js':'launcher_shop_bridge.js',
        }
        for script,bridge in scripts.items():
            with self.subTest(script=script):
                result=subprocess.run([node,str(ROOT/'tests'/script),str(ROOT/'backend/tools') if 'fortress' in script else str(ROOT/'backend/tools'/bridge)],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                report=json.loads(result.stdout)
                self.assertTrue(report.get('passed',report.get('ok',False)),result.stdout)
                print(script+': '+result.stdout.strip(),flush=True)

if __name__=='__main__':unittest.main()
