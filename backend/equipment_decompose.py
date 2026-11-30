"""Revision-checked equipment dismantling for bitmap and explicit-index requests."""
from collections import Counter
import random
from runtime_content import by_id,rows
from interaction_inventory import singleton, currency_material_tables


class Rejected(ValueError):
    def __init__(self,reason,message):
        super().__init__(message);self.reason=reason


def selected_indices(count,values):
    if count<0 or len(values)!=(count+7)//8:
        raise Rejected(19,'Inventory filter length mismatch')
    data=bytes(v['Value'] for v in values)
    if count%8 and data[-1]&((1<<(8-count%8))-1):
        raise Rejected(5,'Nonzero inventory filter padding')
    # The captured 356-entry request has 31 selected tier-one items, no worn
    # items, and four valid high bits in the final byte. Low-bit-first would
    # address worn items and discard those four trailing entries.
    return [i for i in range(count) if data[i//8]&(0x80>>(i%8))]


def protected_uids(tx):
    found={r['EquipmentUid'] for r in tx.read('equipment_inventory')['WearingList']}
    def visit(v):
        if isinstance(v,dict):
            for k,item in v.items():
                if k in ('EquipmentUid','WeaponUid') and type(item) is int:found.add(item)
                else:visit(item)
        elif isinstance(v,list):
            for item in v:visit(item)
    visit(tx.read('equipment_presets'))
    return found


def dismantle(tx,request,rng=None,*,warehouse=0):
    rng=rng or random.SystemRandom()
    if request['InventoryRevision']!=tx.read('inventory_revision')['InventoryRevision']:
        raise Rejected(17,'Inventory revision changed')
    inv=tx.read('equipment_inventory')
    items=sorted(inv['Equipments'],key=lambda r:r['Uid'])
    if request['Count']!=len(items):raise Rejected(19,'Inventory count changed')
    if 'IndexBundle' in request:
        indices=[v['Value'] for v in request['IndexBundle']['ItemShortIndexList']]
        if len(set(indices))!=len(indices) or any(type(i) is not int or not 0<=i<len(items) for i in indices):
            raise Rejected(19,'Invalid or duplicate equipment index')
    else:indices=selected_indices(len(items),request['FilterIndex'])
    if not indices:raise Rejected(19,'No equipment selected')
    if len(indices)>singleton('M1BalanceData')['JunkDecomposeMaxCount']:
        raise Rejected(22,'Too many items selected')
    protected=protected_uids(tx);rewards=Counter();chosen=[]
    definitions=by_id('M1EquipmentData')
    reward_tables = currency_material_tables()
    for index in indices:
        item=items[index];data=definitions.get(item['Tid'])
        if item['Uid'] in protected:raise Rejected(18,'Equipment is equipped or used by a preset')
        if item['TagStatus']>=2 or item['WareHouseType']!=warehouse:raise Rejected(32,'Equipment is protected')
        if not data:raise Rejected(4,'Unknown equipment')
        category={1:1,2:11,3:2,4:3,5:4,6:5,7:6}.get(data['CategoryType'])
        rule=next((r for r in rows('M1EquipmentDecomposeData')
            if r['CategoryType']==category and r['CategoryParam']==f"Tier{data['TierType']}"),None)
        level=next((r for r in rule['RewardsPerLevel'] if r['Level']==item['Level']),None) if rule else None
        if not level:raise Rejected(20,'No dismantling rule for equipment level')
        awards=list(level['Rewards'])
        if data['TierType']==4:
            quality=next((r for r in rows('M1QualityDecomposeData')
                if r['CategoryType']==category and r['CategoryParam']=='Tier4'),None)
            if quality:
                # Quality is the native quality range on the equipment row.
                from equipment_rewards import quality_range
                quality_index=quality_range(item['Quality'])['QualityRange']
                q=next((r for r in quality['RewardsPerQuality'] if r['QualityRange']==quality_index),None)
                if not q:raise Rejected(4,'Unknown equipment quality')
                awards.extend(q['Rewards'])
        for reward in awards:
            reward_item = reward_tables.get(reward['Type'], {}).get(reward['Name'])
            if reward_item is None or not 0<=reward['MinValue']<=reward['MaxValue']:
                raise Rejected(4,'Invalid dismantling reward definition')
            tid = reward_item['TemplateId']
            amount=rng.randint(reward['MinValue'],reward['MaxValue'])
            if data['TierType']==4 and data['CategoryType'] in (1,2):
                from boost_effects import earned
                amount=earned(tx,amount,7)
            rewards[reward['Type'],tid]+=amount
        chosen.append(item['Uid'])
    # Validate every selected item before changing inventory or balances.
    tx.remove_equipment(chosen)
    result=[]
    for (kind,tid),count in sorted(rewards.items()):
        if count:
            tx.grant(kind,tid,count);result.append(dict(TemplateId=tid,Type=kind,Count=count))
    return dict(Reason=1,ItemList=result)


def dismantle_junk(tx,request):
    warehouse=int(request['InWareHouse']);protected=protected_uids(tx)
    items=sorted(tx.read('equipment_inventory')['Equipments'],key=lambda r:r['Uid'])
    indices=[dict(Value=i) for i,r in enumerate(items)
             if r['TagStatus']==1 and r['WareHouseType']==warehouse and r['Uid'] not in protected]
    if not indices:return dict(ItemList=[])
    result=dismantle(tx,dict(InventoryRevision=tx.read('inventory_revision')['InventoryRevision'],
        Count=len(items),IndexBundle=dict(ItemShortIndexList=indices)),warehouse=warehouse)
    return dict(ItemList=result['ItemList'])
