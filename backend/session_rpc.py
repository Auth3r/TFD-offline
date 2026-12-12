"""Observed October 31 requests, with atomic state changes and native replies."""
from protocol import ProtocolError
from wire_schemas import defaults,parse,encode
from session_rpc_schemas import NAMES,request_schema,response_schema
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject
from session_inventory import warehouse,purchases
from session_state import read,write
from network_expansion import ticks
from runtime_content import by_id
from world_progress import GameReply


def dice_info(tx,now):
    from offline_calendar import eligible_events
    values=[]
    for row in eligible_events(tx, 'M1EventDiceData', now):
        tid=row['TemplateId']
        state=read(tx.db,tx.uid,'event_dice',tid,dict(Repetition=0,Location=0,FeeItemAcquireCount=0))
        values.append(dict(TemplateId=dict(Id=tid),**state))
    return dict(EventDiceList=values)


def handle(service,account,proc,body,context=None):
    req = parse(request_schema(proc), body)
    uid = account['AccountUid']
    if proc!=1329 and req['AccountUid']!=uid:raise ProtocolError('Session request account mismatch')
    if proc in (11304,1329):
        from observed_rpc import world_context
        context=world_context(service,uid,context)
    response=defaults(response_schema(proc));notices=[];replayed=False
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise ProtocolError('Unknown account')
            if proc in (115,116):response['Notification']=warehouse(tx,proc,req)
            elif proc==602:response['Notification'],notices=purchases(tx,req)
            elif proc==901:
                from field_location import set_city_start
                response['Notification']=set_city_start(tx,req['LocationString'])
            elif proc==1707:response['Notification']=dice_info(tx,ticks())
            elif proc==1329:
                # A local solo world has no remote entrants. Remember that the
                # native boss phase closed hot join, without leaving that world.
                response['Notification']=True
            elif proc == 11505:
                from risk_loadouts import claim_reward
                claim_reward(tx, req['VoidBattleTid']['Id'], req['RewardGroupIndex'])
                response['Notification'] = 1
            elif proc in (11501,11502,11503,11504):
                from instance_queries import risk_info
                tid=req['VoidBattleTid']['Id']
                if tid not in by_id('M1VoidBattleData'):raise Reject(3,'Unknown void battle')
                value=risk_info(tid,db,uid)
                if not value['LoadoutList']:raise Reject(3,'Battle has no risk loadouts')
                if proc==11501:
                    from risk_loadouts import save
                    save(value,req['Request'],tid)
                elif proc==11503:
                    from risk_loadouts import rename
                    rename(value,req['LoadoutIndex'],req['Name'])
                elif proc==11502:
                    if req['LoadoutIndex'] not in {r['LoadoutIndex'] for r in value['LoadoutList']}:raise Reject(3,'Risk loadout index out of range')
                    value['SelectedLoadoutIndex']=req['LoadoutIndex']
                else:value['DisabledLoadout']=req['Set']
                write(db,uid,'void_risk',tid,value);response['Notification']=1 if proc==11503 else True
            elif proc==11304:
                from session_void import complete
                response['Notification'],replayed=complete(tx,req,context)
            else:raise ProtocolError('Unknown session request')
            notices=tx.flush()+notices+getattr(tx,'progress_notices',[])
            payload=encode(response_schema(proc),response)
    except Reject as exc:
        if proc in (115,116):response['Notification']=exc.reason
        elif proc in (901,11501,11502,11504):response['Notification']=False
        elif proc in (11503,11505):response['Notification']=exc.reason
        elif proc==602:
            response['Notification']['BuyInfoList']=[dict(AccountUid=uid,ShopId=r['ShopTemplateId'],
                ProductId=r['ProductTid'],Result=exc.reason,BuyTime=0,BuyCount=0,AcquireList=[]) for r in req['Bundle']['DataList']]
        else:raise
        extra={'items':[{'shop_id':r['ShopTemplateId']['Id'],'product_id':r['ProductTid']['Id']}
                        for r in req['Bundle']['DataList'][:8]]} if proc==602 else {}
        service.event('GameService','session_request_rejected',procedure=proc,reason=exc.reason,detail=str(exc),**extra)
        return GameReply(encode(response_schema(proc),response))
    if proc==1329:context['hot_join_closed']=True
    service.event('GameService','session_request_handled',procedure=proc,replayed=replayed,notifications=[p for p,_ in notices])
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    return reply
