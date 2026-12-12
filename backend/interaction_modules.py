"""Module upgrades, activators, polarization and paid preset slots."""
from copy import deepcopy
from inventory_transactions import InsufficientBalance
from runtime_content import by_id,by_name
from interaction_inventory import Reject,owner,consume,singleton,tid,CAPACITY_LIMIT
from support_items import catalog,signed_rune_cost,rune_by_uid,rune_item_index,equipped_rune_ids
from rune_schemas import loadout_notice
from item_box_schemas import box
from storage import selected_player

def charge(tx,rule):
    currency = by_name('M1CurrencyData')[rule['Id']]['TemplateId']
    pay_currency(tx,currency,int(rule['Amount']))

def pay_currency(tx,currency,amount):
    if amount<0:raise ValueError('Invalid upgrade cost')
    try:
        tx.currency(currency, -amount)
    except InsufficientBalance as exc:
        raise Reject(17, 'Not enough upgrade currency') from exc

def recost(tx,o):
    spec=catalog()[0];inv=tx.read('support_inventory')
    items = rune_item_index(inv)
    sockets=__import__('initial_profile').socket_types(o)
    for slot in o['LoadoutSlots']:
        for r in slot['RuneEquips']:
            t,item=items[r['RuneUid']];d=spec['runes'][str(t)];lv=next(v for v in d['Levels'] if v['Level']==item['Enchant'])
            module=d['Socket']
            if d['Kind']=='ancestor':module=next(v['SocketType'] for v in inv['AncestorRuneInfos'] if v['RuneUid']==r['RuneUid'])
            socket=sockets[r['SubClassType'],r['SocketIndex']]
            r['RuneCost']=signed_rune_cost(lv, socket, module)
        slot['Version']+=1

def enchant_target(tx,req):
    uid=req['RuneUid'];inv=tx.read('support_inventory')
    group, item = rune_by_uid(inv,uid['Uid'])
    if uid['Type']!=4 or group is None:raise Reject(5,'Module not owned')
    t=group['Tid'];d=catalog()[0]['runes'][str(t)];target=req['TargetEnchantLevel']
    if item['WareHouseType']!=0 or not d['Enchantable'] or target<=item['Enchant'] or target>max(v['Level'] for v in d['Levels']):
        raise Reject(17,'Invalid module upgrade level')
    return t,item,d

def check_enchant(tx,req):
    t,item,d=enchant_target(tx,req);previous=item['Enchant'];over=[]
    try:
        item['Enchant']=req['TargetEnchantLevel']
        for original in tx.read('rune_loadouts')['Values']:
            if not any(r['RuneUid']==item['Uid'] for s in original['LoadoutSlots'] for r in s['RuneEquips']):continue
            candidate=deepcopy(original);recost(tx,candidate)
            for s in candidate['LoadoutSlots']:
                if any(r['RuneUid']==item['Uid'] for r in s['RuneEquips']) and sum(r['RuneCost'] for r in s['RuneEquips'])>candidate['MaxCapacityBase']:
                    over.append(dict(OwnerTid=deepcopy(candidate['OwnerTid']),LoadoutSlotIndex=s['LoadoutSlotIndex']))
    finally:item['Enchant']=previous
    return dict(Reason=1,CapacityOverSlots=over)

def socket_grant_count(owner):
    """Match native 4166da0: nonzero socket entries minus the base template.

    The trigger UI calls 4087540 -> 4166da0, not Character.ResetCount.
    Older GM/imported profiles can own socket grants without level resets.
    """
    base=catalog()[0]['sockets'].get(str(owner['OwnerTid']['TemplateId']))
    if base is None:raise Reject(52,'Missing native socket definition')
    return max(0,sum(bool(v['RuneSocketType']) for v in owner['RuneSockets'])-
                 sum(bool(v['RuneSocketType']) for v in base))


def apply(tx,proc,req):
    spec=catalog()[0];rules=singleton('M1RuneMiscData');balance=singleton('M1BalanceData')
    if proc==421:
        module=req['RuneUid'];inv=tx.read('support_inventory')
        group, item = rune_by_uid(inv,module['Uid'])
        if module['Type']!=4 or group is None or spec['runes'].get(str(group['Tid']),{}).get('Kind')!='trigger':raise Reject(52,'Trigger module not owned')
        notices=[]
        for o in tx.read('rune_loadouts')['Values']:
            changed=False
            for slot in o['LoadoutSlots']:
                kept=[r for r in slot['RuneEquips'] if r['RuneUid']!=module['Uid']]
                if len(kept)!=len(slot['RuneEquips']):
                    slot['RuneEquips']=kept;slot['Version']+=1;changed=True
            if changed:notices.append(loadout_notice(o))
        item['EquipCount']=0;tx.updated.append(box(4,dict(item,Tid=group['Tid'])))
        return True,notices
    if proc==422:
        module=req['RuneUid'];owners=[];seen=set()
        if module['Type']!=4 or module['Uid']<=0:raise Reject(3,'Invalid module identifier')
        for o in tx.read('rune_loadouts')['Values']:
            key=(o['OwnerTid']['Type'],o['OwnerTid']['TemplateId'])
            if key in seen:continue
            if any(r['RuneUid']==module['Uid'] for slot in o['LoadoutSlots'] for r in slot['RuneEquips']):
                owners.append(dict(o['OwnerTid']));seen.add(key)
        return dict(OwnerList=owners),[]
    if proc==139:return exp(tx,req),getattr(tx,'progress_notices',[])
    if proc==3508:
        t=tid(req['VehicleTid']);inv=tx.read('support_inventory')
        from support_items import ensure_vehicle_parts,Rejected
        try:p=ensure_vehicle_parts(inv,t)
        except Rejected as exc:raise Reject(exc.reason,str(exc)) from exc
        if p['BuyLoadoutSlotCount']>=balance['VehiclePartsLoadOutSlotByCash']:raise Reject(3,'All vehicle presets unlocked')
        charge(tx,singleton('M1VehiclePartsMiscData')['LoadoutSlotExpandRequiredItem'])
        index=balance['VehiclePartsLoadOutSlot']+p['BuyLoadoutSlotCount'];p['BuyLoadoutSlotCount']+=1
        p['Infos'].extend(dict(LoadoutIndex=index,LoadoutName='',SlotType=i,TemplateId=0) for i in range(1,5))
        tx.extra['VehiclePartsInfos']=[p];return True,[]
    if proc==406:
        uid=req['RuneUid'];inv=tx.read('support_inventory');t,item,d=enchant_target(tx,req);target=req['TargetEnchantLevel']
        for lv in d['Levels']:
            if item['Enchant']<lv['Level']<=target:
                for cost in lv['Currencies']:pay_currency(tx,cost['Type'],cost['Value'])
        if item['StackCount']>1:
            spare=dict(item,Uid=tx.allocate(),StackCount=item['StackCount']-1,EquipCount=0)
            next(g for g in inv['Runes'] if g['Tid']==t)['Items'].append(spare)
            info=dict(RuneUid=spare['Uid'],TagStatus=0);inv['RuneAdditionalInfos'].append(info)
            tx.extra.setdefault('RuneAdditionalInfos',[]).append(info);tx.created.append(box(4,dict(spare,Tid=t)))
            item['StackCount']=1
        item['Enchant']=target;notices=[]
        for o in tx.read('rune_loadouts')['Values']:
            if any(r['RuneUid']==uid['Uid'] for s in o['LoadoutSlots'] for r in s['RuneEquips']):
                recost(tx,o)
                for s in o['LoadoutSlots']:
                    if sum(r['RuneCost'] for r in s['RuneEquips'])>o['MaxCapacityBase']:
                        s['RuneEquips']=[r for r in s['RuneEquips'] if r['RuneUid']!=uid['Uid']]
                notices.append(loadout_notice(o))
        item['EquipCount']=sum(equipped == uid['Uid'] for equipped in equipped_rune_ids(tx.read('rune_loadouts')['Values']))
        tx.updated.append(box(4,dict(item,Tid=t)))
        return 1,notices
    o=owner(tx,req.get('OwnerTid',req.get('OwnerTidBox',req.get('Tid'))));typ=o['OwnerTid']['Type'];t=o['OwnerTid']['TemplateId']
    if proc==419:
        if typ!=5 or not any(s['SubClassType']==3 for s in o['RuneSockets']):raise Reject(52,'This owner has no trigger slot')
        # Older GM profiles already persist an open slot. Reconcile the native
        # UI with that committed state on a repeated request, without charging
        # again. Error 53 makes the native success delegate silently skip its
        # cache update and leaves the unlock panel stuck on those profiles.
        if o['bOpenTriggerSlot']:return 1,[loadout_notice(o)]
        rule=singleton('M1TriggerRuneMiscData')['TriggerUnlockCondition']
        group=by_id('M1PlayerData')[t]['Group']['TemplateId']
        from arche_progress import normalize as normalize_arche
        row=next((v for v in tx.read('eigenfactor_progress')['Infos'] if v['PlayerGroupId']==group),None)
        level=normalize_arche(dict(row))['Level'] if row is not None else 1
        if socket_grant_count(o)<rule['RuneSocketGrantCount'] or (rule['RuneCapacityIncrease'] and not o['HasAdditionalCapacity']) or level<rule['EigenfactorLevel']:
            raise Reject(54,'Trigger unlock requires catalysts, capacity expansion and adaptation level')
        for cost in rule['RequiredItemDatas']:
            if cost['ItemType']==1:charge(tx,cost)
            elif cost['ItemType']==3:
                definition = by_name('M1ConsumableItemData').get(cost['Id'])
                if definition is None:raise Reject(55,'Trigger unlock material is unavailable')
                consume(tx,definition['TemplateId'],int(cost['Amount']))
            else:raise Reject(55,'Unsupported trigger unlock material')
        o['bOpenTriggerSlot']=True
    elif proc==404:
        if o['HasAdditionalCapacity']:raise Reject(17,'Energy activator already applied')
        cost=rules['CharacterRuneCostIncreaseResource' if typ==5 else 'WeaponRuneCostIncreaseResource']
        consume(tx,cost['ItemData']['TemplateId'],cost['Amount']);o['HasAdditionalCapacity']=True
        from initial_profile import refresh_capacity
        refresh_capacity(tx,o)
    elif proc==405:
        socket=next((v for v in o['RuneSockets'] if v['SubClassType']==req['SubClassType'] and v['SocketIndex']==req['SocketIndex']),None)
        if socket is None or req['SocketType'] not in range(1,7):raise Reject(24,'Invalid polarization slot or type')
        if req['SubClassType']==3:raise Reject(51,'Trigger slots cannot be polarized')
        if req['SocketType'] in __import__('initial_profile').socket_types(o)[(req['SubClassType'],req['SocketIndex'])]:return 1,[loadout_notice(o)]
        if typ==5:
            char=tx.db.execute('SELECT * FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,t)).fetchone()
            if char['level']<40:raise Reject(41,'Descendant must reach level 40')
        else:
            proficiency=next(v for v in tx.read('equipment_inventory')['WeaponProficiencies'] if v['Tid']==t)
            if proficiency['Level']<40:raise Reject(40,'Weapon proficiency must reach level 40')
        consume(tx,rules['RuneSocketGrantItem']['TemplateId'],1)
        o['RuneSockets'].append(dict(socket,RuneSocketType=req['SocketType']))
        if typ==5:
            tx.db.execute('UPDATE characters SET level=1,exp=0,reset_count=reset_count+1,revision=revision+1 WHERE account_uid=? AND uid=?',(tx.uid,char['uid']))
            tx.updated.append(box(5,dict(Uid=char['uid'],Tid=t,Level=1,Exp=0,MaxLevel=char['max_level'],ResetCount=char['reset_count']+1)))
        else:
            proficiency.update(Level=1,Exp=0,IsReset=True);tx.extra['WeaponProficiencies']=[proficiency]
        recost(tx,o)
    elif proc==414:
        if len(o['LoadoutSlots'])>=balance['BaseLoadOutSlot']+balance['LoadoutIncrementSlotByCash']:raise Reject(43,'All module presets unlocked')
        charge(tx,rules['LoadoutSlotExpandRequiredItem']);new=max(v['LoadoutSlotIndex'] for v in o['LoadoutSlots'])+1
        o['LoadoutSlots'].append(dict(LoadoutSlotIndex=new,Version=1,RuneEquips=[]))
    return 1,[loadout_notice(o)]

def trigger_diagnostic(tx,req):
    """Small prerequisite snapshot, without account names or save contents."""
    import json
    target=req['OwnerTidBox'];typ,t=target['Type'],target['TemplateId']
    owner=next((v for v in tx.read('rune_loadouts')['Values'] if v['OwnerTid']==target),None)
    char=tx.db.execute('SELECT reset_count FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,t)).fetchone() if typ==5 else None
    group=by_id('M1PlayerData').get(t,{}).get('Group',{}).get('TemplateId')
    level=next((v['Level'] for v in tx.read('eigenfactor_progress')['Infos'] if v['PlayerGroupId']==group),0)
    rule=singleton('M1TriggerRuneMiscData')['TriggerUnlockCondition']
    costs=[]
    for cost in rule['RequiredItemDatas']:
        table='M1CurrencyData' if cost['ItemType']==1 else 'M1ConsumableItemData'
        definition=by_name(table).get(cost['Id'])
        if not definition:continue
        tid=definition['TemplateId']
        if cost['ItemType']==1:
            have=tx.currency_balance(tid)
        else:have=sum(v['Count'] for v in tx.read('material_inventory')['Consumables'] if v['Tid']==tid)
        costs.append(dict(type=cost['ItemType'],tid=tid,have=have,need=int(cost['Amount'])))
    detail=dict(owner_exists=owner is not None,catalysts=socket_grant_count(owner) if owner else 0,
        reset_count=char[0] if char else 0,
        activator=bool(owner and owner['HasAdditionalCapacity']),arche_level=level,costs=costs)
    return dict(owner_type=typ,owner_tid=t,trigger_slot_open=bool(owner and owner['bOpenTriggerSlot']),
                description=json.dumps(detail,separators=(',',':')))


def exp(tx,req):
    typ=req['ItemTid']['Type'];t=req['ItemTid']['TemplateId'];expected={5:1,2:2,12:3}.get(typ)
    # The bag's "use" shortcut sends the native Max sentinel when no explicit
    # descendant was selected. Only descendant EXP materials have an unambiguous
    # target here; weapon/fellow materials still require an explicit selection.
    if typ==17 and t==0 and req['ResourceInfo']['Items'] and all(
        by_id('M1ExpGrantItemData').get(tid(p['Tid']),{}).get('GrantType') in (1,4)
        for p in req['ResourceInfo']['Items']):
        selected = selected_player(tx.db, tx.uid)
        if selected:typ=5;t=selected['template_id'];expected=1
    if expected is None:raise Reject(3,'Invalid experience target')
    items=req['ResourceInfo']['Items']
    if not items:raise Reject(5,'No experience materials')
    amount=0;grant_type=None;mastery=0
    for p in items:
        d=by_id('M1ExpGrantItemData').get(tid(p['Tid']))
        if not d or d['GrantType'] not in ({1,4} if typ==5 else {expected}) or not 0<p['Count']<=9999:raise Reject(3,'Incompatible experience material')
        if grant_type is not None and grant_type!=d['GrantType']:raise Reject(3,'Mixed experience tracks')
        grant_type=d['GrantType']
        amount+=d['GrantExpValue']*p['Count']
    if typ==5:
        from experience_rewards import advance_character
        # Arche EXP targets a player GROUP in the native upgrade popup. Resolve
        # it only for this track, and only to a character actually owned here.
        if grant_type==4 and t in by_id('M1PlayerGroupData'):
            players=by_id('M1PlayerData')
            member=next((r[0] for r in tx.db.execute(
                'SELECT template_id FROM characters WHERE account_uid=? ORDER BY uid',(tx.uid,))
                if players.get(r[0],{}).get('Group',{}).get('TemplateId')==t),None)
            if member is None:raise Reject(3,'Descendant group not owned')
            t=member
        row=tx.db.execute('SELECT * FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,t)).fetchone()
        if row is None:raise Reject(3,'Descendant not owned')
        if grant_type==4:
            from instance_completion import arche_exp_unlocked, grant_arche_exp
            if not arche_exp_unlocked(tx):raise Reject(17,'Adaptation experience is not unlocked')
            group = by_id('M1PlayerData')[t]['Group']['TemplateId']
            notices = grant_arche_exp(tx, group, amount, reject_at_cap=True)
            tx.progress_notices = getattr(tx, 'progress_notices', []) + notices
            for p in items:consume(tx,tid(p['Tid']),p['Count'])
            return 1
        if row['level']==40:raise Reject(17,'Descendant already at maximum level')
        value,mastery=advance_character(row,amount)
        tx.db.execute('UPDATE characters SET level=?,exp=?,max_level=?,revision=revision+1 WHERE uid=? AND account_uid=?',(value['Level'],value['Exp'],value['MaxLevel'],row['uid'],tx.uid))
        tx.updated.append(box(5,value))
    else:
        field,table,required=('WeaponProficiencies','M1ProficiencyData','RequiredProficiency') if typ==2 else ('FellowInfos','M1FellowLevelExpData','RequiredExp')
        group=tx.read('equipment_inventory' if typ==2 else 'support_inventory')[field]
        row=next((r for r in group if r['Tid']==t),None);levels=by_id(table)
        if row is None:raise Reject(3,'Experience target not owned')
        if row['Level']==max(levels):raise Reject(17,'Target already at maximum level')
        if row['Level'] not in levels or row['Exp']<0 or row['Exp']>=int(levels[row['Level']][required]):
            raise Reject(3,'Invalid saved experience state')
        row['Exp']+=amount
        while row['Level']<max(levels) and row['Exp']>=int(levels[row['Level']][required]):
            row['Exp']-=int(levels[row['Level']][required]);row['Level']+=1
            # A weapon's reset flag persists through every later proficiency
            # cycle. Fellow levels have no reset track in this client build.
            if typ!=2 or not row['IsReset']:
                mastery+=int(levels[row['Level']]['RewardMasteryExp'])
        if row['Level']==max(levels):row['Exp']=0
        tx.extra[field]=[row]
    for p in items:consume(tx,tid(p['Tid']),p['Count'])
    if mastery:
        from experience_rewards import award_mastery
        notice = award_mastery(tx.db, tx.uid, mastery)
        tx.progress_notices=getattr(tx,'progress_notices',[])+[notice]
    return 1
