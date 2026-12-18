"""Handlers for requests observed in the October 29 client session.

Read responses represent this local account's persisted state. They do not
claim that online matchmaking, global trading, or instance AI is implemented.
"""
from protocol import utc_ticks as ticks
from collections import Counter
from copy import deepcopy
import random
from protocol import ProtocolError
from wire_schemas import defaults,parse,encode
from network_expansion_schemas import NAMES,ONEWAY,request_schema,response_schema,response_tail
from world_progress import GameReply
from runtime_content import by_id,rows
from inventory_transactions import InventoryTransaction,project
from item_box_schemas import box
from support_items import rune_by_uid, equipped_rune_ids

QUERY_KEYS={1401:'mailbox',1603:'random_shop_purchases',1901:'platform_achievements',
    2504:'codex_tracking',2800:'equipment_presets',2900:'season_info',3201:'tuning_info',
    3600:'world_quests',3601:'world_buffs',11405:'time_trials',1327:'void_erosion_entrance',1328:'trial_entrance'}

def collections():
    from network_expansion_schemas import schema as expansion_schema
    return {key: expansion_schema('M1Response_' + NAMES[proc])[0][1] for proc, key in QUERY_KEYS.items()}

class Reject(ValueError):
    def __init__(self,reason):self.reason=reason

def equipped_rune_uids(tx):
    # A module is shared by loadouts. EquipCount counts references, not physical
    # copies: several character/weapon presets may all use the same single card.
    return {uid for uid in equipped_rune_ids(tx.read('rune_loadouts')['Values']) if uid}


def available_rune_copies(row, equipped):
    # A single module can appear in several loadouts. Old saves may lack the cached count.
    reserved = bool(row['EquipCount']) or row['Uid'] in equipped
    return max(0, row['StackCount'] - int(reserved))

def consume_rune(tx,group,row,count):
    row['StackCount']-=count
    if row['StackCount']:
        tx.updated.append(box(4,dict(row,Tid=group['Tid'])))
    else:
        inv=tx.read('support_inventory');group['Items'].remove(row)
        if not group['Items']:inv['Runes'].remove(group)
        for key in ('RuneAdditionalInfos','TriggerRuneOptionInfos','AncestorRuneInfos','AncestorRuneOptionInfos'):
            inv[key]=[r for r in inv[key] if r['RuneUid']!=row['Uid']]
        tx.deleted.append(dict(Type=4,Uid=row['Uid']))


def equipment_sale_price(row, definition):
    if not definition:
        raise Reject(5)
    level = next((entry for entry in definition['Lv'] if entry['Level'] == row['Level']), None)
    if level is None:
        raise Reject(5)
    price, currency = level['SellingPrice'], definition['SellingType']
    if price <= 0 or not currency:
        raise Reject(7)
    return currency, price


def sell_equipment_junk(tx, item_type):
    from equipment_decompose import protected_uids

    if item_type != 2:
        raise Reject(4)
    protected = protected_uids(tx)
    protected.update(entry['ItemUid'] for preset in tx.read('equipment_presets')['Presets']
                     for entry in preset['WearingList'] if entry['ItemTid']['Type'] == 2)
    selected = [row for row in tx.read('equipment_inventory')['Equipments']
                if row['TagStatus'] == 1 and not row['WareHouseType'] and row['Uid'] not in protected]
    if not selected:
        raise Reject(3)

    definitions = by_id('M1EquipmentData')
    currencies = by_id('M1CurrencyData')
    payout = Counter()
    for row in selected:
        currency, price = equipment_sale_price(row, definitions.get(row['Tid']))
        if currency not in currencies:
            raise Reject(7)
        payout[currency] += price

    tx.remove_equipment(row['Uid'] for row in selected)
    for currency, amount in payout.items():
        tx.currency(currency, amount)
    return 1


def sell(tx,request):
    kind,item_uid=request['ItemUid']['Type'],request['ItemUid']['Uid'];count=request['Count']
    if count<=0:raise Reject(14)
    if kind==2:
        inv=tx.read('equipment_inventory');row=next((r for r in inv['Equipments'] if r['Uid']==item_uid),None)
        if row is None:raise Reject(3)
        if count!=1:raise Reject(14)
        if row['TagStatus']>=2 or row['WareHouseType'] or any(r['EquipmentUid']==item_uid for r in inv['WearingList']):raise Reject(7)
        currency,price=equipment_sale_price(row,by_id('M1EquipmentData').get(row['Tid']))
        tx.remove_equipment([item_uid])
    elif kind==3:
        inv=tx.read('material_inventory');row=next((r for r in inv['Consumables'] if r['Uid']==item_uid),None)
        if row is None:raise Reject(3)
        if count>row['Count']:raise Reject(14)
        data = by_id('M1ConsumableItemData')[row['Tid']]
        price, payout = data['SellingPrice'], data['SellingType']
        if price <= 0 or payout['Type'] != 1 or not payout['Reference']:raise Reject(7)
        currency = payout['Reference']['TemplateId']
        tx.consume_material_stack(row, count)
    elif kind==4:
        inv=tx.read('support_inventory');group,row=rune_by_uid(inv,item_uid)
        if row is None:raise Reject(3)
        if count>row['StackCount']:raise Reject(14)
        if row['EquipCount'] or row['WareHouseType'] or any(r['RuneUid']==item_uid and r['TagStatus']>=2 for r in inv['RuneAdditionalInfos']):raise Reject(7)
        data=(by_id('M1RuneData').get(group['Tid'])
              or by_id('M1TriggerRuneData').get(group['Tid'])
              or by_id('M1AncestorRuneData').get(group['Tid']))
        if data is None:raise Reject(3)
        price=data['SellingPrice'];currency=data['SellingType']
        if price<=0 or not currency:raise Reject(7)
        consume_rune(tx,group,row,count)
    elif kind==5:
        from character_dismissal import dismiss,DismissRejected
        try:dismiss(tx,item_uid,count)
        except DismissRejected as exc:raise Reject(exc.reason) from exc
        return
    else:raise Reject(2 if kind==1 else 4)
    tx.currency(currency,price*count)

def compose_group(tx,selected,rules,rng):
    inv=tx.read('support_inventory')
    tier=max(d['RuneTierType'] for _,_,_,d in selected)
    cost=next((r for r in rules['CostDataList'] if r['Tier']==tier),None)
    if cost is None:raise Reject(15)
    currency=tx.currency_balance(cost['CurrencyType'], missing=None)
    if currency is None or currency<int(cost['Amount']):raise Reject(29)
    groups=list(by_id('M1RuneComposeData').values())
    weights=[sum(next((w['GroupWeight'] for w in g['ResourceWeightList'] if w['Tier']==d['RuneTierType']),0)*c for _,_,c,d in selected) for g in groups]
    if not sum(weights):raise Reject(15)
    reward_group=rng.choices(groups,weights=weights,k=1)[0]
    rewards=reward_group['RewardDataList'];weights=[]
    classes={d['RuneClassType'] for _,_,_,d in selected};sockets={d['RuneSocketType'] for _,_,_,d in selected}
    for r in rewards:
        weight=r['RewardWeight']
        if len(classes)==1 and r['ClassType'] in classes:weight+=rules['AdditionalRewardWeightByClass']
        if len(sockets)==1 and r['SocketType'] in sockets:weight+=rules['AdditionalRewardWeightBySocket']
        weights.append(weight)
    candidates=rng.choices(rewards,weights=weights,k=1)[0]['RuneDataList']
    tid=rng.choice(candidates)['TemplateId'];new=not any(g['Tid']==tid for g in inv['Runes'])
    for group,row,count,_ in selected:consume_rune(tx,group,row,count)
    tx.currency(cost['CurrencyType'],-int(cost['Amount']));tx.grant(4,tid)
    return {'Result':1,'RewardTemplateIdList':[{'Id':tid}],'NewAcquireTemplateIdList':[{'Id':tid}] if new else []}

def compose(tx,request,rng):
    ingredients=request['Runes']['Runes'];counts=Counter()
    for r in ingredients:
        if r['Count']<=0:raise Reject(28)
        counts[r['RuneUid']]+=r['Count']
    misc=rows('M1RuneComposeMiscData',require_lookup=False)
    if len(misc)!=1:raise ValueError('Ambiguous rune composition rules')
    rules=misc[0];size=rules['ComposeTargetCount'];total=sum(counts.values())
    if size<=0 or not total or total%size:raise Reject(28)
    inv=tx.read('support_inventory');definitions=by_id('M1RuneData')
    selected={};equipped=equipped_rune_uids(tx)
    # Validate the entire request before consuming any stack. The caller's SQL
    # savepoint also rolls back all batches when a later currency check fails.
    for uid,count in counts.items():
        group,row=rune_by_uid(inv,uid)
        if row is None or row['StackCount']<count:raise Reject(5)
        data=definitions.get(group['Tid'])
        if data is None:raise Reject(15)
        if count > available_rune_copies(row, equipped):raise Reject(19)
        if row['WareHouseType'] or not data['Composable'] or any(r['RuneUid']==uid and r['TagStatus']>=2 for r in inv['RuneAdditionalInfos']):raise Reject(33)
        selected[uid]=(group,row,data)
    result=dict(Result=1,RewardTemplateIdList=[],NewAcquireTemplateIdList=[])
    batch=[];remaining=size;new_ids=set()
    # Preserve the client's four-slot order: class/socket bonuses and price
    # belong to each group of four, not the highest tier of the whole batch.
    for ingredient in ingredients:
        group,row,data=selected[ingredient['RuneUid']];count=ingredient['Count']
        while count:
            take=min(count,remaining);batch.append((group,row,take,data))
            count-=take;remaining-=take
            if not remaining:
                reward=compose_group(tx,batch,rules,rng)
                result['RewardTemplateIdList'].extend(reward['RewardTemplateIdList'])
                for item in reward['NewAcquireTemplateIdList']:
                    if item['Id'] not in new_ids:
                        new_ids.add(item['Id']);result['NewAcquireTemplateIdList'].append(item)
                batch=[];remaining=size
    return result

def decompose(tx,request):
    counts=Counter()
    for r in request['Runes']['Runes']:
        if r['Count']<=0:raise Reject(20)
        counts[r['RuneUid']]+=r['Count']
    if not counts:raise Reject(20)
    inv=tx.read('support_inventory');selected=[];rewards=Counter();equipped=equipped_rune_uids(tx)
    for uid,count in counts.items():
        group,row=rune_by_uid(inv,uid)
        if row is None or row['StackCount']<count:raise Reject(5)
        if count > available_rune_copies(row, equipped):raise Reject(19)
        data=(by_id('M1RuneData').get(group['Tid'])
              or by_id('M1TriggerRuneData').get(group['Tid'])
              or by_id('M1AncestorRuneData').get(group['Tid']))
        if not data or not data['Decomposable'] or row['WareHouseType'] or any(r['RuneUid']==uid and r['TagStatus']>=2 for r in inv['RuneAdditionalInfos']):raise Reject(15)
        detail=next((r for r in data['DetailDataList'] if r['EnchantLevel']==row['Enchant']),None)
        if not detail:raise Reject(15)
        for reward in detail['DecomposeRewardCurrencies']:rewards[reward['Type']]+=int(reward['Value'])*count
        selected.append((group,row,count))
    for group,row,count in selected:consume_rune(tx,group,row,count)
    for kind,amount in rewards.items():tx.currency(kind,amount)
    return 1

def codex(tx):
    found=set()
    for r in tx.db.execute('SELECT template_id FROM characters WHERE account_uid=?',(tx.uid,)):found.add((5,r[0]))
    for r in tx.read('equipment_inventory')['Equipments']:found.add((2,r['Tid']))
    for key,kind in [('Consumables',3),('Collectibles',15),('RecordInfos',9)]:
        for r in tx.read('material_inventory')[key]:found.add((kind,r['Tid']))
    for key,kind in [('Runes',4),('FellowInfos',12),('Vehicles',16)]:
        for r in tx.read('support_inventory')[key]:found.add((kind,r['Tid']))
    for r in tx.read('customize_inventory')['GainItems']:found.add((7,r['Tid']))
    for r in tx.read('title_inventory')['GainTitles']:found.add((8,r['Id']))
    # Discovery survives consuming/selling an item and is isolated per account.
    saved=tx.read('codex_discoveries');found.update((r['Type'],r['TemplateId']) for r in saved['ItemInfoList'])
    saved.update(AccountUid=tx.uid,ItemInfoList=[dict(Type=k,TemplateId=t) for k,t in sorted(found)])
    return saved

def period_active(ref,now):
    from offline_calendar import period_ended
    if not ref or period_ended(ref):return False
    row=by_id('M1PeriodAdminData').get(ref['TemplateId'])
    return bool(row and int(row['StartTime'])<=now<int(row['EndTime']))

CODEX_TRACKING_TABLES = {1:'M1ResearchData', 2:'M1ConsumableItemData', 3:'M1RuneData',
                         4:'M1EquipmentData', 5:'M1FellowData'}


def update_codex_tracking(tx, proc, request):
    slot = request['Info']['SlotIndex'] if proc == 2502 else request['SlotIndex']
    mastery = tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?', (tx.uid,)).fetchone()
    limits = by_id('M1MasteryLevelData').get(mastery['level'], {}) if mastery is not None else {}
    if not 0 <= slot < limits.get('CodexTargetSlot', 0):
        return False

    trackings = tx.read('codex_tracking')['Trackings']
    if proc == 2503:
        trackings[:] = [entry for entry in trackings if entry['SlotIndex'] != slot]
        return True

    info = request['Info']
    tracking_type = info['TrackingType']
    table = CODEX_TRACKING_TABLES.get(tracking_type)
    if table is None:
        return False
    tid_lookup = info['TrackingTid']['Id']
    target = by_id(table).get(tid_lookup)
    if target is None and tracking_type == 3:
        target = by_id('M1TriggerRuneData').get(tid_lookup) or by_id('M1AncestorRuneData').get(tid_lookup)
    if target is None or not target.get('bShowInCodex', True):
        return False
    material = info['ResearchMaterial']['Id']
    if material:
        if tracking_type != 1:
            return False
        resources = (ingredient['ItemId'] or {} for ingredient in target['ResearchResourceItems'])
        if not any(ref.get('lookup_verified') and ref['TemplateId'] == material for ref in resources):
            return False

    # The native U handler chooses an empty slot. A stale request for a
    # different target must never overwrite the entry now occupying it.
    for entry in trackings:
        if entry['SlotIndex'] == slot:
            return entry == info
        if all(entry[key] == info[key] for key in ('TrackingType','TrackingTid','ResearchMaterial')):
            return False
    trackings.append(info)
    trackings.sort(key=lambda entry: entry['SlotIndex'])
    return True


def handle(service,account,proc,body):
    if proc == 1311:
        from instance_matching import handle as handle_matching
        return handle_matching(service, account, proc, body)
    from mailbox_actions import PROCEDURES as MAIL_PROCEDURES,handle as mail_handle
    if proc in MAIL_PROCEDURES:return mail_handle(service,account,proc,body)
    request=parse(request_schema(proc),body);uid=account['AccountUid']
    # 3700 carries only a template ID; its account is the authenticated session.
    if proc not in (3601,3700) and request['AccountUid']!=uid:raise ProtocolError('nested request account mismatch')
    if proc in ONEWAY:
        service.event('GameService','account_notification_received',procedure=proc)
        return None
    wire_revision = getattr(getattr(service, 'world_profile', None), 'protocol_revision', None)
    layout = response_schema(proc, revision=wire_revision)
    response=defaults(layout);notices=[]
    with service.store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise ProtocolError('unknown account')
        if proc in (409,410,601,603):
            db.execute('SAVEPOINT inventory_action')
            try:
                if proc==410:response['Notification']=compose(tx,request,random.SystemRandom())
                elif proc==409:response['Notification']=decompose(tx,request)
                elif proc==603:response['Notification']=sell_equipment_junk(tx,request['ItemType'])
                else:
                    sell(tx,request);response['Notification'].update(AccountUid=uid,ItemUid=request['ItemUid'],Count=request['Count'],Result=1)
            except Reject as exc:
                # Keep SQL and staged collections atomic, including dismissal's
                # history, currency and character removal.
                db.execute('ROLLBACK TO inventory_action')
                if proc in (409,603):response['Notification']=exc.reason
                else:response['Notification']['Result']=exc.reason
                tx=InventoryTransaction(db,uid)
                if proc in (409,410):
                    service.event('GameService','module_action_rejected',procedure=proc,reason=exc.reason,
                                  requested_stacks=len(request['Runes']['Runes']),
                                  requested_count=sum(r['Count'] for r in request['Runes']['Runes']))
                if proc==601:response['Notification'].update(AccountUid=uid,ItemUid=request['ItemUid'],Count=request['Count'])
            finally:db.execute('RELEASE inventory_action')
        elif proc==4100:
            tid=request['PlayerId']['Id'];revision=request['Revision'];power=request['Value']
            if revision>=0 and power>=0 and db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(uid,tid)).fetchone():
                values=tx.read('combat_power')['Infos'];old=next((r for r in values if r['PlayerId']==tid),None)
                revisions=getattr(service,'_combat_power_revisions',None)
                if revisions is None:revisions={};service._combat_power_revisions=revisions
                seen=revisions.get((uid,tid))
                if old is None:values.append(dict(PlayerId=tid,Revision=revision,Value=power));response['Notification']=True
                elif seen is None or revision>=seen[0]:
                    old.update(Revision=revision,Value=power);response['Notification']=True
                if response['Notification']:revisions[uid,tid]=(revision,power)
                service.event('GameService','combat_power_report',character_tid=tid,revision=revision,value=power,result=response['Notification'])
        elif proc==3700:
            from instance_rotation import erosion_tid
            tid=request['Tid']['Id'];resolved=erosion_tid(tid,ticks())
            response['Notification']['VoidErosionTid']['Id']=resolved
            service.event('GameService','erosion_tid_state',procedure=proc,tid=tid,instance_id=resolved)
        elif proc==161:
            from event_promotions import infos
            response['Notification']=dict(Infos=infos(tx))
        elif proc==2501:response['Notification']=codex(tx)
        elif proc in (2502,2503):response['Notification']=update_codex_tracking(tx,proc,request)
        elif proc in QUERY_KEYS:
            if proc==2800:
                from interaction_presets import repair_support_entries
                repair_support_entries(tx)
            if proc==11405:
                from time_trial_actions import initialize
                initialize(tx)
            if proc==3201:
                from arche_tuning import initialize
                initialize(tx)
            value=deepcopy(tx.read(QUERY_KEYS[proc]));now=ticks()
            if proc==1401:
                from mailbox_actions import is_visible
                value['reason']=1 if request['MailType'] in range(9) else 2
                value['mailList']=[m for m in sorted(value['mailList'],key=lambda m:m['mailId'],reverse=True) if
                    request['MailType'] in (0,m['mailType']) and (not request['LastMailId'] or m['mailId']<request['LastMailId'])
                    and is_visible(m, now)][:100]
            elif proc==1327:
                from instance_rotation import erosion
                value=erosion(tx,value,request['Difficulty'],now)
                if value['Reason']==2:tx.read(QUERY_KEYS[proc]).update(value)
                service.event('GameService','erosion_entrance_state',procedure=proc,difficulty=value['Difficulty'],reason=value['Reason'],step=value['Step'],count=len(value['RotationSteps']),last_play_step=value['LastPlayStep'])
            elif proc==1328:
                from instance_rotation import trial
                value=dict(trial(tx,value,now))
            elif proc==2900:
                from instance_completion import season_at, season_state
                season = season_at(now)
                if season is not None:
                    value = deepcopy(season_state(tx, season))
            if proc in (1328, 2900):
                # Only supply defaults for the verified wire extensions. A
                # missing storage field must still fail strict encoding.
                for key, _ in response_tail(proc, wire_revision):
                    value.setdefault(key, response['Notification'][key])
            response['Notification']=value
        elif proc in (1701,2101):
            state=tx.read('content_clock');now=ticks()
            if proc==1701:
                from offline_calendar import eligible_events
                active=[r['TemplateId'] for r in eligible_events(tx, 'M1EventData', now)]
                state.update(CheckedAt=now,EventIds=[dict(Id=i) for i in active])
            else:
                active=[r['TemplateId'] for r in by_id('M1BattlePassData').values() if period_active(r['PeriodAdminData'],now)]
                state.update(BattlePassIds=[dict(Id=i) for i in active])
            response['Notification']=True
        elif proc==3801:
            from account_feedback_actions import jumping_available
            response['Notification']=jumping_available(tx)
        elif proc in (3901,3907):
            typ=request.get('TradeCountType',request.get('CountType'));mastery=db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(uid,)).fetchone()[0]
            limit=next((r['Count'] for r in by_id('M1MasteryLevelData')[mastery]['TradeCountList'] if r['Type']==typ),0)
            used=next((r['Count'] for r in tx.read('trade_state')['Counts'] if r['Type']==typ),0)
            response['Notification']=max(0,limit-used) if proc==3907 else 2 if typ not in (1,2,3) else 6 if limit==0 else 7 if used>=limit else 1
        elif proc==3905:
            state=tx.read('trade_state');now=ticks()
            if state['AuthUntil']<=now:state['AuthUntil']=now+86400*10000000
            response['Notification']=state['AuthUntil']
        elif proc==3914:
            # Local marketplace has no listings until a supported registration
            # transaction creates them. Never expose another account's storage.
            response['Notification'].update(Result=request['RegisterName']==account['Name'],AccountUid=uid)
        notices.extend(tx.flush())
        # A codec failure must roll back consumed modules and currency too.
        payload=encode(layout,response)
    service.event('GameService','account_request_handled',procedure=proc,
        **({'result':response['Notification']['Result']} if proc in (410,601) else {'result':response['Notification']} if proc in (409,603) else {}))
    reply=GameReply(payload,notices)
    if proc in (409,410,601,603):reply.notices_before_reply=True
    return reply
