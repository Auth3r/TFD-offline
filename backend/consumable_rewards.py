"""Expand immediate bundles/packages at acquisition instead of storing wrappers."""
from collections import Counter
import random
from runtime_content import by_id
from interaction_inventory import Reject


def grant_reward(tx,ref,count,level=0,enchant=0,quality_group=None,*,grant=None):
    if not ref.get('Reference') or not ref['Reference'].get('lookup_verified'):
        raise Reject(3,'Unresolved consumable reward')
    give = grant or tx.grant
    give(ref['Type'],ref['Reference']['TemplateId'],count,level,quality_group=quality_group,enchant=enchant)


def grant_selection(tx, selection, unit, count):
    totals = Counter()
    quality = (selection.get('T4WeaponQualityGroup') or {}).get('TemplateId')
    for part in unit['Items']:
        item = part['RewardItem']
        amount = part['Count'] * count
        grant_reward(tx, item, amount, part['Level'], part['EnchantLevel'], quality)
        totals[item['Type'], item['Reference']['TemplateId']] += amount
    return totals


def package_choices(group):
    elements = by_id('M1PackageGroupData')[group['TemplateId']]['PackageGroupElementList']
    return [row for row in elements if row['Ratio'] > 0]


def grant_package_entry(tx, entry, rng, *, quality_group=None):
    item = entry['Item']
    amount = rng.randint(entry['ValueMin'], entry['ValueMax'])
    level = rng.randint(entry['LevelMin'], entry['LevelMax'])
    return tx.grant_with_receipt(item['Type'], item['Reference']['TemplateId'], amount, level,
                                 quality_group=quality_group)


def package_rewards(tid,count,rng=None):
    rng=rng or random.SystemRandom()
    data=by_id('M1RandomBoxData')[tid];ref=data['RedeemItem']['Reference']
    if data['RedeemItem']['Type']!=2 or not ref:raise Reject(3,'Missing random-box package')
    group=by_id('M1PackageItemData')[ref['TemplateId']]['DefaultPackageGroupId']
    choices=package_choices(group)
    if not choices or not 0<count<=100000:raise Reject(3,'Invalid random-box draw count')
    weights = [row['Ratio'] for row in choices]
    awards=Counter()
    for _ in range(count):
        p=rng.choices(choices,weights=weights,k=1)[0]
        ref=p['Item'];t=ref['Reference']['TemplateId'];level=rng.randint(p['LevelMin'],p['LevelMax'])
        awards[ref['Type'],t,level]+=rng.randint(p['ValueMin'],p['ValueMax'])
    return awards


def immediate(tx,tid,count,*,ancestor_sections=(),grant=None):
    """True means the wrapper has been applied completely in this transaction."""
    if tid in by_id('M1BoostItemData'):
        from boost_effects import activate
        tx.effect_notices.append(activate(tx,tid,count));return True
    expansion=by_id('M1SlotExpansionItemData').get(tid)
    if expansion:
        from session_inventory import expand_slot
        tx.effect_notices.append(expand_slot(tx,expansion,count));return True
    return grant_package(tx, tid, count, ancestor_sections=ancestor_sections, grant=grant)


def grant_package(tx, tid, count, rng=None, *, ancestor_sections=(), grant=None):
    bunch = by_id('M1BunchItemData').get(tid)
    box = by_id('M1RandomBoxData').get(tid) if not bunch else None
    if not bunch and not box:return False
    path=getattr(tx,'_reward_path',[])
    if tid in path or len(path)>=16:raise Reject(3,'Cyclic consumable package')
    tx._reward_path=path+[tid]
    give = grant or tx.grant
    try:
        if bunch:
            for p in bunch['SubItemList']:
                grant_reward(tx,p['Item'],p['Amount']*count,p['Level'],p['EnchantLevel'],grant=give)
        else:
            from ancestor_reroll import reward_sections
            sections = ancestor_sections or reward_sections(box)
            quality = (box.get('T4WeaponQualityGroup') or {}).get('TemplateId')
            for (kind, template, level), amount in package_rewards(tid, count, rng).items():
                if amount:
                    give(kind, template, amount, level, quality_group=quality, ancestor_sections=sections)
        return True
    finally:tx._reward_path=path
