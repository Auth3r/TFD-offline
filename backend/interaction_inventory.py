"""Inventory helpers and idempotent local-profile repairs, without save copies."""
from collections import Counter
from decimal import Decimal,ROUND_HALF_UP
from runtime_content import rows,by_id,by_name
from inventory_transactions import InventoryTransaction

CAPACITY_LIMIT=80
MATERIAL_STOCK=9999
REPAIR_VERSION=1

class Reject(ValueError):
    def __init__(self,reason,message):super().__init__(message);self.reason=reason

def option_slots(entry, *, reason=3):
    """Map the compact save array back to its occupied native slot numbers."""
    if entry is None:
        return {}
    flags = entry['OptionIndexBitFlags']
    if type(flags) is not int or not -0x8000 <= flags <= 0xffff:
        raise Reject(reason, 'Invalid equipment option slot mask')
    indices = [i for i in range(16) if flags & (1 << i)]
    if len(indices) != len(entry['Options']):
        raise Reject(reason, 'Equipment option slot count does not match the mask')
    return dict(zip(indices, entry['Options']))


def singleton(name):
    values=rows(name,False)
    if len(values)!=1:raise ValueError('Ambiguous rules: '+name)
    return values[0]

def scaled(v):return int((Decimal(str(v))*10000).to_integral_value(rounding=ROUND_HALF_UP))
def tid(v):return v['Id'] if isinstance(v,dict) else v

def currency_material_tables():
    return {1: by_name('M1CurrencyData'), 3: by_name('M1ConsumableItemData')}


def consume(tx,template,count):
    if type(count) is not int or count<0:raise Reject(3,'Invalid material count')
    if not count:return
    inv=tx.read('material_inventory')
    row=next((r for r in inv['Consumables'] if r['Tid']==template),None)
    if row is None or row['Count']<count:
        available=0 if row is None else row['Count']
        raise Reject(5,f'Insufficient crafting material (tid={template}, required={count}, available={available})')
    tx.consume_material_stack(row, count)

def owned_loadout(tx, owner_tid):
    kind, template = owner_tid['Type'], owner_tid['TemplateId']
    uid = None
    if kind == 5:
        row = tx.db.execute('SELECT uid FROM characters WHERE account_uid=? AND template_id=?',
                            (tx.uid, template)).fetchone()
        if row is not None:
            uid = row[0]
    elif kind == 2:
        uid = next((item['Uid'] for item in tx.read('equipment_inventory')['Equipments']
                    if item['Tid'] == template), None)
    if uid is None:
        raise Reject(5, 'Loadout owner not owned')
    loadout = next((row for row in tx.read('rune_loadouts')['Values'] if row['OwnerTid'] == owner_tid), None)
    if loadout is None:
        raise Reject(13, 'Loadout owner not initialized')
    return loadout, uid


def owner(tx, owner_tid):
    return owned_loadout(tx, owner_tid)[0]

def equipment(tx,uid_box):
    if uid_box['Type']!=2:raise Reject(3,'Not equipment')
    r=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==uid_box['Uid']),None)
    if r is None or r['WareHouseType']!=0:raise Reject(3,'Equipment not owned in backpack')
    return r

def repair(store,db,uid):
    if not db.execute('SELECT 1 FROM characters WHERE account_uid=?',(uid,)).fetchone():return False
    marker=db.execute('SELECT applied FROM account_local_support_profiles WHERE account_uid=?',(uid,)).fetchone()
    if not marker or not marker[0]:return False
    tx=InventoryTransaction(db,uid);state=tx.read('interaction_state')
    if state['Version']>=REPAIR_VERSION:return False
    # Restore missing progression resources, not quest completion items.
    materials=set()
    for r in rows('M1ResearchData'):
        materials.update(i['ItemId']['TemplateId'] for i in r['ResearchResourceItems'] if i['ItemId'])
    misc=singleton('M1RuneMiscData')
    materials.update((misc['RuneSocketGrantItem']['TemplateId'],misc['CharacterRuneCostIncreaseResource']['ItemData']['TemplateId']))
    for r in singleton('M1CoreSlotMiscData')['Condition']:
        materials.update((r['CoreSlotOpenItemId']['TemplateId'],r['CoreChangeItemId']['TemplateId']))
    for r in rows('M1CoreItemGroupData'):
        materials.update(i['Id']['TemplateId'] for i in r['CoreList'])
    for r in rows('M1CoreComposeData'):
        materials.add(r['ResourceCoreItem']['Id']['TemplateId'])
        if r['RequiredItem']['Id']:materials.add(r['RequiredItem']['Id']['TemplateId'])
    materials.update(r['TemplateId'] for r in rows('M1ExpGrantItemData'))
    for r in rows('M1ConsumableItemData'):
        if any(w in r['RowName'].lower() for w in ('expgrant','expitem','exp_item','expup','experience')):materials.add(r['TemplateId'])
    owned={r['Tid']:r['Count'] for r in tx.read('material_inventory')['Consumables']}
    for t in sorted(materials):
        if owned.get(t,0)<MATERIAL_STOCK:tx.grant(3,t,MATERIAL_STOCK-owned.get(t,0))
    inv=tx.read('equipment_inventory');items={r['Uid']:r for r in inv['Equipments']}
    from equipment_rewards import t4_quality_definition, t4_stat_value
    weapons=by_id('M1WeaponData')
    point_base = singleton('M1T4WeaponDetailMiscData')['PointRatioBase']
    for row in tx.read('gear_growth')['T4AdditionalInfo']:
        item=items.get(row['EquipmentUid'])
        if not item or not weapons.get(item['Tid'],{}).get('T4DetailData'):continue
        quality = t4_quality_definition(weapons[item['Tid']], 3)
        groups=sorted({r['PointGroup'] for r in row['RandomOptions']})
        points={g:point_base//len(groups)+(i<point_base%len(groups)) for i,g in enumerate(groups)}
        for option in row['RandomOptions']:
            definition=quality['RandomValues'][option['Index']];point=points[option['PointGroup']]
            option['QualityPoint']=point
            option['StatValue'] = t4_stat_value(definition, point, point_base)
    # Preserve every existing preset and expand the account's actual slot record.
    slots=tx.read('inventory_slots')['DataList']
    slot=next((r for r in slots if r['InventoryType']==6),None)
    if slot is None:slots.append(dict(AccountUid=uid,InventoryType=6,MaxCount=50,ExpandCountByBattlePass=0,ExpandSlotItem=True))
    else:slot.update(MaxCount=max(50,slot['MaxCount']),ExpandSlotItem=True)
    from initial_profile import refresh_capacity
    for loadout in tx.read('rune_loadouts')['Values']:
        loadout['HasAdditionalCapacity']=True
        refresh_capacity(tx,loadout)
    state['Version']=REPAIR_VERSION
    tx.flush()
    return True

def enable(store,uid):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        return repair(store,db,uid)
