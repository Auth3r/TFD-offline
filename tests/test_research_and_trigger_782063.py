"""Regression tests for 1.4.11 Event Research (proc 713 / 303010846) and Trigger Modules (422 / 401 / 419 / 409)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import runtime_content as rc
from app_paths import RESOURCE_DIR
from content_database import ContentDatabase
from initial_profile import ensure_owner
from interactions import layouts
from inventory_transactions import InventoryTransaction, notice_schema
from login_server import LocalService
from network_expansion_schemas import request_schema as exp_req, response_schema as exp_res
from protocol import Reader
from rune_schemas import RUNE_LOADOUT
from support_schemas import SUPPORT_MUTATIONS
from wire_schemas import encode, parse

DATABASE = rc.DATABASE
if not DATABASE.is_file():
    raise unittest.SkipTest('Reviewed runtime assets unavailable')
PROVIDER = ContentDatabase(DATABASE, assets=RESOURCE_DIR)
rc.local_database = lambda ignored: PROVIDER

ACTIVE_TICK = 639330000000000000  # inside 2026-12-10 .. 2027-01-21
BEFORE_TICK = 639300000000000000


class ResearchAndTrigger782063Tests(unittest.TestCase):
    def setUp(self):
        parent = ROOT / '.repo-review/temp'
        parent.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(prefix='research-trigger-782063-', dir=parent)
        self.addCleanup(tmp.cleanup)
        from storage import Store
        self.store = Store(Path(tmp.name) / 'synthetic.sqlite3')
        self.account = self.store.local_account('ResearchTriggerQA')
        self.uid = self.account['AccountUid']
        self.player = 101000001  # PLAYER_Lepic (Group 101200001)
        self.store.create_character(self.uid, self.player)
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('UPDATE characters SET level=40,max_level=40 WHERE account_uid=?', (self.uid,))
            db.execute('UPDATE account_mastery SET level=20 WHERE account_uid=?', (self.uid,))
            tx = InventoryTransaction(db, self.uid)
            ensure_owner(tx, 5, self.player)
            tx.flush(notify=False)
        self.service = LocalService(self.store, log=lambda _: None)

    def _call_interaction(self, proc, payload):
        req_s, res_s = layouts(proc)
        body = encode(req_s, payload)
        reply = self.service.game_request(self.account, proc, Reader(body))
        return parse(res_s, bytes(reply))['Notification'], reply

    def _consumable_count(self, tid):
        mat = self.store.load_collection(self.uid, 'material_inventory')['Value']
        return sum(r['Count'] for r in mat['Consumables'] if r['Tid'] == tid)

    def _gold(self):
        with self.store.connection() as db:
            row = db.execute(
                'SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=1',
                (self.uid,),
            ).fetchone()
            return row[0] if row else 0

    def test_713_active_event_research_schedule_and_period_gates(self):
        with patch('interaction_research.ticks', return_value=ACTIVE_TICK):
            res, reply = self._call_interaction(713, {'AccountUid': self.uid})
        self.assertTrue(reply.notices_before_reply)
        infos = res['Infos']
        self.assertEqual(len(infos), 9)
        tier4 = next(x for x in infos if x['ResearchTid']['Id'] == 303010846)
        self.assertEqual(tier4['CompleteCount'], 0)
        self.assertTrue(tier4['IsUserTypeMatched'])
        self.assertEqual(tier4['ScheduleTid']['Id'], 670100001)

        with patch('interaction_research.ticks', return_value=BEFORE_TICK):
            outside, _ = self._call_interaction(713, {'AccountUid': self.uid})
        self.assertEqual(outside['Infos'], [])

        with patch('interaction_research.ticks', return_value=ACTIVE_TICK), \
             patch('offline_calendar.enabled', return_value=True):
            ended, _ = self._call_interaction(713, {'AccountUid': self.uid})
        self.assertEqual(ended['Infos'], [])

    def test_303010846_transcendent_ordering_device_lifecycle_and_limit(self):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            tx.currency(1, 2000000)
            tx.grant(3, 261511013, 2000)   # Research_General_Material_19
            tx.grant(3, 262093001, 40)     # AncestorModule_FixOptionTier_Tier2
            tx.grant(3, 262093002, 10)     # AncestorModule_FixOptionTier_Tier3
            tx.flush(notify=False)

        # Out-of-period start must reject with Reason=27
        with patch('interaction_research.ticks', return_value=BEFORE_TICK):
            oob, _ = self._call_interaction(702, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
                'RepeatCount': 1,
            })
        self.assertEqual(oob['Reason'], 27)
        self.assertEqual(self._gold(), 2000000)

        # Start and cancel must refund materials/gold and NOT consume the 0/1 limit
        with patch('interaction_research.ticks', return_value=ACTIVE_TICK):
            started, _ = self._call_interaction(702, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
                'RepeatCount': 1,
            })
            self.assertEqual(started['Reason'], 1)
            self.assertEqual(started['ResearchStatus'], 1)
            self.assertEqual(started['RemainTicks'], 43200 * 10000000)
            self.assertEqual(self._gold(), 1500000)
            self.assertEqual(self._consumable_count(261511013), 1000)
            self.assertEqual(self._consumable_count(262093001), 20)
            self.assertEqual(self._consumable_count(262093002), 5)

            cancelled, _ = self._call_interaction(704, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
            })
            self.assertEqual(cancelled['Reason'], 1)
            self.assertEqual(cancelled['ResearchStatus'], 0)
            self.assertEqual(self._gold(), 2000000)
            self.assertEqual(self._consumable_count(261511013), 2000)
            self.assertEqual(self._consumable_count(262093001), 40)
            self.assertEqual(self._consumable_count(262093002), 10)

            started2, _ = self._call_interaction(702, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
                'RepeatCount': 1,
            })
            self.assertEqual(started2['Reason'], 1)

        # Claim after 12h elapsed grants 262093003 and updates 713 CompleteCount to 1
        claim_tick = ACTIVE_TICK + 43200 * 10000000
        with patch('interaction_research.ticks', return_value=claim_tick):
            claimed, _ = self._call_interaction(705, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
            })
            self.assertEqual(claimed['Reason'], 1)
            self.assertEqual(claimed['ResearchStatus'], 0)
            self.assertEqual(self._consumable_count(262093003), 1)

            after_infos, _ = self._call_interaction(713, {'AccountUid': self.uid})
            tier4 = next(x for x in after_infos['Infos'] if x['ResearchTid']['Id'] == 303010846)
            self.assertEqual(tier4['CompleteCount'], 1)

            # Second start exceeding Permanent MaxPeriodCount=1 must reject with Reason=28
            blocked, _ = self._call_interaction(702, {
                'AccountUid': self.uid,
                'ResearchTemplateId': {'Id': 303010846},
                'RepeatCount': 1,
            })
            self.assertEqual(blocked['Reason'], 28)

    def test_24_new_research_rows_and_battlepass_compat(self):
        from runtime_content import by_id
        from battle_pass_benefits import research_allowed
        recipes = by_id('M1ResearchData')
        for tid in list(range(303010838, 303010847)) + list(range(303010851, 303010866)):
            self.assertIn(tid, recipes, f'Missing research {tid}')
            ref = recipes[tid]['ResearchResultItem']['Item']['Reference']
            self.assertTrue(ref and ref.get('lookup_verified'), f'Unverified result for {tid}')
        self.assertEqual(recipes[303010855]['ResearchResultItem']['Item']['Reference']['TemplateId'], 221133003)

        # Ensure deprecated weapon rows do not stay IsVisible=True
        for old_tid in (303010811, 303010823, 303010833):
            self.assertFalse(recipes[old_tid]['IsVisible'])

        # Existing BattlePassPremium schema (303010828) and new Condition schema both evaluate cleanly
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            self.assertFalse(research_allowed(tx, recipes[303010828], ACTIVE_TICK))
            self.assertTrue(research_allowed(tx, recipes[303010846], ACTIVE_TICK))

    def test_trigger_422_equipped_owner_401_notice150_419_arche_norm_and_409_decompose(self):
        # 1. Seed stale Level=1 with Exp=18900 (Level 10), 5 granted sockets, activator, & unlock materials
        trigger_tid = 255000049  # TriggerRune_Character_ConvictionThroughDoubt
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            loadouts = tx.read('rune_loadouts')
            owner = next(v for v in loadouts['Values'] if v['OwnerTid'] == {'Type': 5, 'TemplateId': self.player})
            owner['HasAdditionalCapacity'] = True
            used_keys = {(s['SubClassType'], s['SocketIndex'], s['RuneSocketType']) for s in owner['RuneSockets']}
            added = 0
            for idx in range(20):
                cand = (0, idx, 2)
                if cand not in used_keys and any(s['SubClassType'] == 0 and s['SocketIndex'] == idx for s in owner['RuneSockets']):
                    owner['RuneSockets'].append({'SubClassType': 0, 'SocketIndex': idx, 'RuneSocketType': 2})
                    added += 1
                    if added == 5:
                        break
            self.assertEqual(added, 5)
            eigen = tx.read('eigenfactor_progress')
            group_entry = next((v for v in eigen['Infos'] if v['PlayerGroupId'] == 101200001), None)
            if group_entry is None:
                eigen['Infos'].append({'PlayerGroupId': 101200001, 'Exp': 18900, 'Level': 1})
            else:
                group_entry['Level'] = 1
                group_entry['Exp'] = 18900
            tx.currency(4, 300000)         # Qulipothium
            tx.grant(3, 263100001, 1)      # ArcheTrigger_Axium_001
            tx.grant(4, trigger_tid, 1)    # ConvictionThroughDoubt
            tx.flush(notify=False)

        inv = self.store.load_collection(self.uid, 'support_inventory')['Value']
        trig_uid = next(item['Uid'] for g in inv['Runes'] if g['Tid'] == trigger_tid for item in g['Items'])

        # 2. Proc 419 Unlock Trigger Slot succeeds despite stale Level=1
        res419, _ = self._call_interaction(419, {
            'AccountUid': self.uid,
            'OwnerTidBox': {'Type': 5, 'TemplateId': self.player},
        })
        self.assertEqual(res419, 1)

        # 3. Proc 422 before equipping -> empty OwnerList
        res422_before, _ = self._call_interaction(422, {
            'AccountUid': self.uid,
            'RuneUid': {'Type': 4, 'Uid': trig_uid},
        })
        self.assertEqual(res422_before['OwnerList'], [])

        # 4. Proc 401 Equip Trigger Module -> must emit BOTH Notice 150 (EquipCount=1) & Notice 450
        req401 = {
            'AccountUid': self.uid,
            'OwnerTidBox': {'Type': 5, 'TemplateId': self.player},
            'LoadoutSlotIndex': 0,
            'PositionBundle': {'RunePositionList': [{'RuneUid': trig_uid, 'RuneSubClassType': 3, 'SocketIndex': 0}]},
        }
        reply401 = self.service.game_request(self.account, 401, Reader(encode(SUPPORT_MUTATIONS[401][0], req401)))
        self.assertEqual(parse(SUPPORT_MUTATIONS[401][1], bytes(reply401))['Notification'], 1)
        self.assertTrue(reply401.notices_before_reply)
        notice_procs = [p for p, _ in reply401.notices]
        self.assertIn(150, notice_procs)
        self.assertIn(450, notice_procs)
        inv_noti = parse(notice_schema(), next(b for p, b in reply401.notices if p == 150))
        self.assertEqual([u['Box']['Value']['EquipCount'] for u in inv_noti['UpdatedItems'] if u['Box']['Type'] == 4], [1])
        loadout_noti = parse(RUNE_LOADOUT, next(b for p, b in reply401.notices if p == 450))
        self.assertTrue(loadout_noti['bOpenTriggerSlot'])

        # 5. Proc 422 after equipping -> returns Lepic owner
        res422_equipped, _ = self._call_interaction(422, {
            'AccountUid': self.uid,
            'RuneUid': {'Type': 4, 'Uid': trig_uid},
        })
        self.assertEqual(res422_equipped['OwnerList'], [{'Type': 5, 'TemplateId': self.player}])

        # 6. Proc 421 detach from all slots -> EquipCount=0 and 422 returns empty again
        res421, _ = self._call_interaction(421, {
            'AccountUid': self.uid,
            'RuneUid': {'Type': 4, 'Uid': trig_uid},
        })
        self.assertTrue(res421)
        res422_after, _ = self._call_interaction(422, {
            'AccountUid': self.uid,
            'RuneUid': {'Type': 4, 'Uid': trig_uid},
        })
        self.assertEqual(res422_after['OwnerList'], [])

        # 7. Proc 409 decompose unequipped Trigger Module cleanly
        body409 = encode(exp_req(409), {'AccountUid': self.uid, 'Runes': {'Runes': [{'RuneUid': trig_uid, 'Count': 1}]}})
        reply409 = self.service.game_request(self.account, 409, Reader(body409))
        self.assertEqual(parse(exp_res(409), bytes(reply409))['Notification'], 1)


if __name__ == '__main__':
    unittest.main()
