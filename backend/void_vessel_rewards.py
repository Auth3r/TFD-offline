"""Void-vessel completion offers and keyed claims, once per authenticated run."""
import json,random,hashlib
from reward_containers import completed_run
from runtime_content import by_id
from interaction_inventory import Reject,consume
from session_state import read,write


def offer(tx,context,remain_seconds):
    if type(remain_seconds) is not int or not 0<=remain_seconds<=86400:raise Reject(3,'Invalid vessel remaining time')
    run,entry=completed_run(tx,context)
    if entry['table']!='M1VoidVesselData':raise Reject(3,'Not a void vessel run')
    key=run['run_id'];saved=read(tx.db,tx.uid,'vessel-offer:'+key,entry['id'],None)
    if saved is not None:return saved,True
    rng=random.Random(int.from_bytes(hashlib.sha256((str(tx.uid)+':'+key+':vessel').encode()).digest(),'big'))
    choices=[v for v in entry['row']['RewardInfo'] if v['Ratio']>0]
    variant=rng.choices(choices,weights=[v['Ratio'] for v in choices],k=1)[0]
    groups=by_id('M1VoidVesselRewardGroup')
    tids=[v['Reference']['TemplateId'] for v in variant['RewardGroups'] if groups[v['Reference']['TemplateId']]['RemainingTime']<=remain_seconds]
    if not tids:raise Reject(3,'No vessel reward group for completion time')
    from instance_completion import apply_period
    result=dict(Tids=[dict(Id=t) for t in tids],PeriodReward=apply_period(tx,entry['row'],run_id=key),RemainTimeSec=remain_seconds)
    write(tx.db,tx.uid,'vessel-offer:'+key,entry['id'],result)
    return result,False


def open_box(tx,req,context,rng=None):
    run,entry=completed_run(tx,context)
    if entry['table']!='M1VoidVesselData':raise Reject(3,'Not a void vessel run')
    key=run['run_id'];offered=read(tx.db,tx.uid,'vessel-offer:'+key,entry['id'],None);tid=req['Req_1']['Tid']['Id']
    if not offered or tid not in {r['Id'] for r in offered['Tids']}:raise Reject(3,'Container was not offered in this run')
    # A successful selection consumes this run's choice, not each candidate box.
    saved=read(tx.db,tx.uid,'vessel-claim:'+key,entry['id'],None)
    if saved is not None:
        if saved['Tid']!=tid:raise Reject(3,'A vessel reward was already selected')
        return saved['Result'],True
    rng=rng or random.SystemRandom();data=by_id('M1VoidVesselRewardGroup')[tid]
    parts=[p for p in data['Items'] if p['Item']['Ratio']>0]
    chosen=rng.choices(parts,weights=[p['Item']['Ratio'] for p in parts],k=1)[0]['Item']
    keyitem=entry['row']['RewardOpenerKeyItem'];consume(tx,keyitem['Id']['TemplateId'],keyitem['Count'])
    kind=chosen['Item']['Type'];template=chosen['Item']['Reference']['TemplateId'];count=int(chosen['Amount'])
    result = dict(Reason=2, RewardItems=[tx.grant_with_receipt(kind, template, count)])
    from focus_rewards import add_weighted_group, settle as focus_settle
    chances = {}
    # Only the selected, paid box was rolled. Do not count the other offers.
    add_weighted_group(chances, 10000, [part['Item'] for part in parts])
    def grant_focus(kind, template, count):
        result['RewardItems'].append(tx.grant_with_receipt(kind, template, count))
    focus_settle(tx, chances, {template} if kind == 3 else set(), grant=grant_focus)
    write(tx.db,tx.uid,'vessel-claim:'+key,entry['id'],dict(Tid=tid,Result=result))
    return result,False
