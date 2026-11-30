"""Reserve the client's dedicated replay map without granting story progress."""
from quest_catalog import completed_quest_ids, saved_quest_rows
from runtime_content import by_id
from wire_schemas import defaults,JOIN_DEDICATED_RESULT

REPLAY_MAP=610001000

def reserve(service,account,request):
    if request['MapTemplateId']!=REPLAY_MAP:return None
    result=defaults(JOIN_DEDICATED_RESULT);result['Reason']=4
    sub=request['MapSubData'];row=by_id('M1ReplayCinematicData').get(sub['Id'])
    # Native 1445d0ad0..1445d0ae7 copies the current world difficulty
    # into this request even from Albion. Cinema has no combat difficulty,
    # but inherited Normal/Hard are valid and must not reject playback.
    if (sub['Type']!=12 or row is None or sub['FieldDifficulty'] not in (0,1,2) or
        sub['BattleZoneId'] or request['Modifiers']):return result
    quests=service.store.load_collection(account['AccountUid'],'quest_info')['Value']
    completed = completed_quest_ids(saved_quest_rows(quests))
    required={q['TemplateId'] for q in row['UnlockCondition']['Values']}
    if not required.issubset(completed):
        result['Reason']=5
        return result
    definition=by_id('M1MapData')[REPLAY_MAP]
    result['Reason']=1
    result['SelectedDedicatedServerInfo'].update(
        IpAddr='',Port=7777,MapName=definition['Level']['AssetPath']['AssetName'],
        MapTemplateId=REPLAY_MAP,MapSubData=dict(sub),Standalone=True,Private=True,MwIndex=1,
        Oid=dict(Value=1,ExtraInfo='local-cinematic'))
    service.event('ClientService','cinematic_replay_reserved',cinematic_tid=row['TemplateId'],map_template_id=REPLAY_MAP)
    return result
