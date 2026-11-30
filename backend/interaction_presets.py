"""Account equipment presets with owned item validation and transactional apply."""
from copy import deepcopy
from interaction_inventory import Reject,singleton
from interaction_schemas import schema
from wire_schemas import defaults
from storage import selected_player
from support_items import selected_loadouts, select_loadouts
from switching import equipment_fits_slot

def repair_support_entries(tx):
    support=tx.read('support_inventory')
    owned={(kind,r['Tid']):r for kind,key in ((12,'FellowInfos'),(16,'Vehicles')) for r in support[key]}
    for preset in tx.read('equipment_presets')['Presets']:
        for r in preset['WearingList']:
            kind=r['ItemTid']['Type'];t=r['ItemTid']['TemplateId'];item=owned.get((kind,t))
            if item is None or r['SlotIndex']!={12:70,16:71}.get(kind):continue
            # Template-owned support items use their template as item identity.
            # A zero item identity makes an otherwise valid slot look empty.
            if r['ItemUid']==0:r['ItemUid']=t
            if r['Level']==0:r['Level']=item['Level']

def apply(tx,proc,req):
    inv=tx.read('equipment_inventory');support=tx.read('support_inventory');cosmetics=tx.read('customize_inventory')
    presets=tx.read('equipment_presets')['Presets']
    count=next((r['MaxCount'] for r in tx.read('inventory_slots')['DataList'] if r['InventoryType']==6),3)
    def index(i):
        if not 0<=i<count:raise Reject(6,'Preset slot not owned')
        return next((r for r in presets if r['PresetIndex']==i),None)
    if proc==2806:
        a,b=req['IndexFrom'],req['IndexTo'];left,right=index(a),index(b)
        if a!=b:
            if left:left['PresetIndex']=b
            if right:right['PresetIndex']=a
        return 1,[]
    i=req.get('PresetIndex',req.get('Request',{}).get('PresetIndex'));p=index(i)
    if proc==2804:
        if p:presets.remove(p)
        return 1,[]
    if proc==2803:
        name=req['Name']
        if len(name.encode('utf-16le'))//2>singleton('M1BalanceData')['PresetNameLimitLength']:raise Reject(2,'Preset name too long')
        if any(ord(c)<32 for c in name):raise Reject(3,'Invalid preset name')
        if p is None:p=dict(AccountUid=tx.uid,PresetIndex=i,PresetName='',WearingList=[]);presets.append(p)
        p['PresetName']=name;return 1,[]
    if proc==2801:
        save={v['Type']:v['Save'] for v in req['Request']['SaveCustomizes']}
        selected = selected_loadouts(support)
        def entry(slot,typ,t,u=0,level=0,quality=0):
            r=defaults(schema('M1PresetWearingInfo'))
            r.update(SlotIndex=slot,ItemUid=u,ItemTid=dict(Type=typ,TemplateId=t),Level=level,Quality=quality,RuneLoadoutSlotIndex=selected.get((typ,u),0),CustomizeLoadoutSlotIndex=-1)
            if typ==5:
                from arche_tuning import select
                from runtime_content import by_id
                group=by_id('M1PlayerData')[t]['Group']['TemplateId']
                r['TuningBoardLoadoutIndex']=select(tx,group)[1]['LoadoutIndex']
                from grappling_actions import initialize as initialize_grappling
                r['GrapplingHookLoadoutIndex']=initialize_grappling(tx)['GrapplingHookInfo']['SelectedLoadoutIndex']
            if typ in (5,12) and save.get(typ,False):
                key,field=('PlayerTid','CustomizeCharacters') if typ==5 else ('FellowTid','CustomizeFellows')
                look=next((v for v in cosmetics[field] if v[key]==t),None)
                if look:r['CustomizeLoadoutSlotIndex']=look['SelectedLoadoutSlotIndex']
            if typ==16:
                parts=next((v for v in support['VehiclePartsInfos'] if v['VehicleId']==t),None)
                if parts:r['VehiclePartsLoadoutIndex']=parts['SelectedLoadoutIndex']
            return r
        wearing=[];items={r['Uid']:r for r in inv['Equipments']}
        for w in inv['WearingList']:
            item=items[w['EquipmentUid']];wearing.append(entry(w['SocketIndex'],2,item['Tid'],item['Uid'],item['Level'],item['Quality']))
        char = selected_player(tx.db, tx.uid)
        if char is None:raise Reject(10,'No selected descendant')
        wearing.append(entry(80,5,char['template_id'],char['uid'],char['level']))
        for field,typ,slot in (('SelectedFellowTid',12,70),('SelectedVehicleTid',16,71)):
            if support[field]:
                owned=next((v for v in support['FellowInfos' if typ==12 else 'Vehicles'] if v['Tid']==support[field]),None)
                if owned is None:raise Reject(14 if typ==12 else 16,'Selected support item is not owned')
                wearing.append(entry(slot,typ,owned['Tid'],owned['Tid'],owned['Level']))
        if p is None:p=dict(AccountUid=tx.uid,PresetIndex=i,PresetName='',WearingList=[]);presets.append(p)
        p['WearingList']=wearing;return 1,[]
    if p is None or not p['WearingList']:raise Reject(7,'Preset is empty')
    wearing=[];selections=[];notices=[];withdraw=[];support['SelectedVehicleTid']=0
    for r in p['WearingList']:
        typ=r['ItemTid']['Type'];t=r['ItemTid']['TemplateId'];u=r['ItemUid']
        if typ==2:
            item=next((v for v in inv['Equipments'] if v['Uid']==u and v['Tid']==t),None)
            if item is None:
                raise Reject(15,f'Preset {i} equipment uid={u} tid={t}: not owned')
            if item['WareHouseType'] not in (0,1):
                raise Reject(15,f'Preset {i} equipment uid={u} tid={t}: unavailable warehouse={item["WareHouseType"]}')
            if item['WareHouseType']==1:withdraw.append(dict(Type=2,Uid=u))
            if not equipment_fits_slot(t,r['SlotIndex']):raise Reject(15,'Preset equipment incompatible with slot')
            if any(v['SocketIndex']==r['SlotIndex'] or v['EquipmentUid']==u for v in wearing):raise Reject(15,'Duplicate preset equipment slot or item')
            wearing.append(dict(SocketIndex=r['SlotIndex'],EquipmentUid=u))
        elif typ==5:
            char=tx.db.execute('SELECT uid FROM characters WHERE account_uid=? AND uid=? AND template_id=?',(tx.uid,u,t)).fetchone()
            if char is None:raise Reject(10,'Preset descendant is not owned')
            tx.db.execute('UPDATE account_character_selection SET character_uid=? WHERE account_uid=?',(u,tx.uid))
            from arche_tuning import select,notification
            from runtime_content import by_id
            group=by_id('M1PlayerData')[t]['Group']['TemplateId']
            info,_=select(tx,group,r['TuningBoardLoadoutIndex'])
            info['SelectedLoadoutIndex']=r['TuningBoardLoadoutIndex']
            notices.append(notification(tx,info))
            from grappling_actions import select as select_grappling
            select_grappling(tx,r['GrapplingHookLoadoutIndex'])
        elif typ in (12,16):
            field='FellowInfos' if typ==12 else 'Vehicles'
            if not any(v['Tid']==t for v in support[field]):raise Reject(14 if typ==12 else 16,'Preset support item missing')
            support['SelectedFellowTid' if typ==12 else 'SelectedVehicleTid']=t
        else:raise Reject(15,'Preset item type is unavailable')
        if typ in (2,5):
            o=next((v for v in tx.read('rune_loadouts')['Values'] if v['OwnerTid']==r['ItemTid']),None)
            if o:
                if not any(v['LoadoutSlotIndex']==r['RuneLoadoutSlotIndex'] for v in o['LoadoutSlots']):raise Reject(15,'Preset module loadout unavailable')
                selections.append(dict(Uid=dict(Type=typ,Uid=u),SelectedSlotIndex=r['RuneLoadoutSlotIndex']))
        if typ in (5,12) and r['CustomizeLoadoutSlotIndex']>=0:
            key,field=('PlayerTid','CustomizeCharacters') if typ==5 else ('FellowTid','CustomizeFellows')
            look=next((v for v in cosmetics[field] if v[key]==t),None);slot=r['CustomizeLoadoutSlotIndex']
            if look is None or slot>=look['MaxLoadoutSlotCount']:raise Reject(15,'Preset cosmetic loadout unavailable')
            look['SelectedLoadoutSlotIndex']=slot
            if typ==5:look['VisiblePartsOff']=next((v['VisiblePartsOff'] for v in look['Options'] if v['LoadoutSlot']==slot),False)
            from interaction_cosmetics import loadout_notice
            notices.append(loadout_notice(tx.uid,typ,look))
        if typ==16:
            parts=next((v for v in support['VehiclePartsInfos'] if v['VehicleId']==t),None)
            if parts is None or r['VehiclePartsLoadoutIndex'] not in {v['LoadoutIndex'] for v in parts['Infos']}:raise Reject(15,'Preset vehicle parts loadout unavailable')
            parts['SelectedLoadoutIndex']=r['VehiclePartsLoadoutIndex']
    if withdraw:
        # Move the owned instances, with their growth and identity intact. The
        # enclosing transaction rolls back the entire preset on any failure.
        from session_inventory import warehouse
        try:warehouse(tx,116,dict(ItemUidBoxesInfo=dict(ItemBoxList=withdraw)))
        except Reject as exc:raise Reject(11 if exc.reason==4 else 15,f'Preset {i}: {exc}') from exc
    inv['WearingList']=wearing
    notices.append(select_loadouts(tx.uid, support, selections))
    return dict(Reason=1, PresetInfo=deepcopy(p)), notices
