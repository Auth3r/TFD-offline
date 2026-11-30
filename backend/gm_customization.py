"""Bounded, opt-in GM grants. All changes use the service's one transaction."""
from copy import deepcopy
from runtime_content import by_id
from gm_service import number

CATEGORIES={'characters':(5,'继承者'),'equipment':(2,'永久装备'),'modules':(4,'模块'),
    'skins':(7,'皮肤与外观'),'dyes':(7,'染色剂'),'materials':(3,'材料与消耗品'),
    'titles':(8,'称号'),'fellows':(12,'搭档'),'vehicles':(16,'载具'),
    'records':(9,'记录'),'medals':(13,'奖章'),'collectibles':(15,'收藏品')}


def unlock(service,tx,categories,level=1,equipment_level=1,count=1,enhance=False,evolution=False):
    from gm_service import ITEM_TABLES
    from full_gear import catalog as gear_catalog
    from support_items import catalog as support_catalog
    from initial_profile import refresh_capacity
    if not isinstance(categories,list) or not categories or any(k not in CATEGORIES for k in categories):raise ValueError('请选择有效的解锁分类')
    from gm_safety import load
    number(level,'角色/搭档等级',1,40);number(equipment_level,'装备等级',1,190);number(count,'目标库存',1,load(tx.db,tx.uid)['grant_count_max'])
    if type(enhance) is not bool or type(evolution) is not bool:raise ValueError('强化与进化选项须为布尔值')
    result={};skipped=0
    for name in dict.fromkeys(categories):
        kind,label=CATEGORIES[name];defs=by_id(ITEM_TABLES[kind]);ids=set(defs)
        if kind==2:ids={v['Tid'] for v in gear_catalog()[0]['items']}
        if kind==7:ids={t for t in ids if (defs[t]['Category'] in (110,120,121))==(name=='dyes')}
        if kind==3:
            # Immediate-use entries are commands/rewards, not bag stock. They
            # remain in the searchable single-item list; never execute en masse.
            blocked={t for t in ids if defs[t]['HowToUse']==3};skipped+=len(blocked);ids-=blocked
        if kind==5:owned={r[0]:1 for r in tx.db.execute('SELECT template_id FROM characters WHERE account_uid=?',(tx.uid,))}
        else:
            key,field,tidkey={2:('equipment_inventory','Equipments','Tid'),3:('material_inventory','Consumables','Tid'),
                4:('support_inventory','Runes','Tid'),7:('customize_inventory','GainItems','Tid'),8:('title_inventory','GainTitles','Id'),
                12:('support_inventory','FellowInfos','Tid'),16:('support_inventory','Vehicles','Tid'),
                9:('material_inventory','RecordInfos','Tid'),13:('medal_inventory','MedalInfos','Tid'),15:('material_inventory','Collectibles','Tid')}[kind]
            owned={v[tidkey]:sum(x['StackCount'] for x in v['Items']) if kind==4 else v.get('Count',v.get('StackCount',1)) for v in tx.read(key)[field]}
        changed=0
        for tid in sorted(ids):
            target=min(count,defs[tid]['MaxStackCount']) if kind==7 else min(count,defs[tid]['MaxCapacity']) if kind==3 else 1
            if owned.get(tid,0)>=target:continue
            lv=equipment_level if kind==2 else 0
            if kind==2:
                supported=sorted(v['Level'] for v in defs[tid]['Lv'])
                lv=max((v for v in supported if v<=equipment_level),default=supported[0])
            service._grant(tx,kind,tid,target-owned.get(tid,0),lv);changed+=1
            if kind==5:
                tx.db.execute('UPDATE characters SET level=?,max_level=?,exp=0 WHERE account_uid=? AND template_id=?',(level,level,tx.uid,tid))
            if kind==12:
                limits=[v['Level'] for v in defs[tid]['FellowLv']]
                next(v for v in tx.read('support_inventory')['FellowInfos'] if v['Tid']==tid).update(Level=min(level,max(limits)),Exp=0)
        result[label]=changed
    if enhance and 'modules' in categories:result.update(service._modules_max(tx))
    if evolution and 'skins' in categories:
        n=0
        for v in tx.read('customize_inventory')['GainItems']:
            data=by_id('M1CustomizingItemData')[v['Tid']]
            if data['bEvolvable']:
                maximum=max((s['EvolutionIndex'] for s in data['CommonSkinList']),default=0)
                if maximum>v['EvolutionComplete']:v['EvolutionComplete']=maximum;n+=1
        result['解锁皮肤进化数']=n
    for owner in tx.read('rune_loadouts')['Values']:refresh_capacity(tx,owner)
    # Allow all actual grants to remain addressable without overflowing native
    # inventory limits. Increasing counts does not auto-equip anything.
    slots=tx.read('inventory_slots')['DataList']
    needed={1:len(tx.read('equipment_inventory')['Equipments']),3:tx.db.execute('SELECT count(*) FROM characters WHERE account_uid=?',(tx.uid,)).fetchone()[0]}
    for kind,n in needed.items():
        row=next((v for v in slots if v['InventoryType']==kind),None)
        if row and row['MaxCount']<n:inventory_slots(service,tx,kind,n)
    result['跳过即时触发道具']=skipped;result['说明']='仅补足勾选分类；已有物品、配装和角色等级保留。'
    return result


def progression(service,tx,kind,tid,level,exp=0):
    from initial_profile import refresh_capacity
    number(tid,'目标 ID',0);number(exp,'经验',0);number(level,'等级',1,190)
    if kind=='character':
        rows=tx.db.execute('SELECT uid,template_id FROM characters WHERE account_uid=?',(tx.uid,)).fetchall()
        selected=[v for v in rows if tid==0 or v['template_id']==tid]
        if not selected:raise ValueError('继承者未拥有')
        for row in selected:service._character(tx,row['uid'],level,exp,False)
    elif kind in ('weapon','fellow','vehicle'):
        key,field={'weapon':('equipment_inventory','WeaponProficiencies'),'fellow':('support_inventory','FellowInfos'),'vehicle':('support_inventory','Vehicles')}[kind]
        selected=[v for v in tx.read(key)[field] if tid==0 or v['Tid']==tid]
        if not selected:raise ValueError('目标未拥有')
        for row in selected:
            if kind=='vehicle':
                defs=by_id('M1VehicleData')[row['Tid']]['Lv'];levels={v['Level'] for v in defs}
                if level not in levels or exp:raise ValueError('载具等级无效，经验应为 0')
                inv=tx.read('support_inventory');parts=by_id('M1VehiclePartsData')
                from support_items import catalog, ensure_vehicle_parts, fill_vehicle_option_defaults
                owned=ensure_vehicle_parts(inv,row['Tid'])
                if any(v['TemplateId'] and parts[v['TemplateId']]['OpenConditionLevel']>level for v in owned['Infos']):raise ValueError('先卸下超出目标等级的载具部件')
                spec=next(v for v in catalog()[0]['vehicles'] if v['Tid']==row['Tid'])
                inv['VehicleRandomOptions'] = [v for v in inv['VehicleRandomOptions'] if v['Tid'] != row['Tid'] or v['Level'] <= level]
                fill_vehicle_option_defaults(inv, spec, level)
                row['Level']=level
            else:
                table=by_id('M1ProficiencyData' if kind=='weapon' else 'M1FellowLevelExpData');field_exp='RequiredProficiency' if kind=='weapon' else 'RequiredExp'
                if level not in table or (level==max(table) and exp) or (level<max(table) and exp>=int(table[level][field_exp])):raise ValueError('等级或当前等级内经验无效')
                row.update(Level=level,Exp=exp)
    elif kind=='grappling':
        from grappling_actions import initialize
        from interaction_inventory import singleton
        if tid or exp:raise ValueError('抓钩为账号共用成长，目标 ID 和经验应为 0')
        levels={1}|{v['NextLevel'] for v in singleton('M1GrapplingHookMiscData')['LevelUpCost']}
        if level not in levels:raise ValueError('抓钩等级不在当前客户端配置范围内')
        inventory=initialize(tx);parts=by_id('M1GrapplingHookPartsData')
        if any(parts[v['PartsId']]['OpenConditionLevel']>level for slot in inventory['GrapplingHookPartsInfos'] for v in slot['Parts']):
            raise ValueError('先卸下所有预设中超出目标等级的抓钩部件')
        selected=[inventory['GrapplingHookInfo']];selected[0]['Level']=level
    else:raise ValueError('未知成长类别')
    for owner in tx.read('rune_loadouts')['Values']:refresh_capacity(tx,owner)
    return {'修改对象数':len(selected),'等级':level,'经验':exp,'说明':'目标 ID 为 0 时应用于当前账号已拥有的该类对象。'}


def inventory_limits(tx=None):
    from interaction_inventory import singleton
    b=singleton('M1BalanceData');rank=max(by_id('M1MasteryLevelData').values(),key=lambda v:v['TemplateId'])
    limits={1:rank['EquipInventorySlot']+b['EquipInventoryIncrementSlotByCash'],2:rank['WareHouseSlot']+b['WareHouseIncrementSlotByCash'],
        3:b['BaseCharacterSlot']+b['CharacterIncrementSlotByCash'],5:b['BaseRuneInventorySlot'],
        6:rank['PresetSlot']+b['PresetIncrementSlotByCash'],7:b['BaseTriggerRuneInventorySlot'],
        8:max(b['BaseAncestorRuneInventorySlot'],rank['AncestorRuneInventorySlot'])}
    if tx is not None:
        for row in tx.read('inventory_slots')['DataList']:
            kind=row['InventoryType']
            if kind in limits:limits[kind]+=max(0,row.get('ExpandCountByBattlePass',0))
    return limits


def occupied_slots(equipment, runes, character_count):
    from support_items import catalog
    definitions = catalog()[0]['runes']
    rune_slots = {'ordinary': 5, 'trigger': 7, 'ancestor': 8}
    counts = {1: 0, 2: 0, 3: character_count, 5: 0, 7: 0, 8: 0}
    for item in equipment:
        warehouse = item['WareHouseType']
        if warehouse in (0, 1):
            counts[warehouse + 1] += 1
    for group in runes:
        slot = rune_slots.get(definitions[str(group['Tid'])]['Kind'])
        if slot is not None:
            counts[slot] += len(group['Items'])
    return counts


def current_occupied_slots(tx):
    count = tx.db.execute('SELECT count(*) FROM characters WHERE account_uid=?', (tx.uid,)).fetchone()[0]
    return occupied_slots(tx.read('equipment_inventory')['Equipments'],
                          tx.read('support_inventory')['Runes'], count)


def inventory_slots(service, tx, kind, count):
    return _set_slot_count(tx, kind, count, inventory_limits(tx))


def _set_slot_count(tx, kind, count, limits, occupied=None):
    if kind not in limits:raise ValueError('不支持的背包类型')
    number(count,'背包槽位',1,limits[kind])
    if occupied is None:
        occupied = current_occupied_slots(tx)
    if count<occupied.get(kind,0):raise ValueError('槽位不能少于已拥有物品数量')
    if kind==6 and any(v['PresetIndex']>=count for v in tx.read('equipment_presets')['Presets']):raise ValueError('槽位不能移除已保存的预设')
    slots=tx.read('inventory_slots')['DataList'];row=next((v for v in slots if v['InventoryType']==kind),None)
    if row is None:row=dict(AccountUid=tx.uid,InventoryType=kind,ExpandCountByBattlePass=0,ExpandSlotItem=False);slots.append(row)
    row['MaxCount']=count
    return {'背包类型':kind,'槽位':count,'安全上限':limits[kind]}


def sockets(service,tx,owner_type,tid,mode):
    from support_items import catalog
    from interaction_modules import recost
    owner=service._owner(tx,owner_type,tid);base=deepcopy(catalog()[0]['sockets'][str(tid)])
    if mode=='default':owner['RuneSockets']=base
    elif mode=='all':
        owner['RuneSockets']=[dict(v,RuneSocketType=t) for v in base for t in (range(1,7) if v['SubClassType']!=3 else [v['RuneSocketType']])]
    else:raise ValueError('未知插槽操作')
    recost(tx,owner)
    # Restoring defaults must never leave an over-capacity loadout installed.
    if any(sum(v['RuneCost'] for v in s['RuneEquips'])>owner['MaxCapacityBase'] for s in owner['LoadoutSlots']):raise ValueError('恢复默认会导致配装超容，请先卸下模块')
    return {'对象':tid,'模式':mode,'已保存类型数':len(owner['RuneSockets'])}


def validate_changes(service,tx):
    """Reject invalid GM results atomically, before the offline snapshot commits."""
    counts = current_occupied_slots(tx)
    slots = tx.read('inventory_slots')['DataList']
    limits = inventory_limits(tx)
    previous = occupied_slots(tx.original['equipment_inventory']['Equipments'],
                              tx.original['support_inventory']['Runes'], counts[3])
    for kind, count in counts.items():
        if count > limits[kind] and count > previous[kind]:
            raise ValueError('模块数量超出客户端库存上限' if kind in (5, 7, 8) else '物品数量超出客户端库存上限')
        current = next((row['MaxCount'] for row in slots if row['InventoryType'] == kind), 0)
        if count > current:
            _set_slot_count(tx, kind, count, limits, counts)
    old_slots={v['InventoryType']:v['MaxCount'] for v in tx.original['inventory_slots']['DataList']}
    for row in slots:
        if row['InventoryType'] in limits and row['MaxCount']>limits[row['InventoryType']] and row['MaxCount']>old_slots.get(row['InventoryType'],0):raise ValueError('背包容量超出客户端上限')
    owners=tx.read('rune_loadouts')['Values']
    old_owners={(v['OwnerTid']['Type'],v['OwnerTid']['TemplateId']):v for v in tx.original['rune_loadouts']['Values']}
    for owner in owners:
        old=old_owners.get((owner['OwnerTid']['Type'],owner['OwnerTid']['TemplateId']))
        if old==owner:continue
        if any(sum(v['RuneCost'] for v in s['RuneEquips'])>owner['MaxCapacityBase'] for s in owner['LoadoutSlots']):
            raise ValueError('修改会导致模块配装超容，请先调整配装或容量')
    materials=tx.read('material_inventory')['Consumables']
    old_counts={v['Tid']:v['Count'] for v in tx.original['material_inventory']['Consumables']}
    for v in materials:
        maximum=by_id('M1ConsumableItemData')[v['Tid']]['MaxCapacity']
        if maximum>0 and v['Count']>maximum and v['Count']>old_counts.get(v['Tid'],0):raise ValueError(f'材料 {v["Tid"]} 超出客户端库存上限 {maximum}')
