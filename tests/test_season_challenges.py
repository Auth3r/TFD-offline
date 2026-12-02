"""Exercise real challenge refresh, native deltas and SQLite on new QA accounts."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/'.repo-review/temp/season-challenges'
HERE.mkdir(parents=True,exist_ok=True)
if not (ROOT/'backend/evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content assets required for real season integration tests')
sys.path.insert(0,str(ROOT/'backend'))
import challenge_progress as cp
from runtime_content import by_id
from storage import Store
from inventory_transactions import InventoryTransaction
from session_state import read,write

IDS=tuple(range(630701321,630701326))
NOW=639304974000000100

class Challenges(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=HERE);self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'synthetic.sqlite3'
        self.store=Store(self.path);self.uid=self.store.create_account('SeasonQA')['AccountUid']
        self.clock=patch.object(cp,'ticks',return_value=NOW);self.clock.start();self.addCleanup(self.clock.stop)

    def refresh(self):
        with self.store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            tx=InventoryTransaction(db,self.uid);cp.refresh(tx,now=NOW);tx.flush(notify=False)
            return read(db,self.uid,cp.FEATURE,0,{})

    def test_parallel_partial_progress_and_cold_read(self):
        self.refresh()
        req=[dict(questTid=tid,paramIndex=0,incCount=1) for tid in reversed(IDS[1:])]
        result=self.store.advance_quests(self.uid,req)
        self.assertEqual([1]*4,[r['reason'] for r in result['Responses']])
        cold=Store(self.path)
        with cold.connection() as db:
            tx=InventoryTransaction(db,self.uid)
            quests={q['QuestId']:q for g in tx.read('quest_info')['QuestGroups'] for q in g['QuestInfos']}
            self.assertEqual([1]*4,[quests[tid]['QuestParams'][0]['Count'] for tid in IDS[1:]])
            self.assertEqual(0,quests[IDS[0]]['QuestParams'][0]['Count'])

    def test_refresh_repairs_old_binding_without_resetting_progress(self):
        state=self.refresh()
        with self.store.connection() as db:
            for i,tid in enumerate(IDS):state['bindings'][str(tid)]['previous']=IDS[i-1] if i else 0
            write(db,self.uid,cp.FEATURE,0,state)
            tx=InventoryTransaction(db,self.uid)
            for group in tx.read('quest_info')['QuestGroups']:
                for q in group['QuestInfos']:
                    if q['QuestId']==IDS[-1]:q['QuestParams'][0]['Count']=2
            tx.flush(notify=False)
        fixed=self.refresh()
        self.assertEqual([0]*5,[fixed['bindings'][str(t)]['previous'] for t in IDS])
        with self.store.connection() as db:
            tx=InventoryTransaction(db,self.uid)
            q=next(q for g in tx.read('quest_info')['QuestGroups'] for q in g['QuestInfos'] if q['QuestId']==IDS[-1])
            self.assertEqual(2,q['QuestParams'][0]['Count'])

    def test_completion_keeps_response_order_and_does_not_reward_twice(self):
        self.refresh()
        requests=[dict(questTid=tid,paramIndex=0,incCount=20) for tid in reversed(IDS[1:])]
        result=self.store.advance_quests(self.uid,requests,rewards_enabled=True)
        self.assertEqual([1]*4,[r['reason'] for r in result['Responses']])
        self.assertEqual([20,16,12,8],[r['Param']['Count'] for r in result['Responses']])
        def saved():
            with self.store.connection() as db:
                return (db.execute('SELECT * FROM account_currencies ORDER BY account_uid,currency_type').fetchall(),
                        db.execute("SELECT * FROM account_collections WHERE collection_key='battle_pass_seasons' ORDER BY account_uid").fetchall(),
                        db.execute("SELECT * FROM local_feature_state WHERE feature='challenge-reward-v1' ORDER BY item_tid").fetchall())
        first=saved()
        replay=self.store.advance_quests(self.uid,requests,rewards_enabled=True)
        self.assertEqual([3]*4,[r['reason'] for r in replay['Responses']])
        self.assertEqual(first,saved())

    def test_inactive_and_epoch_and_real_predecessor_stay_blocked(self):
        state=self.refresh();tid=IDS[-1]
        with self.store.connection() as db:
            entry=state['bindings'][str(tid)];original=copy.deepcopy(entry)
            entry['previous']=IDS[0];write(db,self.uid,cp.FEATURE,0,state)
            self.assertFalse(cp.allowed(db,self.uid,tid,{IDS[0]:{'CompleteState':0}}))
            self.assertTrue(cp.allowed(db,self.uid,tid,{IDS[0]:{'CompleteState':2}}))
            entry.update(original);entry['epoch']='181100014:681000125:-1';write(db,self.uid,cp.FEATURE,0,state)
            self.assertFalse(cp.allowed(db,self.uid,tid,{}))
            entry.update(original);write(db,self.uid,cp.FEATURE,0,state)
            with patch.object(cp,'ticks',return_value=639385307990000001):
                self.assertFalse(cp.allowed(db,self.uid,tid,{}))

    def test_saved_social_tag_and_native_weekly_delta(self):
        from account_feedback_actions import load_recruitment_option, save_recruitment_option
        weekly = 630701298
        catalog = by_id('M1SocialTagData')
        valid_tag = next(tid for tid, row in catalog.items() if not row['Unused'])
        retired_tag = next(tid for tid, row in catalog.items() if row['Unused'])
        option = dict(tags=[valid_tag], mastery=1, characters=[], all_language=True,
                      all_region=True, all_latency=False)
        self.assertIn(str(weekly), self.refresh()['bindings'])
        self.assertIsNone(load_recruitment_option(self.store, self.uid))
        other = self.store.create_account('AnotherSeasonQA')['AccountUid']
        for bad in (dict(option, tags=[retired_tag]), dict(option, tags=[valid_tag, valid_tag]),
                    dict(option, mastery=41), dict(option, all_latency=1), dict(option, account_uid=other)):
            with self.assertRaises(ValueError):
                save_recruitment_option(self.store, self.uid, bad)
        self.assertIsNone(load_recruitment_option(self.store, self.uid))
        save_recruitment_option(self.store, self.uid, option)
        save_recruitment_option(self.store, self.uid, option)
        cold = Store(self.path)
        self.assertEqual(option, load_recruitment_option(cold, self.uid))
        self.assertIsNone(load_recruitment_option(cold, other))
        with cold.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            objective = next(q for group in tx.read('quest_info')['QuestGroups']
                             for q in group['QuestInfos'] if q['QuestId'] == weekly)
            self.assertEqual(0, objective['QuestParams'][0]['Count'])
        delta = [dict(questTid=weekly, paramIndex=0, incCount=1)]
        self.assertEqual(1, cold.advance_quests(self.uid, delta, rewards_enabled=True)['Responses'][0]['reason'])
        self.assertEqual(3, cold.advance_quests(self.uid, delta, rewards_enabled=True)['Responses'][0]['reason'])
        with cold.connection() as db:
            self.assertEqual(1, db.execute("SELECT count(*) FROM local_feature_state "
                "WHERE account_uid=? AND item_tid=? AND feature='challenge-reward-v1'", (self.uid, weekly)).fetchone()[0])

    def test_full_objective_and_monotonic_targets(self):
        defs=[copy.deepcopy(by_id('M1QuestData')[tid]) for tid in IDS]
        self.assertTrue(cp.cumulative_tiers(defs))
        for mutate in ('target','subcondition','equal','descending','empty'):
            values=copy.deepcopy(defs)
            if mutate=='target':values[-1]['CompleteConditions'][0]['Params']=['Different']
            if mutate=='subcondition':values[-1]['CompleteConditions'][0]['SubConditions']=[{'Type':1,'Count':1}]
            if mutate=='equal':
                for d in values:d['CompleteConditions'][0]['Count']=4
            if mutate=='descending':values.reverse()
            if mutate=='empty':values[-1]['CompleteConditions']=[]
            with self.subTest(mutate=mutate):self.assertFalse(cp.cumulative_tiers(values))

if __name__=='__main__':unittest.main(verbosity=2)
