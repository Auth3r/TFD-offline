"""Weapon readjustment using this build's weighted pools and lock costs."""
import random
from copy import deepcopy
from runtime_content import rows,by_id
from interaction_inventory import Reject,equipment,consume,currency_material_tables,option_slots
from equipment_rewards import draw_random_option,random_option_count
from gear_growth_schemas import random_option_entry
from interaction_modules import pay_currency

def apply(tx,request,rng=None):
    rng=rng or random.SystemRandom()
    item=equipment(tx,request['EquipmentUid']);definition=by_id('M1EquipmentData')[item['Tid']]
    category,tier=definition['CategoryType'],definition['TierType']
    # These are the weapon and melee readjustment categories. Reactors and
    # T4 perks use separate operations and must not spend weapon resources.
    if category not in (1,2):raise Reject(3,'This equipment does not use weapon readjustment')
    count = random_option_count(definition)
    if not count:raise Reject(3,'Weapon tier has no readjustable random options')
    locked=[r['Value'] for r in request['FixedOptionIndexes']['OptionIndexes']]
    if len(set(locked))!=len(locked) or any(not 0<=i<count for i in locked) or len(locked)>=count:
        raise Reject(3,'Invalid locked option indexes')
    current=next((r for r in tx.read('gear_growth')['RandomOptions'] if r['EquipmentUid']==item['Uid']),None)
    values = option_slots(current)
    if any(i not in values for i in locked):raise Reject(3,'Cannot lock an absent random option')
    level=next((r for r in definition['Lv'] if r['Level']==item['Level']),None)
    group=by_id('M1RandomOptionGroupData').get(((level or {}).get('RandomOptionGroupId') or {}).get('TemplateId'))
    if not group:raise Reject(3,'Weapon level has no random option pool')
    options=by_id('M1ItemOptionData');rolled={i:deepcopy(values[i]) for i in locked}
    used={options[v['Tid']]['BaseStat']['StatTypeEnum'] for v in rolled.values()}
    for i in range(count):
        if i in rolled:continue
        rolled[i] = draw_random_option(group, 'ChangeRate', used, rng)
    cost=next((r for r in rows('M1RandomOptionChangeData',False) if r['Category']==category and r['OptionLockStep']==len(locked)),None)
    tier_cost=next((r['Cost'] for r in (cost or {}).get('CostByTier',[]) if r['Tier']==tier),None)
    if tier_cost is None:raise Reject(3,'No readjustment cost for this weapon')
    tables = currency_material_tables()
    for part in tier_cost:
        table = tables.get(part['ItemType'])
        if table is None:raise Reject(3,'Unsupported readjustment cost')
        row = table.get(part['Id'])
        if row is None:raise Reject(3,'Unknown readjustment cost item')
        tid = row['TemplateId']
        amount=int(part['Amount'])
        if part['ItemType']==1:pay_currency(tx,tid,amount)
        else:consume(tx,tid,amount)
    saved=random_option_entry(item['Uid'], [rolled[i] for i in range(count)])
    growth=tx.read('gear_growth');growth['RandomOptions']=[r for r in growth['RandomOptions'] if r['EquipmentUid']!=item['Uid']]+[saved]
    for i in range(count):
        if i not in locked:
            tx.extra.setdefault('UpdatedRandomOptions',[]).append(dict(EquipmentUid=item['Uid'],Index=i,Tid=dict(Id=rolled[i]['Tid']),StatValue=dict(Value=rolled[i]['StatValue'])))
    return True,[]
