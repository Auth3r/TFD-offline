"""Quest-driven field unlocks committed in the quest's existing SQL transaction."""
import json
from gameplay_catalog import quests,maps
from world_progress_schemas import UNLOCKED_FIELDS,FIELD_UNLOCK_NOTICE,FIELD_UNLOCK_PROCEDURE
from wire_schemas import defaults,encode,parse
from world_catalog import initial_access

class GameReply(bytes):
    def __new__(cls,body,notices=()):
        obj=super().__new__(cls,body);obj.notices=tuple(notices);return obj

def load(db,uid,*,progress=None):
    row=db.execute('SELECT value_json,revision FROM account_world_state WHERE account_uid=?',(uid,)).fetchone()
    value=parse(UNLOCKED_FIELDS,encode(UNLOCKED_FIELDS,json.loads(row[0]))) if row else defaults(UNLOCKED_FIELDS)
    ids=[r['MapTemplateId'] for r in value['UnlockedFields']]
    if len(set(ids))!=len(ids) or any(tid not in maps() for tid in ids):raise ValueError('Invalid saved unlocked fields')
    revision=row['revision'] if row else 0;changed=False
    for entry in value['UnlockedFields']:
        for key,required in initial_access(entry['MapTemplateId']).items():
            existing={r['Id'] for r in entry[key]}
            additions=[r for r in required if r['Id'] not in existing]
            if additions:entry[key].extend(additions);changed=True
    from world_access import field_progress, reconcile
    played, gates = field_progress(db, uid) if progress is None else progress
    changed = bool(reconcile(db, uid, value['UnlockedFields'], gates=gates)) or changed
    # Older saves may have unlocked the map before its associated subfield.
    for tid in played:
        definition = quests().get(tid)
        if not definition:continue
        unlock=definition['OpenField']
        if not unlock['MapTemplateId'] or not unlock['SubData']['Type'] or not supported(tid):continue
        if apply_field_unlock(value['UnlockedFields'], tid, unlock['MapTemplateId']):
            changed = True
    if changed:
        revision+=1;save(db,uid,value,revision)
    return value,revision

def save(db,uid,value,revision):
    encoded=json.dumps(parse(UNLOCKED_FIELDS,encode(UNLOCKED_FIELDS,value)),separators=(',',':'))
    db.execute('''INSERT INTO account_world_state(account_uid,value_json,revision) VALUES(?,?,?)
        ON CONFLICT(account_uid) DO UPDATE SET value_json=excluded.value_json,revision=excluded.revision,
        updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')''',(uid,encoded,revision))

def supported(tid):
    unlock=quests()[tid]['OpenField']
    mid=unlock['MapTemplateId'];sub=unlock['SubData']
    return not mid or (mid in maps() and (sub=={'Id':'','Type':0} or
        sub in maps()[mid]['SubData'] and sub['Id']==''))

def quest_subfield(tid):
    sub=quests()[tid]['OpenField']['SubData']
    return dict(Id=0,Type=sub['Type'],FieldDifficulty=0,BattleZoneId=0)

def apply_field_unlock(fields, quest_id, map_id):
    entry = next((field for field in fields if field['MapTemplateId'] == map_id), None)
    created = entry is None
    if created:
        entry = dict(MapTemplateId=map_id, HasEntered=False, MapSubData=[], **initial_access(map_id))
        fields.append(entry)
    subfield = quest_subfield(quest_id)
    if subfield['Type'] and subfield not in entry['MapSubData']:
        entry['MapSubData'].append(subfield)
        return True
    return created


def unlock_completed(db,uid,completed):
    before=db.execute('SELECT value_json FROM account_world_state WHERE account_uid=?',(uid,)).fetchone()
    old_fields={r['MapTemplateId']:r for r in json.loads(before[0])['UnlockedFields']} if before else {}
    from world_access import field_progress, reconcile
    progress = field_progress(db, uid)
    value, revision = load(db, uid, progress=progress)
    notices = []
    for tid in completed:
        template=quests()[tid];field=template['OpenField']['MapTemplateId']
        if not field:continue
        if not supported(tid):raise ValueError('Unimplemented quest subfield unlock')
        apply_field_unlock(value['UnlockedFields'], tid, field)
    reconcile(db, uid, value['UnlockedFields'], gates=progress[1])
    for field in value['UnlockedFields']:
        old=old_fields.get(field['MapTemplateId'],{'BattleZoneId':[],'CampEntryPointId':[]})
        delta={k:[r for r in field[k] if r not in old[k]] for k in ('BattleZoneId','CampEntryPointId')}
        sub_delta=[s for s in field['MapSubData'] if s not in old.get('MapSubData',[])]
        if field['MapTemplateId'] not in old_fields or any(delta.values()) or sub_delta:
            notice=defaults(FIELD_UNLOCK_NOTICE);notice.update(AccountUid=uid,MapTemplateId=field['MapTemplateId'],**delta)
            for sub in sub_delta or [notice['MapSubData']]:
                notice['MapSubData']=sub
                notices.append((FIELD_UNLOCK_PROCEDURE,encode(FIELD_UNLOCK_NOTICE,notice)))
    if notices:
        save(db,uid,value,revision+1)
    return notices

def mark_entered(db,uid,map_id,*,map_sub_data=None):
    value,revision=load(db,uid)
    row=next((r for r in value['UnlockedFields'] if r['MapTemplateId']==map_id),None)
    if row is None:return False
    if map_sub_data and map_sub_data['Type'] == 0 and map_sub_data['Id'] == 0 and maps()[map_id]['Type'] == 1:
        from field_location import remember_field_difficulty
        remember_field_difficulty(db, uid, map_sub_data['FieldDifficulty'])
    if row['HasEntered']:return False
    row['HasEntered']=True
    db.execute("UPDATE account_world_state SET value_json=?,revision=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=?",
               (json.dumps(value,separators=(',',':')),revision+1,uid))
    return True


def field_void_score(store, uid, request):
    """Read the proven unranked state for this account's field-void details.

    World-quest PointValue is community progress, not a saved personal ranking.
    A joined record without the latter remains unknown; it cannot become score 0.
    """
    from protocol import ProtocolError
    from runtime_content import by_id
    tid=request['ContentsTid']
    if request['BoardType']!=7 or tid!=676102001:
        raise ProtocolError('Unsupported field-void score board or contents')
    schedule=by_id('M1WorldQuestScheduleData').get(tid)
    if not schedule or schedule['WorldQuestType']!=2 or not schedule['Available']:
        raise ProtocolError('Field-void score schedule is not available in this build')
    value=store.load_collection(uid,'world_quests')['Value']
    matches=[row for row in value['ForwardDataList'] if row['PointData']['WorldQuestTid']==tid]
    if len(matches)>1 or any(row['IsJoined'] for row in matches):
        return None
    # Native M1SoloRankerScoreResponse constructors initialize these to zero.
    # The details UI renders Rank/Score <=0 as '-' and handles an expired reset
    # with its original countdown logic. No participation supplies a future reset.
    return dict(NextResetTime=0,Rank=0,Score=0,ClearTimeMs=0)
