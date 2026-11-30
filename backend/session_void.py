"""Settle the authenticated local void run once, in native request order."""
import json
from session_rpc_schemas import response_schema
from wire_schemas import defaults
from protocol import ProtocolError
from observed_rpc import ensure_runs,get_run
from runtime_content import by_id
from instance_queries import first_cleared
from instance_completion import add_progress,apply_period
from session_state import write


def complete(tx,req,context):
    ensure_runs(tx.db);run=get_run(tx.db,tx.uid,context)
    tid=req['VoidBattleTId'];definition=by_id('M1VoidBattleData').get(tid)
    if (run is None or not definition or tid!=run['instance_tid'] or
        req['MapId']['Id']!=run['map_tid'] or definition['VoidBattleInfos']['FieldId']['TemplateId']!=run['map_tid'] or
        req['ProficiencySlotType'] not in range(4)):
        raise ProtocolError('Void completion does not match the authenticated run')
    raw=json.dumps(req,sort_keys=True,separators=(',',':'))
    if run['completion_result']:
        if raw!=run['completion_request']:raise ProtocolError('Conflicting duplicate void completion')
        return json.loads(run['completion_result']),True
    # Native success sends 11304 before 10802 and 11313. An active run is
    # therefore valid; require agreement when end statistics already arrived.
    if run['end_json'] and req['Success']!=(json.loads(run['end_json'])['EndType']==1):
        raise ProtocolError('Void completion disagrees with the recorded match result')
    result=defaults(response_schema(11304))['Notification']
    if req['Success']:
        rewards=definition['Rewards']
        result['Rewards']={k:(dict(v) if isinstance(v,dict) else int(v)) for k,v in rewards.items()}
        coin=rewards['Currency']
        if coin['Amount']:tx.currency(coin['Type'],coin['Amount'])
        # These fields are zero for every void battle in the pinned build;
        # refuse future unknown XP rules instead of acknowledging lost XP.
        if int(rewards['CharacterExp']) or int(rewards['ProficiencyExp']):
            raise ValueError('Void character/weapon XP requires the updated native reward contract')
        add_progress(tx,int(rewards['EigenfactorExp']),int(rewards['SeasonExp']))
        if not first_cleared(tx.db,tx.uid,tid):
            for reward in definition['FirstRewards']:
                item=reward['Item'];tx.grant(item['Type'],item['Reference']['TemplateId'],reward['Amount'])
            write(tx.db,tx.uid,'void_clear',tid,dict(FirstCleared=True,ResetTime=int(definition['FirstRewardResetTime'])))
        from risk_loadouts import record_clear
        record_clear(tx, definition, context)
        result['PeriodReward']=apply_period(tx,definition,run_id=context['run_id'])
        from interaction_research import apply_clear_bonus
        apply_clear_bonus(tx, 4, definition, run['map_tid'])
    tx.db.execute('UPDATE local_instance_runs SET completion_request=?,completion_result=? WHERE account_uid=? AND run_id=?',
        (raw,json.dumps(result,separators=(',',':')),tx.uid,run['run_id']))
    return result,False
