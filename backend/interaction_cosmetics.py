"""In-game cosmetics, evolution stages and dye ownership transactions."""
from copy import deepcopy
from functools import lru_cache
import math
from runtime_content import by_id, by_name
from interaction_inventory import Reject,tid,singleton
from inventory_transactions import project
from item_box_schemas import box
from interaction_schemas import schema,CUSTOMIZE_NOTICE
from wire_schemas import encode

PAINT_FIELDS=('Paints','HairPaints','GlassPaints','EmissivePaints','SubPaints','SubGlassPaints','SubEmissivePaints')
NOTICE_FIELDS=('PaintInventory','HairInventory','GlassPaintInventory','EmissivePaintInventory','SubPaintInventory','SubGlassPaintInventory','SubEmissivePaintInventory')

def weapon_targets(tx,data,stage):
    weapons=by_id('M1WeaponData');targets=[]
    for t in sorted({v['Tid'] for v in tx.read('equipment_inventory')['Equipments']}):
        if t not in weapons:continue
        try:skin_variant(data,stage,weapons[t]['RowName'])
        except Reject:continue
        targets.append(t)
    return targets

def repair_weapon_paints(tx):
    """Migrate legacy INDEX_NONE (-1) paint scopes to native 0/slot keys."""
    inv=tx.read('customize_inventory');defs=by_id('M1CustomizingItemData')
    for field in PAINT_FIELDS:
        old=inv['Customize'+field];other=[];normalized={};migrated=False
        # Explicit canonical entries win over older sentinel aliases.
        ordered=sorted(old,key=lambda v:(v['SourceEvolutionIndex']>=0 and v['LoadoutSlotIndex']>=0))
        for v in ordered:
            data=defs.get(v['SkinTid'])
            cat=data['Category'] if data else None
            if data and cat==100 and not data['bEvolvable'] and v['SourceEvolutionIndex'] in (-1,0) and v['LoadoutSlotIndex'] in (-1,0):
                sources=[v['SourceTid']]
                if not v['SourceTid']:sources+=weapon_targets(tx,data,0)
                for source in sources:
                    row=dict(v,SourceTid=source,SourceEvolutionIndex=0,LoadoutSlotIndex=0)
                    k=(source,row['SkinTid'],0,0,row['Slot'])
                    if row!=v or k in normalized:migrated=True
                    normalized[k]=row
                continue
            if data and (cat in range(1,7) or cat in range(220,229)):
                new_evo=0 if (not data['bEvolvable'] and v['SourceEvolutionIndex']==-1) else v['SourceEvolutionIndex']
                new_slot=0 if (cat in range(225,229) and v['LoadoutSlotIndex']==-1) else v['LoadoutSlotIndex']
                if new_evo>=0 and new_slot>=0:
                    row=dict(v,SourceEvolutionIndex=new_evo,LoadoutSlotIndex=new_slot)
                    k=(row['SourceTid'],row['SkinTid'],new_evo,new_slot,row['Slot'])
                    if row!=v or k in normalized:migrated=True
                    normalized[k]=row
                    continue
            other.append(v)
        if migrated:
            result=other+list(normalized.values())
            if result!=old:inv['Customize'+field]=result

def skin_kind(category):
    if category in range(1,7):return 5
    if category==100:return 2
    if category in range(220,225):return 12
    if category in range(225,229):return 16
    raise Reject(3,'Item is not a wearable skin')

def skin_variant(data,stage,name):
    # Shared skins have multiple rows at the SAME evolution stage. Their
    # material channels differ by wearer (notably Serena's sub-body).
    variants=[v for v in data['CommonSkinList'] if v['EvolutionIndex']==stage]
    if not variants:raise Reject(8,'Dye target stage unavailable')
    exact=next((v for v in variants if name.casefold() in {n.casefold() for n in v['TargetNames']}),None)
    generic=next((v for v in variants if not v['TargetNames']),None)
    if exact is None and generic is None:raise Reject(3,'Skin incompatible with target')
    return exact if exact is not None else generic

def equip_painted_skin(row,skin,stage,slot,category):
    defs=by_id('M1CustomizingItemData')
    selected=[v for v in row['Customizes'] if v['LoadoutSlot']==slot and defs[v['SkinTid']]['Category']==category]
    desired=dict(LoadoutSlot=slot,EvolutionIdx=stage,SkinTid=skin)
    if selected==[desired]:return False
    row['Customizes']=[v for v in row['Customizes'] if v not in selected]+[desired]
    return True

def owned_skin(inv,t):
    item=next((r for r in inv['GainItems'] if r['Tid']==t and r['StackCount']>0),None)
    data=by_id('M1CustomizingItemData').get(t)
    if item is None or data is None:raise Reject(6,'Cosmetic not owned')
    return item,data


def owned_cosmetic_snapshot(inventory):
    """1558 lists usable dye stock and per-skin permanent bindings independently."""
    rows = inventory['GainItems']
    if not any(row['StackCount'] == 0 for row in rows):
        return inventory
    definitions = by_id('M1CustomizingItemData')
    def depleted(row):
        if row['StackCount'] != 0 or row['EvolutionIdx'] or row['EvolutionComplete']:
            return False
        item = definitions.get(row['Tid'])
        return item is not None and item['Category'] == 110 and item['MaxStackCount'] > 1 and not item['bEvolvable']

    owned = [row for row in rows if not depleted(row)]
    return dict(inventory, GainItems=owned)

def ensure_default_skins(tx,inv,skins):
    """A validated owned target includes its catalog default skins."""
    for skin in skins:
        item=next((v for v in inv['GainItems'] if v['Tid']==skin),None)
        if item is None:
            item=dict(Tid=skin,EvolutionIdx=0,EvolutionComplete=0,StackCount=1)
            inv['GainItems'].append(item);tx.created.append(box(7,item))
        elif item['StackCount']<=0:
            item['StackCount']=1;tx.updated.append(box(7,item))


@lru_cache(maxsize=1)
def default_weapon_skins():
    """Index only original weapon skins named by the current native catalog."""
    weapons={row['RowName'].casefold():t for t,row in by_id('M1WeaponData').items()}
    result={}
    for row in singleton('M1CustomizingItemMiscData')['DefaultSkins']:
        if row['Type']!=2:continue
        weapon=weapons.get(row['Id'].casefold())
        if weapon is not None:
            result.setdefault(weapon,set()).add(row['Skin']['TemplateId'])
    return {weapon:tuple(sorted(skins)) for weapon,skins in result.items()}


def initialize_owned_weapon_skins(tx,weapon_tids):
    """Fill defaults for weapon IDs already validated in this transaction."""
    weapons=set(weapon_tids)
    if not weapons:return
    definitions=default_weapon_skins()
    skins=sorted({skin for weapon in weapons for skin in definitions.get(weapon,())})
    if skins:ensure_default_skins(tx,tx.read('customize_inventory'),skins)


def ensure_support_outfit(inventory, kind, tid, definition=None):
    collection, key, catalog_key = {
        12: ('CustomizeFellows', 'FellowTid', 'fellows'),
        16: ('CustomizeVehicles', 'VehicleTid', 'vehicles'),
    }[kind]
    outfits = inventory[collection]
    existing = next((row for row in outfits if row[key] == tid), None)
    if existing is not None:
        return existing
    if definition is None:
        from support_items import catalog
        definition = next((row for row in catalog()[0][catalog_key] if row['Tid'] == tid), None)
        if definition is None:
            raise Reject(3, 'Unknown cosmetic target')
    slots = 3 if kind == 12 else 1
    row = {key: tid, 'Customizes': [dict(LoadoutSlot=i, EvolutionIdx=0, SkinTid=skin)
                                    for i in range(slots) for skin in definition['DefaultSkins']]}
    if kind == 12:
        row.update(SelectedLoadoutSlotIndex=0, MaxLoadoutSlotCount=slots, ExpendLoadoutSlotCount=0)
    outfits.append(row)
    return row


def initialize_owned_outfit(tx, kind, definition):
    inventory = tx.read('customize_inventory')
    ensure_support_outfit(inventory, kind, definition['Tid'], definition)
    ensure_default_skins(tx, inventory, definition['DefaultSkins'])


def target(tx,inv,kind,t,slot):
    # All 36 playable rows have identical IDs/names in M1PlayerData. Loading
    # all 764 characters/monsters just for a player's RowName retains ~320 MiB.
    if kind in (12, 16):
        owned_key, table = ('FellowInfos', 'M1FellowData') if kind == 12 else ('Vehicles', 'M1VehicleData')
        if not any(v['Tid'] == t for v in tx.read('support_inventory')[owned_key]):
            raise Reject(6, 'Cosmetic target not owned')
        row = ensure_support_outfit(inv, kind, t)
    elif kind == 5:
        table = 'M1PlayerData'
        row = next((r for r in inv['CustomizeCharacters'] if r['PlayerTid'] == t), None)
        if row is None:
            raise Reject(6, 'Cosmetic target not owned')
    else:
        raise KeyError(kind)
    if not 0<=slot<row.get('MaxLoadoutSlotCount',1):raise Reject(14,'Cosmetic preset unavailable')
    return row,by_id(table)[t]['RowName']

def notice(tx,kind,t,row):
    return (1579,encode(CUSTOMIZE_NOTICE,dict(AccountUid=tx.uid,SourceType=kind,SourceTid=t,Customizes=row['Customizes'])))

def loadout_notice(uid,kind,row):
    # Native 144440550 / 144440880 update the selected-slot cache and then
    # refresh the model. The mutation reply only broadcasts success/failure.
    s=schema('M1ResponseCustomizingCharacterLoadout' if kind==5 else 'M1ResponseCustomizingFellowLoadout')
    return (1576 if kind==5 else 1577,encode(s,project(s,dict(AccountUid=uid,**row))))

def pay_paint(tx,inv,paint,category,bound,bound_field):
    if not paint:return
    data=by_id('M1CustomizingItemData').get(paint)
    if data is None or data['Category'] not in category:raise Reject(3,'Wrong dye type')
    if any(r['Id']==paint for r in bound[bound_field]):return
    item,_=owned_skin(inv,paint)
    item['StackCount']-=1
    tx.updated.append(box(7,item))
    bound[bound_field].append(dict(Id=paint))

def apply(tx,proc,req):
    inv=tx.read('customize_inventory');r=req.get('Request',{});notices=[];result=1
    if proc in (1571,1572,1573,1580,1581):
        kind=12 if proc<1580 else 16;key='FellowTid' if kind==12 else 'VehicleTid'
        t=tid(r[key]);slot=r.get('LoadoutSlotIndex',0);row,name=target(tx,inv,kind,t,slot)
        if proc==1573:
            row['SelectedLoadoutSlotIndex']=slot
            notices.append(loadout_notice(tx.uid,kind,row))
        else:
            skin=tid(r['CustomizeTid']);defs=by_id('M1CustomizingItemData')
            if kind==16:
                from support_items import catalog
                default=next(v for v in catalog()[0]['vehicles'] if v['Tid']==t)
                # An empty vehicle skin means its original body, not removal
                # of front/side/rear accessories. The target is already owned.
                if proc==1581 and skin==0:
                    skin=next((s for s in default['DefaultSkins'] if defs[s]['Category']==225),0)
                if proc==1580 and skin in default['DefaultSkins']:
                    ensure_default_skins(tx,inv,[skin])
            if proc==1581:
                # Removing a known compatible skin must also work when an old
                # save has lost its ownership row. It does not grant the removed skin.
                data=defs.get(skin)
                if data is None:raise Reject(3,'Unknown vehicle cosmetic')
                stage=next((v['EvolutionIdx'] for v in row['Customizes'] if v['LoadoutSlot']==slot and v['SkinTid']==skin),0)
            else:
                item,data=owned_skin(inv,skin);stage=item['EvolutionIdx']
            if data['Category'] not in (range(220,225) if kind==12 else range(225,229)):raise Reject(3,'Wrong cosmetic target category')
            skin_variant(data,stage,name)
            category=data['Category']
            row['Customizes']=[v for v in row['Customizes'] if not(v['LoadoutSlot']==slot and defs.get(v['SkinTid'],{}).get('Category')==category)]
            if proc in (1571,1580):row['Customizes'].append(dict(LoadoutSlot=slot,EvolutionIdx=stage,SkinTid=skin))
            else:
                from support_items import catalog
                default=next(v for v in catalog()[0]['fellows' if kind==12 else 'vehicles'] if v['Tid']==t)
                restored=[s for s in default['DefaultSkins'] if defs[s]['Category']==category]
                if kind==16:ensure_default_skins(tx,inv,restored)
                row['Customizes'].extend(dict(LoadoutSlot=slot,EvolutionIdx=0,SkinTid=s) for s in restored)
        notices.append(notice(tx,kind,t,row))
    elif proc==1564:
        skin=tid(r['SkinTid']);item,data=owned_skin(inv,skin)
        if skin_kind(data['Category'])!=5:raise Reject(3,'Offset target is not a descendant cosmetic')
        source=r['SourceTid'];slot=r['LoadoutSlotIndex']
        row,name=target(tx,inv,5,source,slot)
        stage=next((v['EvolutionIdx'] for v in row['Customizes'] if v['LoadoutSlot']==slot and v['SkinTid']==skin),item['EvolutionIdx'])
        skin_variant(data,stage,name)
        ref=data.get('OffsetId')
        limits=by_id('M1CustomizingOffsetLimitData').get(ref['TemplateId']) if ref else None
        if limits is None:raise Reject(3,'Cosmetic has no offset configuration')
        offset=r['Offset']
        bounds={key:(limits[key+'Min'],limits[key+'Max']) for key in ('X','Y','Z','Pitch','Yaw','Roll')}
        bounds['ScaleRatio']=(limits['ScaleMinRatio'],limits['ScaleMaxRatio'])
        if any(not math.isfinite(offset[key]) or not lo<=offset[key]<=hi for key,(lo,hi) in bounds.items()):
            raise Reject(3,'Cosmetic offset outside its configured range')
        values=inv['CustomizeSkinOptions']
        values[:]=[v for v in values if (v['SourceTid'],v['LoadoutSlotIndex'],v['SkinTid'])!=(source,slot,skin)]
        values.append(dict(SourceTid=source,LoadoutSlotIndex=slot,SkinTid=skin,Offset=dict(offset)))
        # Native 1444dff50 applies the captured request and refreshes the model
        # after result 1. Persistence is all the server needs to add.
    elif proc in (1562,1563):
        skin=tid(r['SkinTid']);item,data=owned_skin(inv,skin);index=r['EvolutionIndex']
        available={v['EvolutionIndex'] for v in data['CommonSkinList']}
        if not data['bEvolvable'] or index not in available or index<0:raise Reject(11,'Invalid evolution stage')
        if index>item['EvolutionComplete']:
            if proc!=1562:raise Reject(8,'Evolution stage not unlocked')
            if index!=item['EvolutionComplete']+1 or index>len(data['EvolutionInfos']):
                raise Reject(8,'Evolution must advance one completed stage at a time')
            condition=by_name('M1QuestData').get(data['EvolutionInfos'][index-1]['ConditionQuestId'])
            quests=tx.read('quest_info')['QuestGroups']
            progress=next((q for g in quests for q in g['QuestInfos']
                if condition and q['QuestId']==condition['TemplateId']),None)
            # A completed quest is durable proof. Active quests must match every
            # native objective; never accept a requested stage as proof itself.
            if progress is None or not (progress['CompleteState']==2 or
                (condition['CompleteConditions'] and len(progress['QuestParams'])==len(condition['CompleteConditions']) and
                 all(p['Complete'] and p['Count']>=c['Count'] for p,c in zip(progress['QuestParams'],condition['CompleteConditions'])))):
                raise Reject(8,'Evolution conditions not completed')
            item['EvolutionComplete']=index
        t=tid(r['CharacterTid']);slot=r['LoadoutSlotIndex'];row,name=target(tx,inv,5,t,slot)
        skin_variant(data,index,name)
        selected=next((v for v in row['Customizes'] if v['LoadoutSlot']==slot and v['SkinTid']==skin),None)
        if selected is None and proc==1563:raise Reject(6,'Skin not equipped in requested preset')
        # Unlocking from the skin gallery is valid even when another skin is
        # equipped. The explicit stage-change request still requires equipment.
        item['EvolutionIdx']=index;tx.updated.append(box(7,item))
        if selected is not None:
            selected['EvolutionIdx']=index;notices.append(notice(tx,5,t,row))
    elif proc==1555:
        skin=tid(r['SkinTid']);item,data=owned_skin(inv,skin);index=r['SourceEvolutionIndex'];slot=r['LoadoutSlotIndex']
        # Native 0x4180180 / 0x41804c0 and Lobby importer 0x454f370 resolve
        # non-evolving skins via EvolutionIdx=0 and vehicles via LoadoutSlot=0.
        # Store canonical (stage, target_slot) on both persistence and 1568.
        stage=0 if index==-1 and not data['bEvolvable'] else index
        if stage<0 or stage>item['EvolutionComplete']:raise Reject(8,'Dye target stage unavailable')
        source=r['SourceTid'];kind=skin_kind(data['Category'])
        if kind!=2:
            target_slot=0 if kind==16 and slot==-1 else slot
            row,name=target(tx,inv,kind,source,target_slot)
            variant=skin_variant(data,stage,name)
            # Native 14443caf0 explicitly handles SuccessWithEquip for all four
            # wearable families. Preview-save must persist the same selection
            # as that client callback, including preset and evolution stage.
            if equip_painted_skin(row,skin,stage,target_slot,data['Category']):
                result=2;notices.append(notice(tx,kind,source,row))
            repair_weapon_paints(tx)
            index=stage;slot=target_slot
        else:
            if slot not in (-1,0):raise Reject(14,'Weapon has no cosmetic preset slot')
            # Weapon paints belong to the owned skin, including skins in the
            # preview before equipping. Native 14443c4f0 leaves SourceTid zero
            # for a shared weapon-skin paint scope; preserve that cache key.
            weapons=by_id('M1WeaponData')
            owned={v['Tid'] for v in tx.read('equipment_inventory')['Equipments']}
            candidates=owned if source==0 else ({source} if source in owned else set())
            variant=None
            for t in sorted(candidates):
                if t not in weapons:continue
                try:variant=skin_variant(data,stage,weapons[t]['RowName']);break
                except Reject as exc:
                    if exc.reason!=3:raise
            if variant is None:raise Reject(6,'Weapon skin has no compatible owned target')
            repair_weapon_paints(tx)
            index=stage;slot=0
        if kind==2 and source:
            old=next((v for v in inv['CustomizeWeapons'] if v['WeaponTid']==source),None)
            if old is None or old['CustomizeTid']!=skin:
                inv['CustomizeWeapons']=[v for v in inv['CustomizeWeapons'] if v['WeaponTid']!=source]+[dict(WeaponTid=source,CustomizeTid=skin)]
                result=2  # EM1CustomizeReason::SuccessWithEquip
        bound=next((v for v in inv['CustomizeBoundedSkin'] if v['SkinTid']==skin),None)
        if bound is None:bound=dict(SkinTid=skin,BindPaintTids=[],BindHairPaintTids=[]);inv['CustomizeBoundedSkin'].append(bound)
        notification={'AccountUid':tx.uid}
        sources=[source]
        if kind==2 and source==0:sources+=weapon_targets(tx,data,stage)
        for field,nfield in zip(PAINT_FIELDS,NOTICE_FIELDS):
            values=r[field];indices=[v['Slot'] for v in values]
            if len(set(indices))!=len(indices):raise Reject(3,'Duplicate dye slot')
            slot_count=variant[field[:-1]+'Indices']
            key='Customize'+field
            def matches(v):return v['SourceTid'] in sources and v['SourceEvolutionIndex']==index and v['SkinTid']==skin and v['LoadoutSlotIndex']==slot
            previous=[v for v in inv[key] if matches(v)];updated=[]
            for v in values:
                at=v['Slot'];paint=tid(v['PaintTid'])
                if not 0<=at<slot_count:raise Reject(7,'Dye slot unavailable')
                pay_paint(tx,inv,paint,{120} if field=='HairPaints' else {110,121},bound,'BindHairPaintTids' if field=='HairPaints' else 'BindPaintTids')
                if paint:
                    updated.extend(dict(SourceTid=t,SourceEvolutionIndex=index,SkinTid=skin,PaintTid=paint,Slot=at,LoadoutSlotIndex=slot) for t in sources)
            # Explicit zero clears removed native cache entries.
            cleared=[dict(v,PaintTid=0) for v in previous if v['Slot'] not in {x['Slot'] for x in updated}]
            inv[key]=[v for v in inv[key] if not matches(v)]+updated
            notification[nfield]=updated+cleared
        s=schema('M1ResponseBoundedSkin');notices.append((1566,encode(s,project(s,dict(AccountUid=tx.uid,**bound)))))
        # The getter filters colours by ownership or skin binding. Publish the
        # binding before refreshing, including when the last dye was consumed.
        notices.append((1568,encode(schema('M1UpdateCustomizingSkinPaints'),project(schema('M1UpdateCustomizingSkinPaints'),notification))))
    elif proc==1578:
        t=tid(r['PlayerTid']);slot=r['LoadoutSlotIndex'];target(tx,inv,5,t,slot)
        channels=by_id('M1PlayerData')[t]['Customize']
        bound=next((v for v in inv['CustomizeBoundedCharacter'] if v['PlayerTid']==t),None)
        if bound is None:bound=dict(PlayerTid=t,BindPaintTids=[],BindHairPaintTids=[]);inv['CustomizeBoundedCharacter'].append(bound)
        updated=[];keys=set()
        for v in r['Paints']:
            typ=v['Type'];at=v['Paint']['Slot'];paint=tid(v['Paint']['PaintTid'])
            count=channels.get({0:'BeardPaintIndices',1:'EyebrowPaintIndices'}.get(typ,''),0)
            if (typ,at) in keys or not 0<=at<count:raise Reject(7,'Invalid character dye slot')
            keys.add((typ,at));pay_paint(tx,inv,paint,{120},bound,'BindPaintTids')
            updated.append(dict(LoadoutSlotIndex=slot,PlayerTid=t,Type=typ,Slot=at,PaintTid=paint))
        previous=[v for v in inv['CustomizeCharacterPaints'] if v['PlayerTid']==t and v['LoadoutSlotIndex']==slot]
        inv['CustomizeCharacterPaints']=[v for v in inv['CustomizeCharacterPaints'] if v not in previous]+[v for v in updated if v['PaintTid']]
        cleared=[dict(v,PaintTid=0) for v in previous if (v['Type'],v['Slot']) not in keys]
        value=dict(AccountUid=tx.uid,PaintInventory=updated+cleared);s=schema('M1UpdateCustomizingCharacterPaints')
        notices.append((1569,encode(s,project(s,value))))
        s=schema('M1ResponseBoundedCharacter');notices.append((1567,encode(s,project(s,dict(AccountUid=tx.uid,**bound)))))
    elif proc in (1574,1575):
        kind=5 if proc==1574 else 12;t=tid(req['PlayerTid' if kind==5 else 'FellowTid']);row,_=target(tx,inv,kind,t,0)
        rules=next(v for v in singleton('M1CustomizingItemMiscData')['LoadoutSlot'] if v['Type']==kind)
        if row['MaxLoadoutSlotCount']>=rules['BaseLoadOutSlot']+rules['LoadoutIncrementSlotByCash']:raise Reject(12,'All cosmetic presets unlocked')
        cost = rules['LoadoutSlotExpandRequiredItem']
        currency = by_name('M1CurrencyData')[cost['Id']]['TemplateId']
        try:tx.currency(currency,-int(cost['Amount']))
        except ValueError as exc:raise Reject(13,'Not enough currency for cosmetic preset') from exc
        new=row['MaxLoadoutSlotCount'];row['MaxLoadoutSlotCount']+=1;row['ExpendLoadoutSlotCount']+=1
        row['Customizes'].extend(dict(v,LoadoutSlot=new) for v in list(row['Customizes']) if v['LoadoutSlot']==row['SelectedLoadoutSlotIndex'])
        if kind==5:
            row['Options'].append(dict(LoadoutSlot=new,VisiblePartsOff=row['VisiblePartsOff']))
            values=inv['CustomizeSkinOptions']
            values.extend(dict(v,LoadoutSlotIndex=new,Offset=dict(v['Offset'])) for v in list(values)
                if v['SourceTid']==t and v['LoadoutSlotIndex']==row['SelectedLoadoutSlotIndex'])
        paint_notice=dict(AccountUid=tx.uid)
        for field,nfield in zip(PAINT_FIELDS,NOTICE_FIELDS):
            values=inv['Customize'+field]
            copied=[dict(v,LoadoutSlotIndex=new) for v in values if v['SourceTid']==t and v['LoadoutSlotIndex']==row['SelectedLoadoutSlotIndex']]
            values.extend(copied);paint_notice[nfield]=copied
        if any(paint_notice[f] for f in NOTICE_FIELDS):
            s=schema('M1UpdateCustomizingSkinPaints');notices.append((1568,encode(s,project(s,paint_notice))))
        if kind==5:
            values=inv['CustomizeCharacterPaints']
            copied=[dict(v,LoadoutSlotIndex=new) for v in values if v['PlayerTid']==t and v['LoadoutSlotIndex']==row['SelectedLoadoutSlotIndex']]
            values.extend(copied)
            if copied:
                s=schema('M1UpdateCustomizingCharacterPaints');notices.append((1569,encode(s,project(s,dict(AccountUid=tx.uid,PaintInventory=copied)))))
        notices.append(notice(tx,kind,t,row))
        notices.append(loadout_notice(tx.uid,kind,row))
    else:raise ValueError('Unhandled cosmetics interaction')
    return result,notices
