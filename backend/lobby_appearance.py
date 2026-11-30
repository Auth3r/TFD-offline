"""Read-only projection of persisted selections into the native lobby response."""
from copy import deepcopy
from lobby_schemas import SKIN_SIMPLE
from wire_schemas import defaults

PAINT_FIELDS=tuple(name for name,kind in SKIN_SIMPLE[4:] if isinstance(kind,tuple))

def populate(snapshot,cosmetics,equipment,support):
    def skin(source,part):
        result=defaults(SKIN_SIMPLE)
        slot=part.get('LoadoutSlot',0);evolution=part.get('EvolutionIdx',0);skin_tid=part['SkinTid']
        # Slot is the reserved per-skin slot, not the cosmetic category. The
        # native lobby importer (144403480) resolves category from SkinTid.
        result.update(LoadoutSlotIndex=slot,SkinTid=skin_tid,Evolution=evolution)
        for field in PAINT_FIELDS:
            result[field]=[dict(LoadoutSlotIndex=slot,EvolutionIndex=evolution,PaintTid=p['PaintTid'],Slot=p['Slot'])
                for p in cosmetics.get('Customize'+field,[]) if p['SourceTid']==source and p['SkinTid']==skin_tid
                and p['SourceEvolutionIndex']==evolution and p['LoadoutSlotIndex']==slot]
        option=next((v for v in cosmetics.get('CustomizeSkinOptions',[]) if v['SourceTid']==source and v['SkinTid']==skin_tid and v['LoadoutSlotIndex']==slot),None)
        if option:result['Offset']=deepcopy(option['Offset'])
        return result

    def active_skins(source,owner):
        slot=owner.get('SelectedLoadoutSlotIndex',0)
        # The native lobby importer applies every row to the selected loadout.
        # Sending inactive loadouts would overwrite the current appearance.
        return [skin(source,p) for p in owner.get('Customizes',[]) if p['LoadoutSlot']==slot]

    characters={c['PlayerTid']:c for c in cosmetics.get('CustomizeCharacters',[])}
    for char in snapshot['CharacterList']:
        tid=char['CharacterTid'];owner=characters.get(tid,{})
        slot=owner.get('SelectedLoadoutSlotIndex',0);char['SelectedLoadoutSlotIndex']=slot
        char['Customizes']=active_skins(tid,owner)
        option=next((p for p in owner.get('Options',[]) if p['LoadoutSlot']==slot),None)
        if owner:
            char['CustomizeOptions']=[dict(LoadoutSlotIndex=slot,VisiblePartsOff=(option or owner).get('VisiblePartsOff',False))]
        char['Paints']=[{k:p[k] for k in ('LoadoutSlotIndex','Type','PaintTid','Slot')}
            for p in cosmetics.get('CustomizeCharacterPaints',[]) if p['PlayerTid']==tid and p['LoadoutSlotIndex']==slot]

    items={p['Uid']:p for p in equipment.get('Equipments',[]) if p['WareHouseType']==0}
    weapon_skins={p['WeaponTid']:p['CustomizeTid'] for p in cosmetics.get('CustomizeWeapons',[])}
    for wearing in equipment.get('WearingList',[]):
        item=items.get(wearing['EquipmentUid'])
        if item is None:continue
        appearance=skin(item['Tid'],dict(SkinTid=weapon_skins[item['Tid']])) if item['Tid'] in weapon_skins else defaults(SKIN_SIMPLE)
        snapshot['WearingList'].append(dict(SocketIndex=wearing['SocketIndex'],EquipmentUid=item['Uid'],EquipmentTid=item['Tid'],Customize=appearance))
    snapshot['CustomizeList']=deepcopy(cosmetics.get('CustomizeEtc',[]))

    for kind,inventory in (('Fellow','FellowInfos'),('Vehicle','Vehicles')):
        owners={p[kind+'Tid']:p for p in cosmetics.get('Customize'+kind+'s',[])}
        owned=support.get(inventory,[]);selected=support.get('Selected'+kind+'Tid',0)
        snapshot['Selected'+kind]=selected if any(p['Tid']==selected for p in owned) else 0
        snapshot[kind+'List']=[{kind+'Tid':p['Tid'],'Level':p['Level'],
            'Customizes':active_skins(p['Tid'],owners.get(p['Tid'],{}))} for p in owned]
        if kind=='Fellow':
            for row in snapshot['FellowList']:
                row['LoadoutSlotIndex']=owners.get(row['FellowTid'],{}).get('SelectedLoadoutSlotIndex',0)
