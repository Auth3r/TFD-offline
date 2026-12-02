"""The dashboard correction must not reset or duplicate weekly rewards."""
import unittest
from copy import deepcopy
from unittest.mock import patch

import os,sys,tempfile
from pathlib import Path
BACKEND=Path(os.environ.get('TFD_TEST_BACKEND',str(Path(__file__).resolve().parents[1]/'backend')))
if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; actual scheduled SQL checks not executed')
sys.path.insert(0,str(BACKEND))
from instance_completion import apply_period, period_key, period_snapshot
from inventory_transactions import InventoryTransaction
from period_rewards import binding, effective_pools, POOL_ID, NEW_TID, OLD_TID
from protocol import saved_utc_ticks
from runtime_content import by_id, rows
from storage import Store


class PeriodRewardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent);self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'period-fixture.sqlite3';self.store=Store(self.path)
        self.uid=self.store.local_account()['AccountUid'];self.store.create_default_player_set(self.uid,106100003)

    def read(self,key):return self.store.load_collection(self.uid,key)['Value']

    def snapshot(self):
        with self.store.connection() as db:
            return [tuple(r) for r in db.execute('SELECT collection_key,value_json FROM account_collections ORDER BY collection_key')]

    def test_current_utc_reward_receipt_reopens_without_duplicate_grant(self):
        from instance_completion import ticks
        now=ticks();first=self.settle(NEW_TID,'current-utc',now);before=self.snapshot()
        self.assertEqual(first['PoolDataTid']['Id'],POOL_ID)
        self.store=Store(self.path)
        self.assertEqual(self.settle(NEW_TID,'current-utc',ticks()),first)
        self.assertEqual(self.snapshot(),before)

    def test_failure_after_reward_before_flush_rolls_back_pool_and_receipt(self):
        now=saved_utc_ticks('2026-11-19T07:00:01Z');before=self.snapshot()
        with self.assertRaisesRegex(RuntimeError,'fixture late failure'):
            with self.store.connection() as db,patch('instance_completion.ticks',return_value=now):
                db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,self.uid)
                apply_period(tx,by_id('M1VoidBattleDataBase')[NEW_TID],run_id='rollback')
                tx.flush();raise RuntimeError('fixture late failure')
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.settle(NEW_TID,'rollback',now)['RewardedCount'],1)

    def settle(self, tid, run, now):
        with self.store.connection() as db, patch('instance_completion.ticks', return_value=now):
            db.execute('BEGIN IMMEDIATE')
            tx = InventoryTransaction(db, self.uid)
            result = apply_period(tx, by_id('M1VoidBattleDataBase')[tid], run_id=run)
            tx.flush()
            return result

    def test_existing_week_count_reload_replay_cap_and_reset(self):
        reset = saved_utc_ticks('2026-11-19T07:00:00Z')
        pool = next(p for p in effective_pools() if p['TemplateId'] == POOL_ID)
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            tx.read('instance_period_rewards')['Pools'] = [
                dict(Tid=POOL_ID, Period=period_key(pool, reset - 1), Count=4)]
            tx.flush()
        before = deepcopy(self.read('material_inventory'))
        lava = self.settle(OLD_TID, 'lava', reset - 1)
        self.assertEqual(lava['PoolDataTid']['Id'], 0)
        self.assertEqual(before, self.read('material_inventory'))
        ice = self.settle(NEW_TID, 'ice', reset - 1)
        self.assertEqual(ice['PoolDataTid']['Id'], POOL_ID)
        self.assertEqual(ice['RewardedCount'], 5)
        self.assertEqual(ice['Acquires'], [dict(ItemInfo=dict(Type=3, TemplateId=263040003), Count=150)])
        after = deepcopy(self.read('material_inventory'))
        self.store = Store(self.path)
        self.assertEqual(self.settle(NEW_TID, 'ice', reset + 1), ice)
        self.assertEqual(after, self.read('material_inventory'))
        capped = self.settle(NEW_TID, 'capped', reset - 1)
        self.assertEqual((capped['RewardedCount'], capped['Acquires']), (5, []))
        self.assertEqual(after, self.read('material_inventory'))
        new_week = self.settle(NEW_TID, 'new-week', reset + 1)
        self.assertEqual((new_week['RewardedCount'], new_week['Acquires']), (1, ice['Acquires']))
        with self.store.connection() as db, patch('instance_completion.ticks', return_value=reset + 1):
            self.assertEqual(period_snapshot(InventoryTransaction(db, self.uid)),
                             [dict(PoolDataTid=dict(Id=POOL_ID), RewardCount=1)])

    def test_shared_binding_preserves_other_pools_and_raw_catalog(self):
        raw = deepcopy(rows('M1PeriodRewardPoolData'))
        effective = effective_pools()
        self.assertEqual(rows('M1PeriodRewardPoolData'), raw)
        corrected = next(p for p in effective if p['TemplateId'] == POOL_ID)
        policy = binding()
        self.assertEqual(corrected['ContentList'][0]['Id'], policy['name'])
        self.assertEqual(corrected['ContentList'][0]['Reference']['TemplateId'], policy['tid'])
        for original, row in zip(raw, effective):
            if original['TemplateId'] != POOL_ID:
                self.assertEqual(original, row)
            else:
                for key in ('Reward', 'ResetType', 'MaxRewardCount', 'TemplateId'):
                    self.assertEqual(original[key], row[key])


if __name__ == '__main__':
    unittest.main()
