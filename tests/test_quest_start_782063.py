"""782063 quest start/tracker resilience and Ice Maiden entrance diagnostic tests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = Path(os.environ.get('TFD_TEST_BACKEND', str(ROOT / 'backend'))).resolve()
if not (BACKEND / 'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; 782063 quest checks not executed')
sys.path.insert(0, str(BACKEND))

from instance_query_schemas import request_schema as iq_request_schema, response_schema as iq_response_schema
from login_server import LocalService
from progression_schemas import QUEST_START_REQUEST, QUEST_START_RESULT, QUEST_TRACKER_REQUEST
from protocol import ProtocolError
from quest_action_schemas import QUEST_ACTIONS
from quest_catalog import initial_quest, saved_quest_rows
from storage import Store
from wire_schemas import encode, parse


class QuestStartAndColossus782063Tests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix='q782063-', dir=parent)
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'synthetic.sqlite3')
        self.account = self.store.local_account('SyntheticQuest782063')
        self.uid = self.account['AccountUid']
        created = self.store.create_default_player_set(self.uid, 106100003)
        self.player_tid = created['Character']['Tid']['Id']
        self.events = []
        self.service = LocalService(self.store, log=self.events.append)

    def _events(self, action):
        return [e for e in self.events if e.get('event') == action]

    def _complete_quest(self, tid):
        def change(value, db):
            kind, row = initial_quest(tid)
            row['CompleteState'] = 2
            row['PlayCount'] = 1
            for p in row['QuestParams']:
                p['Count'] = 1
                p['Complete'] = True
            group = next((g for g in value['QuestGroups'] if g['QuestType'] == kind), None)
            if group is None:
                group = {'QuestType': kind, 'QuestInfos': []}
                value['QuestGroups'].append(group)
            group['QuestInfos'].append(row)
            return {}
        self.store._change_quests(self.uid, change)

    def _set_combat_power(self, value):
        def change(col, db):
            col['Infos'] = [{'PlayerId': self.player_tid, 'Revision': 1, 'Value': value}]
            return {}
        self.store._change_collection(self.uid, 'combat_power', change)

    def test_11002_known_quest_starts_cleanly_with_empty_unknown(self):
        direct = self.store.start_quests(self.uid, [630100001])
        self.assertEqual(direct['Accepted'], [630100001])
        self.assertEqual(direct['Unknown'], [])

        body = encode(QUEST_START_REQUEST, {'AccountUid': self.uid, 'QuestTids': {'Ids': [{'Id': 630100001}]}})
        reply = self.service.game_request(self.account, 11002, body)
        resp = parse(QUEST_START_RESULT, bytes(reply))
        self.assertEqual([r['Id'] for r in resp['StartRequestQuestIds']], [630100001])
        started_events = self._events('quests_started')
        self.assertEqual(len(started_events), 1)
        self.assertNotIn('unknown_quest_ids', started_events[0])

    def test_11002_mixed_known_and_unknown_782063_quest_accepts_only_known(self):
        unknown_tid = 799999999
        body = encode(
            QUEST_START_REQUEST,
            {'AccountUid': self.uid, 'QuestTids': {'Ids': [{'Id': 630100001}, {'Id': unknown_tid}]}},
        )
        reply = self.service.game_request(self.account, 11002, body)
        resp = parse(QUEST_START_RESULT, bytes(reply))
        self.assertEqual([r['Id'] for r in resp['StartRequestQuestIds']], [630100001])

        saved_ids = {q['QuestId'] for q in saved_quest_rows(self.store.load_collection(self.uid, 'quest_info')['Value'])}
        self.assertIn(630100001, saved_ids)
        self.assertNotIn(unknown_tid, saved_ids)

        started_events = self._events('quests_started')
        self.assertEqual(len(started_events), 1)
        self.assertEqual(started_events[0].get('accepted'), 1)
        self.assertEqual(started_events[0].get('unknown_quest_ids'), [unknown_tid])

    def test_11002_all_unknown_batch_and_11001_unknown_reject_cleanly(self):
        unknown_tid = 799999999
        before = self.store.load_collection(self.uid, 'quest_info')['Value']
        body = encode(QUEST_START_REQUEST, {'AccountUid': self.uid, 'QuestTids': {'Ids': [{'Id': unknown_tid}]}})
        reply = self.service.game_request(self.account, 11002, body)
        resp = parse(QUEST_START_RESULT, bytes(reply))
        self.assertEqual(resp['StartRequestQuestIds'], [])
        self.assertEqual(self.store.load_collection(self.uid, 'quest_info')['Value'], before)

        rejected = self._events('quest_start_rejected')
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].get('requested_count'), 1)
        self.assertEqual(rejected[0].get('unknown_quest_ids'), [unknown_tid])
        self.assertIn('Unknown quest template', rejected[0].get('reason', ''))

        req_11001, res_11001 = QUEST_ACTIONS[11001]
        body_11001 = encode(req_11001, {'AccountUid': self.uid, 'QuestTid': unknown_tid})
        reply_11001 = self.service.game_request(self.account, 11001, body_11001)
        self.assertFalse(parse(res_11001, bytes(reply_11001))['Notification'])
        self.assertEqual(self.store.load_collection(self.uid, 'quest_info')['Value'], before)

    def test_1006_oneway_track_quest_unknown_does_not_disconnect_and_preserves_wire_checks(self):
        unknown_tid = 799999999
        before_tracing = self.store.load_collection(self.uid, 'quest_info')['Value']['TracingQuestInfos']
        bad_body = encode(QUEST_TRACKER_REQUEST, {'AccountUid': self.uid, 'QuestTid': unknown_tid, 'TrackingType': 1})
        self.assertIsNone(self.service.game_request(self.account, 1006, bad_body))
        self.assertEqual(self.store.load_collection(self.uid, 'quest_info')['Value']['TracingQuestInfos'], before_tracing)

        rejected = self._events('quest_tracker_rejected')
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].get('quest_id'), unknown_tid)
        self.assertIn('Invalid tracking request', rejected[0].get('reason', ''))

        self.store.start_quests(self.uid, [630100001])
        ok_body = encode(QUEST_TRACKER_REQUEST, {'AccountUid': self.uid, 'QuestTid': 630100001, 'TrackingType': 1})
        self.assertIsNone(self.service.game_request(self.account, 1006, ok_body))
        traced = self.store.load_collection(self.uid, 'quest_info')['Value']['TracingQuestInfos']
        self.assertEqual([t['QuestTId'] for t in traced], [630100001])
        self.assertEqual(len(self._events('quest_tracker_saved')), 1)

        mismatch_body = encode(QUEST_TRACKER_REQUEST, {'AccountUid': self.uid + 1, 'QuestTid': 630100001, 'TrackingType': 1})
        with self.assertRaises(ProtocolError):
            self.service.game_request(self.account, 1006, mismatch_body)

    def test_1301_ice_maiden_653000004_combat_power_gate_and_void_entrance_diagnostic(self):
        self._complete_quest(630500908)  # Sub_GL_DeathStalker_Hard
        req_1301 = encode(iq_request_schema(1301), {'AccountUid': self.uid})

        self._set_combat_power(74020)
        reply_low = self.service.game_request(self.account, 1301, req_1301)
        resp_low = parse(iq_response_schema(1301), bytes(reply_low))
        entrances_low = {e['Tid']['Id']: e['Entrance'] for e in resp_low['Notification']['EntranceInfos'][0]['EntranceInfos']}
        self.assertFalse(entrances_low[653000004])
        gates = [e for e in self._events('void_entrance_gate') if e.get('instance_id') == 653000004]
        self.assertEqual(len(gates), 1)
        self.assertEqual(gates[0].get('reason'), 2)
        self.assertIn('74020', gates[0].get('detail', ''))
        self.assertIn('81580', gates[0].get('detail', ''))

        self._set_combat_power(81580)
        reply_ok = self.service.game_request(self.account, 1301, req_1301)
        resp_ok = parse(iq_response_schema(1301), bytes(reply_ok))
        entrances_ok = {e['Tid']['Id']: e['Entrance'] for e in resp_ok['Notification']['EntranceInfos'][0]['EntranceInfos']}
        self.assertTrue(entrances_ok[653000004])

    def test_4100_same_revision_updates_combat_power_and_unlocks_ice_maiden(self):
        from network_expansion_schemas import request_schema as ne_req, response_schema as ne_res
        self._complete_quest(630500908)  # Sub_GL_DeathStalker_Hard
        req_4100 = ne_req(4100)
        res_4100 = ne_res(4100)

        def send_4100(revision, value):
            body = encode(req_4100, {
                'AccountUid': self.uid,
                'PlayerId': {'Id': self.player_tid},
                'Revision': revision,
                'Value': value,
            })
            reply = self.service.game_request(self.account, 4100, body)
            return parse(res_4100, bytes(reply))['Notification']

        self.assertTrue(send_4100(0, 74081))
        self.assertTrue(send_4100(0, 83140))

        cp_infos = self.store.load_collection(self.uid, 'combat_power')['Value']['Infos']
        self.assertEqual(next(x['Value'] for x in cp_infos if x['PlayerId'] == self.player_tid), 83140)

        req_1301 = encode(iq_request_schema(1301), {'AccountUid': self.uid})
        resp_1301 = parse(iq_response_schema(1301), bytes(self.service.game_request(self.account, 1301, req_1301)))
        entrances = {e['Tid']['Id']: e['Entrance'] for e in resp_1301['Notification']['EntranceInfos'][0]['EntranceInfos']}
        self.assertTrue(entrances[653000004])

        self.assertTrue(send_4100(1, 85000))
        self.assertFalse(send_4100(0, 90000))
        cp_infos_after = self.store.load_collection(self.uid, 'combat_power')['Value']['Infos']
        self.assertEqual(next(x['Value'] for x in cp_infos_after if x['PlayerId'] == self.player_tid), 85000)

    def test_fresh_save_mixed_11002_with_782063_unknowns_unlocks_magister_lab_639900057(self):
        from instance_catalog import lookup, validate
        # 782063 fresh-world 11002 mixes known Type=7 unlock 639900057 with unknown 782063 IDs
        body = encode(
            QUEST_START_REQUEST,
            {'AccountUid': self.uid, 'QuestTids': {'Ids': [
                {'Id': 639900057}, {'Id': 630100001}, {'Id': 630500631}, {'Id': 639900112},
            ]}},
        )
        reply = self.service.game_request(self.account, 11002, body)
        resp = parse(QUEST_START_RESULT, bytes(reply))
        self.assertEqual([r['Id'] for r in resp['StartRequestQuestIds']], [639900057, 630100001])

        started = self._events('quests_started')
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0].get('unknown_quest_ids'), [630500631, 639900112])
        saved_ids = {q['QuestId'] for q in saved_quest_rows(self.store.load_collection(self.uid, 'quest_info')['Value'])}
        self.assertIn(639900057, saved_ids)
        self.assertNotIn(630500631, saved_ids)
        self.assertNotIn(639900112, saved_ids)

        # Complete Main_Q12_Kingston (630100012), then advance 639900057 to unlock Magister Lab
        self._complete_quest(630100012)
        adv = self.store.advance_quests(
            self.uid,
            [{'questTid': 639900057, 'paramIndex': 0, 'incCount': 1}],
            rewards_enabled=True,
        )
        self.assertEqual(adv['Responses'][0]['reason'], 1)
        self.assertTrue(adv['Responses'][0]['CompleteAll'])
        self.assertIn(639900057, adv['Completed'])

        entry = lookup({'Type': 3, 'Id': 620210107, 'BattleZoneId': 0, 'FieldDifficulty': 0}, 610005004)
        with self.store.connection() as db:
            validated = validate(db, self.uid, entry, True, 1)
        self.assertEqual(validated['id'], 620210107)

    def test_602_empty_items_winter_product_rejects_with_bounded_product_diagnostic(self):
        from unittest.mock import patch
        import runtime_content as rc
        from session_rpc_schemas import request_schema as sr_req, response_schema as sr_res

        real_by_id = rc.by_id

        def fake_by_id(name):
            data = real_by_id(name)
            if name == 'M1ProductData':
                patched = dict(data)
                patched[103997395] = {**data[103997395], 'Items': []}
                return patched
            return data

        req_schema = sr_req(602)
        res_schema = sr_res(602)
        item = {
            'ShopTemplateId': {'Id': 103020906},
            'ProductTid': {'Id': 103997395},
            'Count': 1,
            'AdditionalData': {
                'TicketDataId': {'Id': 0},
                'SelectorData': [],
                'ShopCouponUidBox': {'Type': 0, 'Uid': 0},
                'NxLogClientProductShopCategory': '',
            },
        }
        body = encode(req_schema, {'AccountUid': self.uid, 'Bundle': {'DataList': [item]}})
        with patch('session_inventory.by_id', side_effect=fake_by_id):
            reply = self.service.game_request(self.account, 602, body)
        resp = parse(res_schema, bytes(reply))
        self.assertEqual(resp['Notification']['BuyInfoList'][0]['Result'], 3)

        rejected = self._events('session_request_rejected')
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].get('procedure'), 602)
        self.assertEqual(rejected[0].get('reason'), 3)
        self.assertEqual(rejected[0].get('detail'), 'Product has no configured items')
        self.assertEqual(rejected[0].get('items'), [{'shop_id': 103020906, 'product_id': 103997395}])

    def test_602_winter_products_purchase_with_exact_discount_and_correct_386_to_390_mapping(self):
        from unittest.mock import patch
        from inventory_transactions import InventoryTransaction
        from runtime_content import by_id
        from session_rpc_schemas import request_schema as sr_req, response_schema as sr_res

        products = by_id('M1ProductData')
        for tid in list(range(103970493, 103970496)) + list(range(103997386, 103997396)):
            self.assertTrue(products[tid]['Items'], f'Product {tid} should have non-empty Items')
        for idx, tid in enumerate(range(103997386, 103997391)):
            ids = [part['Item']['Id'] for part in products[tid]['Items']]
            self.assertEqual(ids, [f'Skin_Head_CMN_{469 + idx}', f'Skin_Body_CMN_{534 + idx}'])

        shops = by_id('M1CommonShopData')
        for shop_id in (103020411, 103020503, 103020506, 103020906):
            for entry in shops[shop_id]['Items']:
                if isinstance(entry, dict):
                    self.assertNotIn('missing', entry.get('RowName', '').lower())

        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            tx.currency(5, 10000)
            tx.flush(notify=False)

        req_schema = sr_req(602)
        res_schema = sr_res(602)

        def buy(shop_id, product_id):
            item = {
                'ShopTemplateId': {'Id': shop_id},
                'ProductTid': {'Id': product_id},
                'Count': 1,
                'AdditionalData': {
                    'TicketDataId': {'Id': 0},
                    'SelectorData': [],
                    'ShopCouponUidBox': {'Type': 0, 'Uid': 0},
                    'NxLogClientProductShopCategory': '',
                },
            }
            body = encode(req_schema, {'AccountUid': self.uid, 'Bundle': {'DataList': [item]}})
            return parse(res_schema, bytes(self.service.game_request(self.account, 602, body)))

        def red_cash():
            with self.store.connection() as db:
                return db.execute(
                    'SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=5',
                    (self.uid,),
                ).fetchone()[0]

        with patch('session_inventory.ticks', return_value=639330000000000000):
            # 103997393: 1750 - 350 periodic discount = 1400 RedCash
            r1 = buy(103020906, 103997393)
            self.assertEqual(r1['Notification']['BuyInfoList'][0]['Result'], 1)
            self.assertEqual(red_cash(), 10000 - 1400)

            # BuyableCount=1 replay must reject
            r1_replay = buy(103020906, 103997393)
            self.assertEqual(r1_replay['Notification']['BuyInfoList'][0]['Result'], 17)
            self.assertEqual(red_cash(), 8600)

            # 103970493: 250 RedCash, BuyableCount=1
            r2 = buy(103020503, 103970493)
            self.assertEqual(r2['Notification']['BuyInfoList'][0]['Result'], 1)
            self.assertEqual(red_cash(), 8600 - 250)

            # 103997395: 6 of 15 items already owned; remaining 9 items (8*220 + 58) = 1818 RedCash
            r3 = buy(103020906, 103997395)
            self.assertEqual(r3['Notification']['BuyInfoList'][0]['Result'], 1)
            self.assertEqual(red_cash(), 8350 - 1818)

            r3_replay = buy(103020906, 103997395)
            self.assertEqual(r3_replay['Notification']['BuyInfoList'][0]['Result'], 17)
            self.assertEqual(red_cash(), 6532)

    def test_1411_thunderclap_and_new_module_drop_pools_complete(self):
        import json
        from runtime_content import by_id, by_name

        # Group B: Thunderclap (221134001 / MW_1005_CrashOfThunder) + 5 supporting tables + Drop/Package groups
        drop_groups = by_id('M1DropGroupData')
        thunder_dg = [tid for tid, row in drop_groups.items() if 'MW_1005_CrashOfThunder' in json.dumps(row)]
        self.assertEqual(len(thunder_dg), 53)

        pkg_groups = by_id('M1PackageGroupData')
        for deslin_tid in (365500001, 365500002, 365500004):
            self.assertIn('MW_1005_CrashOfThunder', json.dumps(pkg_groups[deslin_tid]))

        self.assertIn(371011404, by_id('M1RuneSlotData'))
        self.assertIn(63010100, by_id('M1EquipmentDecomposeData'))
        self.assertIn(63020002, by_id('M1QualityDecomposeData'))
        self.assertIn('MW_1005_AttackSequence', by_name('M1MeleeWeaponAttackSequenceData', False))
        self.assertIn(269020067, by_id('M1RandomBoxData'))
        self.assertIn(269020067, by_id('M1ConsumableItemData'))

        # Group C: 254029003, 254029004, 254037001, 255000049
        runes = by_id('M1RuneData')
        for tid in (254029003, 254029004, 254037001, 255000049):
            self.assertIn(tid, runes)
        self.assertIn(255000049, by_id('M1TriggerRuneData'))
        self.assertEqual(runes[254029003]['RuneSocketType'], 4)
        self.assertTrue(runes[254037001]['bShowInCodex'])

        compose_json = json.dumps(by_id('M1RuneComposeData')[373000004])
        for rn in ('Rune_Character_Skill_Nell_03', 'Rune_Character_Skill_Nell_04', 'Rune_Character_Skill_Monet_01'):
            self.assertIn(rn, compose_json)

        missions = by_id('M1MissionData')
        self.assertIn('Rune_Character_Skill_Nell_03', json.dumps(missions[620430101]))
        self.assertIn('Rune_Character_Skill_Nell_04', json.dumps(missions[620830100]))
        for tid in (621020900, 621020901, 621020902, 621020903, 623220111):
            self.assertIn('Rune_Character_Skill_Monet_01', json.dumps(missions[tid]))

        dungeons = by_id('M1InstanceDungeonData')
        for tid, rune_rn in ((620420115, 'Rune_Character_Skill_Nell_03'), (620820110, 'Rune_Character_Skill_Nell_04')):
            item_ids = [x['Item']['Id'] for x in dungeons[tid]['RandomMatchBonusReward']['Items']]
            self.assertIn('SupportCoin_001', item_ids)
            self.assertIn(rune_rn, item_ids)

        select_boxes = by_id('M1ItemSelectBoxData')
        consumables = by_id('M1ConsumableItemData')
        for tid in (291000156, 291000157):
            self.assertIn(tid, select_boxes)
            self.assertIn(tid, consumables)
        self.assertIn('TriggerRune_Character_ConvictionThroughDoubt', json.dumps(select_boxes[291000156]))
        self.assertIn('Rune_Character_Skill_Nell_03', json.dumps(select_boxes[291000157]))
        self.assertIn('Rune_Character_Skill_Nell_04', json.dumps(select_boxes[291000157]))

        trig_dg = [tid for tid, row in drop_groups.items() if 'S4_SelectBox_Triggermodule_012' in json.dumps(row)]
        self.assertEqual(len(trig_dg), 12)
        for pkg_tid in (365200010, 365200085):
            self.assertIn('TriggerRune_Character_ConvictionThroughDoubt', json.dumps(pkg_groups[pkg_tid]))

        bunch_items = by_id('M1BunchItemData')
        self.assertIn(290001062, consumables)
        self.assertIn('TriggerRune_Character_ConvictionThroughDoubt', json.dumps(bunch_items[290001062]))


if __name__ == '__main__':
    unittest.main()
