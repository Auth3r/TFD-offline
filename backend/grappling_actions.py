"""Account-wide grappling progression and loadouts from the current client tables."""
from runtime_content import by_id
from interaction_inventory import Reject,singleton,tid
from experience_rewards import award_mastery


def initialize(tx):
    inventory=tx.read('grappling_hook');info=inventory['GrapplingHookInfo']
    balance=singleton('M1BalanceData');rules=singleton('M1GrapplingHookMiscData')
    count=balance['GrapplingHookLoadOutSlot']+info['BuyLoadoutSlotCount']
    if not 1<=count<=255:raise ValueError('Invalid grappling loadout count')
    if not 0<=info['BuyLoadoutSlotCount']<=balance['GrapplingHookLoadOutSlotByCash']:
        raise ValueError('Invalid saved grappling purchase count')
    if info['Level']==0:info['Level']=1
    maximum=max(r['NextLevel'] for r in rules['LevelUpCost'])
    if not 1<=info['Level']<=maximum:raise ValueError('Invalid saved grappling level')
    info['MaxLoadoutSlotCount']=count
    if not 0<=info['SelectedLoadoutIndex']<count:raise ValueError('Invalid selected grappling loadout')
    values=inventory['GrapplingHookPartsInfos'];indices=[v['LoadoutIndex'] for v in values]
    if len(indices)!=len(set(indices)) or any(not 0<=i<count for i in indices):
        raise ValueError('Invalid saved grappling loadouts')
    default=rules['DefaultGrapplingHook']['TemplateId']
    if default not in by_id('M1GrapplingHookData'):raise ValueError('Missing default grappling hook')
    for index in range(count):
        if index not in indices:values.append(dict(LoadoutIndex=index,LoadoutName='',SelectedTid=default,Parts=[]))
    return inventory


def loadout(inventory,index):
    if not 0<=index<inventory['GrapplingHookInfo']['MaxLoadoutSlotCount']:
        raise Reject(3,'Grappling loadout not owned')
    return next(v for v in inventory['GrapplingHookPartsInfos'] if v['LoadoutIndex']==index)


def select(tx,index):
    inventory=initialize(tx);loadout(inventory,index)
    inventory['GrapplingHookInfo']['SelectedLoadoutIndex']=index


def apply(tx,proc,req):
    inventory=initialize(tx);info=inventory['GrapplingHookInfo']
    rules=singleton('M1GrapplingHookMiscData');balance=singleton('M1BalanceData')
    notices=[]
    if proc==2700:
        cost=next((r for r in rules['LevelUpCost'] if r['NextLevel']==info['Level']+1),None)
        if cost is None:raise Reject(3,'Grappling hook already at maximum level')
        from interaction_modules import charge
        for item in cost['RequiredItem']:
            if item['ItemType']!=1:raise ValueError('Unsupported grappling level-up cost')
            charge(tx,item)
        reward=int(cost['RewardMasteryExp'])
        if reward<0:raise ValueError('Invalid grappling mastery reward')
        notices.append(award_mastery(tx.db, tx.uid, reward, saturate=True))
        info['Level']=cost['NextLevel']
    elif proc==2704:
        if info['BuyLoadoutSlotCount']>=balance['GrapplingHookLoadOutSlotByCash']:
            raise Reject(3,'All grappling loadouts already purchased')
        from interaction_modules import charge
        charge(tx,rules['LoadoutSlotExpandRequiredItem'])
        info['BuyLoadoutSlotCount']+=1;initialize(tx)
    else:
        out=loadout(inventory,req['LoadoutIndex'])
        if proc==2701:
            target=tid(req['Tid'])
            if target not in by_id('M1GrapplingHookData'):raise Reject(3,'Unknown grappling hook')
            out['SelectedTid']=target
        elif proc==2702:
            hook=tid(req['HookTid']);part=tid(req['PartsTid']);slot=req['SlotType']
            definition=by_id('M1GrapplingHookData').get(hook)
            if definition is None:raise Reject(3,'Unknown grappling hook')
            allowed={p['PartsId']['TemplateId'] for p in definition['PartsSlot'] if p['Slot']==slot}
            if not allowed:raise Reject(3,'Invalid grappling part slot')
            if part:
                if part not in allowed:raise Reject(3,'Part does not fit this grappling hook and slot')
                if by_id('M1GrapplingHookPartsData')[part]['OpenConditionLevel']>info['Level']:
                    raise Reject(17,'Grappling part level not unlocked')
            out['Parts']=[p for p in out['Parts'] if not (p['Tid']==hook and p['Slot']==slot)]
            if part:out['Parts'].append(dict(Tid=hook,Slot=slot,PartsId=part))
        elif proc==2703:info['SelectedLoadoutIndex']=req['LoadoutIndex']
        elif proc==2705:
            name=req['Name']
            if len(name.encode('utf-16le'))//2>rules['LoadoutNameLimitLength'] or any(ord(c)<32 for c in name):
                raise Reject(3,'Invalid grappling loadout name')
            out['LoadoutName']=name
        else:raise ValueError('Unhandled grappling request')
    return 1,notices
