"""Inventory actions recovered from the November 4 player feedback."""
from collections import Counter
import random
from runtime_content import by_id,rows
from interaction_inventory import Reject,equipment,consume,singleton
from equipment_rewards import draw_random_option
from ancestor_reroll import payment
from item_box_schemas import box

def upgrade(tx,req):
    item=equipment(tx,req['ItemUid']);data=by_id('M1EquipmentData')[item['Tid']]
    if data['CategoryType'] not in (1,2):raise Reject(3,'Only weapons support level injection')
    from weapon_progress import highest_weapon_level
    obtained=highest_weapon_level(tx)
    level=max((v['Level'] for v in data['Lv'] if v['Level']<=obtained),default=0)
    if item['Level']>=level:raise Reject(3,'Weapon already at highest obtained level')
    rule=next((v for v in rows('M1ItemLevelUpgradeData') if v['TargetTier']==data['TierType']),None)
    if not rule:raise Reject(3,'No weapon level injection rule')
    previous=item['Level']
    payment(tx,rule['RequiredItems']);item['Level']=level
    tx.weapon_level_upgrade=dict(item_uid=item['Uid'],tid=item['Tid'],
        level_before=previous,level_after=level,highest_weapon_level=obtained)
    tx.updated.append(box(2,item))
    return dict(req['ItemUid'])

def decompose(tx,req):
    packs=req['ItemPackBundle']['ItemPacks'];amounts=Counter();rewards=Counter()
    if not packs or len(packs)>singleton('M1BalanceData')['JunkDecomposeMaxCount']:raise Reject(3,'Invalid consumable decomposition count')
    for p in packs:
        info=p['ItemInfo'];tid=info['TemplateId']
        if info['Type']!=3 or p['Count']<=0:raise Reject(3,'Invalid consumable material')
        amounts[tid]+=p['Count']
    for tid,count in amounts.items():
        data=by_id('M1ConsumableItemData').get(tid)
        if not data or not data['Decomposable'] or not data['DecomposeRewards']:raise Reject(3,'Consumable cannot be decomposed')
        for r in data['DecomposeRewards']:
            ref=r['RewardItem']['Reference'];kind=r['RewardItem']['Type']
            if not ref or not ref['lookup_verified'] or r['RewardCount']<=0:raise Reject(3,'Invalid decomposition reward')
            rewards[kind,ref['TemplateId']]+=count*r['RewardCount']
        consume(tx,tid,count)
    for (kind,tid),count in rewards.items():
        if count>=2**63:raise Reject(3,'Decomposition reward overflow')
        if kind==3:
            owned=next((r['Count'] for r in tx.read('material_inventory')['Consumables'] if r['Tid']==tid),0)
            if owned+count>by_id('M1ConsumableItemData')[tid]['MaxCapacity']:raise Reject(5,'Decomposition reward exceeds item capacity')
        tx.grant(kind,tid,count)
    return 1

def title(tx,req):
    inv=tx.read('title_inventory');owned={r['Id'] for r in inv['GainTitles']}
    for key,typ in (('PrefixTitleId',0),('SuffixTitleId',1)):
        tid=req[key]['Id'];data=by_id('M1TitleData').get(tid)
        if tid and (tid not in owned or not data or data['Type']!=typ):raise Reject(3,'Title is not owned or has the wrong type')
    inv.update(PrefixTitle=req['PrefixTitleId']['Id'],SuffixTitle=req['SuffixTitleId']['Id'])
    return 1

def roll_vehicle_option(tid, level, rng):
    group = by_id('M1RandomOptionGroupData')[level['RandomOptionGroupId']['TemplateId']]
    option = draw_random_option(group, 'ChangeRate', set(), rng)
    return dict(Level=level['Level'], Tid=tid, OptionTid=option['Tid'], StatValue=option['StatValue'])


def save_vehicle_options(tx, tid, options, *, replace_all):
    inventory = tx.read('support_inventory')
    levels = {row['Level'] for row in options}
    kept = [row for row in inventory['VehicleRandomOptions']
            if row['Tid'] != tid or (not replace_all and row['Level'] not in levels)]
    inventory['VehicleRandomOptions'] = kept + options
    tx.extra.setdefault('VehicleRandomOptions', []).extend(
        dict(row, Tid=dict(Id=tid), OptionTid=dict(Id=row['OptionTid']), StatValue=dict(Value=row['StatValue']))
        for row in options)


def vehicle_option_levels(definition, level):
    return [row for row in definition['Lv'] if row['Level'] <= level and row['RandomOptionGroupId']]


def fill_missing_vehicle_options(tx, definition, level, rng=None):
    tid = definition['TemplateId']
    existing = {row['Level'] for row in tx.read('support_inventory')['VehicleRandomOptions'] if row['Tid'] == tid}
    missing = [row for row in vehicle_option_levels(definition, level) if row['Level'] not in existing]
    if missing:
        rng = rng if rng is not None else random.SystemRandom()
        options = [roll_vehicle_option(tid, row, rng) for row in missing]
        save_vehicle_options(tx, tid, options, replace_all=False)


def level_vehicle(tx,req,rng):
    tid=req['Tid']['Id'];inv=tx.read('support_inventory');data=by_id('M1VehicleData').get(tid)
    owned=next((v for v in inv['Vehicles'] if v['Tid']==tid),None)
    if not owned or not data:raise Reject(3,'Vehicle is not owned')
    level=owned['Level']+1;lv=next((v for v in data['Lv'] if v['Level']==level),None)
    cost=next((v for v in singleton('M1VehicleMiscData')['LevelUpCost'] if v['NextLevel']==level),None)
    if not lv or not cost:raise Reject(3,'Vehicle already at maximum level')
    payment(tx,cost['RequiredItem']);owned['Level']=level
    tx.updated.append(box(16,owned))
    fill_missing_vehicle_options(tx, data, level, rng)
    mastery=int(cost['RewardMasteryExp'])
    if mastery:
        from experience_rewards import award_mastery, MasteryOverflow
        try:
            tx.effect_notices.append(award_mastery(tx.db, tx.uid, mastery))
        except MasteryOverflow as exc:
            raise Reject(3, 'Vehicle mastery overflow') from exc
    return True

def handle(service,account,proc,body,context=None):
    from feedback_schemas import request_schema,response_schema,ONEWAY
    from protocol import ProtocolError
    from wire_schemas import parse,encode,defaults
    from inventory_transactions import InventoryTransaction
    from world_progress import GameReply
    req = parse(request_schema(proc), body)
    uid = account['AccountUid']
    if proc in (10803,10807,10808):
        from mission_wave_actions import handle as wave
        return wave(service,account,proc,req,context)
    if req['AccountUid']!=uid:raise ProtocolError('Feedback action account mismatch')
    if proc in (11401,11402,11403,11404):
        from time_trial_actions import handle as trial
        return trial(service,account,proc,req,context)
    s=response_schema(proc);value=defaults(s)
    try:
        with service.store.connection() as db:
            db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
            if proc==118:result=upgrade(tx,req)
            elif proc==125:result=decompose(tx,req)
            elif proc==2202:result=title(tx,req)
            elif proc==3500:result=level_vehicle(tx,req,random.SystemRandom())
            elif proc==1706:
                from event_dice_actions import roll
                result=roll(tx,req)
            elif proc in (110,605,1703,1704,3800,3802,3804):
                from account_feedback_actions import apply
                result=apply(tx,proc,req)
            else:raise ValueError('Unknown feedback action')
            value['Notification']=result;notices=tx.flush();payload=encode(s,value)
    except Reject as exc:
        if proc in (110,125,2202,3802,3804):value['Notification']=exc.reason
        elif proc==3800:value['Notification']=dict(JumpingResultDataList=[dict(Reason=exc.reason,JumpingTid=dict(Id=0),EquipDataList=[])])
        service.event('GameService','feedback_action_rejected',procedure=proc,reason=exc.reason,detail=str(exc))
        return GameReply(encode(s,value))
    reply=GameReply(payload,notices);reply.notices_before_reply=True
    details=getattr(tx,'weapon_level_upgrade',{}) if proc==118 else {}
    if proc in (1703,1704):
        details=dict(event_tid=result['EventId']['Id'],count=result['Count'],rewarded_index=result['LastRewardIndex'])
    service.event('GameService','feedback_action_saved',procedure=proc,notifications=[p for p,_ in notices],**details)
    return reply
