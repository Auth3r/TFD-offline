"""Weapon/accessory core opening, rolling, confirmation and material crafting."""
import random
from functools import lru_cache
from runtime_content import rows,by_id
from interaction_inventory import Reject,equipment,consume,singleton,scaled,tid,option_slots
from gear_growth_schemas import random_option_entry

@lru_cache(maxsize=1)
def core_sections():
    return {r['ItemOption']['TemplateId']:r['Sections'] for r in rows('M1CoreOptionTierSectionData',False)
            if r.get('ItemOption') and r['ItemOption'].get('lookup_verified')}


def roll_value(option,rng):
    # The client compares against discrete, decimal-truncated tier sections.
    # Continuous floating rolls can fall into gaps (e.g. 0.7601..0.7699),
    # which renders a white tier even though the displayed number is valid.
    places=int(option['BaseStat']['DecimalPlaces'])
    if not 0<=places<=4:raise Reject(3,'Invalid core option precision')
    step=10**(4-places)
    sections=core_sections().get(option['TemplateId'])
    if not sections:raise Reject(3,'Missing core tier sections')
    def trunc(value):
        fixed=scaled(value)
        return (1 if fixed>=0 else -1)*(abs(fixed)//step)*step
    spans=[(r,trunc(r['StatValueMin']),trunc(r['StatValueMax'])) for r in sections]
    spans=[(r,min(lo,hi),max(lo,hi)) for r,lo,hi in spans]
    weights=singleton('M1ItemOptionMiscData')['CoreStatValueSection']
    rates={i+1:r['Rate'] for i,r in enumerate(weights)}
    section,lo,hi=rng.choices(spans,weights=[rates[r['ItemOptionTierType']] for r,_,_ in spans],k=1)[0]
    return rng.randint(lo//step,hi//step)*step


def definition(item):
    row=next((r for r in rows('M1CoreSlotData') if r['EquipmentId']['TemplateId']==item['Tid']),None)
    if row is None:raise Reject(3,'Equipment has no core slots')
    category=by_id('M1EquipmentData')[item['Tid']]['CategoryType']
    rules=next(v for v in singleton('M1CoreSlotMiscData')['Condition'] if v['EquipmentType']==(0 if category in (1,2) else 1))
    return row,rules

def read_options(tx,uid):
    row=next((r for r in tx.read('core_growth')['CoreOptions'] if r['EquipmentUid']==uid),None)
    return option_slots(row)

def write_option(tx,item,index,option):
    inv=tx.read('core_growth');values=read_options(tx,item['Uid']);values[index]=option
    indices = sorted(values)
    row = random_option_entry(item['Uid'], [values[i] for i in indices], indices=indices)
    inv['CoreOptions']=[r for r in inv['CoreOptions'] if r['EquipmentUid']!=item['Uid']]+[row]
    tx.extra.setdefault('UpdatedCoreOptions',[]).append(dict(EquipmentUid=item['Uid'],Index=index,Tid=dict(Id=option['Tid']),StatValue=dict(Value=option['StatValue'])))

def open_slots(tx,item,rules):
    if rules['LevelConditionUse'] and item['Level']<rules['LevelConditionValue']:
        raise Reject(3,'Core opening requires equipment level')
    growth=tx.read('core_growth')
    if any(t['Id']==item['Tid'] for t in growth['CoreOpens']):return
    consume(tx,rules['CoreSlotOpenItemId']['TemplateId'],1)
    growth['CoreOpens'].append(dict(Id=item['Tid']))
    tx.extra.setdefault('CoreOpens',[]).append(dict(Id=item['Tid']))


def diagnostic(tx,req):
    """Numeric pre-request state for core failures; no account or save payload."""
    target=req.get('EquipmentUid',{})
    item=next((r for r in tx.read('equipment_inventory')['Equipments']
               if target.get('Type')==2 and r['Uid']==target.get('Uid')),None)
    if item is None:return {}
    opened=any(r['Id']==item['Tid'] for r in tx.read('core_growth')['CoreOpens'])
    description=f"equipment_tid={item['Tid']} equipment_level={item['Level']} core_open={int(opened)}"
    return dict(description=description)


def apply(tx,proc,req,rng=None):
    rng=rng or random.SystemRandom()
    if proc==141:
        # The current client combines confirmation and the next roll. Reuse
        # both established operations inside the caller's one transaction.
        apply(tx,133,req,rng)
        return apply(tx,132,req,rng)
    if proc in (134,138):return craft(tx,proc,req),[]
    item=equipment(tx,req['EquipmentUid']);data,rules=definition(item);growth=tx.read('core_growth')
    opened=any(t['Id']==item['Tid'] for t in growth['CoreOpens'])
    accessory=by_id('M1EquipmentData')[item['Tid']]['CategoryType'] in (4,5,6,7)
    # External components mount directly. CoreOpens is only a weapon
    # activation prerequisite; old component records need no migration.
    if accessory and rules['LevelConditionUse'] and item['Level']<rules['LevelConditionValue']:
        raise Reject(3,'Core mounting requires equipment level')
    if proc==130:
        if not accessory:open_slots(tx,item,rules)
        return True,[]
    if not accessory and not opened:raise Reject(3,'Core slots are not open')
    index=req['SlotIndex'];slot=next((s for s in data['CoreSlotType'] if s['Index']==index),None)
    if slot is None:raise Reject(3,'Invalid core slot')
    pending=tx.read('interaction_state')['PendingCores']
    if proc==133:
        roll=next((r for r in pending if r['EquipmentUid']==item['Uid'] and r['Index']==index),None)
        if roll is None:raise Reject(3,'No pending core change')
        if req['Change']:write_option(tx,item,index,dict(Tid=roll['Tid'],StatValue=roll['StatValue']))
        pending.remove(roll);return True,[]
    material=req['CoreItemUid']
    if material['Type']!=3:raise Reject(3,'Not a core material')
    owned=next((r for r in tx.read('material_inventory')['Consumables'] if r['Uid']==material['Uid']),None)
    if owned is None:raise Reject(5,'Core material not owned')
    slot_type=by_id('M1CoreSlotType')[slot['Type']['Reference']['TemplateId']]
    possibilities=[]
    for link in slot_type['CoreSlotTypeOption']:
        row=by_id('M1CoreSlotTypeOption')[link['Id']['Reference']['TemplateId']]
        possibilities.extend(v for v in row['CoreOptionGroup'] if v['ItemId']['TemplateId']==owned['Tid'])
    if not possibilities:raise Reject(3,'Core material incompatible with slot')
    selected=possibilities[0];old=read_options(tx,item['Uid']).get(index)
    if proc==131 and old and selected['Grade']<=by_id('M1ItemOptionData')[old['Tid']]['OptionGrade']:raise Reject(3,'Core grade must increase')
    if any(r['EquipmentUid']==item['Uid'] and r['Index']==index for r in pending):raise Reject(3,'Confirm the previous core roll first')
    consume(tx,owned['Tid'],selected['ItemAmount'])
    if proc==132:consume(tx,rules['CoreChangeItemId']['TemplateId'],1)
    choices=by_id('M1CoreOptionGroup')[selected['Id']['Reference']['TemplateId']]['Elements']
    choices=[c for c in choices if c['Rate']>0]
    choice=rng.choices(choices,weights=[c['Rate'] for c in choices],k=1)[0]
    option=by_id('M1ItemOptionData')[choice['OptionId']['TemplateId']]
    value=roll_value(option,rng)
    rolled=dict(Tid=option['TemplateId'],StatValue=value)
    if proc==131:write_option(tx,item,index,rolled);return True,[]
    pending.append(dict(EquipmentUid=item['Uid'],Index=index,**rolled))
    return dict(Result=1,ChangeOption=dict(Tid=dict(Id=rolled['Tid']),StatValue=dict(Value=value))),[]

def craft(tx,proc,req):
    from interaction_modules import pay_currency
    if proc==138:
        target=tid(req['TargetCore']['Tid']);count=req['TargetCore']['Count']
        if not 0<count<=singleton('M1CoreItemGroupMiscData')['ConvertMaxValue']:raise Reject(3,'Invalid core conversion count')
        group=next((r for r in rows('M1CoreItemGroupData') if r['Convertible'] and any(c['Id']['TemplateId']==target for c in r['CoreList'])),None)
        if group is None:raise Reject(3,'Core cannot be converted')
        allowed={r['Id']['TemplateId'] for r in group['CoreList']};materials=req['MaterialBundle']['Items']
        if any(tid(r['Tid']) not in allowed or r['Count']<=0 for r in materials) or sum(r['Count'] for r in materials)!=group['ConvertAmount']*count:raise Reject(3,'Core conversion ingredients mismatch')
        for r in materials:consume(tx,tid(r['Tid']),r['Count'])
        pay_currency(tx,group['RequiredCurrency']['Type'],group['RequiredCurrency']['Price']*count);tx.grant(3,target,count);return True
    target=req['RewardCoreTid'];count=req['Count']
    if not 0<count<=singleton('M1CoreComposeMiscData')['ComposeMaxValue']:raise Reject(3,'Invalid core crafting count')
    recipes={r['RewardCoreItemId']['TemplateId']:r for r in rows('M1CoreComposeData')}
    def make(t,c,depth=0):
        if depth>25 or t not in recipes:raise Reject(3,'Core recipe unavailable')
        recipe=recipes[t];resource=recipe['ResourceCoreItem'];material=resource['Id']['TemplateId'];needed=resource['Amount']*c
        stock=next((r['Count'] for r in tx.read('material_inventory')['Consumables'] if r['Tid']==material),0)
        if stock<needed and req['AutoCalc']:make(material,needed-stock,depth+1)
        consume(tx,material,needed)
        resource=recipe['RequiredItem']
        if resource['Id'] and resource['Amount']:consume(tx,resource['Id']['TemplateId'],resource['Amount']*c)
        currency=recipe['RequiredCurrency'];pay_currency(tx,currency['Id'],currency['Amount']*c)
        tx.grant(3,t,c)
    make(target,count);return True
