"""GM-only affix extensions; ordinary drops and rerolls keep their own rules."""
from copy import deepcopy
from gear_growth_schemas import random_option_entry
from functools import lru_cache
from runtime_content import by_id
from support_items import rune_by_uid
from interaction_inventory import Reject,singleton,option_slots

# User-supplied weapon handover, 2026-11-11. Unknown panel units stay unknown.
PANEL_SCALES={t:100 for t in (301010006,301010031,301010669,301010886,301011198,
    301011414,301011006,301011951,301011943,301012127,301012079,301011927,
    301012007,301012111,301011959,301012103)}
PANEL_SCALES.update({t:10000 for t in (301010171,301010271,301011719,301012335,301012399)})
WEAPON_OPTION_LIMIT=15  # The native OptionIndexBitFlags field is signed int16.


def snapshot(slots):
    return [dict(Tid=s['current']['Tid'],StatValue=s['current']['StatValue'],
                 **({'Index':s['index']} if 'index' in s else {})) for s in slots]


@lru_cache(maxsize=2)
def choices(kind):
    from custom_affixes import option_choice
    result=[]
    for tid,data in sorted(by_id('M1ItemOptionData').items()):
        name=data['RowName']
        allowed=name.startswith('Rand_Ancestor_') if kind=='module' else (
            name.startswith('Rand_') and not name.startswith('Rand_Ancestor_'))
        if not allowed:continue
        c=option_choice(tid)
        if kind=='module':c['label']+=('（减益模板）' if '_Panelty_' in name else '（增益模板）')
        else:c['label']+=f" · 等级 {data.get('OptionGrade',0)}"
        c.update(code=name,panel_scale=PANEL_SCALES.get(tid),unbounded=True)
        result.append(c)
    return result


def module_state(tx,key):
    inv=tx.read('support_inventory')
    group, _ = rune_by_uid(inv,key)
    if group is None or group['Tid'] not in by_id('M1AncestorRuneData'):raise Reject(3,'此账号没有该先觉者模块')
    entry=next((r for r in inv['AncestorRuneOptionInfos'] if r['RuneUid']==key),None)
    meta=next((r for r in inv['AncestorRuneInfos'] if r['RuneUid']==key),None)
    if entry is None or meta is None:raise Reject(3,'红卡词条信息不完整')
    return entry,meta


def gun_state(tx,key):
    item=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key),None)
    data=by_id('M1EquipmentData').get(item['Tid'] if item else 0)
    if not data or data['CategoryType'] not in (1,2):raise Reject(3,'此账号没有该武器')
    if by_id('M1WeaponData').get(item['Tid'],{}).get('T4DetailData'):
        raise Reject(3,'红武请使用超越武器词条和品质编辑')
    entry=next((r for r in tx.read('gear_growth')['RandomOptions'] if r['EquipmentUid']==key),None)
    return item,entry


def dynamic_slots(tx,kind,key):
    if kind=='module':
        entry,meta=module_state(tx,key)
        options=sorted(entry['Options'],key=lambda v:v['Index'])
        indices=list(range(meta['SlotsKind']//10))+list(range(11,11+meta['SlotsKind']%10))
        if [v['Index'] for v in options]!=indices:raise Reject(3,'红卡词条索引与槽位数量不一致，未覆盖原数据')
    else:
        _, entry = gun_state(tx, key)
        occupied = option_slots(entry)
        indices = list(occupied)
        if any(i >= WEAPON_OPTION_LIMIT for i in indices):raise Reject(3,'现有武器槽位超出可编辑范围，未覆盖原数据')
        options = list(occupied.values())
    available=list(choices(kind));ids={c['id'] for c in available}
    # Imported known definitions stay selectable even outside the default catalog.
    from custom_affixes import option_choice
    for value in options:
        if value['Tid'] not in ids and value['Tid'] in by_id('M1ItemOptionData'):
            c=option_choice(value['Tid']);c.update(unbounded=True,panel_scale=PANEL_SCALES.get(value['Tid']))
            available.append(c);ids.add(value['Tid'])
    result=[]
    explicit_indices = kind == 'module' or indices != list(range(len(options)))
    for index,value in zip(indices, options):
        title=(f'增益词条 {index+1}' if index<10 else f'减益词条 {index-10}') if kind=='module' else f'武器词条 {index+1}'
        slot=dict(label=title,choices=available,current=deepcopy(value),dynamic=True,unbounded=True)
        if explicit_indices:slot['index']=index
        result.append(slot)
    return result


def apply_dynamic(tx,kind,key,values,expected=None):
    slots=dynamic_slots(tx,kind,key)
    if expected is not None and snapshot(slots)!=expected:raise Reject(3,'词条已被其他操作修改，请重新读取后保存')
    if not isinstance(values,list):raise Reject(3,'词条列表无效')
    if kind=='gun' and len(values)>WEAPON_OPTION_LIMIT:raise Reject(3,'武器最多保存 15 条词条')
    allowed={c['id'] for c in choices(kind)}|{s['current']['Tid'] for s in slots}
    seen=set();selected=[]
    for v in values:
        if not isinstance(v,dict) or type(v.get('Tid')) is not int or v['Tid'] not in allowed or v['Tid'] not in by_id('M1ItemOptionData'):
            raise Reject(3,'请选择当前版本存在的词条代码')
        raw=v.get('StatValue');bits=64 if kind=='module' else 32
        if type(raw) is not int or not -(1<<(bits-1))<=raw<(1<<(bits-1)):
            raise Reject(3,f'数值超出存储范围（有符号 {bits} 位整数）')
        if v['Tid'] in seen:raise Reject(3,'同一物品不能添加重复的词条代码')
        seen.add(v['Tid']);selected.append(dict(Tid=v['Tid'],StatValue=raw))
    if kind=='module':
        indices=[v.get('Index') for v in values]
        if any(type(i) is not int or i not in (*range(10),*range(11,20)) for i in indices):raise Reject(3,'红卡槽位索引无效')
        positive=sum(i<10 for i in indices);negative=len(indices)-positive
        if not positive or indices!=list(range(positive))+list(range(11,11+negative)):
            raise Reject(3,'红卡至少保留一个增益槽，增益和减益槽须连续排列')
        entry,meta=module_state(tx,key)
        entry['Options']=[dict(Index=i,**v) for i,v in zip(indices,selected)]
        meta['SlotsKind']=positive*10+negative
        from session_state import write
        from ancestor_reroll import FEATURE
        write(tx.db,tx.uid,FEATURE,key,None)
    else:
        growth=tx.read('gear_growth')
        if any('Index' in v for v in values):
            indices = [v.get('Index') for v in values]
            if (any(type(i) is not int or not 0 <= i < WEAPON_OPTION_LIMIT for i in indices)
                    or len(set(indices)) != len(indices)):
                raise Reject(3, '武器词条槽位无效或重复')
        else:
            # Older callers specify only values. Retain the occupied slots in display order.
            indices = [slot.get('index', i) for i, slot in enumerate(slots)][:len(values)]
            free = [i for i in range(WEAPON_OPTION_LIMIT) if i not in indices]
            indices.extend(free[:len(values) - len(indices)])
        ordered = sorted(zip(indices, selected), key=lambda pair: pair[0])
        entry = random_option_entry(key, [v for _, v in ordered], indices=[i for i, _ in ordered])
        growth['RandomOptions']=[r for r in growth['RandomOptions'] if r['EquipmentUid']!=key]+[entry]
    return {'类别':kind,'装备 ID':key,'词条数':len(selected),'说明':'GM 自定义词条已保存；游戏内重新洗练会采用原有随机规则。'}


def quality_state(tx,key):
    item=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key),None)
    weapon=by_id('M1WeaponData').get(item['Tid'] if item else 0)
    if not weapon or not weapon['T4DetailData']:raise Reject(3,'此账号没有该红色超越武器')
    entry=next((r for r in tx.read('gear_growth')['T4AdditionalInfo'] if r['EquipmentUid']==key),None)
    if entry is None:raise Reject(3,'红武附加信息不完整')
    return item,weapon,entry


def quality_snapshot(tx,key):
    item,_,entry=quality_state(tx,key)
    return dict(Quality=item['Quality'],Additional=deepcopy(entry))


def set_quality(tx,key,quality,expected=None):
    from equipment_rewards import quality_range, t4_quality_definition, t4_options, t4_perk_pool
    item,weapon,entry=quality_state(tx,key)
    if expected is not None and quality_snapshot(tx,key)!=expected:raise Reject(3,'武器品质或词条已改变，请重新读取')
    if type(quality) is not int:raise Reject(3,'品质须为整数')
    try:rule=quality_range(quality)
    except StopIteration:raise Reject(3,'品质须在当前版本范围 1～400 内')
    before=item['Quality']
    target = t4_quality_definition(weapon, rule['QualityRange'])
    misc = singleton('M1T4WeaponDetailMiscData')
    points={v['PointGroup']:v['QualityPoint'] for v in entry['RandomOptions']}
    groups={v['PointGroup'] for v in target['RandomValues']}
    if groups!=set(points) or any(type(p) is not int or not 0<=p<=misc['PointRatioBase'] for p in points.values()):
        raise Reject(3,'原有武器点数不完整，请先保存有效词条')
    options = t4_options(target, points, misc['PointRatioBase'])
    definitions = by_id('M1T4WeaponSubPerkData')
    candidates = [row['SubPerkId']['TemplateId'] for row in t4_perk_pool(target)]
    perks=[];channels=set();replacements=[]
    for old in sorted(entry['SubPerks'],key=lambda v:v['Index']):
        channel=definitions[old['Tid']]['ChannelID']
        valid=[t for t in candidates if definitions[t]['ChannelID'] not in channels]
        if not valid:raise Reject(3,'目标品质缺少可用附加效果')
        tid=old['Tid'] if old['Tid'] in valid else next((t for t in valid if definitions[t]['ChannelID']==channel),valid[0])
        channels.add(definitions[tid]['ChannelID']);perks.append(dict(Index=len(perks),Tid=tid))
        if tid!=old['Tid']:replacements.append(dict(原词条=old['Tid'],新词条=tid))
    if len(perks)!=misc['RandomSubPerkCount']:raise Reject(3,'原有附加效果数量不完整')
    item['Quality']=quality;entry.update(RandomOptions=options,SubPerks=perks)
    return {'装备 ID':key,'原品质':before,'品质':quality,'保留点数':points,'适配附加效果':replacements,
            '说明':'仅修改选中实例；按目标品质重算属性，账号基础品质和经验保留。'}
