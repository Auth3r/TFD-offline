from contextlib import contextmanager
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
CATALOG = BACKEND / 'evidence/client-update-20261117/content-catalog.sqlite3'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

NOW = 639327303910447050


class Community555759Tests(unittest.TestCase):
    def setUp(self):
        if not CATALOG.is_file():
            raise unittest.SkipTest('Reviewed external content required for community regressions')
        directory = ROOT / '.repo-review/temp'
        directory.mkdir(parents=True, exist_ok=True)
        self.work = tempfile.TemporaryDirectory(dir=directory)
        self.addCleanup(self.work.cleanup)
        self.new_store('community')

    def new_store(self, name):
        from storage import Store
        self.path = Path(self.work.name) / (name + '.sqlite3')
        self.store = Store(self.path)
        self.uid = self.store.local_account()['AccountUid']

    @contextmanager
    def transaction(self):
        from inventory_transactions import InventoryTransaction
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            yield tx
            tx.flush(notify=False)

    def cold(self, key):
        from inventory_transactions import InventoryTransaction
        from storage import Store
        with Store(self.path).connection() as db:
            return InventoryTransaction(db, self.uid).read(key)

    def balance(self, currency):
        from inventory_transactions import InventoryTransaction
        from storage import Store
        with Store(self.path).connection() as db:
            return InventoryTransaction(db, self.uid).currency_balance(currency)

    def collectible_uids(self, tid):
        return [r['Uid'] for r in self.cold('material_inventory')['Collectibles'] if r['Tid'] == tid]

    def request(self, product_id):
        from runtime_content import rows
        shops = [s for s in rows('M1CommonShopData') if s['ShopType'] == 1
                 and any(r['TemplateId'] == product_id for r in s['Items'])]
        self.assertTrue(shops, product_id)
        return dict(Bundle=dict(DataList=[dict(
            ShopTemplateId=dict(Id=shops[0]['TemplateId']), ProductTid=dict(Id=product_id), Count=1,
            AdditionalData=dict(TicketDataId=dict(Id=0), SelectorData=[],
                                ShopCouponUidBox=dict(Type=0, Uid=0)))]))

    def fund(self, product_id):
        from runtime_content import by_id
        price = by_id('M1ProductData')[product_id]['PriceType']
        self.assertEqual(1, price['Type'])
        currency = price['Reference']['TemplateId']
        with self.transaction() as tx:
            tx.currency(currency, 100000)
        return currency

    def buy(self, request):
        from inventory_transactions import InventoryTransaction
        from item_box_schemas import notice_schema
        from protocol import Reader
        from session_inventory import purchases
        from wire_schemas import parse
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            result, notices = purchases(tx, request, now=NOW)
            notices += tx.flush()
        self.assertEqual([1], [r['Result'] for r in result['BuyInfoList']])
        return [parse(notice_schema(), Reader(payload)) for proc, payload in notices if proc == 150]

    def rejected_purchase(self, request, currency, message):
        from interaction_inventory import Reject
        before = self.balance(currency)
        inventory = self.cold('material_inventory')
        history = self.cold('shop_purchases')
        with self.assertRaises(Reject) as caught:
            self.buy(request)
        self.assertEqual(17, caught.exception.reason)
        self.assertIn(message, str(caught.exception))
        self.assertEqual(before, self.balance(currency))
        self.assertEqual(inventory, self.cold('material_inventory'))
        self.assertEqual(history, self.cold('shop_purchases'))

    def test_row55_mission_references_and_real_settlement(self):
        from mission_settlement import settle
        from runtime_content import by_id, rows

        missions = rows('M1MissionData')
        self.assertTrue(missions)
        missing = [(m['TemplateId'], key, drop['Item']['Id'])
                   for m in missions for key in ('Items', 'FirstItems')
                   for drop in m['Rewards'][key]
                   if (drop['Item'].get('Reference') or {}).get('lookup_verified') is not True]
        self.assertEqual([], missing)
        for tid, name in ((620820110, 'WhiteNight_F_Hard_D1'),
                          (620830100, 'WhiteNight_F_Hard_D1_400')):
            definition = by_id('M1MissionData')[tid]
            self.assertEqual(name, definition['RowName'])
            for key in ('Items', 'FirstItems'):
                refs = [d['Item']['Reference'] for d in definition['Rewards'][key]
                        if d['Item']['Reference']['TemplateId'] == 254024003]
                self.assertEqual(1, len(refs))
                self.assertEqual('Rune_Character_Skill_keelan_03', refs[0]['RowName'])
                self.assertIs(True, refs[0]['lookup_verified'])
        self.store.create_default_player_set(self.uid, 106100003)
        for receipt, tid, first, count in (('white:first', 620820110, True, 1),
                                           ('white:repeat', 620820110, False, 2),
                                           ('white:400', 620830100, True, 1)):
            request = dict(account_uid=str(self.uid), mission_id=tid, clear_time_ms=150000,
                           unique_entry_count=1, clear_score=0, grade=-1)
            result = settle(self.store, self.uid, receipt, request, progress_ready=True)
            self.assertEqual((tid, first, count, False),
                             (result['MissionId'], result['First'], result['CompleteCnt'], result['Replayed']))
            self.assertIn(dict(Type=4, Tid=254024003, Count=1, Level=0), result['Granted'])
        rune = next(r for r in self.cold('support_inventory')['Runes'] if r['Tid'] == 254024003)
        self.assertEqual(3, sum(r['StackCount'] for r in rune['Items']))
        completed = {r['MissionId']: r for r in self.cold('mission_info')['MissionInfos']}
        self.assertEqual(2, completed[620820110]['CompleteCnt'])
        self.assertEqual(1, completed[620830100]['CompleteCnt'])

    def test_rows57_58_bundle_with_one_owned_repeatable_figure(self):
        from runtime_content import by_id
        from shop_rewards import owns_permanent

        product_id, tid = 103997255, 266300352
        request = self.request(product_id)
        self.assertEqual(1, by_id('M1ProductData')[product_id]['BuyableCount'])
        self.assertEqual(30, by_id('M1CollectibleItemData')[tid]['MaxCapacity'])
        currency = self.fund(product_id)
        with self.transaction() as tx:
            for skin in (282080066, 282180071, 282300132, 282500063, 284300062):
                tx.grant(7, skin, 1)
            tx.grant(15, tid, 1)
            self.assertFalse(owns_permanent(tx, 15, tid))
        old_uids = self.collectible_uids(tid)
        self.assertEqual(1, len(old_uids))
        before = self.balance(currency)
        notices = self.buy(request)
        self.assertEqual(100, before - self.balance(currency))
        uids = self.collectible_uids(tid)
        self.assertEqual(2, len(uids))
        self.assertEqual(2, len(set(uids)))
        self.assertTrue(set(old_uids) < set(uids))
        created = [item['Box']['Value']['Uid'] for n in notices for item in n['CreatedItems']
                   if item['Box']['Type'] == 15 and item['Box']['Value']['Tid'] == tid]
        self.assertEqual(set(uids) - set(old_uids), set(created))
        self.rejected_purchase(request, currency, 'purchase limit')

    def test_row57_lounge_limit_capacity_and_permanent_collectible(self):
        from interaction_inventory import Reject
        from inventory_transactions import InventoryTransaction
        from runtime_content import by_id
        from shop_rewards import check_purchase_reward, owns_permanent
        from storage import Store

        product_id = 103948002
        product = by_id('M1ProductData')[product_id]
        self.assertEqual(3, product['BuyableCount'])
        item = product['Items'][0]['Item']
        self.assertEqual(15, item['Type'])
        tid = item['Reference']['TemplateId']
        self.assertEqual(30, by_id('M1CollectibleItemData')[tid]['MaxCapacity'])
        request = self.request(product_id)
        currency = self.fund(product_id)
        notified = []
        for count in range(1, 4):
            notices = self.buy(request)
            created = [entry['Box']['Value']['Uid'] for n in notices for entry in n['CreatedItems']
                       if entry['Box']['Type'] == 15 and entry['Box']['Value']['Tid'] == tid]
            self.assertEqual(1, len(created))
            notified += created
            self.assertEqual(count, len(set(self.collectible_uids(tid))))
        self.assertEqual(3, len(set(notified)))
        self.assertEqual(set(notified), set(self.collectible_uids(tid)))
        self.rejected_purchase(request, currency, 'purchase limit')

        self.new_store('capacity')
        currency = self.fund(product_id)
        with self.transaction() as tx:
            tx.grant(15, tid, 30)
        self.assertEqual(30, len(set(self.collectible_uids(tid))))
        self.assertEqual([], self.cold('shop_purchases')['DataList'])
        self.rejected_purchase(request, currency, 'capacity limit')
        self.assertEqual(1, by_id('M1CollectibleItemData')[266500001]['MaxCapacity'])
        with self.transaction() as tx:
            tx.grant(15, 266500001, 1)
        with Store(self.path).connection() as db:
            tx = InventoryTransaction(db, self.uid)
            self.assertTrue(owns_permanent(tx, 15, 266500001))
            with self.assertRaises(Reject) as caught:
                check_purchase_reward(tx, 15, 266500001, 1)
            self.assertEqual(17, caught.exception.reason)

    def test_row59_attendance_49_day_closure_and_packages(self):
        from account_feedback_actions import attendance
        from attendance_progress import credit
        from consumable_actions import apply
        from consumable_rewards import grant_package_entry, package_choices
        from offline_calendar import event_active
        from package_opening import open_package
        from runtime_content import by_id

        event_id = 671100027
        event = by_id('M1EventAttendanceData')[event_id]
        days = sorted(event['AttendanceInfo'], key=lambda d: d['Days'])
        self.assertEqual(list(range(1, 50)), [d['Days'] for d in days])
        for day in days:
            self.assertIs(True, day['Reward']['Item']['Reference']['lookup_verified'])
            self.assertTrue(day['PriceList'])
            for price in day['PriceList']:
                self.assertIs(True, price['Item']['Reference']['lookup_verified'])
        self.assertTrue(event_active(event, NOW))
        with patch('account_feedback_actions.ticks', return_value=NOW):
            with self.transaction() as tx:
                credit(tx, NOW, event_id=event_id)
                result = attendance(tx, 1703, dict(EventId=dict(Id=event_id)))
                self.assertEqual((1, 1), (result['Count'], result['LastRewardIndex']))
            state = next(r for r in self.cold('attendance_counts')['Infos'] if r['EventId'] == event_id)
            self.assertEqual((1, 0), (state['Count'], state['RewardedIndex']))
            before = self.cold('material_inventory'), self.cold('customize_inventory')
            before_balances = (self.balance(1), self.balance(4))
            with self.transaction() as tx:
                repeat = attendance(tx, 1703, dict(EventId=dict(Id=event_id)))
                self.assertEqual(1, repeat['LastRewardIndex'])
                self.assertEqual([], tx.created)
                self.assertEqual({}, tx.currencies)
            self.assertEqual(before, (self.cold('material_inventory'), self.cold('customize_inventory')))
            self.assertEqual(before_balances, (self.balance(1), self.balance(4)))
            self.assertEqual(state, next(r for r in self.cold('attendance_counts')['Infos'] if r['EventId'] == event_id))

        self.assertEqual(3, by_id('M1BunchItemData')[290001118]['HowToUse'])
        with self.transaction() as tx:
            tx.grant(3, 290001118, 1)
        skins = {r['Tid']: r['StackCount'] for r in self.cold('customize_inventory')['GainItems']}
        for tid, name in ((282070320, 'Skin_Head_CMN_320'), (282170385, 'Skin_Body_CMN_385')):
            self.assertEqual(name, by_id('M1CustomizingItemData')[tid]['RowName'])
            self.assertEqual(1, skins[tid])
        rng = random.Random(59)
        with self.transaction() as tx:
            for table, tid, package_id, group_id in (
                    ('M1RandomBoxData', 263060088, 364500058, 365000008),
                    ('M1VoidVaultData', 262050005, 364500059, 365000009)):
                ref = by_id(table)[tid]['RedeemItem']['Reference']
                self.assertEqual(package_id, ref['TemplateId'])
                self.assertIs(True, ref['lookup_verified'])
                group = by_id('M1PackageItemData')[package_id]['DefaultPackageGroupId']
                self.assertEqual(group_id, group['TemplateId'])
                self.assertIs(True, group['lookup_verified'])
                entries = by_id('M1PackageGroupData')[group_id]['PackageGroupElementList']
                self.assertTrue(entries)
                self.assertEqual(entries, package_choices(group))
                for entry in entries:
                    reward = entry['Item']['Reference']
                    self.assertIs(True, reward['lookup_verified'])
                    self.assertIn(reward['TemplateId'], by_id(reward['ClassName']))
                    receipt = grant_package_entry(tx, entry, rng)
                    self.assertGreater(receipt['Count'], 0)
                tx.grant(3, tid, 1)
            random_box = next(r for r in tx.read('material_inventory')['Consumables'] if r['Tid'] == 263060088)
            result, _ = apply(tx, 103, dict(ConsumableUid=random_box['Uid'], Count=1), rng=rng)
            self.assertEqual(1, result)
            vault = open_package(tx, dict(PackageItemTid=dict(Id=262050005),
                                         KeyItemTid=dict(keys=[]), CeilingBonusItemTid=0), rng=rng)
            self.assertEqual(1, vault['reason'])
            self.assertEqual(1, len(vault['items']))
            materials = tx.read('material_inventory')
            self.assertFalse({263060088, 262050005, 290001118} & {r['Tid'] for r in materials['Consumables']})
            expected_currency = tx.currency_balance(4)
        self.assertEqual(materials, self.cold('material_inventory'))
        self.assertEqual(expected_currency, self.balance(4))


if __name__ == '__main__':
    unittest.main()
