"""Exercise real 1801 PerkEnchant dispatch without relying on unique M1PerkData TemplateIds."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
CATALOG = BACKEND / 'evidence/client-update-20261117/content-catalog.sqlite3'


class PerkEnchantTests(unittest.TestCase):
    def setUp(self):
        if not CATALOG.is_file():
            raise unittest.SkipTest('Reviewed external content required for 1801 PerkEnchant tests')
        if str(BACKEND) not in sys.path:
            sys.path.insert(0, str(BACKEND))

    def test_perk_enchant_resolves_duplicate_perk_tid_and_enhances_ultimate_weapon(self):
        from inventory_transactions import InventoryTransaction
        from item_box_schemas import notice_schema
        from login_server import LocalService
        from player_feedback_schemas import request_schema, response_schema
        from protocol import Reader
        from storage import Store
        from wire_schemas import encode, parse

        gold_tid = 1
        ultimate_tid, ultimate_perk = 211013001, 212010001
        t4_tid, t4_perk = 211064001, 212064001

        directory = ROOT / '.repo-review/temp'
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=directory) as work:
            path = Path(work) / 'perk-enchant.sqlite3'
            store = Store(path)
            account = store.local_account()
            uid = account['AccountUid']
            with store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                tx = InventoryTransaction(db, uid)
                tx.currency(gold_tid, 50000)
                tx.grant(2, ultimate_tid, 3, level=1, initialize_equipment=False)
                tx.grant(2, t4_tid, 2, level=1, initialize_equipment=False)
                eq = tx.read('equipment_inventory')['Equipments']
                ult_a, ult_b, ult_c = [row for row in eq if row['Tid'] == ultimate_tid]
                t4_a, t4_b = [row for row in eq if row['Tid'] == t4_tid]
                tx.flush(notify=False)

            service = LocalService(store, log=lambda _: None)

            def enchant(item_uid, mat_uid, perk_tid):
                payload = dict(
                    AccountUid=uid,
                    ItemUid=dict(Type=2, Uid=item_uid),
                    ResourceItemUid=dict(Type=2, Uid=mat_uid),
                    Perk=dict(Id=perk_tid),
                )
                return service.game_request(account, 1801, Reader(encode(request_schema(1801), payload)))

            # T4 weapon whose M1PerkData tid 212064001 has case-duplicate rows must reject cleanly (max level 0), never raise ValueError/20000
            t4_reply = enchant(t4_a['Uid'], t4_b['Uid'], t4_perk)
            self.assertEqual(dict(Notification=3), parse(response_schema(1801), Reader(t4_reply)))
            self.assertEqual((), t4_reply.notices)

            # Standard Ultimate weapon enchant succeeds (0 -> 1), deducts 50,000 Gold, deletes material UID, emits Notice 150
            ok_reply = enchant(ult_a['Uid'], ult_b['Uid'], ultimate_perk)
            self.assertEqual(dict(Notification=1), parse(response_schema(1801), Reader(ok_reply)))
            self.assertTrue(ok_reply.notices_before_reply)
            (proc, notice_bytes), = ok_reply.notices
            self.assertEqual(150, proc)
            notice = parse(notice_schema(), Reader(notice_bytes))
            self.assertEqual([dict(EquipmentTid=dict(Id=ultimate_tid), PerkTid=dict(Id=ultimate_perk), Level=1)], notice['Perks'])
            self.assertEqual([dict(Type=2, Uid=ult_b['Uid'])], notice['DeletedItems'])

            # Same-UID rejects cleanly with Notification=3; insufficient Gold for next enchant rejects cleanly with Notification=5
            same_uid = enchant(ult_a['Uid'], ult_a['Uid'], ultimate_perk)
            self.assertEqual(dict(Notification=3), parse(response_schema(1801), Reader(same_uid)))
            no_gold = enchant(ult_a['Uid'], ult_c['Uid'], ultimate_perk)
            self.assertEqual(dict(Notification=5), parse(response_schema(1801), Reader(no_gold)))
            self.assertEqual((), no_gold.notices)

            with Store(path).connection() as db:
                tx = InventoryTransaction(db, uid)
                self.assertEqual(0, tx.currency_balance(gold_tid))
                self.assertIn({'EquipmentTid': ultimate_tid, 'PerkTid': ultimate_perk, 'Level': 1}, tx.read('gear_growth')['Perks'])
                remaining_uids = {row['Uid'] for row in tx.read('equipment_inventory')['Equipments']}
                self.assertNotIn(ult_b['Uid'], remaining_uids)
                self.assertIn(ult_a['Uid'], remaining_uids)
                self.assertIn(ult_c['Uid'], remaining_uids)


if __name__ == '__main__':
    unittest.main()
