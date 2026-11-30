"""Keyed end-of-run containers, bound to a committed mission receipt."""
import json,random
from runtime_content import by_id
from interaction_inventory import Reject,consume
from observed_rpc import reward_run, mission_committed


def completed_run(tx,context):
    run, entry = reward_run(tx, context, missing='No matching instance run')
    mission = entry['row'].get('MissionId', {}).get('TemplateId')
    if not mission_committed(tx, context, mission):raise Reject(17,'Container mission is not complete')
    return run,entry


def open_drop_container(tx,req,context,rng=None):
    rng=rng or random.SystemRandom();run,entry=completed_run(tx,context)
    tid=req['DropContainerTid']['Id']
    allowed={v['TemplateId'] for v in entry['row'].get('ContainerRewardData',[])}
    for pool in by_id('M1DropContainerRewardPoolData').values():
        if pool['MissionId']['TemplateId']==entry['row']['MissionId']['TemplateId']:
            allowed.update(v['TemplateId'] for v in pool['ContainerRewardData'])
    if tid not in allowed:raise Reject(3,'Container does not belong to this instance')
    data=by_id('M1DropContainerRewardData')[tid]
    tx.db.execute('''CREATE TABLE IF NOT EXISTS local_container_claims (
        account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
        run_id TEXT NOT NULL, container_tid INTEGER NOT NULL, result_json TEXT NOT NULL,
        PRIMARY KEY(account_uid,run_id,container_tid))''')
    saved=tx.db.execute('SELECT result_json FROM local_container_claims WHERE account_uid=? AND run_id=? AND container_tid=?',
        (tx.uid,run['run_id'],tid)).fetchone()
    if saved:return json.loads(saved[0]),True
    key=data['RewardOpenerKeyItem'];consume(tx,key['Id']['TemplateId'],key['Count'])
    group=by_id('M1DropContainerRewardGroup')[data['RewardInfo']['Reference']['TemplateId']]
    candidates=[p for p in group['Items'] if p['Ratio']>0]
    if group['RandomType']==2:
        selected=rng.choices(candidates,weights=[p['Ratio'] for p in candidates],k=1)
    elif group['RandomType']==1:
        selected=[p for p in candidates if rng.randrange(10000)<p['Ratio']]
    else:raise Reject(3,'Unknown container probability rule')
    result=dict(Rewards=[])
    for part in selected:
        ref=part['Item'];kind=ref['Type'];item=ref['Reference']['TemplateId'];count=int(part['Amount'])
        tx.grant(kind,item,count)
        result['Rewards'].append(dict(ItemInfo=dict(Type=kind,TemplateId=item),Count=count))
    tx.db.execute('INSERT INTO local_container_claims VALUES(?,?,?,?)',
        (tx.uid,run['run_id'],tid,json.dumps(result,separators=(',',':'))))
    return result,False
