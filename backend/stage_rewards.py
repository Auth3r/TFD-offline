"""Commit native 10800 subtask rewards once per authenticated instance run."""
from collections import Counter
from boost_effects import boosted_rewards
import json, random
from runtime_content import by_id
from interaction_inventory import Reject
from observed_rpc import reward_run
from mission_settlement import award_character,award_proficiency
from instance_completion import account_reward_notice, add_progress, grant_stage_loot
from experience_rewards import award_mastery, MasteryOverflow


def apply(tx,req,context,progress_ready):
    run, entry = reward_run(tx, context, missing='No matching stage-reward run')
    ids=[r['Id'] for r in req['Request']['MissionTaskSubTids']]
    if not ids or len(ids)>256 or len(ids)!=len(set(ids)):raise Reject(3,'Invalid stage list')
    tasks=by_id('M1MissionTaskSubData');rewards=by_id('M1MissionTaskSubRewardData');selected=[]
    for tid in ids:
        task=tasks.get(tid);ref=task.get('RewardData') if task else None
        data=rewards.get(ref['TemplateId']) if ref else None
        if entry['table']=='M1ClashModeData':
            belongs=task and task['RowName'].startswith(f"OnslaughtMode_Stage{entry['row']['Step']}_")
        elif entry['table']=='M1TrialModeData':
            belongs=task and task['RowName'].startswith(entry['row']['RowName']+'_')
        else:belongs=False
        if not belongs or not data:raise Reject(3,'Stage does not belong to this instance')
        selected.append((tid,data['TaskReward']))
    tx.db.execute('''CREATE TABLE IF NOT EXISTS local_stage_rewards (
        account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
        run_id TEXT NOT NULL, task_tid INTEGER NOT NULL, result_json TEXT NOT NULL,
        PRIMARY KEY(account_uid,run_id,task_tid))''')
    acquired=Counter();character_changes=[];mastery=0;notices=[];rng=random.SystemRandom()
    for tid,r in selected:
        saved=tx.db.execute('SELECT result_json FROM local_stage_rewards WHERE account_uid=? AND run_id=? AND task_tid=?',
            (tx.uid,run['run_id'],tid)).fetchone()
        if saved:
            for p in json.loads(saved[0]):acquired[p['Type'],p['Tid']]+=p['Count']
            continue
        r = boosted_rewards(tx, r)
        if r['ItemBundles'] or r['ItemsByGrade']:raise Reject(3,'Unexpected stage reward bundle')
        changes,mastery_earned=award_character(tx.db,tx.uid,int(r['CharacterExp']))
        if changes and not progress_ready:raise Reject(17,'Character progress delivery is not ready')
        if changes:
            tx.progress_capacity_dirty = True
        character_changes.extend(changes);mastery+=mastery_earned+int(r['MasteryExp'])
        mastery+=award_proficiency(tx,int(r['ProficiencyExp']))
        add_progress(tx,int(r['EigenfactorExp']),int(r['SeasonExp']))
        parts = grant_stage_loot(tx, r['Currency'], r['Items'], rng,
                                 equipment_levels=(r['LevelMin'], r['LevelMax']),
                                 invalid_ratio=(3, 'Invalid stage reward probability'))
        for p in parts:acquired[p['Type'],p['Tid']]+=p['Count']
        tx.db.execute('INSERT INTO local_stage_rewards VALUES(?,?,?,?)',
            (tx.uid,run['run_id'],tid,json.dumps(parts,separators=(',',':'))))
    if mastery:
        try:
            notices.append(award_mastery(tx.db, tx.uid, mastery))
        except MasteryOverflow as exc:
            raise Reject(3, 'Stage mastery overflow') from exc
    notices+=getattr(tx,'progress_notices',[])
    result=account_reward_notice(tx.uid, acquired)
    return result,notices,character_changes
