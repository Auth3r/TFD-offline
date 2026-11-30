"""Persist local time-trial records and threshold rewards atomically."""
from copy import deepcopy
from runtime_content import by_id
from session_state import read,write
from interaction_inventory import Reject
from inventory_transactions import InventoryTransaction
from feedback_schemas import response_schema
from wire_schemas import defaults,encode
from world_progress import GameReply


def initialize(tx):
    # The native terminal needs a record even before the first attempt.
    # Preserve earned thresholds and personal records; seed missing entries only.
    infos=tx.read('time_trials')['Infos'];known={v['Tid']['Id'] for v in infos}
    for tid in sorted(by_id('M1TimeTrialData')):
        if tid not in known:infos.append(dict(Tid=dict(Id=tid),BestTimeMs=0,RewardedIdxBits=0))


def handle(service,account,proc,req,context):
    uid=account['AccountUid'];tid=req['Tid']['Id'];schema=response_schema(proc)
    value=defaults(schema) if schema else None;notices=[]
    try:
        data=by_id('M1TimeTrialData').get(tid)
        if not data:raise Reject(3,'Unknown time trial')
        if proc!=11404 and (not context or context.get('account_uid')!=uid or not context.get('world_id')):
            raise Reject(17,'Time trial requires an authenticated world')
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid,1)
            infos=tx.read('time_trials')['Infos'];record=next((v for v in infos if v['Tid']['Id']==tid),None)
            if record is None:
                record=dict(Tid=dict(Id=tid),BestTimeMs=0,RewardedIdxBits=0);infos.append(record)
            key='time-trial:'+context['world_id'] if context else ''
            if proc==11404:value['Notification']=deepcopy(record)
            elif proc==11401:write(db,uid,key,tid,dict(phase='started'))
            elif proc==11403:
                state=read(db,uid,key,tid,None)
                # A late leave/fail cannot erase a committed success receipt.
                # Only the next explicit 11401 starts another attempt.
                if not state or state['phase']!='finished':
                    write(db,uid,key,tid,dict(phase='failed'))
            else:
                state=read(db,uid,key,tid,None);elapsed=req['ClearTimeMs']
                if elapsed<=0 or not state or state['phase']=='failed':raise Reject(3,'No matching successful time trial')
                if state['phase']=='finished':
                    if elapsed!=state['time']:raise Reject(3,'Completed time trial has a different result')
                    value['Notification']=state['result']
                else:
                    before=record['BestTimeMs'];newbits=0
                    for reward in data['RewardInfo']:
                        index=reward['Index']
                        if not 0<=index<63:raise Reject(3,'Invalid time trial reward index')
                        bit=1<<index
                        if elapsed>round(reward['Time']*1000) or record['RewardedIdxBits']&bit:continue
                        item=reward['Item'];ref=item['Reference']
                        if not ref or not ref['lookup_verified'] or reward['Amount']<=0:raise Reject(3,'Invalid time trial reward')
                        tx.grant(item['Type'],ref['TemplateId'],reward['Amount']);newbits|=bit
                    better=before==0 or elapsed<before
                    record.update(BestTimeMs=elapsed if better else before,RewardedIdxBits=record['RewardedIdxBits']|newbits)
                    value['Notification']=dict(Reason=2,IsNewRecord=better,LastBestTimeMs=before,ClearTimeMs=elapsed,NewRewardedIdxBits=newbits,RewardedIdxBits=record['RewardedIdxBits'])
                    write(db,uid,key,tid,dict(phase='finished',time=elapsed,result=value['Notification']))
            notices=tx.flush()
    except Reject as exc:
        service.event('GameService','time_trial_rejected',procedure=proc,reason=exc.reason,detail=str(exc))
        if proc==11402:value['Notification']['Reason']=exc.reason
    service.event('GameService','time_trial_handled',procedure=proc)
    if schema is None:return None
    reply=GameReply(encode(schema,value),notices);reply.notices_before_reply=True;return reply
