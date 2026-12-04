"""Single-quest NPC requests backed by the same SQL state as batch requests."""
from protocol import ProtocolError
from quest_action_schemas import QUEST_ACTIONS
from quest_catalog import catalog
from wire_schemas import parse,encode,defaults

def handle(service,account,procedure,body):
    request_schema,response_schema=QUEST_ACTIONS[procedure]
    request=parse(request_schema,body);uid=account['AccountUid']
    if request['AccountUid']!=uid:raise ProtocolError('nested request account mismatch')
    if procedure==1009:
        from challenge_progress import reshuffle_daily
        from inventory_transactions import InventoryTransaction
        from interaction_inventory import Reject
        from world_progress import GameReply
        try:
            with service.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                tx=InventoryTransaction(db,uid)
                value=reshuffle_daily(tx,request['TargetTid'])
                tx.flush(notify=False)
                payload=encode(response_schema,dict(Notification=value))
        except Reject as exc:
            # This native reply has no failure discriminator. Do not synthesize
            # an empty replacement or falsely advance the client's allowance.
            # Preserve this connection and every saved quest on a rejected call.
            service.event('GameService','daily_challenge_reshuffle_rejected',
                procedure=procedure,target=request['TargetTid'],reason=exc.reason,detail=str(exc))
            return None
        service.event('GameService','daily_challenge_reshuffled',procedure=procedure,
            target=request['TargetTid'],replacement=value['AfterQuestInfo']['QuestId'])
        return GameReply(payload)
    tid=request['QuestTid'];notices=()
    if procedure==11007:
        from command_rewards import claim
        saved=claim(service.store,uid,tid,request['RewardId'])
        response={'Notification':saved['Notification']};notices=saved.get('Notices',())
        service.event('GameService','command_reward_claim',quest_id=tid,reward_id=request['RewardId'],accepted=response['Notification'])
    elif procedure==11003:
        response=defaults(response_schema)
        if tid not in catalog():response['reason']=4
        elif request['QuestType']!=catalog()[tid][0]:response['reason']=5
        elif request['ForceComplete']:
            saved=service.advance_quests(uid,[{'questTid':tid,'paramIndex':0,'incCount':0}],force_complete=True)
            response=saved['Responses'][0];notices=saved.get('Notices',())
        else:
            saved=service.advance_quests(uid,[{'questTid':tid,'paramIndex':request['ParamIndex'],'incCount':request['IncCount']}])
            response=saved['Responses'][0];notices=saved.get('Notices',())
        service.event('GameService','quest_single_progress',procedure=procedure,quest_id=tid,reason=response['reason'])
    else:
        try:
            if procedure==11001:
                saved=service.store.start_quests(uid,[tid]);response={'Notification':tid in saved['Accepted']}
            else:
                saved=service.store.cancel_quest(uid,tid);response={'Notification':saved['Cancelled']}
        except ValueError:
            response={'Notification':False}
        service.event('GameService','quest_single_start' if procedure==11001 else 'quest_cancel',
            procedure=procedure,quest_id=tid,accepted=response['Notification'])
    from world_progress import GameReply
    reply=GameReply(encode(response_schema,response),notices)
    if procedure==11007:reply.notices_before_reply=True
    return reply
