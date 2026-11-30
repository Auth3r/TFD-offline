"""Reactor level enhancement, using the pinned tier/level material schedule."""
from collections import Counter
from runtime_content import rows,by_id,by_name
from interaction_inventory import Reject,equipment,consume


def apply(tx,proc,req):
    if req['InventoryRevision']!=tx.read('inventory_revision')['InventoryRevision']:
        raise Reject(3,'Inventory revision changed')
    item=equipment(tx,req['ReactorEquipmentId']);data=by_id('M1EquipmentData')[item['Tid']]
    if data['CategoryType']!=3:raise Reject(3,'Only a reactor can be enhanced')
    infos=tx.read('gear_growth')['ReactorInfos']
    saved=next((v for v in infos if v['EquipmentUid']==item['Uid']),None)
    current=saved['EnchantLevel'] if saved else 0;target=req['UpToLv']
    rule=next((v for v in rows('M1ReactorEnchantRequireData',False) if v['Tier']==data['TierType']),None)
    level=next((v for v in rule['EnchantRequireDataByItemLv'] if v['ItemLevel']==item['Level']),None) if rule else None
    steps={v['EnchantLevel']:v for v in level['RequireDataByEnchantLv']} if level else {}
    if not current<target<=max(steps,default=0) or any(n not in steps for n in range(current+1,target+1)):
        raise Reject(3,'Reactor enhancement level is outside its configured range')
    materials = by_name('M1ConsumableItemData')
    cost = Counter()
    for n in range(current+1,target+1):
        for material in steps[n]['RequiredItemDataList']:
            if material['ConditionLevel'] and item['Level']<material['ConditionLevel']:raise Reject(3,'Reactor item level is too low')
            if material['ItemType']!=3 or material['Id'] not in materials:raise Reject(3,'Invalid reactor enhancement material')
            cost[materials[material['Id']]['TemplateId']]+=int(material['Amount'])
    for tid,count in cost.items():consume(tx,tid,count)
    if saved is None:saved=dict(EquipmentUid=item['Uid'],EnchantLevel=0);infos.append(saved)
    saved['EnchantLevel']=target;tx.extra.setdefault('ReactorInfos',[]).append(dict(saved))
    return 1,[]
