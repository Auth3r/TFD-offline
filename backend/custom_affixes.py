"""Local account affix editor with explicit GM-only extension paths."""
from functools import lru_cache
from gear_growth_schemas import random_option_entry
from contextlib import closing
import json,sqlite3
from runtime_content import by_id,labels
from interaction_inventory import Reject,scaled,singleton,option_slots
from inventory_transactions import InventoryTransaction
from equipment_rewards import random_option_count, quality_range, t4_quality_definition, t4_stat_value, t4_perk_pool

@lru_cache(maxsize=4096)
def label(key,fallback):
    return labels([key]).get(key,fallback)

def names(row):
    from gm_labels_zh import name
    # Numeric effect summaries remain useful for choosing affixes. Item names
    # themselves come from the client's actual simplified localization.
    if 'BaseStat' in row or ('StatOps' in row and 'ChannelID' in row):
        return name(row) or row['RowName']
    from gm_service import name_key
    from client_localization import labels as local_labels
    key=name_key(row)
    result=local_labels([key]).get(key) or name(row) or label(key,row['RowName'])
    return result

def list_items(store,uid,kind):
    with store.connection() as db:
        tx=InventoryTransaction(db,uid)
        if kind == 'core':
            from gm_core_extensions import list_core_items
            return list_core_items(tx)
        if kind in ('reactor','weapon','gun','component'):
            result=[];defs=by_id('M1EquipmentData');weapons=by_id('M1WeaponData')
            for v in tx.read('equipment_inventory')['Equipments']:
                d=defs[v['Tid']]
                if (kind=='reactor' and d['CategoryType']==3 and d['TierType']>=2) or (kind=='weapon' and weapons.get(v['Tid'],{}).get('T4DetailData')) or (kind=='gun' and d['CategoryType'] in (1,2) and not weapons.get(v['Tid'],{}).get('T4DetailData')) or (kind=='component' and d['CategoryType'] in (4,5,6,7) and d['TierType']>=2):
                    result.append(dict(id=v['Uid'],tid=v['Tid'],label=names(d)+' · '+str(v['Tid'])+' · UID '+str(v['Uid'])))
            return result
        if kind=='module':
            defs=by_id('M1AncestorRuneData')
            return [dict(id=v['Uid'],tid=g['Tid'],label=names(defs[g['Tid']])+' · '+str(g['Tid'])+' · UID '+str(v['Uid'])) for g in tx.read('support_inventory')['Runes'] if g['Tid'] in defs for v in g['Items']]
        if kind=='vehicle':return [dict(id=v['Tid'],label=names(by_id('M1VehicleData')[v['Tid']])) for v in tx.read('support_inventory')['Vehicles']]
        raise Reject(3,'未知词条类别')

def option_choice(t):
    d=by_id('M1ItemOptionData')[t];stat=d['BaseStat']
    return dict(id=t,label=names(d),min=min(scaled(stat['StatValueMin']),scaled(stat['StatValueMax'])),max=max(scaled(stat['StatValueMin']),scaled(stat['StatValueMax'])),stat=stat['StatTypeEnum'])

def pool(group,ancestor=False):
    d=by_id('M1AncestorRuneOptionGroupData' if ancestor else 'M1RandomOptionGroupData')[group]
    values=d['Options'] if ancestor else d['Elements']
    return [option_choice(v['OptionId']['TemplateId']) for v in values if v.get('Rate',v.get('InitialRate',0))>0]

def view(tx,kind,key):
    if kind == 'core':
        from gm_core_extensions import core_slots
        return core_slots(tx,key)
    if kind in ('module','gun'):
        from gm_affix_extensions import dynamic_slots
        return dynamic_slots(tx,kind,key)
    support=tx.read('support_inventory');slots=[]
    if kind in ('reactor','component'):
        item=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key),None)
        if not item:raise Reject(3,'此账号没有该装备')
        data=by_id('M1EquipmentData')[item['Tid']]
        categories={'reactor':(3,),'component':(4,5,6,7)}
        if data['CategoryType'] not in categories[kind] or data['TierType']<2:raise Reject(3,'该装备没有此类随机词条槽')
        level=next(v for v in data['Lv'] if v['Level']==item['Level']);choices=pool(level['RandomOptionGroupId']['TemplateId'])
        count = random_option_count(data)
        entry = next((r for r in tx.read('gear_growth')['RandomOptions'] if r['EquipmentUid'] == key), None)
        occupied = option_slots(entry)
        if count != 2 or any(i > count for i in occupied):
            raise Reject(3, '现有词条槽超出可编辑范围，已停止以避免覆盖数据')
        empty = dict(id=0, label='保留空槽', min=0, max=0, stat=None)
        for i in range(count + 1):
            optional = i == count or (entry is not None and i not in occupied)
            default = empty if optional else choices[0]
            slots.append(dict(label='第三词条（GM扩展）' if i == count else f'随机词条 {i+1}',
                              optional=optional, choices=[empty, *choices] if optional else choices,
                              current=occupied.get(i, dict(Tid=default['id'], StatValue=default['max']))))
    elif kind=='vehicle':
        owned=next((r for r in support['Vehicles'] if r['Tid']==key),None)
        if owned is None:raise Reject(3,'此账号没有该移动工具')
        from feedback_actions import vehicle_option_levels
        for lv in vehicle_option_levels(by_id('M1VehicleData')[key], owned['Level']):
            choices=pool(lv['RandomOptionGroupId']['TemplateId']);old=next((v for v in support['VehicleRandomOptions'] if v['Tid']==key and v['Level']==lv['Level']),None)
            slots.append(dict(label=f"等级 {lv['Level']} 词条",level=lv['Level'],choices=choices,current=dict(Tid=old['OptionTid'],StatValue=old['StatValue']) if old else dict(Tid=choices[0]['id'],StatValue=choices[0]['max'])))
    elif kind=='weapon':
        item=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key),None)
        weapon=by_id('M1WeaponData').get(item['Tid'] if item else 0)
        if not weapon or not weapon['T4DetailData']:raise Reject(3,'此账号没有该超越武器')
        quality = t4_quality_definition(weapon, quality_range(item['Quality'])['QualityRange'])
        misc = singleton('M1T4WeaponDetailMiscData')
        current=next(r for r in tx.read('gear_growth')['T4AdditionalInfo'] if r['EquipmentUid']==key)
        for group in sorted({v['PointGroup'] for v in quality['RandomValues']}):
            old=next(v for v in current['RandomOptions'] if v['PointGroup']==group)
            from gm_labels_zh import points
            caption=points(quality['RandomValues'],group)
            slots.append(dict(label=caption+'（点数）',point=True,group=group,choices=[dict(id=group,label=caption,min=0,max=misc['PointRatioBase'],stat=group)],current=dict(Tid=group,StatValue=old['QualityPoint'])))
        perks=by_id('M1T4WeaponSubPerkData');choices=[]
        for e in t4_perk_pool(quality):
            d=perks[e['SubPerkId']['TemplateId']];choices.append(dict(id=d['TemplateId'],label=names(d),min=0,max=0,stat=d['ChannelID']))
        for i in range(misc['RandomSubPerkCount']):
            old=next(v for v in current['SubPerks'] if v['Index']==i)
            slots.append(dict(label=f'附加效果 {i+1}',perk=True,choices=choices,current=dict(Tid=old['Tid'],StatValue=0)))
    else:raise Reject(3,'未知词条类别')
    return slots

def describe(store,uid,kind,key):
    with store.connection() as db:return view(InventoryTransaction(db,uid),kind,key)

def apply(tx,kind,key,values,expected=None,*,allow_overflow=False):
    if kind == 'core':
        from gm_core_extensions import apply_core
        return apply_core(tx,key,values,expected,allow_overflow=allow_overflow)
    if allow_overflow:raise Reject(3,'显式超限开关仅适用于核词条')
    if kind in ('module','gun'):
        from gm_affix_extensions import apply_dynamic
        return apply_dynamic(tx,kind,key,values,expected)
    slots=view(tx,kind,key)
    from gm_affix_extensions import snapshot
    if expected is not None and snapshot(slots)!=expected:
        raise Reject(3,'装备词条已被其他操作修改，请重新读取后再保存。')
    if len(values)!=len(slots):raise Reject(3,'词条槽数量不匹配')
    seen=set();selected=[];points={};perks=[]
    for i,(s,v) in enumerate(zip(slots,values)):
        choice=next((c for c in s['choices'] if c['id']==v['Tid']),None)
        if choice is None or type(v['StatValue']) is not int or not choice['min']<=v['StatValue']<=choice['max']:raise Reject(3,'词条或数值超出客户端范围')
        if s.get('optional') and v['Tid']==0:continue
        if kind in ('reactor','component') or s.get('perk'):
            if choice['stat'] in seen:raise Reject(3,'不能选择重复的属性类型')
            seen.add(choice['stat'])
        if s.get('point'):points[s['group']]=v['StatValue']
        elif s.get('perk'):perks.append(dict(Index=len(perks),Tid=v['Tid']))
        else:selected.append(dict(Tid=v['Tid'],StatValue=v['StatValue']))
    if kind in ('reactor','component'):
        growth = tx.read('gear_growth')
        indices = [i for i, value in enumerate(values) if value['Tid'] != 0]
        entry = random_option_entry(key, selected, indices=indices)
        growth['RandomOptions']=[r for r in growth['RandomOptions'] if r['EquipmentUid']!=key]+[entry]
    elif kind=='vehicle':
        inv=tx.read('support_inventory');inv['VehicleRandomOptions']=[r for r in inv['VehicleRandomOptions'] if r['Tid']!=key]+[dict(Level=s['level'],Tid=key,OptionTid=v['Tid'],StatValue=v['StatValue']) for s,v in zip(slots,selected)]
    else:
        point_base = singleton('M1T4WeaponDetailMiscData')['PointRatioBase']
        # GM may fill each quality group to its own client-derived maximum.
        # Ordinary upgrades continue using their separate shared point budget.
        item=next(r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key)
        weapon = by_id('M1WeaponData')[item['Tid']]
        quality = t4_quality_definition(weapon, quality_range(item['Quality'])['QualityRange'])
        entry=next(r for r in tx.read('gear_growth')['T4AdditionalInfo'] if r['EquipmentUid']==key)
        for option in entry['RandomOptions']:
            d=quality['RandomValues'][option['Index']];p=points[d['PointGroup']];option['QualityPoint']=p
            option['StatValue'] = t4_stat_value(d, p, point_base)
        entry['SubPerks']=perks
    return {'类别':kind,'装备 ID':key,'词条数':len(selected) if kind in ('reactor','gun','component') else len(values)}

def save(store,uid,kind,key,values):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        result=apply(tx,kind,key,values)
        tx.flush()
        return result
