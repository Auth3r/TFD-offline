"""Exact-build instance lookup and entry gates; no invented maps or party members."""
from datetime import datetime,timezone
from functools import cached_property, lru_cache
import re
import time

from runtime_content import rows,by_id,by_name
from inventory_transactions import InventoryTransaction
from gameplay_catalog import descendant_allowed, quest_names
from quest_catalog import completed_quest_ids, quest_info_by_id
from storage import selected_player

TABLES={
    1:('M1VoidBattleData','M1CharacterVoidBattleData'),
    2:('M1WorldMissionData',),3:('M1InstanceDungeonData','M1CharacterDungeonData'),
    4:('M1InvasionDungeonData',),5:('M1VoidVesselData',),6:('M1VoidErosionData',),
    7:('M1ExploreRegionData',),8:('M1CrackTraceData',),9:('M1ClashModeData',),
    10:('M1MegaDungeonData',),11:('M1BountyHuntData',),13:('M1TrialModeData',),
    14:('M1DynamicOperationData',),
}


class EntryRejected(ValueError):
    def __init__(self,reason,detail):
        super().__init__(detail);self.reason=reason


@lru_cache(maxsize=1)
def entries():
    result={}
    maps=by_id('M1MapData')
    for kind,tables in TABLES.items():
        for table in tables:
            for source in rows(table):
                v=source.get('VoidBattleInfos',source)
                mapref=v.get('FieldId') if table=='M1VoidBattleData' else source.get('MapId')
                if not mapref or mapref['TemplateId'] not in maps:continue
                mid=mapref['TemplateId'];m=maps[mid]
                # The cinematic placeholder has no playable instance mission.
                if not any(s['Type']==kind for s in m['SubData']):continue
                key=(kind,source['TemplateId'])
                if key in result:raise ValueError(f'Ambiguous instance {key}')
                result[key]=dict(table=table,row=source,map=m,type=kind,id=source['TemplateId'],
                    map_id=mid,difficulty=v.get('Difficulty',0))
    return result


def lookup(sub,map_id):
    entry=entries().get((sub['Type'],sub['Id']))
    if entry is None or entry['map_id']!=map_id:
        raise EntryRejected(4,'Instance/map identifiers do not match the client table')
    if sub['BattleZoneId']!=0:
        raise EntryRejected(4,'An instance request cannot select a public-field battle zone')
    if sub['FieldDifficulty'] not in (0,entry['difficulty']):
        raise EntryRejected(4,'Instance difficulty does not match its definition')
    return entry


def instance_from_context(context):
    sub = (context or {}).get('map_sub_data')
    if not isinstance(sub, dict) or 'Id' not in sub or 'Type' not in sub:
        return None
    try:
        return lookup({'BattleZoneId': 0, 'FieldDifficulty': 0, **sub}, context.get('map_template_id'))
    except EntryRejected:
        return None


@lru_cache(maxsize=1)
def wave_missions():
    """Index only existing wave rows up to each configured last wave."""
    families = {}
    missions = by_id('M1MissionData')
    wave_modes = {5: 'WN_ContinuousSurvival', 6: 'G1_Wavedefense', 7: 'WN_VoidExperiment'}
    for (kind, tid), entry in entries().items():
        if kind != 2 or not entry['row']['IsAccessible'] or tid not in missions:
            continue
        mission = missions[tid]
        mode = wave_modes.get(mission['MissionCategory'])
        if mode is None:
            continue
        region = mission['RowName'].partition('_')[0]
        # The CorrodedLand map's native English label and wave rows use Hagios.
        if region == 'CorrodedLand':
            region = 'Hagios'
        key = (f'{region}_{mode}'.casefold(), entry['difficulty'])
        if key in families:
            raise ValueError(f'Ambiguous special operation family: {key}')
        families[key] = tid

    terminals = by_name('M1QuestParamGroupData', False)['MissionWaveGroup_LastWave']['Ids']
    waves = by_name('M1MissionWaveData')
    owners = {}
    for name in terminals:
        match = re.fullmatch(r'(.+)_([0-9]+)(_Hard)?', name)
        if match is None:
            continue
        prefix, number, suffix = match.groups()
        difficulty = 2 if suffix or prefix.endswith('_Hard') else 1
        mission_id = families.get((prefix.removesuffix('_Hard').casefold(), difficulty))
        if mission_id is None:
            continue
        if name not in waves:
            raise ValueError(f'Missing configured final wave: {name}')
        for index in range(1, int(number) + 1):
            row_name = f"{prefix}_{index:0{len(number)}d}{suffix or ''}"
            wave = waves.get(row_name)
            if wave is None:
                continue
            wave_id = wave['TemplateId']
            if wave_id in owners:
                raise ValueError(f'Ambiguous special operation wave: {row_name}')
            owners[wave_id] = mission_id
    return owners


@lru_cache(maxsize=32)
def wave_drop_sources(mission_id):
    waves = by_id('M1MissionWaveData')
    sources = {}
    for tid, owner in wave_missions().items():
        if owner != mission_id:
            continue
        row = waves[tid]
        for drop in row['DropItems']:
            ref = drop['DropItem']['Reference']
            if ref and ref['lookup_verified']:
                sources.setdefault(ref['TemplateId'], set()).add(row['RowName'])
    return sources


@lru_cache(maxsize=32)
def wave_drop_ids(mission_id):
    return frozenset(wave_drop_sources(mission_id))


def npc_service(entry):
    kind=entry['type'];d=entry['difficulty'];r=entry['row']
    if entry['table'] in ('M1CharacterDungeonData','M1CharacterVoidBattleData'):return 38,r['RowName']
    if kind==1:return {1:18,2:19,3:47,4:60}.get(d,0),''
    if kind==2:return {1:21,2:22}.get(d,0),''
    if kind==3:return {1:34,2:35}.get(d,0),''
    if kind==5:return 44,r['RowName']
    if kind==6:return 49,{1:'Normal',2:'Challenge'}.get(d,'')
    if kind==7:return 52,entry['map']['RowName']
    if kind==8:return 78,'TheFortress_F_D1_Crack'
    if kind==9:return 82,''
    if kind==10:return 86,{1:'Normal',2:'Hard',3:'Conquest'}.get(d,'')
    if kind==11:return 83,''
    if kind==13:return 87,''
    if kind==14:return 92,''
    return 0,''


def entry_quest_state(tx):
    acquired = quest_info_by_id(tx.read('quest_info'))
    return acquired, set(completed_quest_ids(acquired.values()))


def require_npc_service(service, value, questrows, completed):
    qnames = quest_names()
    for gate in rows('M1NpcServiceUnlockData', False):
        if gate['ServiceType']!=service or gate['ServiceValue']!=value:continue
        for c in gate['UnlockConditions']:
            if c['Type']==0:continue
            if c['Type']==1:allowed=all(qnames.get(n) in completed for n in c['Values'])
            elif c['Type']==2:allowed=all(qnames.get(n) in questrows for n in c['Values'])
            elif c['Type']==4:allowed=all(qnames.get(n) not in completed for n in c['Values'])
            else:raise EntryRejected(14,'NPC prerequisite evaluator unavailable')
            if not allowed:raise EntryRejected(2,f'NPC service {service}/{value} prerequisite is not complete: {c["Values"]}')


class EntryEligibility:
    """Account state shared by the entries checked within one request."""
    def __init__(self, db, uid, now=None):
        self.tx = InventoryTransaction(db, uid)
        self.now = time.time() if now is None else now
        self.quests, self.completed = entry_quest_state(self.tx)
        self.selected = selected_player(db, uid)

    @cached_property
    def mastery_level(self):
        row = self.tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?', (self.tx.uid,)).fetchone()
        return row[0] if row is not None else None

    def validate(self, entry, private, members):
        r = entry['row']
        now, selected = self.now, self.selected
        questrows, completed = self.quests, self.completed
        qnames = quest_names()
        if selected is None:raise EntryRejected(13,'No selected descendant')
        if r.get('IsAccessible') is False:raise EntryRejected(32,'Instance is disabled in this client build')
        from local_settings import INSTANCE_CALENDAR_ENABLED
        if INSTANCE_CALENDAR_ENABLED:
            ticks=int(now*10_000_000)+621355968000000000
            if int(r.get('StartTime',0))>ticks or (int(r.get('EndTime',0)) and ticks>=int(r['EndTime'])):
                raise EntryRejected(11,'Instance is outside its opening period')
            if r.get('OpenDayOfWeeks') and (datetime.fromtimestamp(now,timezone.utc).weekday()+1)%7 not in r['OpenDayOfWeeks']:
                raise EntryRejected(11,'Instance is not open on this server day')
            if entry['type'] == 6:
                from instance_rotation import erosion_tid
                if erosion_tid(entry['id'], ticks) != entry['id']:
                    raise EntryRejected(11, 'Void Erosion stage is outside the current rotation')
            elif entry['type'] == 13:
                from instance_rotation import trial_rotation
                steps, _ = trial_rotation(ticks)
                if not any(step['TrialModeTid']['Id'] == entry['id'] for step in steps):
                    raise EntryRejected(11, 'Trial is outside the current rotation')
        if not descendant_allowed(r, selected['template_id']):
            raise EntryRejected(28, 'Selected descendant is not eligible')
        private_only=r.get('OnlyPrivateMatching',False)
        if entry['type']==6:
            misc=rows('M1VoidErosionMiscData',False)[0]
            private_only=private_only or any(v['TemplateId']==entry['id'] for key in ('OnlyPrivateMatchingVoidErosionIds','ChallengeOnlyPrivateMatchingVoidErosionIds') for v in misc[key])
        if private_only and not private:raise EntryRejected(4,'This instance only permits private entry')
        min_members=r.get('MinMembers',r.get('BossInfo',{}).get('MinMembers',1))
        if members<min_members:raise EntryRejected(20,'Not enough party members for this instance')
        matchref=r.get('MatchmakingDataId')
        if matchref:
            rule=by_name('M1MatchmakingData', False).get(matchref['RowName'])
            if rule is None:raise EntryRejected(14,'Matching rule missing')
            counts=rule['PrivateMatchingPlayerCount' if private else 'PublicMatchingPlayerCount']
            # Both local buttons enter a Standalone world. A solo-capable native
            # private variant also works when reached through the public button.
            local_solo=members==1 and 1 in rule['PrivateMatchingPlayerCount']
            if members not in counts and not local_solo:
                raise EntryRejected(34 if private else 33,'Party size is not allowed for this entry mode')
        if r.get('bStandalone') and members!=1:raise EntryRejected(17,'Story instance is single-player only')
        questref=r.get('QuestId')
        if questref:
            allowed={questref['TemplateId']}|{x['TemplateId'] for x in r.get('AllowedQuests',[])}
            if not allowed.intersection(questrows):raise EntryRejected(2,'Story quest is not acquired')
        for c in r.get('UnlockConditions',[]):
            p=c['Params'];kind=c['Type']
            if kind==0 and len(p)==2 and p[1].isdigit():
                q=questrows.get(qnames.get(p[0]),{})
                allowed=q.get('CompleteState')==2 and max(1,q.get('PlayCount',0))>=int(p[1])
            elif kind==2 and len(p)==1:
                mastery=next((m for m in by_id('M1MasteryLevelData').values() if m['RowName']==p[0]),None)
                current = self.mastery_level
                allowed=bool(mastery and current is not None and current>=mastery['TemplateId'])
            else:raise EntryRejected(14,'Entry condition has no verified evaluator')
            if not allowed:
                raise EntryRejected(2,f'Instance prerequisite is not complete: type={kind}, params={p}, quest_id={qnames.get(p[0],0) if p else 0}')
        # Field portals and the Albion terminal have different unlock quests.
        # All infiltration variants declare their real gates on MissionId; checking
        # City_InstanceDungeon here deadlocks early story entry before Main_Q19.
        ref = r.get('MissionId')
        mission = by_id('M1MissionData').get(ref['TemplateId']) if ref else None
        if mission is None and (ref or entry['table'] == 'M1InstanceDungeonData'):
            raise EntryRejected(14, 'Instance mission definition missing')
        if mission is not None:
            quest=mission.get('PrerequsiteQuestId')
            if quest and quest['TemplateId'] not in completed:
                raise EntryRejected(2,'Instance mission prerequisite is not complete')
            rank=mission.get('RequiredMasteryRank',0)
            if rank:
                current = self.mastery_level
                if current is None or current<rank:raise EntryRejected(2,'Required mastery rank has not been reached')
            if (mission.get('PrerequisiteMissionIds') or
                mission.get('FieldPrerequisite',{}).get('Type',0) or
                mission.get('RequiredActivateCondition',{}).get('Type',0)):
                raise EntryRejected(14,'Mission entry condition has no verified evaluator')
        service,value=npc_service(entry)
        # The story shortcut can enter a void battle before its Albion menu opens.
        # The current GraveWalker row requires Main_Q23, an independent branch
        # from Q19. Honor this explicit battle gate; a later Albion terminal gate
        # must still not replace it. Older rows used Q20 here.
        direct_void_entry=entry['table']=='M1VoidBattleData' and bool(r.get('UnlockConditions'))
        if entry['table'] != 'M1InstanceDungeonData' and not direct_void_entry:
            require_npc_service(service, value, questrows, completed)
        power=(mission if mission is not None else r).get('RequiredCombatPower',{})
        # Linked missions enforce mandatory Arche Activity for public matchmaking.
        # Direct void-battle definitions have their own entry requirement.
        if power.get('Type') == 1 and (mission is None or not private):
            powers=self.tx.read('combat_power')['Infos']
            current=next((x['Value'] for x in powers if x['PlayerId']==selected['template_id']),0)
            if current<power['CombatPower']:raise EntryRejected(2,f'Required combat power has not been reached: actual={current}, required={power["CombatPower"]}')
        if entry['type'] == 6 and members == 1:
            from instance_rotation import erosion_progress
            progress, _, _ = erosion_progress(self.tx, entry['difficulty'], self.tx.read('void_erosion_entrance'))
            if r['VoidErosionStep'] > progress['Step']:
                raise EntryRejected(2, 'Void Erosion stage is not unlocked')
        if r.get('RequiredItems') or r.get('StartConditions'):
            raise EntryRejected(14,'Ticket or scheduled-entry settlement is not ready')
        return entry


def validate(db, uid, entry, private, members, now=None):
    return EntryEligibility(db, uid, now).validate(entry, private, members)
