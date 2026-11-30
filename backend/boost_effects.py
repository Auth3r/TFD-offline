"""Acquired booster timers and earned-reward multipliers from captured groups."""
from fractions import Fraction
from functools import lru_cache
from runtime_content import by_id,by_name,rows
from interaction_inventory import Reject
from network_expansion import ticks,period_active
from wire_schemas import BOOST_EFFECTS,encode,parse


BOOST_EFFECT = BOOST_EFFECTS[0][1][1]


@lru_cache(maxsize=1)
def counted_weapon_groups():
    return frozenset(row['BoostGroupId'] for row in rows('M1BoostItemData')
                     if (row['BuffItemType'], row['TimeType'], row['AdaptType']) == (8, 3, 3))


def activate(tx,tid,count,now=None):
    now=ticks() if now is None else now;data=by_id('M1BoostItemData')[tid]
    values=tx.read('boost_effects')['DataList'];saved=next((r for r in values if r['BoostGroupId']==data['BoostGroupId']),None)
    remaining = 0
    if data['TimeType']==1 and data['AdaptType']==1 and data['RemainSec']>0:
        end=max(now,saved['EndTime'] if saved else now)+data['RemainSec']*count*10000000
        value=data['BoostValue']
    elif data['TimeType']==2 and data['AdaptType']==2:
        # Battle-pass boosts expire with the main pass, not a wall-clock duration
        # and not the independently persisted inversion loadout.
        active=[b for b in rows('M1BattlePassData') if b['Type']==1 and period_active(b['PeriodAdminData'],now)]
        if len(active)!=1:raise Reject(17,'No active battle pass for this booster')
        end=int(by_id('M1PeriodAdminData')[active[0]['PeriodAdminData']['TemplateId']]['EndTime'])
        value=max(data['BoostValue'],saved['BoostValue'] if saved and saved['EndTime']>now else 0)
    elif (data['BuffItemType'], data['TimeType'], data['AdaptType']) == (8, 3, 3):
        end = 0
        value = data['BoostValue']
        remaining = (saved['RemainCount'] if saved else 0) + count * data['GoalCount']
        if not 0 < remaining <= 2**31 - 1:
            raise Reject(3, 'Boost count exceeds the native remaining-count field')
    else:raise Reject(3,'Unknown boost duration or stacking rule')
    if end>=3155378976000000000:raise Reject(3,'Boost duration exceeds native DateTime')
    if saved is None:
        saved=dict(AccountUid=tx.uid,BoostGroupId=data['BoostGroupId']);values.append(saved)
    saved.update(BuffType=data['BuffItemType'],BoostValue=value,EndTime=end,newBoostItemTid=tid,RemainCount=remaining)
    return (154,encode(BOOST_EFFECT,saved))


CURRENCY_BUFF_TYPES = {1: 3, 4: 4}


def active_rates(tx, now):
    groups = {}
    for effect in tx.read('boost_effects')['DataList']:
        if (effect['EndTime'] > now or
                (effect.get('RemainCount', 0) > 0 and effect['BoostGroupId'] in counted_weapon_groups())):
            key = (effect['BuffType'], effect['BoostGroupId'])
            groups[key] = max(groups.get(key, 0), effect['BoostValue'])
    totals = {}
    for (buff_type, _), value in groups.items():
        totals[buff_type] = totals.get(buff_type, 0) + value
    return totals


@lru_cache(maxsize=64)
def event_reward_rates(event_id, *, drop_groups=False):
    from event_promotions import boost_conditions
    # EM1EventBoostType and BuffItemType use different values for these tracks.
    experience_types = {1: 1, 3: 2, 4: 6}
    targets = {}
    for rule in by_id('M1EventBoostingData')[event_id]['BoostDataList']:
        reward_type = rule['BoostType']
        if drop_groups:
            if reward_type != 9:
                continue
        elif reward_type != 0 and reward_type not in experience_types:
            continue
        for reward in rule['RewardTypeList']:
            item = reward['RewardItem']
            if drop_groups:
                if not reward['DropGroupType'] or item['Type'] != 0:
                    continue
                buff = reward['DropGroupType']
            elif reward['DropGroupType'] != 0:
                continue
            elif reward_type == 0:
                ref = item.get('Reference')
                if item['Type'] != 1 or not ref or not ref.get('lookup_verified'):
                    continue
                buff = CURRENCY_BUFF_TYPES.get(ref['TemplateId'])
                if buff is None:
                    continue
            elif item['Type'] == 0:
                buff = experience_types[reward_type]
            else:
                continue
            coefficient = int(reward['Coefficient'])
            if coefficient < 0:
                raise ValueError('Negative event reward rate')
            for kind, name, field in boost_conditions(rule):
                key = (kind, name.casefold() if name is not None else None, field)
                group = targets.setdefault(key, {})
                if buff in group and group[buff] != coefficient:
                    raise ValueError('Conflicting event reward rates for the same target')
                group[buff] = coefficient
    return targets


def event_bonuses(tx, kind, name, map_id, now, *, drop_groups=False):
    from offline_calendar import eligible_events
    rates = {}
    names = name if isinstance(name, tuple) else (name,)
    fields = (None, map_id) if map_id is not None else (None,)
    for event in eligible_events(tx, 'M1EventBoostingData', now):
        if event['Type'] != 1:  # Ordinary Boosting. WorldBoosting has separate activation rules.
            continue
        targets = event_reward_rates(event['TemplateId'], drop_groups=drop_groups)
        if not targets:
            continue
        # A monster drop row can belong to several waves. Credit only rules
        # that give the same bonus for every possible wave, once per event.
        common = None
        for candidate in names:
            matched = {}
            for condition in ((None, candidate.casefold()) if candidate else (None,)):
                for field in fields:
                    matched.update(targets.get((kind, condition, field), {}))
            common = matched if common is None else {k: v for k, v in common.items() if matched.get(k) == v}
            if not common:
                break
        for buff, bonus in (common or {}).items():
            rates[buff] = rates.get(buff, 0) + bonus
    return rates


def combined_rates(tx, bonuses, now=None):
    rates = active_rates(tx, ticks() if now is None else now)
    for buff, bonus in bonuses.items():
        rates[buff] = rates.get(buff, 0) + bonus
    return rates


def settlement_rates(tx, kind, name, map_id, now=None):
    now = ticks() if now is None else now
    return combined_rates(tx, event_bonuses(tx, kind, name, map_id, now), now)


T4_DROP_GROUP = 7
RATE_BASE = 10000
BASE_DROP_FACTOR = RATE_BASE * RATE_BASE


@lru_cache(maxsize=1)
def boosted_weapon_boxes():
    return frozenset(tid for tid, row in by_id('M1RandomBoxData').items() if row['T4BoostAffected'])


@lru_cache(maxsize=1)
def component_drop_options():
    stat = by_name('M1StatData', False)['Stat_EquipmentDropCoefficient']['StatTypeEnum']
    return frozenset(tid for tid, row in by_id('M1ItemOptionData').items()
                     if row['BaseStat']['StatTypeEnum'] == stat and row['BaseStat']['Op'] == 0)


def component_weapon_drop_rate(tx):
    bonus = 0
    inventory = tx.read('equipment_inventory')
    wearing = {r['EquipmentUid'] for r in inventory['WearingList'] if r['EquipmentUid'] > 0}
    if not wearing:
        return bonus
    equipment = by_id('M1EquipmentData')
    components = {r['Uid'] for r in inventory['Equipments'] if r['Uid'] in wearing
                  and equipment.get(r['Tid'], {}).get('CategoryType') in (4, 5, 6, 7)}
    if components:
        options = component_drop_options()
        for row in tx.read('gear_growth')['RandomOptions']:
            if row['EquipmentUid'] in components:
                bonus += sum(option['StatValue'] for option in row['Options'] if option['Tid'] in options)
    return bonus


def spend_weapon_boosts(tx, count):
    if count <= 0:
        return
    for effect in tx.read('boost_effects')['DataList']:
        remaining = effect.get('RemainCount', 0)
        if remaining > 0 and effect['BoostGroupId'] in counted_weapon_groups():
            effect['RemainCount'] = max(0, remaining - count)
            tx.effect_notices.append((154, encode(BOOST_EFFECT, effect)))


def spend_weapon_box_boosts(tx, grants):
    count = sum(row['Count'] for row in grants if row['Type'] == 3 and row['Tid'] in boosted_weapon_boxes())
    spend_weapon_boosts(tx, count)


def current_boost_notice(tx, payload):
    previous = parse(BOOST_EFFECT, payload)
    if previous['BoostGroupId'] in counted_weapon_groups():
        for effect in tx.read('boost_effects')['DataList']:
            if effect['BoostGroupId'] == previous['BoostGroupId']:
                return encode(BOOST_EFFECT, effect)
        return encode(BOOST_EFFECT, dict(previous, EndTime=0, RemainCount=0))
    return payload


def weapon_drop_factor(personal, rotation):
    return (RATE_BASE + personal) * (RATE_BASE + rotation)


def boosted_ratio(base, factor):
    if not 0 <= base <= RATE_BASE:
        raise ValueError('Invalid base drop ratio')
    numerator = min(RATE_BASE * BASE_DROP_FACTOR, base * factor)
    whole, remainder = divmod(numerator, BASE_DROP_FACTOR)
    return Fraction(numerator, BASE_DROP_FACTOR) if remainder else whole


def roll_drop(rng, ratio):
    draw = rng.randrange(RATE_BASE)
    if isinstance(ratio, Fraction):
        whole, remainder = divmod(ratio.numerator, ratio.denominator)
        if draw == whole:
            return rng.randrange(ratio.denominator) < remainder
    return draw < ratio


def weapon_reward_rows(tx, items, kind, name, map_id, now, rates):
    boxes = boosted_weapon_boxes()
    targets = [i for i, row in enumerate(items) if row['Item']['Type'] == 3
               and (row['Item'].get('Reference') or {}).get('TemplateId') in boxes]
    if not targets:
        return items
    rotation = event_bonuses(tx, kind, name, map_id, now, drop_groups=True).get(T4_DROP_GROUP, 0)
    factor = weapon_drop_factor(rates.get(8, 0) + component_weapon_drop_rate(tx), rotation)
    if factor == BASE_DROP_FACTOR:
        return items
    result = list(items)
    for i in targets:
        result[i] = dict(items[i], Ratio=boosted_ratio(items[i]['Ratio'], factor))
    return result


def rate(tx, buff_type, now=None):
    return active_rates(tx, ticks() if now is None else now).get(buff_type, 0)


def earned(tx, amount, buff_type, now=None, *, rates=None):
    bonus = rate(tx, buff_type, now) if rates is None else rates.get(buff_type, 0)
    return int(amount) * (10000 + bonus) // 10000


def currency_amount(tx, kind, tid, amount, now=None, *, rates=None):
    if kind == 1 and tid in CURRENCY_BUFF_TYPES:
        return earned(tx, amount, CURRENCY_BUFF_TYPES[tid], now, rates=rates)
    return amount


def boosted_rewards(tx, definition, *, rates=None):
    """Use one snapshot of the account's active groups for this reward."""
    if rates is None:
        rates = active_rates(tx, ticks())
    reward = dict(definition)
    for field, buff_type in (('CharacterExp', 1), ('ProficiencyExp', 2), ('SeasonExp', 5), ('EigenfactorExp', 6)):
        reward[field] = earned(tx, definition[field], buff_type, rates=rates)
    coin = definition['Currency']
    reward['Currency'] = dict(coin, Amount=currency_amount(tx, 1, coin['Type'], int(coin['Amount']), rates=rates))
    return reward
