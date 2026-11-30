"""Owned amorphous materials, stabilizer counts and guaranteed reward selection."""
import random
from session_state import read,write
from runtime_content import by_id
from consumable_rewards import package_choices, grant_package_entry
from interaction_inventory import Reject,consume,singleton


def open_package(tx,req,rng=None):
    rng=rng or random.SystemRandom();tid=req['PackageItemTid']['Id']
    data=by_id('M1VoidVaultData').get(tid)
    if not data:raise Reject(2,'Unknown amorphous material')
    item=next((r for r in tx.read('material_inventory')['Consumables'] if r['Tid']==tid),None)
    if not item or item['Count']<1:raise Reject(3,'Amorphous material not owned')
    package=by_id('M1PackageItemData')[data['RedeemItem']['Reference']['TemplateId']]
    choices=package_choices(package['DefaultPackageGroupId'])
    if not choices:raise Reject(8,'Empty amorphous reward pool')
    keys=[k['Id'] for k in req['KeyItemTid']['keys']]
    allowed={k['TemplateId'] for k in package['RequiredStabilizer']}
    additions={r['ItemId']['TemplateId']:r['AddCount'] for r in singleton('M1PackageItemMiscData')['RequiredStabilizer']}
    if len(keys)>1 or any(k not in allowed or k not in additions for k in keys):raise Reject(7,'Stabilizer is not linked to this material')
    state=read(tx.db,tx.uid,'void-vault-ceiling',0,[]);saved=next((r for r in state if r['TemplateId']['Id']==tid),None)
    count=saved['OpenCnt'] if saved else 0;limit=data['VoidValutMaxOpenCount'];bonus=req['CeilingBonusItemTid']
    if bonus:
        candidates=[r for r in choices if r['Item']['Reference']['TemplateId']==bonus]
        if not limit or count<limit or len(candidates)!=1 or keys:raise Reject(8,'Guaranteed reward is not available')
        chosen=candidates[0];next_count=0
    else:
        if limit and count>=limit:raise Reject(9,'Choose the guaranteed reward first')
        chosen=rng.choices(choices,weights=[r['Ratio'] for r in choices],k=1)[0]
        next_count=min(limit,count+1+sum(additions[k] for k in keys)) if limit else 0
    # All deductions and the resulting award share the caller's transaction.
    consume(tx,tid,1)
    for key in keys:
        try:consume(tx,key,1)
        except Reject as exc:raise Reject(6,'Stabilizer not owned') from exc
    reward = grant_package_entry(tx, chosen, rng)
    if saved is None:saved=dict(TemplateId=dict(Id=tid),OpenCnt=0);state.append(saved)
    saved['OpenCnt']=next_count
    write(tx.db,tx.uid,'void-vault-ceiling',0,state)
    return dict(reason=1,items=[reward],BuyCount=next_count)
