import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import os
import sys
BACKEND=Path(os.environ.get('TFD_TEST_BACKEND',str(Path(__file__).resolve().parents[1]/'backend')))
if not (BACKEND/'evidence/client-update-20261117/content-catalog.sqlite3').is_file():
    raise unittest.SkipTest('Reviewed external content required; real mission SQLite checks not executed')
sys.path.insert(0,str(BACKEND))
from storage import Store
from mission_settlement import settle,UnsupportedMission,reward_rows,PROFICIENCY_EXP_NOTICE
from gameplay_catalog import quests

# Existing test_experience_rewards.deltas fixture, kept local to avoid importing unrelated test suites.
def deltas(tid):
    return [{'questTid':tid,'paramIndex':i,'incCount':c['Count']}
            for i,c in enumerate(quests()[tid]['CompleteConditions'])]


class MissionSettlementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent);self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'save.sqlite3')
        self.uid=self.store.local_account()['AccountUid']
        self.char=self.store.create_default_player_set(self.uid,106100003)['Character']['Uid']
        self.request=dict(account_uid=str(self.uid),mission_id=620210101,clear_time_ms=150000,unique_entry_count=1,clear_score=0,grade=-1)

    def finish(self,key='run:actor:1',ready=True,request=None):
        return settle(self.store,self.uid,key,request or self.request,progress_ready=ready)

    def snapshot(self):
        with self.store.connection() as db:
            return {t:[tuple(r) for r in db.execute('SELECT * FROM '+t)] for t in (
                'characters','account_mastery','account_currencies','account_collections','local_mission_receipts','account_item_sequence')}

    def test_field_communications_success_persists_and_replay_never_rewards_twice(self):
        first=self.finish();before=self.snapshot()
        self.assertTrue(first['First']);self.assertEqual(first['CompleteCnt'],1)
        self.assertEqual(self.store.read(self.char)['Exp'],1000)
        self.assertIn(251001002,{r['Tid'] for r in first['Granted']})
        from protocol import Reader
        from wire_schemas import decode
        experience=[payload for procedure,payload in first['Notices'] if procedure==1102]
        self.assertEqual(len(experience),1)
        reader=Reader(experience[0]);notice=decode(PROFICIENCY_EXP_NOTICE,reader);reader.finish()
        self.assertEqual((notice['NotiType'],notice['AccountUid']),(1,self.uid))
        self.assertTrue(notice['ResultList'])
        for earned in notice['ResultList']:
            self.assertGreater(earned['OriginExp'],0)
            self.assertGreater(earned['BoostedExp'],0)
        expected_notices=[(procedure,payload) for procedure,payload in first['Notices'] if procedure!=1102]
        replay=self.finish()
        self.assertTrue(replay['Replayed']);self.assertEqual(replay['Notices'],expected_notices)
        self.assertNotIn(1102,[procedure for procedure,_ in replay['Notices']])
        self.assertEqual(before,self.snapshot())
        self.store=Store(self.store.path)
        cold_replay=self.finish()
        self.assertTrue(cold_replay['Replayed']);self.assertEqual(cold_replay['Notices'],expected_notices)
        self.assertNotIn(1102,[procedure for procedure,_ in cold_replay['Notices']])
        self.assertEqual(before,self.snapshot())

    def test_repeated_clear_only_grants_mastery_on_first_clear(self):
        self.finish();m=self.store.load_mastery(self.uid)['Exp']
        result=self.finish('run:actor:2')
        self.assertFalse(result['First']);self.assertEqual(result['CompleteCnt'],2)
        self.assertEqual(self.store.load_mastery(self.uid)['Exp'],m)
        self.assertNotIn(251001002,{r['Tid'] for r in result['Granted']})

    def test_parallel_retry_commits_once(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.finish(),range(8)))
        self.assertEqual(sum(not r['Replayed'] for r in results),1)
        self.assertEqual(self.store.read(self.char)['Exp'],1000)

    def test_unavailable_delivery_and_late_failure_roll_back_every_change(self):
        before=self.snapshot()
        with self.assertRaises(UnsupportedMission):self.finish(ready=False)
        self.assertEqual(before,self.snapshot())
        with patch('inventory_transactions.InventoryTransaction.flush',side_effect=ValueError('write failed')):
            with self.assertRaises(ValueError):self.finish()
        self.assertEqual(before,self.snapshot())

    def test_other_account_or_changed_replay_cannot_take_reward(self):
        before=self.snapshot()
        with self.assertRaises(ValueError):self.finish(request=dict(self.request,account_uid=str(self.uid+1)))
        self.assertEqual(before,self.snapshot())
        self.finish();before=self.snapshot()
        with self.assertRaises(ValueError):self.finish(request=dict(self.request,clear_time_ms=1))
        self.assertEqual(before,self.snapshot())

    def test_max_level_mission_does_not_wait_for_exp_bridge(self):
        with self.store.connection() as db:db.execute('UPDATE characters SET level=40,max_level=40 WHERE uid=?',(self.char,))
        result=self.finish(ready=False)
        self.assertEqual(result['CharacterChanges'],[]);self.assertEqual(result['CompleteCnt'],1)

    def test_migration_from_eighteen_preserves_characters_without_backup(self):
        before=self.store.read(self.char)
        with self.store.connection() as db:
            # Version 18 predates the grappling collection; build a valid legacy fixture.
            db.execute("DELETE FROM account_collections WHERE collection_key='grappling_hook'")
            db.execute('DROP TABLE local_mission_receipts');db.execute('PRAGMA user_version=18')
        self.store=Store(self.store.path)
        self.assertEqual(before,self.store.read(self.char));self.assertEqual(self.finish()['CompleteCnt'],1)

    def test_mission_settlement_leaves_native_quest_request_authoritative(self):
        self._insert_active_quest(630100006)
        self.finish()
        result=self.store.advance_quests(self.uid,deltas(630100006),rewards_enabled=True)
        self.assertEqual(result['Completed'],[630100006])
        self.assertEqual(result['Responses'][0]['reason'],1)
        self.assertEqual(self.store.start_quests(self.uid,[630100007])['Accepted'],[630100007])
        before=self.snapshot()
        self.assertEqual(self.store.advance_quests(self.uid,deltas(630100006),rewards_enabled=True)['Responses'][0]['reason'],3)
        self.assertEqual(before,self.snapshot())

    def test_replayed_mission_does_not_double_increment_group_quest(self):
        self._insert_active_quest(630100011)
        req=dict(self.request,mission_id=620210105)
        self.finish(request=req);self.finish(request=req)
        result=self.store.advance_quests(self.uid,deltas(630100011),rewards_enabled=True)
        self.assertEqual(result['Completed'],[630100011])
        self.assertEqual(result['Responses'][0]['Param']['Count'],1)

    def test_grade_reward_keeps_base_drops_and_uses_reported_grade(self):
        from runtime_content import by_id
        m=by_id('M1MissionData')[620120501];r=m['Rewards']
        self.assertEqual(reward_rows(m,False,2),r['Items']+r['ItemsByGrade'][2]['Items'])
        self.assertEqual(reward_rows(m,True,2),(r['FirstItems'] or r['Items'])+r['ItemsByGrade'][2]['Items'])

    def test_unavailable_optional_rewards_are_durable_and_do_not_block_mainline(self):
        req=dict(self.request,mission_id=621010900)
        from protocol import saved_utc_ticks
        with patch('boost_effects.ticks', return_value=saved_utc_ticks('2026-11-18T12:00:00Z')):
            result=self.finish(request=req)
        pending={r['Kind']:r['Amount'] for r in result['DeferredRewards']}
        self.assertEqual(pending,dict(SeasonExp=1200,EigenfactorExp=750))
        self.store=Store(self.store.path)
        self.assertEqual(self.finish(request=req)['DeferredRewards'],result['DeferredRewards'])

    def test_weekend_clear_persists_combined_exp_and_replays_after_event(self):
        from experience_rewards import levels
        from protocol import saved_utc_ticks
        from inventory_transactions import InventoryTransaction
        from runtime_content import by_id
        now = saved_utc_ticks('2026-11-21T12:00:00Z')
        request = dict(self.request, mission_id=621010900)
        with self.store.connection() as db:
            tx = InventoryTransaction(db, self.uid)
            tx.read('boost_effects')['DataList'].append(dict(AccountUid=self.uid, BuffType=1,
                BoostGroupId=1, EndTime=now+1, BoostValue=3000, RemainCount=0, newBoostItemTid=0))
            tx.flush(notify=False)
        def total(row, key, table):
            return row['Exp'] + sum(int(table[i][key]) for i in range(1, row['Level']))
        def character_exp():
            return total(self.store.read(self.char), 'RequiredExp', levels())
        def weapon_exp():
            inv = self.store.load_collection(self.uid, 'equipment_inventory')['Value']
            equipped = {r['EquipmentUid'] for r in inv['WearingList'] if r['SocketIndex'] in (0,1,2)}
            tids = {r['Tid'] for r in inv['Equipments'] if r['Uid'] in equipped}
            table = by_id('M1ProficiencyData')
            return {r['Tid']: total(r, 'RequiredProficiency', table) for r in inv['WeaponProficiencies'] if r['Tid'] in tids}
        before = character_exp()
        weapons = weapon_exp()
        self.assertTrue(weapons)
        with patch('boost_effects.ticks', return_value=now):
            first = self.finish(request=request)
        self.assertEqual(character_exp() - before, 45000)
        self.assertEqual(weapon_exp(), {tid: exp + 36000 for tid, exp in weapons.items()})
        self.assertEqual({r['Kind']: r['Amount'] for r in first['DeferredRewards']},
                         {'SeasonExp': 1200, 'EigenfactorExp': 900})
        saved = self.snapshot()
        with patch('boost_effects.ticks', return_value=saved_utc_ticks('2026-11-24T12:00:00Z')):
            self.assertTrue(self.finish(request=request)['Replayed'])
        self.assertEqual(saved, self.snapshot())

    def test_missing_grade_is_recorded_instead_of_fabricating_a_reward_tier(self):
        req=dict(self.request,mission_id=620120501)
        result=self.finish(request=req)
        self.assertTrue(any(r['Kind']=='GradeItems' for r in result['DeferredRewards']))

    def test_unlocked_season_and_adaptation_exp_commit_once_with_the_mission(self):
        from runtime_content import rows
        from network_expansion import ticks
        from interaction_inventory import singleton
        from quest_catalog import initial_quest
        from inventory_transactions import InventoryTransaction
        active=next(r for r in rows('M1SeasonData') if int(r['StartTime'])<=ticks()<int(r['EndTime']))
        unlocks=(active['SeasonUnlockQuestId']['TemplateId'],singleton('M1EigenfactorLevelMiscData')['ExpUnlockQuestTemplateId'])
        with self.store.connection() as db:
            tx=InventoryTransaction(db,self.uid)
            for tid in unlocks:
                kind,q=initial_quest(tid);q.update(CompleteState=2,PlayCount=1)
                tx.read('quest_info')['QuestGroups'].append(dict(QuestType=kind,QuestInfos=[q]))
            tx.flush()
        req=dict(self.request,mission_id=621010900)
        result=self.finish(request=req)
        self.assertEqual([],[r for r in result['DeferredRewards'] if r['Kind'] in ('SeasonExp','EigenfactorExp')])
        self.assertTrue({2904,3302}.issubset({p for p,_ in result['Notices']}))
        before=self.snapshot();self.assertTrue(self.finish(request=req)['Replayed']);self.assertEqual(before,self.snapshot())

    def _insert_active_quest(self, tid):
        """Install one active quest after its real prerequisite chain is tested elsewhere."""
        from inventory_transactions import InventoryTransaction
        from quest_catalog import initial_quest
        with self.store.connection() as db:
            tx=InventoryTransaction(db,self.uid);value=tx.read('quest_info')
            kind,quest=initial_quest(tid)
            group=next((g for g in value['QuestGroups'] if g['QuestType']==kind),None)
            if group is None:
                group={'QuestType':kind,'QuestInfos':[]};value['QuestGroups'].append(group)
            group['QuestInfos'].append(quest);tx.flush()


if __name__=='__main__':unittest.main()
