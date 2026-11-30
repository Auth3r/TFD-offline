"""Transactional local equipment, character and cosmetic selection.

Ownership and compatibility use this client's tables. Inventory grants and
story progression are separate operations; switching never invents an item.
"""
from functools import lru_cache
import json
from pathlib import Path
from build_info import CATALOG_SHA256 as CLIENT_SHA256
from switching_schemas import SWITCH_MUTATIONS
from wire_schemas import parse,encode
from protocol import ProtocolError
from world_progress import GameReply

class Rejected(ValueError):
    def __init__(self,reason,message):super().__init__(message);self.reason=reason

# Verified against native 143d37e50. Slot 90 is a transient skill weapon.
EQUIPMENT_SLOT_CATEGORIES={0:(1,2),1:(1,2),2:(1,2),9:(3,),10:(4,),11:(5,),12:(6,),13:(7,)}

def equipment_fits_slot(template_id,slot):
    definition=catalog()['equipment'].get(str(template_id))
    return bool(definition and definition['Category'] in EQUIPMENT_SLOT_CATEGORIES.get(slot,()))

def set_equipped_item(inventory, slot, equipment_uid):
    if slot not in EQUIPMENT_SLOT_CATEGORIES:raise Rejected(3,'Invalid equipment slot')
    wearing={w['SocketIndex']:w['EquipmentUid'] for w in inventory['WearingList']}
    if equipment_uid is None:wearing.pop(slot,None)
    else:
        item=next((v for v in inventory['Equipments'] if v['Uid']==equipment_uid),None)
        if not item or item['WareHouseType']!=0:raise Rejected(6,'Equipment not in owned inventory')
        if not equipment_fits_slot(item['Tid'],slot):raise Rejected(3,'Equipment incompatible with slot')
        previous_slot=next((s for s,u in wearing.items() if u==item['Uid']),None)
        displaced=wearing.get(slot)
        if previous_slot is not None and previous_slot!=slot:
            if displaced is None:wearing.pop(previous_slot)
            else:wearing[previous_slot]=displaced
        wearing[slot]=item['Uid']
    inventory['WearingList']=[dict(SocketIndex=s,EquipmentUid=u) for s,u in sorted(wearing.items())]


@lru_cache(maxsize=1)
def catalog():
    from runtime_content import asset_bytes
    value=json.loads(asset_bytes('assets/switching-catalog.json'))
    if value['source_sha256']!=CLIENT_SHA256:raise ValueError('Switching catalog client mismatch')
    return value

def apply(store,uid,procedure,request):
    from storage import Missing
    from storage import collection_access
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise Missing('Account not found')
        read, write = collection_access(store, db, uid)
        if procedure==107:
            row=db.execute('SELECT uid FROM characters WHERE account_uid=? AND template_id=?',(uid,request['TemplateId'])).fetchone()
            if row is None:raise Rejected(6,'Character not owned')
            old=db.execute('SELECT character_uid FROM account_character_selection WHERE account_uid=?',(uid,)).fetchone()
            db.execute('INSERT INTO account_character_selection VALUES(?,?) ON CONFLICT(account_uid) '
                       'DO UPDATE SET character_uid=excluded.character_uid',(uid,row[0]))
            return {'Changed':not old or old[0]!=row[0],'CharacterUid':row[0],'TemplateId':request['TemplateId']}
        if procedure in (104,106):
            inventory=read('equipment_inventory');slot=request['SlotIndex']
            set_equipped_item(inventory, slot, None if procedure == 106 else request['EquipmentUid'])
            return {'Changed':write('equipment_inventory',inventory),'WearingList':inventory['WearingList']}
        inventory=read('customize_inventory');r=request['Request'];spec=catalog();notices=[]
        def skin(tid,categories):
            definition=spec['skins'].get(str(tid))
            owned=next((x for x in inventory['GainItems'] if x['Tid']==tid and x['StackCount']>0),None)
            if not definition or not owned:raise Rejected(6,'Skin not owned')
            if definition['Category'] not in categories:raise Rejected(3,'Incorrect skin category')
            return definition,owned
        def category(tid):return spec['skins'].get(str(tid),{}).get('Category')
        def compatible(definition,owned,name):
            variants=[v for v in definition['CommonSkinList'] if v['EvolutionIndex']==owned['EvolutionIdx']]
            if not variants or not any(not v['TargetNames'] or name.casefold() in {n.casefold() for n in v['TargetNames']} for v in variants):
                raise Rejected(3,'Skin is incompatible with target')
        if procedure in (1550,1552,1553,1559):
            tid=r['PlayerTid'];slot=r['LoadoutSlotIndex']
            if not db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(uid,tid)).fetchone():raise Rejected(6,'Character not owned')
            owner=next((v for v in inventory['CustomizeCharacters'] if v['PlayerTid']==tid),None)
            if owner is None:raise Rejected(6,'Character customization not initialized')
            if not 0<=slot<owner['MaxLoadoutSlotCount']:raise Rejected(14,'Loadout slot unavailable')
            if procedure==1553:
                owner['SelectedLoadoutSlotIndex']=slot
                owner['VisiblePartsOff']=next((v['VisiblePartsOff'] for v in owner['Options'] if v['LoadoutSlot']==slot),False)
                from interaction_cosmetics import loadout_notice
                notices.append(loadout_notice(uid,5,owner))
            elif procedure==1552:
                owner['Options']=[v for v in owner['Options'] if v['LoadoutSlot']!=slot]+[dict(LoadoutSlot=slot,VisiblePartsOff=r['VisiblePartsOff'])]
                if owner['SelectedLoadoutSlotIndex']==slot:owner['VisiblePartsOff']=r['VisiblePartsOff']
            else:
                definition,owned=skin(r['CustomizeTid'],set(range(1,7)))
                compatible(definition,owned,spec['players'][str(tid)])
                cat=definition['Category']
                owner['Customizes']=[v for v in owner['Customizes'] if not(v['LoadoutSlot']==slot and category(v['SkinTid'])==cat)]
                if procedure==1550:owner['Customizes'].append(dict(LoadoutSlot=slot,EvolutionIdx=owned['EvolutionIdx'],SkinTid=r['CustomizeTid']))
                elif cat in (1,2):
                    from full_profile import catalog as profile_catalog
                    default=next(p for p in profile_catalog()[0]['players'] if p['Tid']==tid)
                    skin_tid=next(s for s in default['DefaultSkins'] if category(s)==cat)
                    owner['Customizes'].append(dict(LoadoutSlot=slot,EvolutionIdx=0,SkinTid=skin_tid))
        elif procedure==1554:
            tid=r['WeaponTid'];skin_tid=r['CustomizeTid']
            # The owned-skin gallery configures a weapon template, including a
            # weapon whose last instance was dismantled. It grants no weapon.
            weapon=spec['equipment'].get(str(tid))
            if not weapon or weapon['Category'] not in (1,2):raise Rejected(3,'Invalid weapon')
            # Zero is the native original appearance, which needs no owned skin.
            if skin_tid:
                try:
                    definition, owned = skin(skin_tid, {100})
                except Rejected as exc:
                    if exc.reason != 6:
                        raise
                    from interaction_inventory import singleton
                    originals = singleton('M1CustomizingItemMiscData')['DefaultSkins']
                    if not any(item['Type'] == 2 and item['Id'].casefold() == weapon['Name'].casefold()
                               and item['Skin']['TemplateId'] == skin_tid for item in originals):
                        raise
                    # Old saves can lack the built-in skin. Clearing the override
                    # selects the native original without granting an inventory item.
                    skin_tid = 0
                else:
                    compatible(definition, owned, weapon['Name'])
            inventory['CustomizeWeapons']=[v for v in inventory['CustomizeWeapons'] if v['WeaponTid']!=tid]
            if skin_tid:inventory['CustomizeWeapons'].append(dict(r))
        elif procedure in (1556,1560):
            if not 0<=r['Page']<4 or not 0<=r['Slot']<spec['max_emotions']:raise Rejected(3,'Invalid radial slot')
            # Native removal identifies a slot, and may send a zero skin ID.
            # It must also let a player clear a stale/deleted cosmetic safely.
            if procedure==1556:
                from runtime_content import by_id
                # Functional wheel entries have their own native templates and
                # are not purchasable/owned skins (map, inventory, party, etc.).
                action=by_id('M1RingMenuActionData').get(r['CustomizeTid'])
                if action is None or action['CategoryType'] not in (1,2):
                    skin(r['CustomizeTid'],{206,207,208})
            inventory['CustomizeRingSlot']=[v for v in inventory['CustomizeRingSlot'] if not(v['Page']==r['Page'] and v['Slot']==r['Slot'])]
            if procedure==1556:inventory['CustomizeRingSlot'].append(dict(r))
        elif procedure in (1557,1561):
            definition,owned=skin(r['CustomizeTid'],{200,201,202,203,204,205})
            if r['CustomizeType']!=definition['Category']:raise Rejected(3,'Category mismatch')
            inventory['CustomizeEtc']=[v for v in inventory['CustomizeEtc'] if category(v['Id'])!=definition['Category']]
            if procedure==1557:inventory['CustomizeEtc'].append(dict(Id=r['CustomizeTid']))
        else:raise ValueError('Unknown switch operation')
        return {'Changed':write('customize_inventory',inventory),'Notices':notices}

def handle(service,account,procedure,body):
    request_schema,response_schema=SWITCH_MUTATIONS[procedure]
    request=parse(request_schema,body)
    if request['AccountUid']!=account['AccountUid']:raise ProtocolError('nested request account mismatch')
    notices=[]
    try:result=apply(service.store,account['AccountUid'],procedure,request)
    except Rejected as exc:
        service.event('GameService','selection_rejected',procedure=procedure,reason=exc.reason,detail=str(exc),
                      **({'slot':request['SlotIndex'],'equipment_uid':request.get('EquipmentUid',0)} if procedure in (104,106) else
                         {k:v for k,v in request.get('Request',{}).items() if k in ('CustomizeTid','Page','Slot')}))
        response={'Notification':False if procedure<1000 else exc.reason}
    else:
        notices=result.pop('Notices',[])
        service.event('GameService','selection_saved',procedure=procedure,**result)
        if procedure in (104,106) and service.on_equipment_selection is not None:
            try:service.on_equipment_selection(account['AccountUid'])
            except Exception as exc:service.event('GameService','selection_refresh_failed',procedure=procedure,error=str(exc))
        response={'Notification':True if procedure<1000 else 1}
    reply=GameReply(encode(response_schema,response),notices)
    if notices:reply.notices_before_reply=True
    return reply
