"""Daily event allowances and configured reroll discounts from client tables."""
from protocol import utc_ticks as ticks
from datetime import date
from functools import lru_cache
from runtime_content import by_id
from offline_calendar import day_key, eligible_events
from session_state import read,write
from wire_schemas import encode

def cycle(row,now):
    if row['ResetType']==0:return 'once'
    if row['ResetType']!=1:raise ValueError('Unsupported promotion reset type')
    return date.fromordinal(day_key(now) + 1).isoformat()

def used(tx,row,now):
    state=read(tx.db,tx.uid,'event-promotion-use',row['TemplateId'],{})
    return max(0,int(state.get('count',0))) if state.get('cycle')==cycle(row,now) else 0

def infos(tx,now=None):
    now=ticks() if now is None else now
    return [dict(TemplateId=dict(Id=r['TemplateId']),Count=used(tx,r,now))
            for r in eligible_events(tx, 'M1EventPromotionData', now)]

def take_free_reroll(tx,now=None):
    now=ticks() if now is None else now
    for row in eligible_events(tx, 'M1EventPromotionData', now):
        if row['PromotionType']!=1 or row['CountType']!=1:continue
        count=used(tx,row,now)
        if count>=row['Count']:continue
        write(tx.db,tx.uid,'event-promotion-use',row['TemplateId'],dict(cycle=cycle(row,now),count=count+1))
        from network_expansion_schemas import schema
        return [(162,encode(schema('M1EventPromotionCountUpdateNoti'),
            dict(AccountUid=tx.uid,EventId=dict(Id=row['TemplateId']),Count=count+1)))]
    return []

def reroll_cost(tx,items,now=None):
    now=ticks() if now is None else now;discounts={}
    for row in eligible_events(tx, 'M1EventBoostingData', now):
        for boost in row['BoostDataList']:
            if boost['BoostType']!=8 or boost['FieldList']:continue
            if any(c['ContentType']!=0 or c['ConditionList'] for c in boost['ContentList']):continue
            for reward in boost['RewardTypeList']:
                ref=reward['RewardItem'];coefficient=int(reward['Coefficient'])
                if 0<=coefficient<=10000:
                    key=(ref['Type'],ref['Id']);discounts[key]=max(discounts.get(key,0),coefficient)
    return [dict(item,Amount=(int(item['Amount'])*(10000-discounts.get((item['ItemType'],item['Id']),0))+9999)//10000) for item in items]


def boost_conditions(rule):
    fields = [field['TemplateId'] for field in rule['FieldList']] or (None,)
    for content in rule['ContentList']:
        for name in content['ConditionList'] or (None,):
            for field in fields:
                yield content['ContentType'], name, field


@lru_cache(maxsize=64)
def research_targets(event_id):
    """Index configured success conditions by content kind, native row name and map."""
    targets = {}
    for rule in by_id('M1EventBoostingData')[event_id]['BoostDataList']:
        if rule['BoostType'] != 7:
            continue
        rewards = rule['RewardTypeList']
        if len(rewards) != 1 or rewards[0]['RewardItem']['Type'] != 0 or rewards[0]['DropGroupType'] != 0:
            raise ValueError('Unexpected research acceleration reward')
        # Event coefficients are fixed-point seconds (10,000 per second).
        # Research jobs and status use 10,000,000 DateTime ticks per second.
        duration = int(rewards[0]['Coefficient']) * 1000
        if duration < 0:
            raise ValueError('Negative research acceleration')
        for key in boost_conditions(rule):
            if key[1] is None:
                continue
            if key in targets and targets[key] != duration:
                raise ValueError('Conflicting research acceleration for the same content')
            targets[key] = duration
    return targets


def research_clear_ticks(tx, kind, name, map_id, now):
    total = 0
    for event in eligible_events(tx, 'M1EventBoostingData', now):
        targets = research_targets(event['TemplateId'])
        total += targets.get((kind, name, map_id), targets.get((kind, name, None), 0))
    return total
