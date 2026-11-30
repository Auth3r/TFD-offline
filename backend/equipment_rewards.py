"""Initialize acquired equipment with its level-specific options and T4 data."""
import random
from copy import deepcopy
from decimal import Decimal
from gear_growth_schemas import random_option_entry
from runtime_content import by_id, by_name
from interaction_inventory import Reject,singleton,scaled
from network_expansion import ticks


def quality_range(quality):
    return next(r for r in singleton('M1T4WeaponDetailMiscData')['QualityRanges'] if r['QualityRangeStart']<=quality<=r['QualityRangeEnd'])


def t4_quality_definition(weapon, range_id):
    details = by_name('M1T4WeaponDetailData', require_lookup=False)
    detail = details[weapon['T4DetailData']['RowName']]
    return next(row for row in detail['QualityRanges'] if row['QualityRange'] == range_id)


def t4_stat_value(definition, points, point_base):
    start, end = Decimal(str(definition['ValueMin'])), Decimal(str(definition['ValueMax']))
    if definition['BenefitType'] != 1:
        start, end = end, start
    return scaled(start + (end - start) * points / point_base)


def t4_options(definition, points, point_base):
    return [dict(Index=index, PointGroup=row['PointGroup'], QualityPoint=points[row['PointGroup']],
                 StatValue=t4_stat_value(row, points[row['PointGroup']], point_base))
            for index, row in enumerate(definition['RandomValues'])]


def roll_t4_options(quality, rule, definition, point_base, rng):
    groups = sorted({row['PointGroup'] for row in definition['RandomValues']})
    total = min(point_base, rule['BasePoints'] + quality - rule['QualityRangeStart'] + 1)
    cuts = [0] + sorted(rng.randint(0, total) for _ in groups[1:]) + [total]
    points = {group: cuts[i + 1] - cuts[i] for i, group in enumerate(groups)}
    return t4_options(definition, points, point_base)


def t4_perk_pool(definition):
    group = by_id('M1T4WeaponSubPerkGroupData')[definition['RandomSubPerkGroupID']['TemplateId']]
    return [row for row in group['Elements'] if row['Rate'] > 0]


def roll_t4_perks(definition, count, rng, fixed=()):
    perks = by_id('M1T4WeaponSubPerkData')
    pool = t4_perk_pool(definition)
    chosen = {row['Index']: deepcopy(row) for row in fixed}
    channels = {perks[row['Tid']]['ChannelID'] for row in chosen.values()}
    for index in range(count):
        if index in chosen:
            continue
        candidates = [row for row in pool if perks[row['SubPerkId']['TemplateId']]['ChannelID'] not in channels]
        if not candidates:
            raise Reject(3, 'Insufficient distinct T4 sub-perks')
        row = rng.choices(candidates, weights=[r['Rate'] for r in candidates], k=1)[0]
        tid = row['SubPerkId']['TemplateId']
        chosen[index] = dict(Index=index, Tid=tid)
        channels.add(perks[tid]['ChannelID'])
    return [chosen[i] for i in range(count)]


def t4_wire_options(options):
    return [dict(row, StatValue=dict(Value=row['StatValue'])) for row in options]


def t4_notice(tx, entry):
    value = deepcopy(entry)
    value['RandomOptions'] = t4_wire_options(value['RandomOptions'])
    for perk in value['SubPerks']:
        perk['Tid'] = dict(Id=perk['Tid'])
    tx.extra.setdefault('T4AdditionalInfo', []).append(value)


def roll_stat_section(sections, rng):
    ranges = []
    lower = 1
    for section in sections:
        upper = section['UpperRange']
        ranges.append((lower, upper, section['Rate']))
        lower = upper + 1
    low, high, _ = rng.choices(ranges, weights=[part[2] for part in ranges], k=1)[0]
    return rng.randint(low, high)


def quality_roll(tx,group_id,rng):
    rule=by_id('M1T4WeaponQualityGroupData')[group_id]
    lower,upper=rule['QualityLimitMin'],rule['QualityLimitMax']
    if rule['T4WeaponQualityReferenceType']==1:
        from weapon_quality import standard_level
        standard=standard_level(tx)
        lower=max(lower,min(upper,standard+rule['LowLimitFromStandardQuality']))
    sections=next(r['StatValueSection'] for r in singleton('M1T4WeaponQualityGroupMiscData')['StatValues'] if r['Id']==rule['T4WeaponQualityStatValueSectionId'])
    ratio = roll_stat_section(sections, rng)
    return min(upper, lower + (upper - lower + 1) * (ratio - 1) // 10000)


def random_option_count(definition):
    category, tier = definition['CategoryType'], definition['TierType']
    counts = next(row['Tier'] for row in singleton('M1BalanceData')['RandomOptionCountInfos'] if row['Category'] == category)
    return counts[tier] if 0 <= tier < len(counts) else 0


def draw_random_option(group, weight_field, used_stats, rng):
    options = by_id('M1ItemOptionData')
    candidates = [row for row in group['Elements'] if row[weight_field] > 0
                  and options[row['OptionId']['TemplateId']]['BaseStat']['StatTypeEnum'] not in used_stats]
    if not candidates:
        raise Reject(3, 'Insufficient distinct random option stats')
    choice = rng.choices(candidates, weights=[row[weight_field] for row in candidates], k=1)[0]
    tid = choice['OptionId']['TemplateId']
    stat = options[tid]['BaseStat']
    low, high = sorted((scaled(stat['StatValueMin']), scaled(stat['StatValueMax'])))
    used_stats.add(stat['StatTypeEnum'])
    return dict(Tid=tid, StatValue=rng.randint(low, high))


def initialize(tx,item,quality_group=None,rng=None):
    rng=rng or random.SystemRandom();tid=item['Tid'];uid=item['Uid'];data=by_id('M1EquipmentData')[tid]
    growth=tx.read('gear_growth');weapon=by_id('M1WeaponData').get(tid)
    is_t4=bool(weapon and weapon['T4DetailData'])
    if not is_t4:
        count = random_option_count(data)
        if count:
            level=next(r for r in data['Lv'] if r['Level']==item['Level']);group=by_id('M1RandomOptionGroupData')[level['RandomOptionGroupId']['TemplateId']]
            used = set()
            values = [draw_random_option(group, 'InitialRate', used, rng) for _ in range(count)]
            growth['RandomOptions'].append(random_option_entry(uid, values))
            tx.extra.setdefault('UpdatedRandomOptions',[]).extend(dict(EquipmentUid=uid,Index=i,Tid=dict(Id=v['Tid']),StatValue=dict(Value=v['StatValue'])) for i,v in enumerate(values))
        return
    # Source-specific groups retain their own limits, offsets and reference type.
    # An ungrouped grant uses the existing account floor, without inventing a roll.
    from weapon_quality import standard_level
    item['Quality']=quality_roll(tx,quality_group,rng) if quality_group else standard_level(tx)
    rule=quality_range(item['Quality']);misc=singleton('M1T4WeaponDetailMiscData')
    definition = t4_quality_definition(weapon, rule['QualityRange'])
    options = roll_t4_options(item['Quality'], rule, definition, misc['PointRatioBase'], rng)
    selected = roll_t4_perks(definition, misc['RandomSubPerkCount'], rng)
    entry=dict(EquipmentUid=uid,RandomOptions=options,SubPerks=selected,RandomOptionRerollCount=0,SubPerkRerollCount=0,GainedTime=ticks())
    growth['T4AdditionalInfo'].append(entry)
    t4_notice(tx, entry)
