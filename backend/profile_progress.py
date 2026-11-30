"""Owned medals and four persistent target-reward selections."""
from protocol import ProtocolError, utc_ticks
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject,singleton
from runtime_content import by_id
from session_state import read,write
from wire_schemas import parse,encode
from world_progress import GameReply

REQUEST=[('AccountUid','i64'),('ItemTid','raw32')]
MEDAL_RESULT=[('Result','i32'),('ResultMedalTid','raw32'),('ResultMedalLevel','i32')]

def medal_snapshot(tx):
    selected=read(tx.db,tx.uid,'equipped-medal',0,0)
    now=utc_ticks()
    medal=next((r for r in tx.read('medal_inventory')['MedalInfos'] if r['Tid']==selected and
                (not r['bPeriod'] or r['ExpireTime']>now)),None)
    return dict(EquippedMedalTid=medal['Tid'] if medal else 0,EquippedMedalLevel=medal['Level'] if medal else 0)

def handle(service,account,proc,body):
    req = parse(REQUEST, body)
    uid = account['AccountUid']
    tid = req['ItemTid']
    if req['AccountUid']!=uid:raise ProtocolError('Profile action account mismatch')
    result=dict(Result=1,ResultMedalTid=0,ResultMedalLevel=0) if proc==2250 else 1
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if proc==2250:
                if tid:
                    now=utc_ticks()
                    medal=next((r for r in tx.read('medal_inventory')['MedalInfos'] if r['Tid']==tid),None)
                    if not medal or medal['bPeriod'] and medal['ExpireTime']<=now:raise Reject(3,'Medal is not owned or has expired')
                    result.update(ResultMedalTid=tid,ResultMedalLevel=medal['Level'])
                write(db,uid,'equipped-medal',0,tid)
            else:
                goals=tx.read('focus_goals');goals['Reason']=1;items=goals['FocusGoalInfoList']
                if proc==3101:
                    data=by_id('M1ConsumableItemData').get(tid)
                    if not data or not data['bFocusGoalAvailable']:raise Reject(9,'Item cannot be a target reward')
                    if not any(r['ItemTid']==tid for r in items):
                        limit=int(singleton('M1BalanceData')['FocusGoalItemMaxCount'])
                        if len(items)>=limit:raise Reject(3,'All target reward slots are occupied')
                        items.append(dict(Index=next(i for i in range(limit) if not any(r['Index']==i for r in items)),ItemTid=tid,Value=0.0))
                elif proc==3102:items[:]=[r for r in items if r['ItemTid']!=tid]
                else:raise ValueError('Unknown profile procedure')
            notices=tx.flush()
        service.event('GameService','profile_action_saved',procedure=proc,item_tid=tid)
    except Reject as exc:
        result=dict(Result=exc.reason,ResultMedalTid=0,ResultMedalLevel=0) if proc==2250 else exc.reason
        notices=[];service.event('GameService','profile_action_rejected',procedure=proc,reason=exc.reason)
    payload=encode(MEDAL_RESULT,result) if proc==2250 else encode([('Reason','i32')],dict(Reason=result))
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    return reply
