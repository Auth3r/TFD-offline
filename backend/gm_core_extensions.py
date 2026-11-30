"""Explicit offline GM core editing using the current equipment slot definitions."""
from functools import lru_cache
from copy import deepcopy
from runtime_content import by_id, rows
from interaction_inventory import Reject, scaled
from gear_growth_schemas import random_option_entry


@lru_cache(maxsize=1)
def core_equipment():
    return {r['EquipmentId']['TemplateId']: r for r in rows('M1CoreSlotData')}


def list_core_items(tx):
    from custom_affixes import names
    definitions=by_id('M1EquipmentData')
    opened={r['Id'] for r in tx.read('core_growth')['CoreOpens']}
    return [dict(id=r['Uid'],tid=r['Tid'],label=f"{names(definitions[r['Tid']])} · {r['Tid']} · UID {r['Uid']}"+
                 ('（核槽未开启）' if r['Tid'] not in opened else ''))
            for r in tx.read('equipment_inventory')['Equipments'] if r['Tid'] in core_equipment()]


@lru_cache(maxsize=128)
def core_choices(type_id):
    from custom_affixes import option_choice
    from interaction_cores import core_sections
    slot=by_id('M1CoreSlotType')[type_id];option_ids=set()
    for link in slot['CoreSlotTypeOption']:
        definition=by_id('M1CoreSlotTypeOption')[link['Id']['Reference']['TemplateId']]
        for group in definition['CoreOptionGroup']:
            options=by_id('M1CoreOptionGroup')[group['Id']['Reference']['TemplateId']]
            option_ids.update(r['OptionId']['TemplateId'] for r in options['Elements'] if r['Rate']>0)
    result=[dict(id=0,label='空槽（移除此核词条）',min=0,max=0,stat=None)]
    for tid in sorted(option_ids):
        option=by_id('M1ItemOptionData')[tid];choice=option_choice(tid)
        places=int(option['BaseStat']['DecimalPlaces'])
        if not 0<=places<=4:raise Reject(3,'当前核词条精度配置无效')
        step=10**(4-places)
        def truncate(value):
            raw=scaled(value)
            return (1 if raw>=0 else -1)*(abs(raw)//step)*step
        sections=core_sections().get(tid)
        if not sections:raise Reject(3,'当前版本缺少核词条区间')
        spans=[sorted((truncate(r['StatValueMin']),truncate(r['StatValueMax']))) for r in sections]
        choice.update(label=f"{choice['label']} · 核等级 {option['OptionGrade']}",code=option['RowName'],
                      min=min(lo for lo,hi in spans),max=max(hi for lo,hi in spans),spans=spans,step=step)
        result.append(choice)
    return result


def core_slots(tx,key):
    from interaction_cores import read_options
    item=next((r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key),None)
    if item is None or item['Tid'] not in core_equipment():raise Reject(3,'此账号没有可编辑核词条的该装备')
    slots=core_equipment()[item['Tid']]['CoreSlotType'];occupied=read_options(tx,key)
    if set(occupied)-{r['Index'] for r in slots}:raise Reject(3,'已有核槽与当前配置不一致，保留原数据')
    result=[]
    for slot in sorted(slots,key=lambda r:r['Index']):
        choices=deepcopy(core_choices(slot['Type']['Reference']['TemplateId']))
        index=slot['Index'];current=occupied.get(index,dict(Tid=0,StatValue=0))
        result.append(dict(label=f'核词条槽 {index+1}',index=index,optional=True,core=True,
                           choices=choices,current=deepcopy(current)))
    return result


def apply_core(tx,key,values,expected=None,*,allow_overflow=False):
    from gm_affix_extensions import snapshot
    if type(allow_overflow) is not bool:raise Reject(3,'核词条超限开关无效')
    slots=core_slots(tx,key)
    if expected is not None and snapshot(slots)!=expected:raise Reject(3,'核词条已改变，请重新读取')
    if any(r['EquipmentUid']==key for r in tx.read('interaction_state')['PendingCores']):
        raise Reject(3,'此装备有待确认核重洗，请在游戏内确认后编辑')
    if not isinstance(values,list) or len(values)!=len(slots):raise Reject(3,'核槽数量不匹配')
    indices=[];options=[];overflows=0
    for slot,value in zip(slots,values):
        if not isinstance(value,dict) or type(value.get('Index')) is not int or value['Index']!=slot['index']:
            raise Reject(3,'核槽索引不匹配')
        tid=value.get('Tid');raw=value.get('StatValue')
        choice=next((c for c in slot['choices'] if c['id']==tid),None) if type(tid) is int else None
        if choice is None:raise Reject(3,'核词条不属于当前装备此槽的配置')
        if type(raw) is not int or not -(1<<63)<=raw<(1<<63):raise Reject(3,'核数值须为有符号 64 位整数')
        if tid==0:
            if raw!=0:raise Reject(3,'空核槽数值必须为零')
            continue
        in_range=raw%choice['step']==0 and any(lo<=raw<=hi for lo,hi in choice['spans'])
        if not in_range and not allow_overflow:raise Reject(3,'核数值不在当前客户端区间或精度内；超限须显式启用 GM 开关')
        overflows+=not in_range;indices.append(slot['index']);options.append(dict(Tid=tid,StatValue=raw))
    item=next(r for r in tx.read('equipment_inventory')['Equipments'] if r['Uid']==key)
    growth=tx.read('core_growth')
    growth['CoreOptions']=[r for r in growth['CoreOptions'] if r['EquipmentUid']!=key]
    if options:
        growth['CoreOptions'].append(random_option_entry(key,options,indices=indices))
        if not any(r['Id']==item['Tid'] for r in growth['CoreOpens']):growth['CoreOpens'].append(dict(Id=item['Tid']))
    return {'装备 ID':key,'核词条数':len(options),'显式超限词条数':overflows,
            '说明':'仅 GM 编辑；填入词条时开启此型号核槽，普通安装和重洗规则保留。'}
