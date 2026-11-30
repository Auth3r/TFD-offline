"""Validated housing changes committed with their costs in one transaction."""
import math
from copy import deepcopy
from runtime_content import by_id,rows
from inventory_transactions import InventoryTransaction,project
from interaction_inventory import Reject,consume,currency_material_tables
from housing_schemas import NAMES,request_schema,response_schema,flatten
from wire_schemas import parse,encode,defaults
from protocol import ProtocolError
from world_progress import GameReply

def need(condition,reason=2,message='Invalid housing request'):
    if not condition:raise Reject(reason,message)

def inventory(tx):return tx.read('agit_inventory')
def collectible(tx,uid):
    item=next((v for v in tx.read('material_inventory')['Collectibles'] if v['Uid']==uid),None)
    need(item is not None,3,'Collectible not owned')
    data=by_id('M1CollectibleItemData').get(item['Tid'])
    need(data is not None,3,'Collectible template is unavailable')
    return item,data

def room(tx,tid,*,locked=False):
    data=by_id('M1AgitData').get(tid);need(data is not None)
    if not locked:need(not data['Extendable'] or {'AgitTid':tid} in inventory(tx)['ExpandAgitRooms'],7,'Room is locked')
    return data

def cost(tx,data):
    rank=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()
    need(rank and rank[0]>=data['RequiredMasteryRank'],4,'Mastery requirement not met')
    quest=data.get('UnlockQuest')
    if quest:
        from instance_completion import completed_quest
        need(completed_quest(tx, quest['TemplateId']), 4, 'Required quest is incomplete')
    tables = currency_material_tables()
    for item in data['RequiredItems']:
        kind = item['ItemType']
        table = tables.get(kind)
        need(table is not None,2,'Unsupported housing cost')
        definition = table.get(item['Id'])
        need(definition is not None)
        amount=int(item['Amount']);need(amount>=0)
        if kind==1:
            balance=tx.currency_balance(definition['TemplateId'], missing=None)
            need(balance is not None and balance>=amount,4,'Insufficient currency')
            tx.currency(definition['TemplateId'],-amount)
        else:consume(tx,definition['TemplateId'],amount)

def destination(tx,req,*,locked=False):
    data=room(tx,req['AgitTid']);key=req['AgitNpc'];npc=by_id('M1AgitNpcData').get(key['AgitNpcTid'])
    need(npc is not None)
    if npc['LinkedItem']:
        item,_=collectible(tx,key['AgitNpcUid'])
        need(item['Tid']==npc['LinkedItem']['TemplateId'])
        need(any(v['AgitTid']==req['AgitTid'] and v['BatchItemType']==15 and v['BatchItemUid']==item['Uid'] for v in inventory(tx)['BatchItems']),4,'Parent decoration is not placed')
        expanded=inventory(tx)['ExpandCollectibleSlots'];unlock=dict(CollectibleUid=item['Uid'],AgitSlot=req['AgitSlot'])
    else:
        # Static NPC keys use M1AgitData.Items.Index, including nonzero indexes.
        # Collectible-backed NPC keys above instead use the owned item UID.
        need(any(v['Item']['TemplateId']==key['AgitNpcTid'] and v['Index']==key['AgitNpcUid']
                 for v in data['Items']),2,'Static display NPC key does not belong to this room')
        expanded=inventory(tx)['ExpandStaticSlots'];unlock={k:req[k] for k in ('AgitTid','AgitNpc','AgitSlot')}
    slot=next((v for v in npc['Slots'] if v['Index']==req['AgitSlot']['AgitSlotIndex'] and v['Slot']['TemplateId']==req['AgitSlot']['AgitSlotTid']),None)
    need(slot is not None)
    if not locked:need(not slot['Extendable'] or unlock in expanded,7,'Display slot is locked')
    return by_id('M1AgitSlotData')[slot['Slot']['TemplateId']],slot,expanded,unlock

def slotkey(req):return (req['AgitTid'],req['AgitNpc']['AgitNpcTid'],req['AgitNpc']['AgitNpcUid'],req['AgitSlot']['AgitSlotTid'],req['AgitSlot']['AgitSlotIndex'])

def remove(tx,entries):
    inv=inventory(tx);keys={slotkey(v) for v in entries};parents={v['BatchItemUid'] for v in entries if v['BatchItemType']==15}
    # Removing a diorama also removes its contents, recursively; ownership stays.
    while True:
        children=[v for v in inv['BatchItems'] if v['AgitNpc']['AgitNpcUid'] in parents and slotkey(v) not in keys]
        if not children:break
        keys.update(slotkey(v) for v in children);parents.update(v['BatchItemUid'] for v in children if v['BatchItemType']==15)
    inv['BatchItems'][:]=[v for v in inv['BatchItems'] if slotkey(v) not in keys]
    inv['BatchPoseMotions'][:]=[v for v in inv['BatchPoseMotions'] if slotkey(v) not in keys]

def batch(tx,req):
    slot,_,_,_=destination(tx,req);inv=inventory(tx)
    old=[v for v in inv['BatchItems'] if slotkey(v)==slotkey(req)]
    if not req['Batch']:
        remove(tx,old);return 1
    typ,uid=req['BatchItemType'],req['BatchItemUid'];size=0
    if typ==5:
        row=tx.db.execute('SELECT template_id FROM characters WHERE account_uid=? AND uid=?',(tx.uid,uid)).fetchone()
        need(row is not None,3,'Character not owned');category=0
    elif typ in (12,16):
        key='FellowInfos' if typ==12 else 'Vehicles'
        need(any(v['Tid']==uid for v in tx.read('support_inventory')[key]),3,'Companion or vehicle not owned');category=1 if typ==12 else 2
    elif typ==15:
        _,data=collectible(tx,uid);category={1:9,2:10,3:11,4:12}.get(data['Category']);size=data['SizeType']
        need(category is not None)
        parent=req['AgitNpc']['AgitNpcUid'];seen={uid}
        while parent:
            need(parent not in seen,2,'Decoration cycle');seen.add(parent)
            placement=next((v for v in inv['BatchItems'] if v['BatchItemType']==15 and v['BatchItemUid']==parent),None)
            parent=placement['AgitNpc']['AgitNpcUid'] if placement else 0
    elif typ==7:
        data=by_id('M1CustomizingItemData').get(uid)
        need(data is not None and data['AgitSetting']['AgitUse'])
        need(any(v['Tid']==uid for v in tx.read('customize_inventory')['GainItems']),3,'Cosmetic not owned')
        category={3:5,4:6,100:7,225:8}.get(data['Category']);size=data['AgitSetting']['SizeType']
    else:raise Reject(2,'Unsupported display item')
    need(category in slot['SlotTypes'])
    need(not slot['SizeType'] or size<=slot['SizeType'],2,'Item does not fit slot')
    need(math.isfinite(req['BatchItemRotate']) and abs(req['BatchItemRotate'])<=360000)
    loadout=req['BatchItemCustomizeLoadoutSlot']
    # Native decoration requests use INDEX_NONE (-1): they have no outfit preset.
    need((0 if typ==5 else -1)<=loadout<=49)
    if typ==5:
        custom=next((v for v in tx.read('customize_inventory')['CustomizeCharacters'] if v['PlayerTid']==row[0]),None)
        maximum=max(1,custom['MaxLoadoutSlotCount']+custom['ExpendLoadoutSlotCount']) if custom else 1
        need(loadout<maximum,2,'Outfit preset is not unlocked')
    row={k:deepcopy(v) for k,v in req.items() if k!='Batch'}
    if old==[row]:return 1
    # A physical collectible/descendant may occupy one place at a time.
    duplicates=[v for v in inv['BatchItems'] if v['BatchItemType']==typ and v['BatchItemUid']==uid and slotkey(v)!=slotkey(req)]
    if typ in (5,12,15,16):need(not duplicates,5,'Item already displayed elsewhere')
    if old and old[0]['BatchItemType']==typ and old[0]['BatchItemUid']==uid:
        # Rotation/outfit changes preserve decorations and poses attached here.
        inv['BatchItems'][:]=[v for v in inv['BatchItems'] if slotkey(v)!=slotkey(req)]
    else:remove(tx,old)
    inv['BatchItems'].append(row);return 1

def apply(tx,proc,req):
    inv=inventory(tx)
    if proc==129:
        from collections import Counter
        boxes=req['Bundle']['ItemBoxList'];need(1<=len(boxes)<=200)
        ids=[v['Uid'] for v in boxes];need(len(set(ids))==len(ids))
        rewards=Counter()
        for item in boxes:
            need(item['Type']==15)
            owned,data=collectible(tx,item['Uid'])
            need(data['Decomposable'],2,'Collectible cannot be dismantled')
            need(not any(v['BatchItemType']==15 and v['BatchItemUid']==owned['Uid'] for v in inv['BatchItems']),2,'Remove displayed collectible before dismantling')
            for reward in data['DecomposeRewards']:
                r=reward['RewardItem'];rewards[r['Type'],r['Reference']['TemplateId']]+=reward['RewardCount']
            tx.deleted.append(dict(Type=15,Uid=owned['Uid']))
        tx.read('material_inventory')['Collectibles'][:]=[v for v in tx.read('material_inventory')['Collectibles'] if v['Uid'] not in ids]
        inv['ExpandCollectibleSlots'][:]=[v for v in inv['ExpandCollectibleSlots'] if v['CollectibleUid'] not in ids]
        results=[]
        for (kind,tid),count in sorted(rewards.items()):
            need(0<count<=2147483647)
            tx.grant(kind,tid,count);results.append(dict(TemplateId=tid,Type=kind,Count=count))
        return dict(Reason=1,ItemList=results)
    if proc==3401:return batch(tx,req)
    if proc==3402:
        room(tx,req['AgitTid'])
        remove(tx,[v for v in inv['BatchItems'] if v['AgitTid']==req['AgitTid'] and v['AgitNpc']==req['AgitNpc']]);return 1
    if proc==3404:
        data=room(tx,req['AgitTid'],locked=True);row=dict(AgitTid=req['AgitTid'])
        if not data['Extendable'] or row in inv['ExpandAgitRooms']:return 1
        cost(tx,data['UnlockData']);inv['ExpandAgitRooms'].append(row);return 1
    if proc in (3405,3406):
        if proc==3405:
            item,_=collectible(tx,req['CollectibleUid']);npc=next((v for v in rows('M1AgitNpcData') if v['LinkedItem'] and v['LinkedItem']['TemplateId']==item['Tid']),None)
            need(npc is not None)
            placement=next((v for v in inv['BatchItems'] if v['BatchItemType']==15 and v['BatchItemUid']==item['Uid']),None)
            need(placement is not None,4,'Decoration is not placed')
            req=dict(AgitTid=placement['AgitTid'],AgitNpc=dict(AgitNpcTid=npc['TemplateId'],AgitNpcUid=item['Uid']),AgitSlot=req['AgitSlot'])
        data,slot,expanded,row=destination(tx,req,locked=True)
        if not slot['Extendable'] or row in expanded:return 1
        cost(tx,data['UnlockData']);expanded.append(deepcopy(row));return 1
    if proc==3411:
        npc=by_id('M1NpcData').get(req['GuideTid']);need(npc and any(v['ServiceType']==76 for v in npc['Services']))
        data=by_id('M1CollectibleItemData').get(req['CollectibleTid'])
        need((not req['Equip'] and req['CollectibleTid']==0) or (data and data['Category']==6))
        # The default guide body is intrinsic; alternate bodies must be owned.
        need(not req['Equip'] or req['CollectibleTid']==266600001 or any(v['Tid']==req['CollectibleTid'] for v in tx.read('material_inventory')['Collectibles']),3,'Guide outfit not owned')
        row=next((v for v in inv['GuideVisualInventory'] if v['NpcTid']==req['GuideTid']),None)
        if row is None:row=dict(NpcTid=req['GuideTid'],Parts=[]);inv['GuideVisualInventory'].append(row)
        row['Parts']=[dict(CollectibleTid=req['CollectibleTid'])] if req['Equip'] else [];return 1
    if proc==3408:
        data,_,_,_=destination(tx,req)
        need(any(slotkey(v)==slotkey(req) and v['BatchItemType']==5 for v in inv['BatchItems']),4,'No displayed character')
        pose=req['BatchFixedPoseMotionTid'];definition=by_id('M1PoseMotionItemData').get(pose)
        if req['Fix']:
            need(definition and any(v['LocoType']==data['LocoType'] for v in definition['AssetData']))
            need(any(v['Tid']==pose for v in tx.read('material_inventory')['Collectibles']),3,'Pose not owned')
        row=next((v for v in inv['BatchPoseMotions'] if slotkey(v)==slotkey(req)),None)
        if row is None:row={k:deepcopy(req[k]) for k in ('AgitTid','AgitNpc','AgitSlot')};row['BatchFixedPoseMotions']=[];inv['BatchPoseMotions'].append(row)
        value=dict(Id=pose)
        if req['Fix'] and value not in row['BatchFixedPoseMotions']:row['BatchFixedPoseMotions'].append(value)
        if not req['Fix']:row['BatchFixedPoseMotions'][:]=[v for v in row['BatchFixedPoseMotions'] if pose and v!=value]
        return 1
    from housing_social import apply as social
    return social(tx,proc,req)

def placement_notices(tx,proc,req):
    """3410 drives the native Agit cache, scene actors and placement UI."""
    if proc not in (3401,3402):return []
    from collection_schemas import AGIT_BATCH_ITEM
    schema=[('AccountUid','i64'),('AddOrUpdate',('array',AGIT_BATCH_ITEM)),('Delete',('array',AGIT_BATCH_ITEM))]
    current={slotkey(v):v for v in inventory(tx)['BatchItems']}
    previous={slotkey(v):v for v in tx.original['agit_inventory']['BatchItems']}
    adds=[deepcopy(v) for k,v in current.items() if previous.get(k)!=v]
    deleted={k:deepcopy(v) for k,v in previous.items() if k not in current}
    if proc==3401:
        key=slotkey(req)
        if req['Batch']:
            # Retries also repair a missed client update without duplicating SQL rows.
            if not any(slotkey(v)==key for v in adds):adds.append(deepcopy(current[key]))
        else:deleted.setdefault(key,{k:deepcopy(req[k]) for k in ('AgitTid','AgitNpc','AgitSlot')})
    else:
        # An NPC-wide clear must also remove stale client slots after a retry.
        npc=by_id('M1AgitNpcData').get(req['AgitNpc']['AgitNpcTid'])
        need(npc is not None,2,'Display NPC template is unavailable')
        for slot in npc['Slots']:
            row=dict(AgitTid=req['AgitTid'],AgitNpc=deepcopy(req['AgitNpc']),
                     AgitSlot=dict(AgitSlotTid=slot['Slot']['TemplateId'],AgitSlotIndex=slot['Index']))
            deleted.setdefault(slotkey(row),row)
    for row in deleted.values():
        # Native 4078f50 erases a slot when BOTH item type and UID are zero.
        row.update(BatchItemType=0,BatchItemUid=0,BatchItemRotate=0.,BatchItemCustomizeLoadoutSlot=0)
    return [(3410,encode(schema,dict(AccountUid=tx.uid,AddOrUpdate=adds,Delete=list(deleted.values()))))]

def handle(service,account,proc,body):
    req=flatten(parse(request_schema(proc),body));uid=account['AccountUid'];res=response_schema(proc)
    if proc!=3416 and req['AccountUid']!=uid:raise ProtocolError('nested request account mismatch')
    r=req.get('Request',req)
    context=dict(agit_tid=r.get('AgitTid',0),npc_tid=r.get('AgitNpc',{}).get('AgitNpcTid',0),npc_uid=r.get('AgitNpc',{}).get('AgitNpcUid',0),
                 slot_tid=r.get('AgitSlot',{}).get('AgitSlotTid',0),slot_index=r.get('AgitSlot',{}).get('AgitSlotIndex',-1),
                 item_uid=r.get('BatchItemUid',r.get('CollectibleUid',0)),item_type=r.get('BatchItemType',0))
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            result=apply(tx,proc,req.get('Request',req))
            response=dict(Notification=result)
            payload=encode(res,project(res,response))
            placement=placement_notices(tx,proc,r)
            notices=tx.flush()+placement
            reply=GameReply(payload,notices);reply.notices_before_reply=True
    except Reject as exc:
        response=defaults(res)
        if res[0][1]=='i32':response['Notification']=exc.reason
        elif 'ErrorCode' in response['Notification']:response['Notification']['ErrorCode']=exc.reason
        elif 'Reason' in response['Notification']:response['Notification']['Reason']=exc.reason
        service.event('GameService','housing_rejected',procedure=proc,reason=exc.reason,detail=str(exc),request_context=context)
        return GameReply(encode(res,response))
    service.event('GameService','housing_saved',procedure=proc,request_context=context)
    return reply
