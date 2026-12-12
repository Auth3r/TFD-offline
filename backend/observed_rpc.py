"""Durable handlers for every missing request in the October 30 play session."""
from copy import deepcopy
import json,secrets,time
from observed_rpc_schemas import NAMES,ONEWAY,request_schema,response_schema
from wire_schemas import defaults,parse,encode
from protocol import ProtocolError
from inventory_transactions import InventoryTransaction
from world_progress import GameReply
from runtime_content import by_id
from network_expansion import period_active,ticks
from equipment_decompose import dismantle,dismantle_junk,Rejected


def battle_pass(tx,now):
    from offline_calendar import enabled
    if enabled():return dict(AccountUid=tx.uid,Bundles=[])
    from battle_pass_rewards import levels, local_exp
    saved=tx.read('battle_pass_seasons');saved['AccountUid']=tx.uid
    existing={r['BattlePassId']['Id']:r for r in saved['Bundles']}
    for tid,data in by_id('M1BattlePassData').items():
        if tid not in existing and period_active(data['PeriodAdminData'],now):
            first=min(r['Level'] for r in levels(tid))
            saved['Bundles'].append(dict(BattlePassId=dict(Id=tid),Level=first,
                RewardMaxLevel=first,Exp=0,PremiumGrade=0,LevelUpgrade=False))
    from battle_pass_benefits import sync_slots
    sync_slots(tx,now)
    result=deepcopy(saved)
    for state in result['Bundles']:
        if state['BattlePassId']['Id'] in by_id('M1BattlePassData'):state['Exp']=local_exp(state)
    return result


def chapter_status(tx,tid):
    definition=by_id('M1JumpingData').get(tid)
    if not definition:raise ProtocolError('Unknown jumping chapter template')
    saved=tx.read('jumping_chapter_rewards')['Claims']
    return dict(StatusList=[dict(OrderIndex=c['Order'],RewardIndexList=[dict(Value=i) for i in
        sorted({r['RewardIndex'] for r in saved if r['Tid']==tid and r['OrderIndex']==c['Order']
                and 0<=r['RewardIndex']<len(c['Rewards'])})])
        for c in definition['BeginnerPassChallengeList']])


def ensure_runs(db):
    db.execute('''CREATE TABLE IF NOT EXISTS local_instance_runs (
        account_uid INTEGER NOT NULL REFERENCES accounts(uid) ON DELETE CASCADE,
        run_id TEXT NOT NULL, world_id TEXT NOT NULL, map_tid INTEGER NOT NULL,
        instance_tid INTEGER NOT NULL, started_at INTEGER NOT NULL,
        ended_at INTEGER, end_json TEXT, completion_request TEXT,
        completion_result TEXT, PRIMARY KEY(account_uid,run_id))''')


def world_context(service,uid,context):
    if context is None:
        values=[v for v in service.world_contexts.values() if v.get('account_uid')==uid]
        context=values[0] if len(values)==1 else None
    if not context or context.get('account_uid')!=uid or not context.get('world_id'):
        raise ProtocolError('Instance event outside the authenticated world')
    sub=context['map_sub_data']
    from instance_catalog import entries
    entry=entries().get((sub.get('Type'),sub.get('Id')))
    if not entry or entry['map_id']!=context['map_template_id']:
        raise ProtocolError('Instance event outside an instance')
    return context


def get_run(db,uid,context):
    return db.execute('SELECT * FROM local_instance_runs WHERE account_uid=? AND run_id=? AND world_id=? AND instance_tid=?',
        (uid,context.get('run_id',''),context['world_id'],context['map_sub_data']['Id'])).fetchone()


def reward_run(tx, context, *, missing):
    from instance_catalog import entries
    from interaction_inventory import Reject
    ensure_runs(tx.db)
    run = get_run(tx.db, tx.uid, context)
    sub = context['map_sub_data']
    entry = entries().get((sub['Type'], sub['Id']))
    if not run or not entry or entry['map_id'] != run['map_tid']:
        raise Reject(17, missing)
    return run, entry


def mission_committed(tx, context, mission):
    receipt = context.get('mission_receipts', {}).get(mission)
    if not receipt:
        return False
    return tx.db.execute('SELECT 1 FROM local_mission_receipts WHERE account_uid=? AND receipt_id=? AND mission_tid=?',
                         (tx.uid, receipt, mission)).fetchone() is not None


def match_event(db,uid,proc,request,context):
    ensure_runs(db);run=get_run(db,uid,context)
    if proc==11312:
        if run is not None and run['ended_at'] is None:return False
        run_id=secrets.token_hex(16)
        db.execute('INSERT INTO local_instance_runs(account_uid,run_id,world_id,map_tid,instance_tid,started_at) VALUES(?,?,?,?,?,?)',
            (uid,run_id,context['world_id'],context['map_template_id'],context['map_sub_data']['Id'],int(time.time())))
        context['run_id']=run_id;context['mission_receipts']={}
        return True
    if run is None:raise ProtocolError('Match ended before it started')
    stats=request['Req_2']
    if request['EndType'] not in (0,1,2,3,4):
        raise ProtocolError('Invalid match end type')
    # Native match telemetry uses signed int32 fields. Unused round/template
    # values can be -1, and accumulated damage can wrap the native counter.
    # These statistics are retained for diagnostics and never authorize rewards.
    # Rejecting their sign tears down the socket after a valid mission success.
    for player in stats['playerAttributes']:
        if player['accountUid']!=uid:
            raise ProtocolError('Match statistics account mismatch')
    raw=json.dumps(request,sort_keys=True,separators=(',',':'))
    if run['end_json']:
        if run['end_json']!=raw:raise ProtocolError('Conflicting duplicate match result')
        return False
    db.execute('UPDATE local_instance_runs SET ended_at=?,end_json=? WHERE account_uid=? AND run_id=?',
        (int(time.time()),raw,uid,run['run_id']))
    return True


def complete_instance(tx,request,context):
    from instance_completion import settle
    db=tx.db;ensure_runs(db);run=get_run(db,tx.uid,context)
    from instance_catalog import entries
    tid=request['Request']['Tid']['Id'];entry=entries().get((context['map_sub_data']['Type'],tid))
    # BaseInstanceDungeonComplete is shared by derived modes, including bounty
    # missions. Bind to the actual catalog entry and its committed mission,
    # rather than rejecting a successful run through a partial table whitelist.
    definition=entry['row'] if entry and entry['row'].get('MissionId') else None
    answer=defaults(response_schema(11322))['Notification'];answer['Reason']=1
    if (run is None or not definition or tid!=run['instance_tid'] or
        definition['MapId']['TemplateId']!=run['map_tid'] or
        request['Request']['Score']<0 or request['Request']['ProficiencySlotType'] not in range(4)):
        return answer,True
    raw=json.dumps(request,sort_keys=True,separators=(',',':'))
    if run['completion_result']:
        if run['completion_request']!=raw:return answer,True
        return json.loads(run['completion_result']),True
    mission=definition['MissionId']['TemplateId']
    if not mission_committed(tx, context, mission):return answer,True
    answer=settle(tx,definition,request['Request'],context)
    db.execute('UPDATE local_instance_runs SET completion_request=?,completion_result=? WHERE account_uid=? AND run_id=?',
        (raw,json.dumps(answer,separators=(',',':')),tx.uid,run['run_id']))
    return answer,False


def handle(service,account,proc,body,context=None):
    revision = getattr(getattr(service, 'world_profile', None), 'protocol_revision', None)
    request = parse(request_schema(proc, protocol_revision=revision), body)
    uid = account['AccountUid']
    if proc in ONEWAY:
        if [r['Value'] for r in request['AccountList']['accounts']]!=[uid]:
            raise ProtocolError('Match event account mismatch')
    elif request['AccountUid']!=uid:raise ProtocolError('Request account mismatch')
    if proc in (11312,11313,11322):context=world_context(service,uid,context)
    response=defaults(response_schema(proc)) if proc not in ONEWAY else None
    notices=[];progress=[];changed=False;replayed=False
    with service.store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise ProtocolError('Unknown account')
        if proc in ONEWAY:
            # Publish a new run identity only after its database transaction commits.
            match_context = dict(context) if proc == 11312 else context
            changed = match_event(db, uid, proc, request, match_context)
        elif proc in (120,127,128):
            db.execute('SAVEPOINT observed_decompose')
            try:response['Notification']=dismantle_junk(tx,request) if proc==120 else dismantle(tx,request)
            except Rejected as exc:
                db.execute('ROLLBACK TO observed_decompose');tx=InventoryTransaction(db,uid)
                response['Notification']=dict(ItemList=[]) if proc==120 else dict(Reason=exc.reason,ItemList=[])
                service.event('GameService','decompose_rejected',procedure=proc,reason=exc.reason,detail=str(exc))
            db.execute('RELEASE observed_decompose')
        elif proc in (2103,2104,2111):
            from battle_pass_purchase import purchase
            db.execute('SAVEPOINT observed_purchase')
            try:
                progress=purchase(tx,proc,request,ticks());response['Notification']=1
            except Rejected as exc:
                db.execute('ROLLBACK TO observed_purchase');tx=InventoryTransaction(db,uid)
                response['Notification']=exc.reason
            db.execute('RELEASE observed_purchase')
        elif proc==2107:response['Notification']=battle_pass(tx,ticks())
        elif proc==3803:response['Notification']=chapter_status(tx,request['Tid']['Id'])
        elif proc==11322:response['Notification'],replayed=complete_instance(tx,request,context)
        notices=tx.flush()+progress
        if hasattr(tx,'progress_notices'):notices+=tx.progress_notices
        if response is not None:payload=encode(response_schema(proc),response)
    if proc == 11312 and changed:
        if context.get('run_id'):
            # The first run may start after its first wave notice. Keep its world receipts.
            # A subsequent native match in the same world owns a separate set.
            context['wave_restart_id'] = match_context['run_id']
        context.update(run_id=match_context['run_id'], mission_receipts=match_context['mission_receipts'])
    service.event('GameService','observed_request_handled',procedure=proc,
        **({'changed':changed} if proc in ONEWAY else {'reason':response['Notification']['Reason'],'replayed':replayed}
           if proc in (127,128,11322) else {'reason':response['Notification']} if proc in (2103,2104,2111) else {}))
    if proc in ONEWAY:return None
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    return reply
