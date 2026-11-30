"""Explicit, account-scoped GM batch operations, committed as one transaction."""
from support_items import refresh_rune_equip_counts, rune_items
from runtime_content import by_id


def grant(service,tx,kind,tids,count=1,level=0,enhance=False):
    from gm_service import number
    from gm_safety import load
    if not isinstance(tids,list) or not tids or len(tids)!=len(set(tids)):raise ValueError('请选择不重复的物品')
    limits=load(tx.db,tx.uid)
    number(count,'每种数量',1)
    number(len(tids)*count,'整批数量',1,limits['equipment_count_max'] if kind==2 else limits['grant_count_max'])
    result=[service._grant(tx,kind,t,count,level,enhance) for t in tids]
    return {'已发放种类':len(result),'每种数量':count,'模块满级':bool(enhance and kind==4)}


def rename(tx,name):
    import unicodedata
    if not isinstance(name,str):raise ValueError('昵称无效')
    name=name.strip()
    if not 1<=len(name)<=64 or any(unicodedata.category(c).startswith('C') for c in name):raise ValueError('游戏昵称须为 1～64 个可见字符')
    old=tx.db.execute('SELECT name FROM accounts WHERE uid=?',(tx.uid,)).fetchone()[0]
    tx.db.execute('UPDATE accounts SET name=? WHERE uid=?',(name,tx.uid))
    return {'原游戏昵称':old,'游戏昵称':name}


def delete(tx,kind,items):
    from gm_service import number
    from interaction_inventory import consume
    from network_expansion import consume_rune,equipped_rune_uids,available_rune_copies
    if kind not in (2,3,4,5,7,12,15):raise ValueError('此物品类型暂不支持删除')
    if not isinstance(items,list) or not items or len(items)>4096:raise ValueError('请选择要删除的数据')
    if len({r['tid'] for r in items})!=len(items):raise ValueError('删除列表包含重复物品')
    removed=[]
    for item in items:
        tid=item['tid'];count=item['count'];number(tid,'物品 ID',1);number(count,'删除数量',1)
        if kind==3:
            row=next((r for r in tx.read('material_inventory')['Consumables'] if r['Tid']==tid),None)
            owned=row['Count'] if row else 0
        elif kind==2:
            inv=tx.read('equipment_inventory');rows=[r for r in inv['Equipments'] if r['Tid']==tid];owned=len(rows)
        elif kind==4:
            inv=tx.read('support_inventory');group=next((g for g in inv['Runes'] if g['Tid']==tid),None)
            rows=group['Items'] if group else [];owned=sum(r['StackCount'] for r in rows)
        elif kind in (7,12,15):
            key,field={7:('customize_inventory','GainItems'),12:('support_inventory','FellowInfos'),15:('material_inventory','Collectibles')}[kind]
            inv=tx.read(key);rows=[r for r in inv[field] if r['Tid']==tid]
            owned=sum(r['StackCount'] for r in rows) if kind==7 else len(rows)
        else:
            rows=tx.db.execute('SELECT uid FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,tid)).fetchall();owned=len(rows)
        if type(item['expected']) is not int or item['expected']!=owned:raise ValueError('库存已变化，请刷新后重试')
        if count>owned:raise ValueError('删除数量超过库存')
        if kind==3:consume(tx,tid,count)
        elif kind in (7,12,15):
            delete_collection(tx,kind,tid,count,rows,owned)
        elif kind==5:
            from character_dismissal import dismiss
            for r in rows[:count]:dismiss(tx,r['uid'],1,refund=False)
        elif kind==4:
            equipped=equipped_rune_uids(tx)
            tags={r['RuneUid']:r['TagStatus'] for r in inv['RuneAdditionalInfos']}
            eligible=[r for r in rows if tags.get(r['Uid'],0)<2]
            if sum(available_rune_copies(r,equipped) for r in eligible)<count:raise ValueError('模块已装备或收藏；可删除的副本数量不足')
            remaining=count
            for r in sorted(eligible,key=lambda r:(r['Enchant'],r['Uid'])):
                n=min(remaining,available_rune_copies(r,equipped))
                if n:consume_rune(tx,group,r,n);remaining-=n
                if not remaining:break
        else:
            from equipment_decompose import protected_uids
            protected=protected_uids(tx)
            chosen=sorted((r for r in rows if r['Uid'] not in protected and r['TagStatus']<2),key=lambda r:(r['Level'],r['Uid']))[:count]
            if len(chosen)<count:raise ValueError('装备已穿戴、被预设引用或收藏；可删除数量不足')
            ids={r['Uid'] for r in chosen}
            tx.remove_equipment(ids)
            support=tx.read('support_inventory')
            support['SelectedLoadoutInfo']=[r for r in support['SelectedLoadoutInfo'] if not(r['Uid']['Type']==2 and r['Uid']['Uid'] in ids)]
            if not any(r['Tid']==tid for r in inv['Equipments']):
                owners=tx.read('rune_loadouts')['Values'];owners[:]=[o for o in owners if o['OwnerTid']!=dict(Type=2,TemplateId=tid)]
                refresh_rune_equip_counts(owners, rune_items(support))
        removed.append({'物品 ID':tid,'删除数量':count,'剩余数量':owned-count})
    return {'删除结果':removed}


def delete_collection(tx,kind,tid,count,rows,owned):
    """Remove owned copies, preserving references to equipped/displayed items."""
    house=tx.read('agit_inventory')
    placements=house['BatchItems']
    if kind==7:
        cosmetics=tx.read('customize_inventory')
        if count==owned:
            worn=any(r['SkinTid']==tid for field in ('CustomizeCharacters','CustomizeFellows','CustomizeVehicles')
                     for owner in cosmetics[field] for r in owner['Customizes'])
            worn=worn or any(r['CustomizeTid']==tid for field in ('CustomizeWeapons','CustomizeRingSlot') for r in cosmetics[field])
            worn=worn or any(r['Id']==tid for r in cosmetics['CustomizeEtc'])
            worn=worn or any(r['BatchItemType']==7 and r['BatchItemUid']==tid for r in placements)
            if worn:raise ValueError('外观已用于配装、快捷栏或家园展示，请先移除引用')
        remaining=count
        for row in rows:
            n=min(row['StackCount'],remaining);row['StackCount']-=n;remaining-=n
            if not row['StackCount']:cosmetics['GainItems'].remove(row)
            if not remaining:break
        # Paint bindings are paid unlocks and survive consuming the last dye.
        # An unused skin's saved paints/offsets likewise survive reacquisition.
        return
    if kind==12:
        support=tx.read('support_inventory')
        used=support['SelectedFellowTid']==tid
        used=used or any(r['ItemTid']==dict(Type=12,TemplateId=tid)
                        for preset in tx.read('equipment_presets')['Presets'] for r in preset['WearingList'])
        used=used or any(r['BatchItemType']==12 and r['BatchItemUid']==tid for r in placements)
        if used:raise ValueError('搭档正在出战、被预设引用或在家园展示，请先切换并移除引用')
        for row in rows[:count]:support['FellowInfos'].remove(row)
        cosmetics=tx.read('customize_inventory')
        cosmetics['CustomizeFellows'][:]=[r for r in cosmetics['CustomizeFellows'] if r['FellowTid']!=tid]
        return
    protected={r['BatchItemUid'] for r in placements if r['BatchItemType']==15}
    candidates=sorted((r for r in rows if r['Uid'] not in protected),key=lambda r:r['Uid'])
    if len(candidates)<count:raise ValueError('收藏品正在家园展示，可删除的副本数量不足')
    if count==owned:
        used=any(r['CollectibleTid']==tid for owner in house['GuideVisualInventory'] for r in owner['Parts'])
        used=used or any(r['Id']==tid for owner in house['BatchPoseMotions'] for r in owner['BatchFixedPoseMotions'])
        if used:raise ValueError('收藏品正用于引导员外观或固定动作，请先移除引用')
    ids={r['Uid'] for r in candidates[:count]}
    tx.read('material_inventory')['Collectibles'][:]=[r for r in tx.read('material_inventory')['Collectibles'] if r['Uid'] not in ids]
    house['ExpandCollectibleSlots'][:]=[r for r in house['ExpandCollectibleSlots'] if r['CollectibleUid'] not in ids]
    tx.deleted.extend(dict(Type=15,Uid=uid) for uid in sorted(ids))
