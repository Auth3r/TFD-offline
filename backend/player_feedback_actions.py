"""Atomic equipment actions; failed requests never consume player resources."""
import random
from runtime_content import rows,by_id,by_name
from interaction_inventory import Reject,equipment,singleton
from ancestor_reroll import payment
from session_state import read,write
from equipment_rewards import (quality_range, t4_quality_definition, roll_t4_options,
                               roll_t4_perks, t4_notice, t4_wire_options)
from feedback_actions import roll_vehicle_option, save_vehicle_options, vehicle_option_levels

FEATURE='t4-option-nomination'

def pay(tx,category,tier,locked=0):
    rule=next((r for r in rows('M1RandomOptionChangeData',False) if r['Category']==category and r['OptionLockStep']==locked),None)
    cost=next((r['Cost'] for r in (rule or {}).get('CostByTier',[]) if r['Tier']==tier),None)
    if cost is None:raise Reject(3,'No configured reroll cost')
    payment(tx,cost)

def t4(tx,proc,req,rng):
    box=req.get('Request',req)['Item']
    if box['Type']!=2:raise Reject(3,'Expected a weapon instance')
    item=equipment(tx,box);weapon=by_id('M1WeaponData').get(item['Tid'])
    if not weapon or not weapon['T4DetailData']:raise Reject(3,'Weapon has no transcendent abilities')
    growth=tx.read('gear_growth');entry=next((v for v in growth['T4AdditionalInfo'] if v['EquipmentUid']==item['Uid']),None)
    if entry is None:raise Reject(3,'Transcendent weapon growth missing')
    pending=read(tx.db,tx.uid,FEATURE,item['Uid'],None)
    if proc==165:
        if pending is None:raise Reject(3,'No nominated weapon options')
        if req['Change']:
            entry['RandomOptions']=[dict(v,StatValue=v['StatValue']['Value']) for v in pending['NominatedSlotOptions']]
            t4_notice(tx,entry)
        write(tx.db,tx.uid,FEATURE,item['Uid'],None)
        return True
    rule = quality_range(item['Quality'])
    quality = t4_quality_definition(weapon, rule['QualityRange'])
    misc=singleton('M1T4WeaponDetailMiscData')
    if proc==163:
        if pending is not None:return pending
        options = t4_wire_options(roll_t4_options(item['Quality'], rule, quality, misc['PointRatioBase'], rng))
        if entry['RandomOptionRerollCount']>=2147483647:raise Reject(3,'Reroll count exhausted')
        pay(tx,4,4);entry['RandomOptionRerollCount']+=1;t4_notice(tx,entry)
        result=dict(Result=1,NominatedSlotOptions=options,RerollCount=entry['RandomOptionRerollCount'])
        write(tx.db,tx.uid,FEATURE,item['Uid'],result)
        return result
    locked=[v['Value'] for v in req['Request']['FixedOptionIndixes']['OptionIndexes']]
    count=misc['RandomSubPerkCount']
    if len(set(locked))!=len(locked) or any(i<0 or i>=count for i in locked) or len(locked)>=count:raise Reject(3,'Invalid locked sub-perk slots')
    old={v['Index']:v for v in entry['SubPerks']}
    if any(i not in old for i in locked):raise Reject(3,'Cannot lock a missing sub-perk')
    chosen = roll_t4_perks(quality, count, rng, (old[i] for i in locked))
    if entry['SubPerkRerollCount']>=2147483647:raise Reject(3,'Reroll count exhausted')
    pay(tx,5,4,len(locked));entry['SubPerks']=chosen;entry['SubPerkRerollCount']+=1
    t4_notice(tx,entry);return True

def vehicle(tx,req,rng):
    tid=req['Tid']['Id'];inv=tx.read('support_inventory')
    owned=next((v for v in inv['Vehicles'] if v['Tid']==tid),None)
    definition=by_id('M1VehicleData').get(tid)
    if not owned or not definition:raise Reject(3,'Vehicle is not owned')
    options = [roll_vehicle_option(tid, lv, rng) for lv in vehicle_option_levels(definition, owned['Level'])]
    if not options:raise Reject(3,'No vehicle option slots unlocked')
    pay(tx,3,definition['Tier'])
    save_vehicle_options(tx, tid, options, replace_all=True)
    return True

def perk(tx,req):
    a,b=req['ItemUid'],req['ResourceItemUid'];tid=req['Perk']['Id']
    if a['Type']!=2 or b['Type']!=2 or a['Uid']==b['Uid']:raise Reject(3,'Distinct weapon material required')
    target=equipment(tx,a);material=equipment(tx,b);definition=by_id('M1WeaponData').get(target['Tid'])
    if not definition or not definition['Perk'] or definition['Perk']['TemplateId']!=tid or material['Tid']!=target['Tid']:raise Reject(3,'Weapon material or perk does not match')
    from equipment_decompose import protected_uids
    presets=tx.read('equipment_presets')['Presets']
    if material['TagStatus']>=2 or material['Uid'] in protected_uids(tx) or any(v.get('ItemUid')==material['Uid'] for p in presets for v in p['WearingList']):raise Reject(3,'Material weapon is equipped, protected or in a preset')
    growth=tx.read('gear_growth');current=next((v for v in growth['Perks'] if v['EquipmentTid']==target['Tid'] and v['PerkTid']==tid),None)
    level=current['Level'] if current else 0
    perk_row=by_name('M1PerkData').get(definition['Perk'].get('RowName'))
    if not perk_row or perk_row.get('TemplateId')!=tid:raise Reject(3,'Unique ability definition not found')
    nextlevel=next((v for v in perk_row['DetailDataList'] if v['EnchantLevel']==level+1),None)
    if nextlevel is None:raise Reject(3,'Unique ability already at maximum')
    payment(tx,[dict(ItemType=v['Type'],Id=v['Id'],Amount=v['Amount']) for v in nextlevel['EnchantRequiredItems']])
    if current is None:current=dict(EquipmentTid=target['Tid'],PerkTid=tid,Level=0);growth['Perks'].append(current)
    current['Level']=level+1
    tx.extra.setdefault('Perks',[]).append(dict(EquipmentTid=dict(Id=target['Tid']),PerkTid=dict(Id=tid),Level=current['Level']))
    tx.remove_equipment([material['Uid']])
    return 1

def handle(service,account,proc,body):
    from player_feedback_schemas import request_schema,response_schema
    from protocol import ProtocolError
    from wire_schemas import parse,encode,defaults
    from inventory_transactions import InventoryTransaction
    from world_progress import GameReply
    req = parse(request_schema(proc), body)
    uid = account['AccountUid']
    if req['AccountUid']!=uid:raise ProtocolError('Equipment action account mismatch')
    result_schema=response_schema(proc);response=defaults(result_schema)
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid);rng=random.SystemRandom()
            if proc==1602:
                from random_exchange import buy
                response['Notification']=buy(tx,req,rng)
            else:response['Notification']=t4(tx,proc,req,rng) if proc in (163,164,165) else vehicle(tx,req,rng) if proc==3501 else perk(tx,req)
            notices=tx.flush();payload=encode(result_schema,response)
    except Reject as exc:
        if proc==163:response['Notification']['Result']=exc.reason
        elif proc==1602:response['Notification']['reason']=exc.reason
        elif proc==1801:response['Notification']=exc.reason
        service.event('GameService','equipment_action_rejected',procedure=proc,reason=exc.reason,detail=str(exc))
        return GameReply(encode(result_schema,response))
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    service.event('GameService','equipment_action_saved',procedure=proc,notifications=[p for p,_ in notices])
    return reply
