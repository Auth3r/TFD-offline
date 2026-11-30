"""Owned shared-world vessel offers using the existing durable reward rules."""
import json
from inventory_transactions import InventoryTransaction
from interaction_inventory import Reject
from protocol import ProtocolError
from void_vessel_rewards import offer
from world_progress import GameReply

VESSEL_REQUEST=32702

def request(room,uid,receipt,remain):
    if (not isinstance(room,str) or not 1<=len(room)<=128 or type(uid) is not int or not 0<uid<2**63
            or not isinstance(receipt,str) or not 1<=len(receipt)<=200
            or type(remain) is not int or not 0<=remain<=86400):raise ProtocolError('Invalid vessel offer request')
    return json.dumps(dict(room=room,account_uid=str(uid),receipt=receipt,remain_seconds=remain),separators=(',',':')).encode()

def response(raw,room,uid,receipt):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=65536:raise ProtocolError('Invalid vessel offer response')
    try:value=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ProtocolError('Invalid vessel offer encoding') from exc
    if (not isinstance(value,dict) or value.get('room')!=room or value.get('account_uid')!=str(uid)
            or value.get('receipt')!=receipt or type(value.get('ok')) is not bool):raise ProtocolError('Vessel offer owner changed')
    return value

def execute(game,raw):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=4096:raise ProtocolError('Invalid vessel request size')
    try:value=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ProtocolError('Invalid vessel request encoding') from exc
    if (not isinstance(value,dict) or set(value)!={'room','account_uid','receipt','remain_seconds'}
            or value['account_uid']!=str(game.uid) or value['room']!=game.room['room']):raise ProtocolError('Vessel request is outside this owned room')
    canonical=request(value['room'],game.uid,value['receipt'],value['remain_seconds'])
    if canonical!=raw:raise ProtocolError('Noncanonical vessel request')
    result=dict(value,ok=False,retry=False);notices=[]
    try:
        if not game.context.get('run_id'):raise Reject(17,'Vessel run is not ready')
        with game.service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,game.uid)
            offered,replayed=offer(tx,game.context,value['remain_seconds'])
            notices=tx.flush()+getattr(tx,'progress_notices',[])
        result.update(ok=True,result=offered)
    except Reject as exc:result.update(reason=str(exc),retry=exc.reason==17)
    return GameReply(json.dumps(result,separators=(',',':')).encode(),notices)
