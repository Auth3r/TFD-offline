"""Account-isolated module / Fellow / Vehicle inventory and equipment changes."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json,math,struct
from build_info import CATALOG_SHA256 as CLIENT_SHA256
from protocol import ProtocolError
from support_schemas import SUPPORT_MUTATIONS
from storage import collection_access as access

class Rejected(ValueError):
 def __init__(self,reason,message):super().__init__(message);self.reason=reason

def socket_value(value,slot_type,module_type,*,capacity=False):
 """Native float32 multiplication and nearest rounding, with .5 rounded up."""
 if capacity:return 0 # CapacityIncrement was removed from current module definitions.
 types={slot_type} if isinstance(slot_type,int) else set(slot_type)
 matched=module_type in types
 if module_type==1 or (not matched and 1 in types):return value
 rules=catalog()[0]['rune_rules']
 factor=1-rules['RuneCostReduceValue'] if matched else 1+rules['RuneCostIncreaseValue']
 f32=lambda x:struct.unpack('<f',struct.pack('<f',x))[0]
 return math.floor(f32(f32(value)*f32(factor))+.5)

def signed_rune_cost(level, sockets, polarity):
    cost = socket_value(level['Cost'], sockets, polarity)
    gain = socket_value(level['Capacity'], sockets, polarity, capacity=True)
    return cost - gain


@lru_cache(maxsize=1)
def catalog():
 from runtime_content import asset_bytes
 raw=asset_bytes('assets/support-catalog.json');value=json.loads(raw)
 if value['source_sha256']!=CLIENT_SHA256:raise ValueError('Support catalog client mismatch')
 return value,hashlib.sha256(raw).hexdigest()

def select_first_fellow(inventory):
    if inventory['SelectedFellowTid'] == 0 and inventory['FellowInfos']:
        inventory['SelectedFellowTid'] = inventory['FellowInfos'][0]['Tid']


def validate_support(key,value):
 if key!='support_inventory':return
 def unique(rows,key):
  vals=[r[key] for r in rows]
  if len(vals)!=len(set(vals)):raise ValueError('Duplicate '+key)
 unique(value['Runes'],'Tid');uids=[]
 for group in value['Runes']:
  if group['Tid']<=0:raise ValueError('Invalid module template')
  for item in group['Items']:
   if item['Uid']<=0 or item['Enchant']<0 or item['EquipCount']<0 or item['StackCount']<1 or item['WareHouseType'] not in (0,1):raise ValueError('Invalid module instance')
   uids.append(item['Uid'])
 uid_set=set(uids)
 if len(uids)!=len(uid_set):raise ValueError('Duplicate module UID')
 for field in ('RuneAdditionalInfos','TriggerRuneOptionInfos','AncestorRuneInfos','AncestorRuneOptionInfos'):
  unique(value[field],'RuneUid')
  if any(v['RuneUid'] not in uid_set for v in value[field]):raise ValueError('Missing module reference')
 for key in ('FellowInfos','Vehicles'):
  unique(value[key],'Tid')
  if any(v['Tid']<=0 or v['Level']<1 for v in value[key]):raise ValueError('Invalid owned support item')
 for field,key in [('SelectedFellowTid','FellowInfos'),('SelectedVehicleTid','Vehicles')]:
  if value[field] and not any(v['Tid']==value[field] for v in value[key]):raise ValueError('Selected support item not owned')
 unique(value['VehiclePartsInfos'],'VehicleId')
 for r in value['VehiclePartsInfos']:
  keys=[(p['LoadoutIndex'],p['SlotType']) for p in r['Infos']]
  if len(keys)!=len(set(keys)):raise ValueError('Duplicate vehicle part slot')
 selections=[(r['Uid']['Type'],r['Uid']['Uid']) for r in value['SelectedLoadoutInfo']]
 if len(selections)!=len(set(selections)):raise ValueError('Duplicate selected module loadout')

def enable(store,uid):
 from storage import integer,Missing
 integer(uid,'AccountUid');_,digest=catalog()
 with store.connection() as db:
  db.execute('BEGIN IMMEDIATE')
  if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise Missing('Account not found')
  old=db.execute('SELECT * FROM account_local_support_profiles WHERE account_uid=?',(uid,)).fetchone()
  if old and old['catalog_sha256']!=digest:raise ValueError('Support grant catalog changed')
  db.execute('INSERT INTO account_local_support_profiles(account_uid,catalog_sha256) VALUES(?,?) ON CONFLICT DO NOTHING',(uid,digest))
  applied=apply_pending(store,db,uid)
  special=reconcile_special_runes(store,db,uid)
  return {'Applied':applied,'AlreadyApplied':bool(old and old['applied']),
          'SpecialRunesRepaired':special,
          'CostsRepaired':reconcile_capacity_costs(store,db,uid)}


@lru_cache(maxsize=8)
def polarized_socket_types(rune_class):
 from runtime_content import rows
 # None (0) and Neutral (1) are not the five polarized types in the
 # captured EM1RuneSocketType enum. Ancestor templates leave this dynamic.
 values=tuple(sorted({r['SocketType'] for r in rows('M1RuneSocketGrantData')
                      if r['ClassType']==rune_class and 2<=r['SocketType']<=6}))
 if not values:raise ValueError('No captured module polarities for class')
 return values


def rune_items(inventory):
    for group in inventory['Runes']:
        for item in group['Items']:
            yield group['Tid'], item


def rune_item_index(inventory):
    return {item['Uid']: (tid, item) for tid, item in rune_items(inventory)}


def equipped_rune_ids(owners):
    for owner in owners:
        for slot in owner['LoadoutSlots']:
            for entry in slot['RuneEquips']:
                yield entry['RuneUid']


def refresh_rune_equip_counts(owners, items):
    """Update inventory in order and return changed rows for native notices."""
    counts = Counter(equipped_rune_ids(owners))
    changed = {}
    for tid, item in items:
        uid = item['Uid']
        if item['EquipCount'] != counts[uid]:
            item['EquipCount'] = counts[uid]
            changed[uid] = (tid, item)
    return changed


def rune_by_uid(inventory, uid):
    for group in inventory['Runes']:
        for item in group['Items']:
            if item['Uid'] == uid:
                return group, item
    return None, None


def initialize_special_rune(inv,definition,rune_uid,*,ancestor_sections=()):
 """Fill per-instance metadata; retain existing options and valid polarity.

 Local grants choose a supported polarity once and persist it. We cannot
 recover an original polarity from older grants that only stored Neutral.
 """
 from secrets import choice
 from runtime_content import rows
 changed={}
 def ensure(field,value):
  entry=next((v for v in inv[field] if v['RuneUid']==rune_uid),None)
  if entry is None:
   entry=value;inv[field].append(entry);changed.setdefault(field,[]).append(entry)
  return entry
 if definition['Kind']=='trigger':
  ensure('TriggerRuneOptionInfos',dict(RuneUid=rune_uid,RandomOptions=deepcopy(definition['Options'])))
 elif definition['Kind']=='ancestor':
  existing=next((v for v in inv['AncestorRuneInfos'] if v['RuneUid']==rune_uid),None)
  options=definition['Options']
  if existing is None:
   slots=20
   if ancestor_sections:
    from random import SystemRandom
    from ancestor_reroll import roll_options
    slots,options=roll_options(definition['Tid'],ancestor_sections,SystemRandom())
   rules=rows('M1AncestorRuneMiscData',False)[0]
   ensure('AncestorRuneInfos',dict(RuneUid=rune_uid,RequiredMasteryLevel=rules['RequireMasteryLevelMin'],
          SocketType=choice(polarized_socket_types(definition['Class'])),RerollCount=0,SlotsKind=slots))
  elif existing['SocketType'] in (0,1):
   existing['SocketType']=choice(polarized_socket_types(definition['Class']))
   changed.setdefault('AncestorRuneInfos',[]).append(existing)
  ensure('AncestorRuneOptionInfos',dict(RuneUid=rune_uid,Options=deepcopy(options)))
 return changed


def reconcile_special_runes(store, db, uid):
    from inventory_transactions import InventoryTransaction
    from runtime_content import by_id
    tx = InventoryTransaction(db, uid)
    inv = tx.read('support_inventory')
    from interaction_cosmetics import initialize_owned_outfit
    spec = catalog()[0]
    fellows = {row['Tid']: row for row in spec['fellows']}
    for fellow in inv['FellowInfos']:
        if fellow['Tid'] in fellows:
            initialize_owned_outfit(tx, 12, fellows[fellow['Tid']])
    for vehicle in inv['Vehicles']:
        definition = by_id('M1VehicleData').get(vehicle['Tid'])
        if definition is not None:
            initialize_vehicle(tx, definition)
        else:
            ensure_vehicle_parts(inv, vehicle['Tid'])
    for group in inv['Runes']:
        definition = spec['runes'].get(str(group['Tid']))
        if definition:
            for item in group['Items']:
                initialize_special_rune(inv, definition, item['Uid'])
    changed = any(value != tx.original[key] for key, value in tx.values.items())
    if changed:
        tx.flush(notify=False)
    return changed


def reconcile_capacity_costs(store,db,uid):
 """Repair stale costs and weapon caps using each saved socket's actual polarity.

 Login calls this within the existing transaction. Keep every owner, slot and
 module choice; never reset loadouts or create a save backup.
 """
 read,write=access(store,db,uid);bundle=read('rune_loadouts');spec=catalog()[0]
 from interaction_inventory import CAPACITY_LIMIT
 inventory=read('support_inventory')
 items=rune_item_index(inventory)
 ancestors={v['RuneUid']:v['SocketType'] for v in inventory['AncestorRuneInfos']}
 for owner in bundle['Values']:
  # Repair the previously published 85-point weapon cap without rerunning
  # grants, resetting polarization, changing module choices or copying saves.
  if owner['OwnerTid']['Type']==2 and owner['MaxCapacityBase']>CAPACITY_LIMIT:
   owner['MaxCapacityBase']=CAPACITY_LIMIT
  sockets=__import__('initial_profile').socket_types(owner)
  for slot in owner['LoadoutSlots']:
   changed=False
   for row in slot['RuneEquips']:
    if row['RuneUid'] not in items:continue
    tid,item=items[row['RuneUid']];definition=spec['runes'].get(str(tid))
    if not definition:continue
    level=next((v for v in definition['Levels'] if v['Level']==item['Enchant']),None)
    key=(row['SubClassType'],row['SocketIndex'])
    if not level or key not in sockets:continue
    module=ancestors.get(row['RuneUid'],definition['Socket']) if definition['Kind']=='ancestor' else definition['Socket']
    value=signed_rune_cost(level, sockets[key], module)
    if value!=row['RuneCost']:row['RuneCost']=value;changed=True
   if changed:slot['Version']+=1
 return write('rune_loadouts',bundle)

def apply_pending(store,db,uid):
 from interaction_cosmetics import initialize_owned_outfit
 from inventory_transactions import InventoryTransaction
 from rune_schemas import RUNE_LOADOUT
 from wire_schemas import defaults
 marker=db.execute('SELECT * FROM account_local_support_profiles WHERE account_uid=?',(uid,)).fetchone()
 chars=db.execute('SELECT uid,template_id FROM characters WHERE account_uid=?',(uid,)).fetchall()
 if not marker or marker['applied'] or not chars:return False
 spec,digest=catalog()
 if marker['catalog_sha256']!=digest:raise ValueError('Support grant catalog changed')
 read,write=access(store,db,uid);inv=read('support_inventory');equip=read('equipment_inventory')
 next_uid=max([999999]+[v['Uid'] for g in inv['Runes'] for v in g['Items']]+[v['Uid'] for v in equip['Equipments']])+1
 groups={g['Tid']:g for g in inv['Runes']}
 extra={v['RuneUid']:v for v in inv['RuneAdditionalInfos']}
 # Older full profiles can contain repeated metadata rows. Keep the last saved value.
 for field in ('TriggerRuneOptionInfos', 'AncestorRuneInfos', 'AncestorRuneOptionInfos'):
  inv[field] = list({row['RuneUid']: row for row in inv[field]}.values())
 for r in sorted(spec['runes'].values(),key=lambda v:v['Tid']):
  group=groups.setdefault(r['Tid'],dict(Tid=r['Tid'],Items=[]))
  if not group['Items']:
   group['Items'].append(dict(Uid=next_uid,Enchant=max(v['Level'] for v in r['Levels']),EquipCount=0,StackCount=1,WareHouseType=0));next_uid+=1
  for item in group['Items']:
   item['Enchant']=max(v['Level'] for v in r['Levels']);rid=item['Uid']
   extra.setdefault(rid,dict(RuneUid=rid,TagStatus=0))
   initialize_special_rune(inv,r,rid)
 inv['Runes']=list(groups.values());inv['RuneAdditionalInfos']=list(extra.values())
 tx=InventoryTransaction(db,uid)
 for r in spec['fellows']:
  owned=next((x for x in inv['FellowInfos'] if x['Tid']==r['Tid']),None)
  if owned is None:inv['FellowInfos'].append(dict(Tid=r['Tid'],Name='',Level=r['Level'],Exp=0,EnableSkill=True))
  else:owned['Level']=r['Level'];owned['Exp']=0
  initialize_owned_outfit(tx, 12, r)
 for r in spec['vehicles']:
  owned=next((x for x in inv['Vehicles'] if x['Tid']==r['Tid']),None)
  if owned is None:inv['Vehicles'].append(dict(Tid=r['Tid'],Level=r['Level']))
  else:owned['Level']=r['Level']
  fill_vehicle_option_defaults(inv, r, r['Level'])
  ensure_vehicle_parts(inv,r['Tid'])
  initialize_owned_outfit(tx, 16, r)
 loadouts=read('rune_loadouts');owners={(v['OwnerTid']['Type'],v['OwnerTid']['TemplateId']):v for v in loadouts['Values']}
 for kind,tid in [(5,c['template_id']) for c in chars]+[(2,v['Tid']) for v in equip['Equipments'] if str(v['Tid']) in spec['weapons']]:
  owner=owners.get((kind,tid))
  if owner is None:
   owner=defaults(RUNE_LOADOUT);owner.update(AccountUid=uid,OwnerTid=dict(Type=kind,TemplateId=tid));owners[(kind,tid)]=owner
  if kind==5:
   from initial_profile import refresh_capacity
   owner['HasAdditionalCapacity']=True;owner['bOpenTriggerSlot']=True
   refresh_capacity(tx,owner)
  keys={(x['SubClassType'],x['SocketIndex']) for x in owner['RuneSockets']}
  owner['RuneSockets'].extend(deepcopy(x) for x in spec['sockets'].get(str(tid),[]) if (x['SubClassType'],x['SocketIndex']) not in keys)
  slots={v['LoadoutSlotIndex'] for v in owner['LoadoutSlots']}
  owner['LoadoutSlots'].extend(dict(LoadoutSlotIndex=i,Version=1,RuneEquips=[]) for i in range(spec['limits']['BaseLoadOutSlot']) if i not in slots)
 loadouts['Values']=list(owners.values())
 slots=read('inventory_slots')
 for typ,count in ((5,spec['limits']['BaseRuneInventorySlot']),(7,spec['limits']['BaseTriggerRuneInventorySlot']),(8,spec['limits']['BaseAncestorRuneInventorySlot'])):
  old=next((x for x in slots['DataList'] if x['InventoryType']==typ),None)
  if old:old['MaxCount']=max(old['MaxCount'],count)
  else:slots['DataList'].append(dict(AccountUid=uid,InventoryType=typ,MaxCount=count,ExpandCountByBattlePass=0,ExpandSlotItem=False))
 write('support_inventory',inv);write('rune_loadouts',loadouts);write('inventory_slots',slots)
 tx.flush(notify=False)
 db.execute("UPDATE account_local_support_profiles SET applied=1,applied_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=?",(uid,))
 return True

def initialize_vehicle(tx, definition, level=0):
    from feedback_actions import fill_missing_vehicle_options
    from interaction_cosmetics import initialize_owned_outfit
    from item_box_schemas import box
    tid = definition['TemplateId']
    levels = {row['Level'] for row in definition['Lv']}
    if type(level) is not int or (level != 0 and level not in levels):
        raise ValueError('Vehicle reward level outside configured range')
    preset = next(row for row in catalog()[0]['vehicles'] if row['Tid'] == tid)
    inv = tx.read('support_inventory')
    owned = next((row for row in inv['Vehicles'] if row['Tid'] == tid), None)
    if owned is None:
        owned = dict(Tid=tid, Level=level or min(levels))
        inv['Vehicles'].append(owned)
        tx.created.append(box(16, owned))
    ensure_vehicle_parts(inv, tid)
    initialize_owned_outfit(tx, 16, preset)
    fill_missing_vehicle_options(tx, definition, owned['Level'])


def fill_vehicle_option_defaults(inventory, preset, level):
    options = inventory['VehicleRandomOptions']
    existing = {row['Level'] for row in options if row['Tid'] == preset['Tid']}
    options.extend(deepcopy(row) for row in preset['Options'] if row['Level'] <= level and row['Level'] not in existing)


def ensure_vehicle_parts(inv,tid):
 """Repair missing base slots for an owned vehicle without replacing loadouts."""
 if not any(v['Tid']==tid for v in inv['Vehicles']):raise Rejected(3,'Vehicle not owned')
 parts=next((v for v in inv['VehiclePartsInfos'] if v['VehicleId']==tid),None)
 if parts is None:
  parts=dict(VehicleId=tid,SelectedLoadoutIndex=0,BuyLoadoutSlotCount=0,Infos=[])
  inv['VehiclePartsInfos'].append(parts)
 count=catalog()[0]['limits']['VehiclePartsLoadOutSlot']+parts['BuyLoadoutSlotCount']
 if not 1<=count<=255:raise Rejected(3,'Invalid vehicle loadout count')
 keys={(v['LoadoutIndex'],v['SlotType']) for v in parts['Infos']}
 for index in range(count):
  name=next((v['LoadoutName'] for v in parts['Infos'] if v['LoadoutIndex']==index),'')
  for slot in range(1,5):
   if (index,slot) not in keys:parts['Infos'].append(dict(LoadoutIndex=index,LoadoutName=name,SlotType=slot,TemplateId=0))
 return parts

def selected_loadouts(inventory):
    return {(v['Uid']['Type'], v['Uid']['Uid']): v['SelectedSlotIndex']
            for v in inventory.get('SelectedLoadoutInfo', ())}


def select_loadouts(account_uid, inventory, selections):
    from support_schemas import RUNE_SELECTION_NOTICE, RUNE_SELECTION_NOTIFICATION
    from wire_schemas import encode
    keys = {(v['Uid']['Type'], v['Uid']['Uid']) for v in selections}
    values = [v for v in inventory['SelectedLoadoutInfo'] if (v['Uid']['Type'], v['Uid']['Uid']) not in keys]
    values.extend(selections)
    inventory['SelectedLoadoutInfo'] = values
    # Native 14453ad70 applies each row as a delta and refreshes for EACH row.
    # Keep the full persisted list, but publish only the requested owners.
    return RUNE_SELECTION_NOTICE, encode(RUNE_SELECTION_NOTIFICATION, dict(AccountUid=account_uid, SelectedLoadoutInfo=selections))


def set_rune_positions(db, uid, inv, loadouts, owner, slot, positions):
    spec = catalog()[0]
    typ, tid = owner['OwnerTid']['Type'], owner['OwnerTid']['TemplateId']
    mastery = db.execute('SELECT level FROM account_mastery WHERE account_uid=?', (uid,)).fetchone()[0] if any(p['RuneUid'] for p in positions) else 0
    keys=[(v['RuneSubClassType'],v['SocketIndex']) for v in positions]
    if len(keys)!=len(set(keys)):raise Rejected(39,'Duplicate module socket')
    sockets=__import__('initial_profile').socket_types(owner)
    items = rune_item_index(inv)
    # Native UI 144939c30 -> 144164810 enumerates all occupied sockets;
    # omissions are removals, including the empty-list "remove all" request.
    equipped={}
    for pos in positions:
        key=(pos['RuneSubClassType'],pos['SocketIndex'])
        if key not in sockets:raise Rejected(13,'Socket does not exist')
        if not pos['RuneUid']:continue
        if pos['RuneUid'] not in items:raise Rejected(5,'Module not owned')
        equipped[key]=dict(SubClassType=key[0],SocketIndex=key[1],RuneUid=pos['RuneUid'],RuneCost=0)
    seen=set();groups=set();ancestors=0;cost=0
    # Native MaxCapacityBase already includes the applied activator.
    for key,r in equipped.items():
        module_tid,item=items[r['RuneUid']];definition=spec['runes'][str(module_tid)]
        if item['WareHouseType']!=0:raise Rejected(5,'Module not in backpack')
        if module_tid in seen:raise Rejected(3,'Duplicate module template')
        seen.add(module_tid)
        if definition['Group'] and definition['Group'] in groups:raise Rejected(36,'Duplicate module group')
        if definition['Group']:groups.add(definition['Group'])
        if definition['SubClass']!=key[0]:raise Rejected(32,'Module socket subclass mismatch')
        if typ==5 and definition['Class']!=1:raise Rejected(35,'Not a descendant module')
        if definition['Players'] and tid not in definition['Players']:raise Rejected(38,'Wrong descendant for module')
        if typ==2:
            weapon=spec['weapons'].get(str(tid),{})
            if definition['Class']!=weapon.get('RuneClassType'):raise Rejected(35,'Wrong weapon module class')
            if definition['LimitedClass'] and definition['LimitedClass']!=weapon.get('WeaponClassType'):raise Rejected(35,'Wrong weapon class')
        level=next(v for v in definition['Levels'] if v['Level']==item['Enchant'])
        # Detail.RequiredMasteryLevel gates enhancement; ownership can come from
        # a quest or GM grant above that rank. Equipment uses the item threshold.
        from runtime_content import by_id
        # Ordinary, trigger and ancestor modules live in separate client tables.
        # Look up whichever table owns this template before checking mastery.
        definition_row=(by_id('M1RuneData').get(module_tid)
                        or by_id('M1TriggerRuneData').get(module_tid)
                        or by_id('M1AncestorRuneData').get(module_tid))
        if definition_row and definition_row.get('MasteryLevel',0)>mastery:raise Rejected(8,'Insufficient mastery')
        if definition['Kind']=='ancestor':
            ancestors+=1
            if ancestors>1:raise Rejected(58,'Too many ancestor modules')
            meta=next(v for v in inv['AncestorRuneInfos'] if v['RuneUid']==r['RuneUid'])
            if mastery<meta['RequiredMasteryLevel']:raise Rejected(57,'Ancestor mastery requirement')
            socket_type=meta['SocketType']
        else:socket_type=definition['Socket']
        if key[0]==3 and not owner['bOpenTriggerSlot']:raise Rejected(54,'Trigger socket locked')
        r['RuneCost'] = signed_rune_cost(level, sockets[key], socket_type)
        cost += r['RuneCost']
    if cost > owner['MaxCapacityBase']:raise Rejected(10,'Module capacity exceeded')
    updated=list(equipped.values())
    if updated!=slot['RuneEquips']:slot['RuneEquips']=updated;slot['Version']+=1
    return refresh_rune_equip_counts(loadouts['Values'], items.values())


def apply(store,uid,proc,request):
 from storage import Missing
 from rune_schemas import loadout_notice
 from wire_schemas import encode
 spec,_=catalog()
 with store.connection() as db:
  db.execute('BEGIN IMMEDIATE')
  if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(uid,)).fetchone():raise Missing('Account not found')
  read,write=access(store,db,uid);inv=read('support_inventory');changed=False;notices=[]
  if 3000<=proc<=3004:
   tid=request['Tid'];owned=next((v for v in inv['FellowInfos'] if v['Tid']==tid),None)
   if not owned:raise Rejected(3,'Fellow not owned')
   if proc==3000:inv['SelectedFellowTid']=tid
   elif proc==3001:raise Rejected(5,'An equipped Fellow cannot be removed')
   elif proc==3002:
    name=request['Name']
    if not name.strip() or len(name.encode('utf-16le'))//2>spec['limits']['FellowNameLimitLength'] or any(ord(c)<32 for c in name):raise Rejected(7,'Invalid Fellow name')
    owned['Name']=name
   else:owned['EnableSkill']=proc==3003
  elif proc in (3502,3503,3505,3506,3507):
   tid=request['Tid'];owned=next((v for v in inv['Vehicles'] if v['Tid']==tid),None)
   if not owned:raise Rejected(3,'Vehicle not owned')
   ensure_vehicle_parts(inv,tid)
   if proc==3502:inv['SelectedVehicleTid']=tid
   elif proc==3503:
    if inv['SelectedVehicleTid'] not in (0,tid):raise Rejected(3,'Different Vehicle is equipped')
    inv['SelectedVehicleTid']=0
   else:
    parts=ensure_vehicle_parts(inv,tid)
    if request['LoadoutIndex'] not in {v['LoadoutIndex'] for v in parts['Infos']}:raise Rejected(3,'Vehicle loadout not owned')
    if proc==3506:parts['SelectedLoadoutIndex']=request['LoadoutIndex']
    elif proc==3507:
     name=request['Name']
     if len(name.encode('utf-16le'))//2>spec['vehicle_name_limit'] or any(ord(c)<32 for c in name):raise Rejected(0,'Invalid vehicle loadout name')
     for v in parts['Infos']:
      if v['LoadoutIndex']==request['LoadoutIndex']:v['LoadoutName']=name
    else:
     target=next((v for v in parts['Infos'] if v['LoadoutIndex']==request['LoadoutIndex'] and v['SlotType']==request['SlotType']),None)
     if target is None:raise Rejected(3,'Invalid vehicle part slot')
     part=spec['vehicle_parts'].get(str(request['TemplateId']))
     if request['TemplateId']:
      if not part or part['Level']>owned['Level']:raise Rejected(3,'Vehicle part not unlocked')
      definition=next(v for v in spec['vehicles'] if v['Tid']==tid)
      if dict(Slot=request['SlotType'],Tid=request['TemplateId']) not in definition['PartsSlots']:raise Rejected(3,'Vehicle part incompatible with vehicle or slot')
      if any(v!=target and v['LoadoutIndex']==request['LoadoutIndex'] and v['TemplateId']==request['TemplateId'] for v in parts['Infos']):raise Rejected(3,'Duplicate vehicle part')
     target['TemplateId']=request['TemplateId']
  else:
   loadouts=read('rune_loadouts')
   box = request['Uid'] if proc == 402 else request.get('OwnerTidBox', request.get('OwnerTid'))
   typ = box['Type']
   if typ == 2:
    equipment = read('equipment_inventory')['Equipments']
   if proc==402:
    if typ==5:
     row=db.execute('SELECT template_id FROM characters WHERE account_uid=? AND uid=?',(uid,box['Uid'])).fetchone();tid=row[0] if row else 0
    elif typ==2:tid=next((v['Tid'] for v in equipment if v['Uid']==box['Uid']),0)
    else:raise Rejected(42,'Invalid loadout owner')
   else:tid=box['TemplateId']
   if typ==5 and not db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(uid,tid)).fetchone():raise Rejected(4,'Character not owned')
   if typ==2 and not any(v['Tid']==tid for v in equipment):raise Rejected(5,'Weapon not owned')
   owner=next((v for v in loadouts['Values'] if v['OwnerTid']==dict(Type=typ,TemplateId=tid)),None)
   if owner is None:raise Rejected(13,'Module owner not initialized')
   slot=next((v for v in owner['LoadoutSlots'] if v['LoadoutSlotIndex']==request['LoadoutSlotIndex']),None)
   if slot is None:raise Rejected(43,'Module loadout not owned')
   if proc==402:
    selection_notice = select_loadouts(uid, inv, [dict(Uid=box, SelectedSlotIndex=request['LoadoutSlotIndex'])])
   elif proc==413:
    name=request['Name']
    if len(name.encode('utf-16le'))//2>spec['rune_rules']['LoadoutNameLimitLength'] or any(ord(c)<32 for c in name):raise Rejected(45,'Invalid loadout name')
    owner['LoadoutSlotNames']=[v for v in owner['LoadoutSlotNames'] if v['LoadoutSlotIndex']!=request['LoadoutSlotIndex']]+[dict(LoadoutSlotIndex=request['LoadoutSlotIndex'],Name=name)]
   elif proc==401:
    updated_runes=set_rune_positions(db, uid, inv, loadouts, owner, slot, request['PositionBundle']['RunePositionList'])
    if updated_runes:
     from inventory_transactions import InventoryTransaction
     from item_box_schemas import box
     tx=InventoryTransaction(db,uid)
     for rune_tid,rune_item in updated_runes.values():tx.updated.append(box(4,dict(rune_item,Tid=rune_tid)))
     notices.extend(tx.flush())
   if proc in (401,413):
    changed=write('rune_loadouts',loadouts)
    # A success ACK completes the pending request but does not refresh the
    # account's module cache. Native notification 450 performs that update.
    # Send even for an idempotent save to repair a stale client cache.
    notices.append(loadout_notice(owner))
   elif proc==402:
    notices.append(selection_notice)
  if proc==3000:
   # Equip success is only an ACK; native 3005 selects and respawns the Fellow.
   from support_schemas import FELLOW_EQUIP_NOTICE,FELLOW_EQUIP_NOTIFICATION
   notices.append((FELLOW_EQUIP_NOTICE,encode(FELLOW_EQUIP_NOTIFICATION,dict(AccountUid=uid,Tid=inv['SelectedFellowTid']))))
  if proc in (3502,3503):
   # The success response is an ACK. The client changes equipped vehicle only
   # when its dedicated inventory notification 3504 is delivered.
   from network_expansion_schemas import schema
   notices.append((3504,encode(schema('M1VehicleEquipNoti'),dict(AccountUid=uid,Tid=dict(Id=inv['SelectedVehicleTid'])))))
  # A rename only touches the loadout, except when a legacy save needs its first Fellow selected.
  if proc != 413 or (inv['FellowInfos'] and not inv['SelectedFellowTid']):
   changed=write('support_inventory',inv) or changed
  if proc in (3002,3003,3004):
   # Publish the committed name/skill state before native success delegates.
   # Repeating a successful request also repairs a stale client cache.
   from inventory_transactions import InventoryTransaction
   tx=InventoryTransaction(db,uid)
   tx.extra['FellowInfos']=[dict(owned)]
   notices.extend(tx.flush())
  return dict(Changed=changed,Procedure=proc,Notices=tuple(notices))

def handle(service,account,proc,body):
 from wire_schemas import parse,encode
 from world_progress import GameReply
 schema,response=SUPPORT_MUTATIONS[proc];request=parse(schema,body);uid=account['AccountUid'];notices=()
 if request['AccountUid']!=uid:raise ProtocolError('nested request account mismatch')
 try:result=apply(service.store,uid,proc,request)
 except Rejected as exc:
  service.event('GameService','support_action_rejected',procedure=proc,reason=exc.reason,detail=str(exc),
                vehicle_tid=request.get('Tid',0) if 3500<=proc<3600 else 0,loadout_index=request.get('LoadoutIndex',-1))
  value=False if response[0][1]=='bool' else exc.reason
 else:
  notices=result['Notices']
  details={}
  if proc in (401,402,413):
   details=dict(owner=request.get('OwnerTidBox',request.get('OwnerTid',request.get('Uid'))),slot=request['LoadoutSlotIndex'])
   if proc==401:details['equipped_count']=sum(bool(v['RuneUid']) for v in request['PositionBundle']['RunePositionList'])
  if 3500<=proc<3600:details.update(vehicle_tid=request.get('Tid',0),loadout_index=request.get('LoadoutIndex',-1))
  service.event('GameService','support_action_saved',procedure=proc,changed=result['Changed'],notifications=[n[0] for n in notices],**details)
  value=True if response[0][1]=='bool' else 1
 reply=GameReply(encode(response,{'Notification':value}),notices)
 # Native success listeners read the selection/name cache immediately.
 if proc in (401,402,413,3000,3002,3003,3004,3502,3503):reply.notices_before_reply=True
 return reply
