"""Reuse reviewed wheel/weapon SQL regressions on new synthetic accounts only."""
import argparse,io,json,sys,tempfile,unittest
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
TEMP=HERE.parent/'.repo-review/temp/cosmetic-sql'
TEMP.mkdir(parents=True,exist_ok=True)
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--backend',type=Path,default=HERE.parent/'backend')
ap.add_argument('--assets',type=Path,required=True)
ap.add_argument('--out',type=Path,default=HERE/'sqlite-evidence.json')
args=ap.parse_args();sys.path.insert(0,str(args.backend))
import runtime_content as rc
from content_database import ContentDatabase
provider=ContentDatabase(args.assets/'evidence/client-update-20261117/content-catalog.sqlite3',assets=args.assets)
rc.local_database=lambda unused:provider
from storage import Store
from inventory_transactions import InventoryTransaction
from runtime_content import by_id
from tools.probe_standalone import DiagnosticService
from switching_schemas import SWITCH_MUTATIONS
from wire_schemas import defaults,encode,parse
from protocol import Reader,ProtocolError
from interactions import layouts
from interaction_schemas import schema
from full_gear import enable as gear
from support_items import enable as support
from interaction_cosmetics import PAINT_FIELDS


class WheelRegressions(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'save.sqlite3')
        self.account = self.store.local_account()
        self.uid = self.account['AccountUid']
        self.store.create_default_player_set(self.uid, 106100002)
        self.service = DiagnosticService(self.store, log=lambda e: None)

    def read(self, key):
        return self.store.load_collection(self.uid, key)['Value']

    def call(self, p, **kwargs):
        req, res = SWITCH_MUTATIONS[p] if p in SWITCH_MUTATIONS else layouts(p)
        self.reply = self.service.game_request(self.account, p, Reader(encode(req, dict(AccountUid=self.uid, **kwargs))))
        return parse(res, self.reply)['Notification']

    def wheel(self, p, tid, page=0, slot=0):
        return self.call(p, Request=dict(CustomizeTid=tid, Page=page, Slot=slot))

    def grants(self):
        result = [next((r['TemplateId'] for r in by_id('M1CustomizingItemData').values() if r['Category'] == c)) for c in (206, 207, 208)]
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            for tid in result:
                tx.grant(7, tid, 1)
            tx.flush()
        return result

    def test_wheel_set_replace_clear_zero_and_restart(self):
        a, b, c = self.grants()
        for page in range(4):
            self.assertEqual(1, self.wheel(1556, a, page, 7))
            self.assertEqual(1, self.wheel(1556, b, page, 7))
        self.assertEqual(4, len(self.read('customize_inventory')['CustomizeRingSlot']))
        self.assertEqual(1, self.wheel(1560, 0, 2, 7))
        self.assertEqual(1, self.wheel(1560, 0, 2, 7))
        rows = self.read('customize_inventory')['CustomizeRingSlot']
        self.assertEqual({0, 1, 3}, {r['Page'] for r in rows})
        self.assertTrue(all((r['CustomizeTid'] == b for r in rows)))
        self.assertEqual(rows, Store(self.store.path).load_collection(self.uid, 'customize_inventory')['Value']['CustomizeRingSlot'])

    def test_wheel_reject_unowned_or_invalid_slot_and_clear_stale(self):
        a, b, c = self.grants()
        self.assertEqual(1, self.wheel(1556, a))
        before = self.read('customize_inventory')
        for p, tid, page, slot in ((1556, 0, 0, 0), (1556, 123, 0, 0), (1556, a, 4, 0), (1560, 0, 0, 8), (1560, 0, -1, 0)):
            self.assertNotEqual(1, self.wheel(p, tid, page, slot))
            self.assertEqual(before, self.read('customize_inventory'))
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            tx.read('customize_inventory')['GainItems'] = [r for r in tx.read('customize_inventory')['GainItems'] if r['Tid'] != a]
            tx.flush()
        self.assertEqual(1, self.wheel(1560, a))
        self.assertEqual([], self.read('customize_inventory')['CustomizeRingSlot'])


class PaintRegressions(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'save.sqlite3')
        self.uid = self.store.local_account()['AccountUid']
        self.store.enable_full_profile(self.uid)
        gear(self.store, self.uid)
        support(self.store, self.uid)
        self.store.create_default_player_set(self.uid, 106100002)
        self.service = DiagnosticService(self.store, log=lambda event: None)
        self.defs = by_id('M1CustomizingItemData')

    def read(self, key='customize_inventory'):
        return self.store.load_collection(self.uid, key)['Value']

    def write(self, value, key='customize_inventory'):
        self.store.save_collection(self.uid, key, self.store.load_collection(self.uid, key)['Revision'], value)

    def call(self, proc, **kwargs):
        req, res = SWITCH_MUTATIONS[proc] if proc in SWITCH_MUTATIONS else layouts(proc)
        value = defaults(req)
        value.update(AccountUid=self.uid, **kwargs)
        self.reply = self.service.game_request({'AccountUid': self.uid}, proc, encode(req, value))
        return parse(res, self.reply)['Notification']

    def notice(self, proc, name):
        payload = next((data for p, data in self.reply.notices if p == proc))
        return parse(schema(name), payload)

    def dye(self, source, skin, slot=0, stage=-1, paint=None):
        r = defaults(layouts(1555)[0])['Request']
        if paint is None:
            paint = next((v['Tid'] for v in self.read()['GainItems'] if self.defs[v['Tid']]['Category'] == 110))
        r.update(SourceTid=source, SkinTid={'Id': skin}, LoadoutSlotIndex=slot, SourceEvolutionIndex=stage, Paints=[dict(PaintTid={'Id': paint}, Slot=0)])
        return r

    def weapon(self, tid=211094001, skin=282309078):
        self.assertEqual(self.call(1554, Request=dict(WeaponTid=tid, CustomizeTid=skin)), 1)
        return self.dye(tid, skin, -1)

    def owned_snapshot(self):
        from collection_schemas import CUSTOMIZE_INVENTORY
        from wire_schemas import GAME_ACCOUNT_REQUEST
        request = encode(GAME_ACCOUNT_REQUEST, {"AccountUid": self.uid})
        return parse(CUSTOMIZE_INVENTORY, self.service.game_request({"AccountUid": self.uid}, 1558, request))

    def buy_rubber_dark_red(self):
        from session_rpc_schemas import request_schema, response_schema
        request = defaults(request_schema(602))
        request["AccountUid"] = self.uid
        request["Bundle"]["DataList"] = [dict(
            ProductTid={"Id": 103930202}, ShopTemplateId={"Id": 103010003}, Count=1,
            AdditionalData=dict(TicketDataId={"Id": 0}, ShopCouponUidBox={"Type": 0, "Uid": 0},
                                SelectorData=[], NxLogClientProductShopCategory=""))]
        self.reply = self.service.game_request({"AccountUid": self.uid}, 602, encode(request_schema(602), request))
        result = parse(response_schema(602), self.reply)["Notification"]["BuyInfoList"]
        self.assertEqual([1], [row["Result"] for row in result])
        return self.notice(150, "M1InventoryUpdateNoti")

    def test_empty_body_dye_and_per_skin_binding_survive_reopen_and_repurchase(self):
        dye, first, other = 283000083, 282500090, 282500001
        inventory = self.read()
        inventory["GainItems"] = [r for r in inventory["GainItems"] if r["Tid"] != dye]
        control = dict(Tid=282100013, EvolutionIdx=0, EvolutionComplete=0, StackCount=0)
        inventory["GainItems"] = [r for r in inventory["GainItems"] if r["Tid"] != control["Tid"]] + [control]
        self.write(inventory)
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            tx.currency(5, 100 - tx.currency_balance(5))
            for wearable in (first, other):
                if not tx.cosmetic_count(wearable):
                    tx.grant(7, wearable)
            tx.flush(notify=False)

        def stock(snapshot):
            return [r["StackCount"] for r in snapshot["GainItems"] if r["Tid"] == dye]

        def boxes(delta, category):
            return [r["Box"]["Value"]["StackCount"] for r in delta[category] if r["Box"]["Type"] == 7
                    and r["Box"]["Value"]["Tid"] == dye]

        self.assertEqual(stock(self.owned_snapshot()), [])
        self.assertEqual(boxes(self.buy_rubber_dark_red(), "CreatedItems"), [1])
        paint = self.dye(101000002, first, paint=dye)
        self.assertIn(self.call(1555, Request=paint), (1, 2))
        update = self.notice(150, "M1InventoryUpdateNoti")
        self.assertEqual(boxes(update, "UpdatedItems"), [0])
        self.assertFalse(update["DeletedItems"])
        self.service = DiagnosticService(Store(self.store.path), log=lambda event: None)
        snapshot = self.owned_snapshot()
        self.assertEqual(stock(snapshot), [])
        self.assertIn(control, snapshot["GainItems"])
        unlocked = {r["SkinTid"] for r in snapshot["CustomizeBoundedSkin"] if {"Id": dye} in r["BindPaintTids"]}
        self.assertIn(first, unlocked)
        self.assertNotIn(other, unlocked)
        self.assertEqual(self.call(1555, Request=paint), 1)
        self.assertFalse(any(p == 150 for p, _ in self.reply.notices))
        self.assertEqual(self.call(1555, Request=self.dye(101000002, other, paint=dye)), 6)
        delta = self.buy_rubber_dark_red()
        self.assertEqual(boxes(delta, "CreatedItems"), [])
        self.assertEqual(boxes(delta, "UpdatedItems"), [1])
        self.assertEqual(stock(self.owned_snapshot()), [1])
        self.assertEqual(boxes(self.buy_rubber_dark_red(), "UpdatedItems"), [2])
        self.assertIn(self.call(1555, Request=self.dye(101000002, other, paint=dye)), (1, 2))
        self.service = DiagnosticService(Store(self.store.path), log=lambda event: None)
        self.assertEqual(stock(self.owned_snapshot()), [1])
        with self.store.connection() as db:
            self.assertEqual(InventoryTransaction(db, self.uid).currency_balance(5), 25)

    def test_depleted_dye_immediate_repurchase_keeps_existing_inventory_update(self):
        dye, skin = 283000083, 282500090
        inventory = self.read()
        next(row for row in inventory["GainItems"] if row["Tid"] == dye)["StackCount"] = 1
        self.write(inventory)
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            if not tx.cosmetic_count(skin):
                tx.grant(7, skin)
            tx.currency(5, 25 - tx.currency_balance(5))
            tx.flush(notify=False)
        paint = self.dye(101000002, skin, paint=dye)
        self.assertIn(self.call(1555, Request=paint), (1, 2))
        spent = self.notice(150, "M1InventoryUpdateNoti")
        bought = self.buy_rubber_dark_red()
        for delta, expected in ((spent, 0), (bought, 1)):
            self.assertFalse(delta["CreatedItems"])
            self.assertFalse(delta["DeletedItems"])
            values = [r["Box"]["Value"]["StackCount"] for r in delta["UpdatedItems"]
                      if r["Box"]["Type"] == 7 and r["Box"]["Value"]["Tid"] == dye]
            self.assertEqual(values, [expected])
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            self.assertEqual(tx.cosmetic_count(dye), 1)
            self.assertEqual(tx.currency_balance(5), 0)

    def test_weapon_gallery_saves_owned_skin_without_granting_weapon(self):
        tid, skin = (211094001, 282309078)
        equipment = self.read('equipment_inventory')
        equipment['Equipments'] = [v for v in equipment['Equipments'] if v['Tid'] != tid]
        self.write(equipment, 'equipment_inventory')
        before = self.read('equipment_inventory')
        self.assertEqual(1, self.call(1554, Request=dict(WeaponTid=tid, CustomizeTid=skin)))
        self.assertIn(dict(WeaponTid=tid, CustomizeTid=skin), self.read()['CustomizeWeapons'])
        self.assertEqual(before, self.read('equipment_inventory'))
        reopened = Store(self.store.path)
        self.assertEqual(self.read(), reopened.load_collection(self.uid, 'customize_inventory')['Value'])
        inv = self.read()
        inv['GainItems'] = [v for v in inv['GainItems'] if v['Tid'] != skin]
        self.write(inv)
        before = self.read()
        self.assertNotEqual(1, self.call(1554, Request=dict(WeaponTid=tid, CustomizeTid=skin)))
        self.assertEqual(before, self.read())

    def test_weapon_default_is_available_even_if_missing_from_old_save(self):
        weapon, original, painted = (211064002, 282309110, 282300146)

        def equip(skin):
            return self.call(1554, Request=dict(WeaponTid=weapon, CustomizeTid=skin))
        self.assertEqual(equip(painted), 1)
        inventory = self.read()
        inventory['GainItems'] = [item for item in inventory['GainItems'] if item['Tid'] != original]
        self.write(inventory)
        self.assertEqual(equip(original), 1)
        restored = self.read()
        self.assertEqual(restored['GainItems'], inventory['GainItems'])
        self.assertEqual(restored['CustomizeWeapons'], [row for row in inventory['CustomizeWeapons'] if row['WeaponTid'] != weapon])
        self.assertEqual(equip(0), 1)
        self.assertEqual(self.read(), restored)
        self.store = Store(self.store.path)
        self.assertEqual(self.read(), restored)
        self.assertEqual(equip(painted), 1)
        inventory = self.read()
        next((i for i in inventory['GainItems'] if i['Tid'] == painted))['StackCount'] = 0
        self.write(inventory)
        for invalid in (painted, 282309078):
            self.assertNotEqual(equip(invalid), 1)
            self.assertEqual(self.read(), inventory)
        inventory['GainItems'].append(dict(Tid=original, EvolutionIdx=0, EvolutionComplete=0, StackCount=0))
        self.write(inventory)
        self.assertEqual(equip(original), 1)
        self.assertEqual(self.read()['GainItems'], inventory['GainItems'])

    def test_weapon_native_sentinels_save_clear_and_reapply_last_bound_dye(self):
        r = self.weapon()
        paint = r['Paints'][0]['PaintTid']['Id']
        inv = self.read()
        next((v for v in inv['GainItems'] if v['Tid'] == paint))['StackCount'] = 1
        self.write(inv)
        for repeat in range(2):
            self.assertEqual(self.call(1555, Request=r), 1)
            self.assertTrue(self.reply.notices_before_reply)
            p = self.notice(1568, 'M1UpdateCustomizingSkinPaints')['PaintInventory'][0]
            self.assertEqual((p['SourceEvolutionIndex'], p['LoadoutSlotIndex']), (0, 0))
            ids = [p for p, _ in self.reply.notices]
            self.assertLess(ids.index(1566), ids.index(1568))
            self.assertEqual(next((v for v in self.read()['GainItems'] if v['Tid'] == paint))['StackCount'], 0)
        r['Paints'] = []
        self.assertEqual(self.call(1555, Request=r), 1)
        self.assertEqual(self.notice(1568, 'M1UpdateCustomizingSkinPaints')['PaintInventory'][0]['PaintTid']['Id'], 0)
        r['Paints'] = [dict(PaintTid={'Id': paint}, Slot=0)]
        self.assertEqual(self.call(1555, Request=r), 1)
        self.assertEqual(Store(self.store.path).load_collection(self.uid, 'customize_inventory')['Value'], self.read())

    def test_weapon_invalid_stage_slot_and_channels_roll_back(self):
        base = self.weapon()
        before = self.read()
        for field, value in (('LoadoutSlotIndex', 2), ('LoadoutSlotIndex', -2), ('SourceEvolutionIndex', -2), ('SourceEvolutionIndex', 8)):
            r = deepcopy(base)
            r[field] = value
            self.assertNotEqual(self.call(1555, Request=r), 1)
            self.assertEqual(self.read(), before)
        for paints in ([dict(PaintTid={'Id': base['Paints'][0]['PaintTid']['Id']}, Slot=99)], base['Paints'] * 2):
            r = deepcopy(base)
            r['Paints'] = paints
            self.assertNotEqual(self.call(1555, Request=r), 1)
            self.assertEqual(self.read(), before)
        r = deepcopy(base)
        r['HairPaints'] = base['Paints']
        self.assertNotEqual(self.call(1555, Request=r), 1)
        self.assertEqual(self.read(), before)

    def test_character_fellow_vehicle_sentinel_paints_normalize_persist_and_project_lobby(self):
        from initial_profile import open_profile
        from wire_schemas import account_snapshot
        dye = 283000083
        char_tid, char_skin = 101000002, 282109002
        fellow_tid, fellow_skin = 107200001, 285500001
        vehicle_tid, vehicle_skin = 107300001, 286000001
        weapon_tid, weapon_default_skin = 211011001, 282309029

        # Ensure dye stock is plentiful and equipped weapon has no CustomizeWeapons override.
        inv = self.read()
        next(row for row in inv['GainItems'] if row['Tid'] == dye)['StackCount'] = 10
        inv['CustomizeWeapons'] = [row for row in inv['CustomizeWeapons'] if row['WeaponTid'] != weapon_tid]
        self.write(inv)
        eq = self.read('equipment_inventory')
        w_item = next(row for row in eq['Equipments'] if row['Tid'] == weapon_tid and row['WareHouseType'] == 0)
        eq['WearingList'] = [dict(SocketIndex=0, EquipmentUid=w_item['Uid'])]
        self.write(eq, 'equipment_inventory')

        # 1. Character (SourceEvolutionIndex=-1), Fellow (-1), Vehicle (-1, LoadoutSlotIndex=-1),
        #    and Weapon default skin (-1, -1) must store and emit canonical 0/0 indices.
        for source, skin, slot in (
            (char_tid, char_skin, 0),
            (fellow_tid, fellow_skin, 0),
            (vehicle_tid, vehicle_skin, -1),
            (weapon_tid, weapon_default_skin, -1),
        ):
            res = self.call(1555, Request=self.dye(source, skin, slot=slot, stage=-1, paint=dye))
            self.assertIn(res, (1, 2))
            p = self.notice(1568, 'M1UpdateCustomizingSkinPaints')['PaintInventory'][0]
            self.assertEqual((p['SourceEvolutionIndex'], p['LoadoutSlotIndex']), (0, 0))

        # Cold reopen verifies SQLite storage and 1558 snapshot preserve canonical (0, 0).
        reopened = Store(self.store.path)
        self.service = DiagnosticService(reopened, log=lambda event: None)
        snapshot = self.owned_snapshot()
        saved = {(v['SourceTid'], v['SkinTid']): (v['SourceEvolutionIndex'], v['LoadoutSlotIndex'], v['PaintTid'], v['Slot'])
                 for v in snapshot['CustomizePaints']}
        for source, skin in (
            (char_tid, char_skin),
            (fellow_tid, fellow_skin),
            (vehicle_tid, vehicle_skin),
            (weapon_tid, weapon_default_skin),
        ):
            self.assertEqual(saved[(source, skin)], (0, 0, dye, 0))

        # Lobby snapshot projects Character, Fellow, Vehicle, and default Weapon paints.
        lobby = account_snapshot(
            reopened.local_account(), reopened.list_characters(self.uid),
            reopened.selected_character(self.uid), reopened.load_mastery(self.uid),
            cosmetics=reopened.load_collection(self.uid, 'customize_inventory')['Value'],
            equipment=reopened.load_collection(self.uid, 'equipment_inventory')['Value'],
            support=reopened.load_collection(self.uid, 'support_inventory')['Value'],
        )
        char_entry = next(c for c in lobby['CharacterList'] if c['CharacterTid'] == char_tid)
        self.assertEqual(next(s for s in char_entry['Customizes'] if s['SkinTid'] == char_skin)['Paints'][0]['PaintTid'], dye)
        fellow_entry = next(f for f in lobby['FellowList'] if f['FellowTid'] == fellow_tid)
        self.assertEqual(next(s for s in fellow_entry['Customizes'] if s['SkinTid'] == fellow_skin)['Paints'][0]['PaintTid'], dye)
        vehicle_entry = next(v for v in lobby['VehicleList'] if v['VehicleTid'] == vehicle_tid)
        self.assertEqual(next(s for s in vehicle_entry['Customizes'] if s['SkinTid'] == vehicle_skin)['Paints'][0]['PaintTid'], dye)
        self.assertEqual(lobby['WearingList'][0]['Customize']['Paints'][0]['PaintTid'], dye)

        # 2. Legacy migration: -1 rows written directly into SQLite migrate to 0 on open_profile,
        #    while explicit canonical rows win over stale -1 aliases on the same slot.
        other_dye = 283000001
        inv = reopened.load_collection(self.uid, 'customize_inventory')['Value']
        inv['CustomizePaints'] = [
            dict(SourceTid=char_tid, SourceEvolutionIndex=-1, SkinTid=char_skin, PaintTid=other_dye, Slot=0, LoadoutSlotIndex=0),
            dict(SourceTid=char_tid, SourceEvolutionIndex=0, SkinTid=char_skin, PaintTid=dye, Slot=0, LoadoutSlotIndex=0),
            dict(SourceTid=fellow_tid, SourceEvolutionIndex=-1, SkinTid=fellow_skin, PaintTid=dye, Slot=0, LoadoutSlotIndex=0),
            dict(SourceTid=vehicle_tid, SourceEvolutionIndex=-1, SkinTid=vehicle_skin, PaintTid=dye, Slot=0, LoadoutSlotIndex=-1),
        ]
        reopened.save_collection(self.uid, 'customize_inventory', reopened.load_collection(self.uid, 'customize_inventory')['Revision'], inv)
        open_profile(reopened, self.uid)
        migrated = Store(self.store.path).load_collection(self.uid, 'customize_inventory')['Value']['CustomizePaints']
        self.assertEqual(
            {(v['SourceTid'], v['SkinTid'], v['SourceEvolutionIndex'], v['LoadoutSlotIndex'], v['Slot']): v['PaintTid'] for v in migrated},
            {
                (char_tid, char_skin, 0, 0, 0): dye,
                (fellow_tid, fellow_skin, 0, 0, 0): dye,
                (vehicle_tid, vehicle_skin, 0, 0, 0): dye,
            },
        )



fixture=HERE/'sql-fixtures';fixture.mkdir(exist_ok=True)
assert fixture.resolve().is_relative_to(HERE.resolve())
owned_temp=tempfile.TemporaryDirectory
def temp_in_case(*a,**kw):
    kw['dir']=fixture
    return owned_temp(*a,**kw)
suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(WheelRegressions),unittest.defaultTestLoader.loadTestsFromTestCase(PaintRegressions)])
log=io.StringIO()
with patch.object(tempfile,'TemporaryDirectory',temp_in_case):
    result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
report=dict(passed=result.wasSuccessful(),tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),log=log.getvalue(),
    backend=str(args.backend.resolve()),assets_read_only=str(args.assets.resolve()),actual_sqlite=True,original_account_read=False,backend_modified=False,
    native_client_executed=False,game_started=False,ui_verified=False,
    scope='Wheel save/replace/clear/reject/reopen; weapon gallery ownership, default/zero restore, paint debit/idempotence/reopen and invalid dye atomicity; regular dye last-use, immediate repurchase without 1558, cold ownership projection, permanent skin bindings and repurchase.')
args.out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
print(log.getvalue())
print(json.dumps({k:report[k] for k in ('passed','tests','failures','errors','actual_sqlite','game_started')}))
raise SystemExit(0 if result.wasSuccessful() else 1)
