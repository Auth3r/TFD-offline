"""Move paid module settings atomically between two owned native templates."""
from copy import deepcopy
from collections import Counter
from interaction_inventory import owned_loadout,Reject,consume,singleton
from interaction_modules import charge,recost,socket_grant_count,loadout_notice
from initial_profile import refresh_capacity
from support_items import catalog, refresh_rune_equip_counts, rune_items
from item_box_schemas import box
from runtime_content import by_id, by_name


def apply(tx,proc,req):
    source, source_uid = owned_loadout(tx, req['SrcTid'])
    target, target_uid = owned_loadout(tx, req['TargetTid'])
    kind=source['OwnerTid']['Type'];src=source['OwnerTid']['TemplateId'];dst=target['OwnerTid']['TemplateId']
    if kind not in (2,5) or target['OwnerTid']['Type']!=kind or src==dst:raise Reject(17,'Invalid transplant owners')
    if kind==5:
        players=by_id('M1PlayerData')
        if players[src]['Group']['TemplateId']!=players[dst]['Group']['TemplateId']:raise Reject(17,'Descendant groups differ')
    if not source_uid or not target_uid:raise Reject(5,'Transplant owner is not owned')
    def snapshot(o, uid):
        return dict(Uid=uid, Tid=deepcopy(o['OwnerTid']),
            AdditionalCapacityGradeBefore=o['HasAdditionalCapacity'],
            SocketTypeGrantedCountBefore=socket_grant_count(o),
            TriggerSlotOpenedBefore=o['bOpenTriggerSlot'])
    result=dict(Result=1,Source=snapshot(source, source_uid),Target=snapshot(target, target_uid),RefundItems=[],RefundCurrencies=[])
    base=deepcopy(catalog()[0]['sockets'][str(src)])
    key=lambda v:(v['SubClassType'],v['SocketIndex'],v['RuneSocketType'])
    basekeys={key(v) for v in base};existing={key(v) for v in target['RuneSockets']}
    granted=[v for v in source['RuneSockets'] if key(v) not in basekeys and v['RuneSocketType']]
    if not granted and not source['HasAdditionalCapacity'] and not source['bOpenTriggerSlot']:raise Reject(17,'Source has no transferable settings')
    rules=singleton('M1RuneMiscData');balance=singleton('M1BalanceData');refunds=Counter()
    costs=balance['ModuleSetTransCostCharacter' if kind==5 else 'ModuleSetTransCostWeapon']
    materials = by_name('M1ConsumableItemData')
    for c in costs:
        if c['ItemType']==1:charge(tx,c)
        elif c['ItemType']==3:consume(tx,materials[c['Id']]['TemplateId'],int(c['Amount']))
        else:raise Reject(17,'Unsupported transplant cost')
    valid_slots={(v['SubClassType'],v['SocketIndex']) for v in target['RuneSockets']}
    for socket in granted:
        k=key(socket)
        if k in existing or k[:2] not in valid_slots:refunds[rules['RuneSocketGrantItem']['TemplateId']]+=1
        else:target['RuneSockets'].append(deepcopy(socket));existing.add(k)
    source['RuneSockets']=base
    if source['HasAdditionalCapacity']:
        if target['HasAdditionalCapacity']:
            cost=rules['CharacterRuneCostIncreaseResource' if kind==5 else 'WeaponRuneCostIncreaseResource']
            refunds[cost['ItemData']['TemplateId']]+=cost['Amount']
        target['HasAdditionalCapacity']=True;source['HasAdditionalCapacity']=False
    if source['bOpenTriggerSlot']:
        if target['bOpenTriggerSlot']:
            for c in singleton('M1TriggerRuneMiscData')['TriggerUnlockCondition']['RequiredItemDatas']:
                if c['ItemType']==3:refunds[materials[c['Id']]['TemplateId']]+=int(c['Amount'])
                elif c['ItemType']==1:
                    t = by_name('M1CurrencyData')[c['Id']]['TemplateId']
                    amount = int(c['Amount'])
                    tx.currency(t, amount)
                    result['RefundCurrencies'].append(dict(Type=t, Count=amount))
        target['bOpenTriggerSlot']=True;source['bOpenTriggerSlot']=False
    # Preserve valid presets. A removed activator/polarity must not leave the
    # source over capacity or with a now locked trigger slot still equipped.
    for o,label in ((source,'Source'),(target,'Target')):
        refresh_capacity(tx,o);recost(tx,o)
        for slot in o['LoadoutSlots']:
            if not o['bOpenTriggerSlot']:slot['RuneEquips']=[r for r in slot['RuneEquips'] if r['SubClassType']!=3]
            while sum(r['RuneCost'] for r in slot['RuneEquips'])>o['MaxCapacityBase']:
                positive=next((r for r in reversed(slot['RuneEquips']) if r['RuneCost']>0),None)
                if positive is None:break
                slot['RuneEquips'].remove(positive)
        result[label].update(AdditionalCapacityGradeAfter=o['HasAdditionalCapacity'],
            SocketTypeGrantedCountAfter=socket_grant_count(o),TriggerSlotOpenedAfter=o['bOpenTriggerSlot'])
    changed = refresh_rune_equip_counts(tx.read('rune_loadouts')['Values'], rune_items(tx.read('support_inventory')))
    tx.updated.extend(box(4, dict(item, Tid=tid)) for tid, item in changed.values())
    for t,n in refunds.items():
        if n:
            tx.grant(3,t,n)
            item=next(r for r in tx.read('material_inventory')['Consumables'] if r['Tid']==t)
            result['RefundItems'].append(dict(Uid=item['Uid'], Tid=dict(Id=t), Count=n))
    return result,[loadout_notice(source),loadout_notice(target)]
