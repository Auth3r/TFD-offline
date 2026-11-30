"""Ordinary monster rewards selected from the native client's resolved drop rows.

The native manager already resolves field, mission, elite, boss and part rules.
Keep those row IDs; roll only DropItemElementList here. Instant-use drops remain
native. Issued objects do not enter the account until pickup is committed.
"""
from collections import defaultdict
from functools import lru_cache
from runtime_content import by_id, transient_by_id


@lru_cache(maxsize=1)
def catalog():
    groups=transient_by_id('M1DropGroupData');result={}
    for tid,drop in transient_by_id('M1DropItem').items():
        config=[]
        for outer in drop['DropItemElementList']:
            group=groups[outer['DropGroupId']['TemplateId']]
            elements=group['DropGroupElementList']
            if not 0<=outer['Ratio']<=10000:raise ValueError('Invalid monster drop probability')
            if not elements or sum(e['Ratio'] for e in elements)<=0:continue
            for e in elements:
                if e['Ratio']<0 or int(e['Ratio'])!=e['Ratio'] or not 0<=e['ValueMin']<=e['ValueMax']<=2147483647:
                    raise ValueError('Invalid monster drop range')
                if not e['NoDrop']:
                    item=e['Item'];ref=item['Reference']
                    if item['Type'] not in (1,2,3,4) or not ref or not ref.get('lookup_verified'):
                        raise ValueError('Unresolved monster drop item')
            quality=group.get('T4WeaponQualityGroup')
            config.append(dict(Ratio=int(outer['Ratio']),Elements=elements,
                QualityGroup=quality['TemplateId'] if quality else None, DropGroupType=group['DropGroupType']))
        result[tid]=config
    return result


@lru_cache(maxsize=1)
def level_rules():
    all_rules=defaultdict(set);spawns={}
    origins = defaultdict(set)
    for table,field in (('M1MonsterSpawnGroupData','MonsterDropInfoList'),
            ('M1MissionTaskSubData','MonsterDropInfoList'),('M1MissionWaveData','DropItems'),
            ('M1MissionVoidErosionData','DropItems'),('M1IncursionSetData','DropRewards')):
        for row in transient_by_id(table).values():
            local=defaultdict(set)
            for rule in row.get(field,[]):
                ref=rule['DropItem']['Reference']
                if not ref:continue
                value=(rule['MonsterCategory'],rule['MonsterSubType'],rule['DropEquipLevelRangeMin'],rule['DropEquipLevelRangeMax'])
                all_rules[ref['TemplateId']].add(value);local[ref['TemplateId']].add(value)
                origins[ref['TemplateId']].add(table)
            if table=='M1MonsterSpawnGroupData':spawns[row['TemplateId']]=dict(local)
    return dict(all_rules), spawns, origins


def kill_content(drop_tids, context):
    from instance_catalog import instance_from_context, wave_drop_sources
    if not context or not drop_tids:
        return None
    instance = instance_from_context(context)
    origins = level_rules()[2]
    if any(tid not in origins for tid in drop_tids):
        return None
    sources = set().union(*(origins[tid] for tid in drop_tids))
    if not instance:
        sub = context.get('map_sub_data') or {}
        map_id = context.get('map_template_id')
        if (sources == {'M1MissionTaskSubData'} and sub.get('Type') == 0 and sub.get('Id') == 0
                and by_id('M1MapData').get(map_id, {}).get('Type') == 1):
            return 6, map_id
        return None
    if sources == {'M1MissionWaveData'} and instance['table'] == 'M1WorldMissionData':
        if wave_drop_sources(instance['id']).keys() >= set(drop_tids):
            return 7, instance['map_id']
    if sources == {'M1MissionVoidErosionData'} and instance['table'] == 'M1VoidErosionData':
        if erosion_drop_ids(instance['row']['MissionId']['TemplateId']).issuperset(drop_tids):
            return 9, instance['map_id']
    if sources == {'M1MissionTaskSubData'} and instance['table'] != 'M1WorldMissionData':
        return 6, instance['map_id']
    return None


@lru_cache(maxsize=64)
def erosion_drop_ids(mission):
    return frozenset(ref['TemplateId'] for row in by_id('M1MissionVoidErosionData').values()
                     if row['MissionId']['TemplateId'] == mission for drop in row['DropItems']
                     if (ref := drop['DropItem']['Reference']) and ref['lookup_verified'])


@lru_cache(maxsize=1)
def boss_rules():
    def drop_rule(row):
        ref = row['DropItemIdBossKill']['Reference']
        if ref and not ref.get('lookup_verified'):
            raise ValueError('Unresolved boss kill drop')
        return (ref['TemplateId'] if ref else None, row['DropEquipLevelRangeMin'], row['DropEquipLevelRangeMax'])

    result = {}
    for tid, boss in transient_by_id('M1BossMonsterData').items():
        levels = {row['StandardLv']: drop_rule(row) for row in boss.get('LvDrop', [])}
        tiers = [(row['RiskCostMin'], row['RiskCostMax'], drop_rule(row)) for row in boss.get('RiskModeDrop', [])]
        result[tid] = levels, tiers
    return result


def boss_world_risk(monster_tid, context):
    rules = boss_rules().get(monster_tid)
    if not rules or not rules[1]:
        return None
    from risk_loadouts import risk_definition, world_risk_cost
    sub = (context or {}).get('map_sub_data', {})
    battle = by_id('M1VoidBattleData').get(sub.get('Id')) if sub.get('Type') == 1 else None
    info = battle['VoidBattleInfos'] if battle else None
    if not info or info['FieldId']['TemplateId'] != context['map_template_id'] or info['MonsterId']['TemplateId'] != monster_tid:
        raise ValueError('Risk boss does not belong to the active battle')
    definition = risk_definition(battle)
    if definition is None:
        return None
    return world_risk_cost(definition, context)


def boss_kill_rule(monster_tid, level, *, risk_cost=None):
    rules = boss_rules().get(monster_tid)
    if rules is None:
        raise ValueError('Unknown boss drop template')
    levels, tiers = rules
    if level not in levels:
        raise ValueError('Boss drop level is not configured')
    if risk_cost is not None:
        matches = [rule for low, high, rule in tiers if low <= risk_cost <= high]
        if len(matches) != 1:
            raise ValueError('No unique boss drop tier for this risk cost')
        return matches[0]
    return levels[level]


def equipment_level(tid,monster_level,drop_tid,category,subtypes,spawn_tid,rng,monster_tid=0,boss_kill=False,*,risk_cost=None):
    levels=sorted(v['Level'] for v in by_id('M1EquipmentData')[tid]['Lv'])
    if boss_kill:
        selected,low,high=boss_kill_rule(monster_tid,monster_level,risk_cost=risk_cost)
        if selected!=drop_tid:raise ValueError('Boss equipment rule mismatch')
        target=rng.randint(max(levels[0],min(levels[-1],monster_level+low)),
                           max(levels[0],min(levels[-1],monster_level+high)))
        return min(levels,key=lambda v:abs(v-target))
    all_rules,spawns,_=level_rules()
    rules=spawns.get(spawn_tid,{}).get(drop_tid) or all_rules.get(drop_tid,set())
    matches=[v for v in rules if v[0]==category and (v[1]==0 or v[1] in subtypes)]
    # Difficulty-specific values are offsets (e.g. level 130 plus -30).
    # A row reused by several missions can have multiple ranges. Restrict to
    # the native monster's category/subtype and a legal equipment-level range.
    ranges=sorted({(max(levels[0],min(levels[-1],monster_level+v[2])),
                    max(levels[0],min(levels[-1],monster_level+v[3]))) for v in matches})
    if len(ranges)==1:target=rng.randint(*ranges[0])
    else:target=monster_level
    return min(levels,key=lambda v:abs(v-target))


def configs(drop_tids):
    if not isinstance(drop_tids,list) or not 1<=len(drop_tids)<=64 or any(type(t) is not int for t in drop_tids):
        raise ValueError('Invalid native monster drop rows')
    data=catalog();result=[]
    for tid in drop_tids:
        if tid not in data:raise ValueError('Unknown native monster drop row')
        result.extend(dict(group,DropTid=tid) for group in data[tid])
    return result
