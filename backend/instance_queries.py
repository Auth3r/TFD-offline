"""Read account-specific entrance status from the same gates used by matching."""
from instance_query_schemas import request_schema,response_schema
from wire_schemas import defaults,encode,parse
from protocol import ProtocolError
from instance_catalog import entries, EntryEligibility, EntryRejected
from session_state import read_all
from runtime_content import by_id
from risk_loadouts import risk_definition
from world_progress import GameReply

def risk_info(tid,db=None,uid=None):
    row=by_id('M1VoidBattleData').get(tid)
    if row is None:raise ProtocolError('Unknown void battle template')
    definition = risk_definition(row)
    # No completed risk run is implied by a UI query. Start with an unmodified
    # loadout; normal bosses have no risk configuration at all.
    from interaction_inventory import singleton
    value=dict(Tid=dict(Id=tid),UnlockGroupIndex=0,UnlockRewardFlag=0,
        SelectedLoadoutIndex=0,DisabledLoadout=definition is None,
        LoadoutList=[dict(LoadoutIndex=i,LoadoutName='',SlotList=[])
                    for i in range(singleton('M1BalanceData')['VoidBattleRiskModeLoadOutSlot'])] if definition else [])
    if db is not None:
        from session_state import read
        value.update(read(db, uid, 'void_risk', tid, {}))
    return value


def first_cleared(db,uid,tid):
    from session_state import read
    value=read(db,uid,'void_clear',tid,{})
    return clearance_active(value, tid)


def clearance_active(value, tid):
    return bool(value.get('FirstCleared') and
                value.get('ResetTime') == int(by_id('M1VoidBattleData')[tid]['FirstRewardResetTime']))

def handle(service,account,proc,body):
    request=parse(request_schema(proc),body);uid=account['AccountUid']
    if request['AccountUid']!=uid:raise ProtocolError('Instance query account mismatch')
    response=defaults(response_schema(proc))
    if proc in (1322,1323):
        from infiltration_operations import entrance_info,limit_info
        response['Notification']=entrance_info() if proc==1323 else limit_info()
    elif proc==11500:
        with service.store.connection() as db:
            response['Notification']=risk_info(request['VoidBattleTid']['Id'],db,uid)
    else:
        result=response['Notification'];entrances=[];risks=[]
        with service.store.connection() as db:
            db.execute('BEGIN')
            clearances = read_all(db, uid, 'void_clear')
            risk_settings = read_all(db, uid, 'void_risk')
            checks = EntryEligibility(db, uid)
            for entry in entries().values():
                if entry['table']!='M1VoidBattleData':continue
                try:checks.validate(entry,True,1);allowed=True
                except EntryRejected as exc:
                    allowed=False
                    if entry['id'] in (653000004,653000008,653000009,654000001):
                        service.event('GameService','void_entrance_gate',procedure=proc,instance_id=entry['id'],
                                      map_template_id=entry['map_id'],difficulty=entry['difficulty'],reason=exc.reason,detail=str(exc))
                tid=entry['id'];entrances.append(dict(Tid=dict(Id=tid),Entrance=allowed))
                if entry['row'].get('VoidBattleRiskModeDataId'):
                    risks.append(dict(Tid=dict(Id=tid),UnlockGroupIndex=risk_settings.get(tid, {}).get('UnlockGroupIndex', 0)))
                result['StartConditions'].append(dict(Tid=dict(Id=tid),StartConditions=entry['row'].get('StartConditions',[])))
                result['FirstClearedInfos'].append(dict(Tid=dict(Id=tid),FirstCleared=clearance_active(clearances.get(tid, {}), tid)))
        result['EntranceInfos']=[dict(AccId=uid,EntranceInfos=entrances,RiskModeEntranceInfos=risks)]
        from local_settings import INSTANCE_CALENDAR_ENABLED
        result['NoTimeCheck']=not INSTANCE_CALENDAR_ENABLED
    detail={}
    if proc==1323:
        value=response['Notification']
        detail=dict(schedule=value['ScheduleIdx'],remain_time_sec=value['RemainTimeSec'],
                    entrance_ids=[r['InvasionDungeon']['Id'] for r in value['EntranceInfos']])
    service.event('GameService','instance_query_answered',procedure=proc,**detail)
    return GameReply(encode(response_schema(proc),response))
