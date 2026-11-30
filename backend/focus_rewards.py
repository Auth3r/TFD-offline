"""Persistent target-reward pity, applied inside existing reward receipts.

The local rule uses the captured correction factor (0.25): a failed eligible
roll adds chance-in-percent * correction to the native 0..100 progress bar.
Natural acquisition and a guaranteed award both reset the selected target.
"""
from decimal import Decimal
from interaction_inventory import singleton
from wire_schemas import encode


# Exact native dispatcher: 0xc1f -> 144df7600 (complete),
# 0xc20 -> 144df86a0 (progress). These are not in the old observed-RPC asset.
COMPLETE=[('AccountUid','i64'),('ItemTid','raw32')]
PROGRESS=COMPLETE+[('Value','float'),('Reason','i32')]


def add_chance(chances,tid,probability):
    p=max(0.0,min(1.0,float(probability)))
    chances[tid]=1-(1-chances.get(tid,0))*(1-p)


def settle(tx,chances,acquired,*,grant=None):
    if not chances:return []
    goals=tx.read('focus_goals')['FocusGoalInfoList']
    if not goals:return []
    factor=Decimal(str(singleton('M1BalanceData')['FocusGoalItemCorrectionValue']))
    bonus=[]
    give = grant or tx.grant
    for goal in goals:
        tid=goal['ItemTid'];probability=chances.get(tid,0)
        if probability<=0:continue
        natural=tid in acquired
        value=Decimal(0) if natural else Decimal(str(goal['Value']))+Decimal(str(probability))*100*factor
        if value>=100:
            give(3,tid,1);bonus.append(tid);goal['Value']=0.0
            tx.effect_notices.append((3103,encode(COMPLETE,dict(AccountUid=tx.uid,ItemTid=tid))))
        else:
            goal['Value']=float(value)
            tx.effect_notices.append((3104,encode(PROGRESS,dict(AccountUid=tx.uid,ItemTid=tid,Value=goal['Value'],Reason=2 if natural else 1))))
    return bonus


def mission_chances(items):
    result={}
    for row in items:
        item=row['Item'];ref=item.get('Reference')
        if item['Type']==3 and ref:add_chance(result,ref['TemplateId'],row['Ratio']/10000)
    return result


def add_weighted_group(chances, ratio, elements):
    total = sum(row['Ratio'] for row in elements)
    if not total:
        return
    group = {}
    for row in elements:
        item = row['Item']
        ref = item.get('Reference')
        if not row.get('NoDrop') and item['Type'] == 3 and ref:
            tid = ref['TemplateId']
            group[tid] = group.get(tid, 0) + ratio / 10000 * row['Ratio'] / total
    for tid, probability in group.items():
        add_chance(chances, tid, probability)


def monster_chances(drop_tids):
    from monster_loot import configs
    result = {}
    for group in configs(drop_tids) if drop_tids else []:
        add_weighted_group(result, group['Ratio'], group['Elements'])
    return result
