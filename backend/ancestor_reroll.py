"""Account-scoped ancestor module nomination, confirmation and cost reset."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
import random
from runtime_content import rows,by_id
from interaction_inventory import Reject,consume,singleton,scaled,currency_material_tables
from equipment_rewards import roll_stat_section
from session_state import read,write
from support_items import rune_by_uid

FEATURE='ancestor-option-nomination'


def payment(tx,items):
    tables = currency_material_tables()
    amounts=Counter()
    for item in items:
        kind = item['ItemType']
        row = tables.get(kind, {}).get(item['Id'])
        amount = int(item['Amount'])
        if row is None or amount < 0:raise Reject(3,'Invalid ancestor material definition')
        amounts[kind, row['TemplateId']] += amount
    for (kind,tid),amount in amounts.items():
        if amount==0:continue
        if kind==3:consume(tx,tid,amount)
        else:
            try:tx.currency(tid,-amount)
            except ValueError as exc:raise Reject(5,'Insufficient ancestor reroll currency') from exc


@lru_cache(maxsize=1)
def sections():
    return {r['ItemOption']['TemplateId']:r['Sections'] for r in rows('M1AncestorOptionTierSectionData',False)}


def option_value(data, value_sections, rng):
    ratio = roll_stat_section(value_sections, rng)
    # The captured tier table describes both positive and negative benefits.
    # Select the tier before sampling its valid decimal steps.
    tier=1 if ratio<=4000 else 2 if ratio<=8000 else 3 if ratio<=9500 else 4
    interval=next(v for v in sections()[data['TemplateId']] if v['ItemOptionTierType']==tier)
    step=10**max(0,4-data['BaseStat']['DecimalPlaces'])
    lo,hi=sorted((scaled(interval['StatValueMin']),scaled(interval['StatValueMax'])))
    return rng.randint((lo+step-1)//step,hi//step)*step


def reward_sections(definition):
    count = definition.get('AncestorRuneOptionRewardCount', 0)
    if not count:
        return ()
    ref = definition['AncestorRuneOptionTierGroup']['Reference']
    group = by_id('M1StatValueSectionGroup')[ref['TemplateId']]
    sections = [group['StatValueSection']]
    if group['SectionCount'] == 2:
        sections.append(group['StatValueSection2'])
    if len(sections) != group['SectionCount'] or not all(sections):
        raise ValueError('Invalid ancestor reward section group')
    return tuple(section for section in sections for _ in range(count))


def roll_options(tid, fixed_sections, rng):
    slots = singleton('M1AncestorRuneMiscData')['OptionSlotSection']
    kind = rng.choices(slots, weights=[slot['Rate'] for slot in slots], k=1)[0]['Kind']
    advantages = list(range(kind // 10))
    indices = advantages + list(range(11, 11 + kind % 10))
    if len(fixed_sections) > len(advantages):
        raise ValueError('More guaranteed ancestor options than advantage slots')
    fixed_slots = dict(zip(rng.sample(advantages, len(fixed_sections)), fixed_sections))
    standard = by_id('M1StatValueSectionGroup')[1]['StatValueSection']
    detail = by_id('M1AncestorRuneData')[tid]['AncestorDetail']
    groups = by_id('M1AncestorRuneOptionGroupData')
    items = by_id('M1ItemOptionData')
    options = []
    used = set()
    for index in indices:
        ref = detail['AdvantageOptionGroup' if index < 10 else 'PaneltyOptionGroup']
        candidates = [part for part in groups[ref['TemplateId']]['Options'] if part['Rate'] > 0
                      and items[part['OptionId']['TemplateId']]['BaseStat']['StatTypeEnum'] not in used]
        if not candidates:
            raise Reject(3, 'Ancestor option pool is exhausted')
        choice = rng.choices(candidates, weights=[part['Rate'] for part in candidates], k=1)[0]
        data = items[choice['OptionId']['TemplateId']]
        used.add(data['BaseStat']['StatTypeEnum'])
        # The client applies the slot-kind multiplier to this base value.
        value = option_value(data, fixed_slots.get(index, standard), rng)
        options.append(dict(Index=index, Tid=data['TemplateId'], StatValue=value))
    return kind, options


def wire_options(options):
    return [dict(SlotType=o['Index'], Tid=dict(Id=o['Tid']), StatValue=dict(Value=o['StatValue'])) for o in options]


def apply(tx,proc,req,rng=None):
    rng=rng or random.SystemRandom();box=req['Rune'];inv=tx.read('support_inventory')
    group, item = rune_by_uid(inv,box['Uid'])
    if box['Type']!=4 or group is None or group['Tid'] not in by_id('M1AncestorRuneData') or item['WareHouseType']!=0:
        raise Reject(3,'Ancestor module is not owned in the backpack')
    tid=group['Tid'];uid=item['Uid'];rules=singleton('M1AncestorRuneMiscData')
    meta=next((r for r in inv['AncestorRuneInfos'] if r['RuneUid']==uid),None)
    options=next((r for r in inv['AncestorRuneOptionInfos'] if r['RuneUid']==uid),None)
    if meta is None or options is None:raise Reject(3,'Ancestor module information is missing')
    pending=read(tx.db,tx.uid,FEATURE,uid,None)
    if proc==4001:
        if pending is None:raise Reject(3,'No ancestor option nomination to confirm')
        if req['Change']:
            meta['SlotsKind']=pending['NominatedSlotsKind']
            options['Options']=[dict(Index=o['SlotType'],Tid=o['Tid']['Id'],StatValue=o['StatValue']['Value']) for o in pending['NominatedSlotOptions']]
            tx.extra.setdefault('AncestorRuneInfos',[]).append(deepcopy(meta))
            tx.extra.setdefault('AncestorRuneOptionInfos',[]).append(dict(RuneUid=uid,Options=deepcopy(pending['NominatedSlotOptions'])))
        write(tx.db,tx.uid,FEATURE,uid,None)
        return True,[]
    if pending is not None:
        if proc==4000:return pending,[]
        raise Reject(3,'Confirm the pending ancestor options before resetting the cost')
    if proc==4002:
        if meta['RerollCount']==0:return True,[]
        payment(tx,rules['RerollCountReset']);meta['RerollCount']=0
        tx.extra.setdefault('AncestorRuneInfos',[]).append(deepcopy(meta))
        return True,[]
    fixed=req['OptionTierFixItems']['requiredItems'];fixrules=rules['AncestorRuneOptionTierFix']
    allowed={v['RequiredItem']['Id']:v for v in fixrules['Detail']};total=0;fixgroup=None
    if len({v['Id'] for v in fixed})!=len(fixed):raise Reject(3,'Duplicate ancestor tier-fix item')
    for v in fixed:
        definition=allowed.get(v['Id'])
        if not definition or v['ItemType']!=definition['RequiredItem']['ItemType'] or not 0<int(v['Amount'])<=definition['MaxOptionTierFixCount']:
            raise Reject(3,'Invalid ancestor tier-fix item/count')
        total+=int(v['Amount']);fixgroup=by_id('M1StatValueSectionGroup')[definition['RerollTierFixItemStatValueSection']['Reference']['TemplateId']]
    if total>fixrules['MaxOptionTierFixSum']:raise Reject(3,'Too many ancestor tier-fix items')
    # Pinned UI 144b22c30 looks up the exact count, then falls back to the last
    # row. Do not extrapolate the visible sequence beyond the table.
    cost=next((r for r in rules['RerollCost'] if r['RerollCount']==meta['RerollCount']),rules['RerollCost'][-1])
    from event_promotions import take_free_reroll,reroll_cost
    notices=take_free_reroll(tx)
    payment(tx,([] if notices else reroll_cost(tx,cost['Item']))+fixed)
    fixed_sections = (fixgroup['StatValueSection'],) if fixgroup else ()
    kind, options = roll_options(tid, fixed_sections, rng)
    chosen = wire_options(options)
    result=dict(Result=1,NominatedSlotsKind=kind,NominatedSlotOptions=chosen)
    meta['RerollCount']+=1;tx.extra.setdefault('AncestorRuneInfos',[]).append(deepcopy(meta))
    write(tx.db,tx.uid,FEATURE,uid,result)
    return result,notices
