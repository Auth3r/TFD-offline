"""Complete permanent-item grants for the GM service's existing SQL transaction."""
from copy import deepcopy
from runtime_content import by_id
from initial_profile import ensure_owner
from item_box_schemas import box


def equipment(tx,tid,count,level):
    from full_gear import catalog, preset_growth
    definition=next((r for r in catalog()[0]['items'] if r['Tid']==tid),None)
    if definition is None:raise ValueError('这是技能生成的临时装备，不能存入永久背包。')
    if level:
        if level not in {v['Level'] for v in by_id('M1EquipmentData')[tid]['Lv']}:raise ValueError('等级不在该装备的客户端配置范围内')
        tx.grant(2,tid,count,level)
        if definition['Category'] in (1,2):
            perks=tx.read('gear_growth')['Perks']
            if 'Perk' in definition and not any(v['EquipmentTid']==tid for v in perks):perks.append(dict(definition['Perk'],Level=0))
        return
    inv=tx.read('equipment_inventory');growth=tx.read('gear_growth')
    source=next((r for r in inv['Equipments'] if r['Tid']==tid),None)
    target_level=source['Level'] if source else definition['Level']
    metadata={key:[deepcopy(v) for v in values if source and v.get('EquipmentUid')==source['Uid']]
        for key,values in growth.items() if isinstance(values,list)}
    tx.grant(2,tid,count,target_level,initialize_equipment=False)
    for created in inv['Equipments'][-count:]:
        uid=created['Uid']
        if source:
            created.update(deepcopy(source),Uid=uid,WareHouseType=0,TagStatus=0)
            for key,values in metadata.items():
                growth[key]=[v for v in growth[key] if v.get('EquipmentUid')!=uid]
                growth[key].extend(dict(v,EquipmentUid=uid) for v in deepcopy(values))
        else:
            created['Quality']=definition['Quality']
            for field, record in preset_growth(uid, definition):
                if field == 'ReactorInfos':
                    # The acquisition notice shares this initial record with the inventory.
                    next(v for v in growth[field] if v['EquipmentUid'] == uid).update(record)
                else:
                    growth[field].append(record)
        # tx.grant copied the pre-initialization object into its native notice.
        next(v['Box']['Value'] for v in tx.created if v['Box']['Type']==2 and v['Box']['Value']['Uid']==uid).update(created)
    if definition['Category'] in (1,2):
        if 'Perk' in definition and not any(v['EquipmentTid']==tid for v in growth['Perks']):
            growth['Perks'].append(deepcopy(definition['Perk']))
    # GMService validates and expands inventory capacity within native limits.


def unique(tx,kind,tid):
    """Grant once, including the native dependent data needed on next login."""
    if kind==5:
        cosmetics=tx.read('customize_inventory')
        from full_profile import catalog, character_outfit
        spec=catalog()[0];definition=next((r for r in spec['players'] if r['Tid']==tid),None)
        if definition is None:raise ValueError('未找到可用的继承者初始化定义')
        if not tx.db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,tid)).fetchone():
            from character_dismissal import recorded_level
            tx.db.execute('INSERT INTO characters(account_uid,template_id,level,max_level) VALUES(?,?,1,?)',
                          (tx.uid,tid,recorded_level(tx.db,tx.uid,tid)))
        if not any(r['PlayerTid']==tid for r in cosmetics['CustomizeCharacters']):
            cosmetics['CustomizeCharacters'].append(character_outfit(definition, spec['customize_loadouts']))
        for skin in definition['DefaultSkins']:tx.grant(7,skin)
        ensure_owner(tx,5,tid)
    elif kind==8:
        rows=tx.read('title_inventory')['GainTitles']
        if not any(r['Id']==tid for r in rows):rows.append(dict(Id=tid))
    elif kind==13:
        rows=tx.read('medal_inventory')['MedalInfos']
        if not any(r['Tid']==tid for r in rows):
            # Ownership alone does not equip a badge or synthesize its upgrades.
            value=dict(Tid=tid,Level=min(v['Level'] for v in by_id('M1MedalData')[tid]['Medal']),bPeriod=False,RemainTimeSec=0,ExpireTime=0)
            rows.append(value);tx.created.append(box(13,value))
    elif kind == 12:
        from support_items import catalog, select_first_fellow
        from interaction_cosmetics import initialize_owned_outfit
        definition = next((r for r in catalog()[0]['fellows'] if r['Tid'] == tid), None)
        if definition is None:
            raise ValueError('未找到搭档初始化定义')
        inv = tx.read('support_inventory')
        if not any(row['Tid'] == tid for row in inv['FellowInfos']):
            value = dict(Tid=tid, Level=1, Name='', Exp=0, EnableSkill=True)
            inv['FellowInfos'].append(value)
            select_first_fellow(inv)
            tx.extra.setdefault('FellowInfos', []).append(value)
        initialize_owned_outfit(tx, kind, definition)
    elif kind == 16:
        tx.grant(16, tid)
    else:
        raise ValueError('不支持的永久物品类型')
