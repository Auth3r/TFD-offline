"""One-time permanent equipment grants, scoped to one local account save."""
from functools import lru_cache
from copy import deepcopy
from gear_growth_schemas import random_option_entry
import hashlib,json
from pathlib import Path
from build_info import CATALOG_SHA256 as CLIENT_SHA256

@lru_cache(maxsize=1)
def catalog():
    from runtime_content import asset_bytes
    raw=asset_bytes('assets/full-gear-catalog.json');value=json.loads(raw)
    if value['source_sha256']!=CLIENT_SHA256:raise ValueError('Equipment catalog client mismatch')
    return value,hashlib.sha256(raw).hexdigest()

def preset_growth(uid, definition):
    """Create fresh per-item records from the selected equipment preset."""
    if 'ReactorEnchant' in definition:
        yield 'ReactorInfos', dict(EquipmentUid=uid, EnchantLevel=definition['ReactorEnchant'])
    if 'RandomOptions' in definition:
        yield 'RandomOptions', random_option_entry(uid, deepcopy(definition['RandomOptions']))
    if 'T4AdditionalInfo' in definition:
        yield 'T4AdditionalInfo', dict(EquipmentUid=uid, **deepcopy(definition['T4AdditionalInfo']))


def enable(store,account_uid):
    from storage import integer,Missing
    integer(account_uid,'AccountUid');spec,digest=catalog()
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():raise Missing('Account not found')
        old=db.execute('SELECT * FROM account_local_gear_profiles WHERE account_uid=?',(account_uid,)).fetchone()
        if old and old['catalog_sha256']!=digest:raise ValueError('Equipment grant catalog changed')
        db.execute('INSERT INTO account_local_gear_profiles(account_uid,catalog_sha256) VALUES(?,?) ON CONFLICT DO NOTHING',(account_uid,digest))
        changed=apply_pending(store,db,account_uid)
        return {'Applied':changed,'AlreadyApplied':bool(old and old['applied'])}

def apply_pending(store,db,uid):
    from storage import collection_access
    from rune_schemas import RUNE_LOADOUT
    from wire_schemas import defaults
    row=db.execute('SELECT * FROM account_local_gear_profiles WHERE account_uid=?',(uid,)).fetchone()
    if row is None or row['applied'] or not db.execute('SELECT 1 FROM characters WHERE account_uid=?',(uid,)).fetchone():return False
    spec,digest=catalog()
    if row['catalog_sha256']!=digest:raise ValueError('Equipment grant catalog changed')
    read, write = collection_access(store, db, uid, skip_unchanged=False)
    inv=read('equipment_inventory');growth=read('gear_growth');loadouts=read('rune_loadouts');loadouts['AccountUid']=uid
    by_tid={}
    for item in inv['Equipments']:by_tid.setdefault(item['Tid'],[]).append(item)
    next_uid=max((i['Uid'] for i in inv['Equipments']),default=1000)+1
    profs={p['Tid']:p for p in inv['WeaponProficiencies']};perks={p['EquipmentTid']:p for p in growth['Perks']}
    growth_by_uid = {key: {row['EquipmentUid']: row for row in growth[key]}
                     for key in ('ReactorInfos', 'RandomOptions', 'T4AdditionalInfo')}
    owners={(r['OwnerTid']['Type'],r['OwnerTid']['TemplateId']):r for r in loadouts['Values']}
    for definition in spec['items']:
        tid=definition['Tid'];items=by_tid.get(tid)
        if not items:
            item=dict(Uid=next_uid,Tid=tid,CreateDate=0,Level=definition['Level'],TagStatus=0,WareHouseType=0,Quality=definition['Quality'])
            next_uid+=1;inv['Equipments'].append(item);items=[item]
        for item in items:
            item['Level']=definition['Level'];item['Quality']=definition['Quality']
            for field, record in preset_growth(item['Uid'], definition):
                growth_by_uid[field][item['Uid']] = record
        if definition['Category'] in (1,2):
            old=profs.get(tid,{})
            profs[tid]=dict(Tid=tid,Level=spec['weapon_proficiency_level'],Exp=0,IsReset=old.get('IsReset',False))
            key=(2,tid);owner=owners.get(key)
            if owner is None:
                owner=defaults(RUNE_LOADOUT);owner.update(AccountUid=uid,OwnerTid=dict(Type=2,TemplateId=tid),
                    LoadoutSlots=[dict(LoadoutSlotIndex=0,Version=1,RuneEquips=[])],
                    RuneSockets=spec['weapon_sockets'][str(tid)])
                owners[key]=owner
            from interaction_inventory import CAPACITY_LIMIT
            owner['MaxCapacityBase']=min(spec['weapon_capacity'],CAPACITY_LIMIT);owner['HasAdditionalCapacity']=True
        if 'Perk' in definition:perks[tid]=definition['Perk']
    inv['WeaponProficiencies']=sorted(profs.values(),key=lambda p:p['Tid'])
    growth['Perks']=sorted(perks.values(),key=lambda p:p['EquipmentTid'])
    for field, records in growth_by_uid.items():
        growth[field] = [records[item_uid] for item_uid in sorted(records)]
    growth['WeaponStandardQuality']=spec['standard_quality']
    loadouts['Values']=list(owners.values())
    write('equipment_inventory',inv);write('gear_growth',growth);write('rune_loadouts',loadouts)
    slots=read('inventory_slots');equipment_slot=next((v for v in slots['DataList'] if v['InventoryType']==1),None)
    needed=len([v for v in inv['Equipments'] if v['WareHouseType']==0])+100
    if equipment_slot is None:slots['DataList'].append(dict(AccountUid=uid,InventoryType=1,MaxCount=needed,ExpandCountByBattlePass=0,ExpandSlotItem=False))
    else:equipment_slot['MaxCount']=max(equipment_slot['MaxCount'],needed)
    write('inventory_slots',slots)
    db.execute("UPDATE account_local_gear_profiles SET applied=1,applied_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=?",(uid,))
    return True
