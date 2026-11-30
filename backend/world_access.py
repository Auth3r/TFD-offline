"""Reconcile captured zone gates with persisted quest and mission completion."""
from functools import lru_cache
from runtime_content import by_id,rows
from gameplay_catalog import quests
from quest_catalog import completed_quest_ids, saved_quest_rows


def played_quest_ids(progress):
    return completed_quest_ids(saved_quest_rows(progress), require_play=True)


def difficulty_allowed(store,uid,map_id,difficulty):
    definition=by_id('M1FieldDifficultyInfoData').get(difficulty)
    if not definition or map_id not in {r['MapId']['TemplateId'] for r in definition['FieldDifficultyData']}:
        return False
    quest=definition['UnlockQuest']
    if not quest:return True
    progress=store.load_collection(uid,'quest_info')['Value']
    return quest['TemplateId'] in played_quest_ids(progress)

@lru_cache(maxsize=1)
def mission_names():return {r['RowName']:tid for tid,r in by_id('M1MissionData').items()}

@lru_cache(maxsize=1)
def mission_groups():
    return {r['RowName']:r['Ids'] for r in rows('M1QuestParamGroupData',False) if r['QuestParamType']==7}

def field_progress(db, uid):
    from inventory_transactions import InventoryTransaction
    tx = InventoryTransaction(db, uid)
    played = tuple(played_quest_ids(tx.read('quest_info')))
    finished = set(played)
    mission_info=tx.read('mission_info');saved={m['MissionId']:m for m in mission_info['MissionInfos']}
    names=mission_names()
    # Only an explicit completed mission condition proves a mission clear.
    # Partial "N of group" conditions never mark the entire group complete.
    for tid in finished:
        q=quests().get(tid)
        if not q:continue
        for c in q['CompleteConditions']:
            p=c['Params']
            if c['Type']!=2 or len(p)!=2 or p[0]!='Id':continue
            candidates=[p[1]] if p[1] in names else mission_groups().get(p[1],[])
            if not candidates or (len(candidates)>1 and c['Count']<len(candidates)):continue
            for name in candidates:
                if name not in names:continue
                mid=names[name]
                old=saved.get(mid)
                if old is None:
                    old=dict(MissionId=mid,Complete=True,CompleteCnt=1);saved[mid]=old;mission_info['MissionInfos'].append(old)
                elif not old['Complete']:old.update(Complete=True,CompleteCnt=max(1,old['CompleteCnt']))
    tx.flush()
    quest_names = {quests()[tid]['RowName'] for tid in finished if tid in quests()}
    cleared = {name for name, tid in names.items() if tid in saved and saved[tid]['Complete']}
    return played, (quest_names, cleared)

def progression(db, uid):
    return field_progress(db, uid)[1]


def reconcile(db,uid,fields,*,gates=None):
    maps=by_id('M1MapData');zones=by_id('M1MapBattleZoneData');byname={r['RowName']:tid for tid,r in zones.items()}
    fields_by_id={r['MapTemplateId']:r for r in fields}
    # Albion's return/dialogue gates belong to the always-available city,
    # which is deliberately absent from the field-unlock collection.
    available_maps=set(fields_by_id)|{tid for tid,m in maps.items() if m['Type']==0}
    map_for_zone={z['TemplateId']:tid for tid,m in maps.items() for z in m['BattleZones'] if z}
    finished_quests, finished_missions = progression(db, uid) if gates is None else gates
    opened={r['Id'] for f in fields for r in f['BattleZoneId']};complete=set()
    def target_done(t):return t['TargetId'] in (finished_quests if t['TargetType']==0 else finished_missions)
    for _ in range(len(zones)+1):
        before=(len(opened),len(complete))
        for tid,z in zones.items():
            conditions=z['BattleZoneOpenCondition'];owner=map_for_zone.get(tid)
            if owner and owner not in available_maps:continue
            allowed=bool(conditions)
            for c in conditions:
                kind,params=c['Type'],c['Params']
                if kind==2:allowed=allowed and owner in available_maps and not params
                elif kind==3:allowed=allowed and bool(params) and all(byname.get(p) in complete for p in params)
                elif kind==0:allowed=allowed and bool(params) and all(p in finished_quests for p in params)
                elif kind==1:allowed=allowed and bool(params) and all(p in finished_missions for p in params)
                else:allowed=False
            if allowed:opened.add(tid)
            targets=z['TargetInfo']
            if tid in opened and targets and sum(t['ProgressValue'] for t in targets if target_done(t))>=100 and all(target_done(t) for t in targets if t['bEssential']):complete.add(tid)
        if before==(len(opened),len(complete)):break
    changed=[]
    for mid,f in fields_by_id.items():
        existing={r['Id'] for r in f['BattleZoneId']};existing_camps={r['Id'] for r in f['CampEntryPointId']}
        additions=sorted(tid for tid in opened-existing if map_for_zone.get(tid)==mid)
        camps=[p['PointId'] for p in maps[mid]['EntryPointInfos'] if p['PointId'] not in existing_camps and (p['UnlockType']==0 or p['UnlockType']==1 and p['BattleZone'] and p['BattleZone']['TemplateId'] in opened)]
        if additions or camps:
            f['BattleZoneId'].extend({'Id':tid} for tid in additions);f['CampEntryPointId'].extend({'Id':name} for name in camps)
            changed.append((mid,additions,camps))
    return changed
