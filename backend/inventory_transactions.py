"""SQL item and currency changes, with native inventory delta notifications.

All methods run inside the caller's BEGIN IMMEDIATE transaction. No method
commits, opens another connection, or copies a player database.
"""
from collections import Counter
import json,time
from item_box_schemas import box,notice_schema
from wire_schemas import defaults,encode
from runtime_content import by_id

MAX_I64=(1<<63)-1

class InventoryFull(ValueError):
    pass


class InsufficientBalance(ValueError):
    pass


def currency_stack_limit(definition):
    return min(9_999_999_999, int(definition['StackLimit']))


def project(schema,value):
    if isinstance(value,int) and schema==[('Id','raw32')]:return {'Id':value}
    result=defaults(schema)
    for key,kind in schema:
        if key not in value:continue
        v=value[key]
        if isinstance(kind,list):v=project(kind,v)
        elif isinstance(kind,tuple):v=[project(kind[1],r) for r in v]
        result[key]=v
    return result

class InventoryTransaction:
    def __init__(self,db,uid,reason=0):
        self.db=db;self.uid=uid;self.values={};self.original={};self.reason=reason
        self.created=[];self.updated=[];self.deleted=[];self.currencies={};self.extra={}
        self.next_uid=None;self.effect_notices=[]

    def read(self,key):
        from collection_schemas import initial_collection
        if key not in self.values:
            row=self.db.execute('SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key=?',(self.uid,key)).fetchone()
            value=json.loads(row[0]) if row else initial_collection(key)
            # Retain a separate original for the value comparison at commit.
            self.original[key] = value
            from client_state_migration import migrate, with_customization_defaults
            if key == 'customize_inventory' and row is not None:
                # A second JSON decode detaches every nested object. For a full
                # wardrobe this is cheaper than recursively deep-copying each item.
                self.values[key] = with_customization_defaults(json.loads(row[0]))
            else:
                self.values[key]=migrate(key,value,db=self.db,uid=self.uid)
        return self.values[key]

    def allocate(self):
        if self.next_uid is None:
            ids=[2000000]
            ids.extend(r['Uid'] for r in self.read('equipment_inventory')['Equipments'])
            ids.extend(i['Uid'] for r in self.read('support_inventory')['Runes'] for i in r['Items'])
            for k in ('Consumables','Collectibles'):ids.extend(r['Uid'] for r in self.read('material_inventory')[k])
            ids.extend(r[0] for r in self.db.execute('SELECT uid FROM characters WHERE account_uid=?',(self.uid,)))
            saved=self.db.execute('SELECT next_uid FROM account_item_sequence WHERE account_uid=?',(self.uid,)).fetchone()
            self.next_uid=max(max(ids)+1,saved[0] if saved else 1)
        value=self.next_uid;self.next_uid+=1
        if self.next_uid>MAX_I64:raise ValueError('Item UID overflow')
        self.db.execute('INSERT INTO account_item_sequence(account_uid,next_uid) VALUES(?,?) ON CONFLICT(account_uid) DO UPDATE SET next_uid=excluded.next_uid',(self.uid,self.next_uid))
        return value

    def currency_balance(self, typ, *, missing=0):
        row = self.db.execute('SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=?',
                              (self.uid, typ)).fetchone()
        return row[0] if row is not None else missing

    def cosmetic_count(self, tid):
        return next((row['StackCount'] for row in self.read('customize_inventory')['GainItems'] if row['Tid'] == tid), 0)

    def currency(self,typ,amount):
        if type(amount) is not int or typ not in by_id('M1CurrencyData'):raise ValueError('Invalid currency reward')
        value=self.currency_balance(typ)+amount
        if value<0:raise InsufficientBalance('Insufficient balance')
        # The full-profile preset already reaches this native stack limit.
        # A positive reward must not roll back its quest when the purse is full.
        limit=currency_stack_limit(by_id('M1CurrencyData')[typ])
        value=min(value,limit)
        self.db.execute('INSERT INTO account_currencies(account_uid,currency_type,amount) VALUES(?,?,?) ON CONFLICT(account_uid,currency_type) DO UPDATE SET amount=excluded.amount',(self.uid,typ,value))
        self.currencies[typ]=dict(Type=typ,Count=value)

    def consume_material_stack(self, row, count):
        if type(count) is not int or not 0 < count <= row['Count']:
            raise ValueError('Invalid quantity for material stack')
        row['Count'] -= count
        if row['Count']:
            self.updated.append(box(3, row))
        else:
            self.read('material_inventory')['Consumables'].remove(row)
            self.deleted.append(dict(Type=3, Uid=row['Uid']))

    def remove_equipment(self, uids):
        """Remove validated instances and their growth data in the current transaction."""
        removed = set(uids)
        if not removed:
            return
        inventory = self.read('equipment_inventory')
        inventory['Equipments'][:] = [item for item in inventory['Equipments'] if item['Uid'] not in removed]
        for collection, fields in (
            ('gear_growth', ('ReactorInfos', 'RandomOptions', 'T4AdditionalInfo')),
            ('core_growth', ('CoreOptions',)),
            ('interaction_state', ('PendingCores',)),
        ):
            state = self.read(collection)
            for field in fields:
                state[field][:] = [row for row in state[field] if row['EquipmentUid'] not in removed]
        self.deleted.extend(dict(Type=2, Uid=uid) for uid in sorted(removed))

    def equipment_fits(self, count):
        from session_inventory import slot_record
        used = sum(r['WareHouseType'] == 0 for r in self.read('equipment_inventory')['Equipments'])
        return used + count <= slot_record(self, 1)['MaxCount']

    def grant_claim(self, kind, tid, count, level=0, *, enchant=0, quality_group=None, ancestor_sections=()):
        """Grant a claimable reward inside its receipt transaction, respecting backpack capacity."""
        from session_inventory import slot_record
        if kind == 2 and not self.equipment_fits(count):
            raise InventoryFull('Equipment inventory is full')
        if kind == 4:
            from experience_rewards import UnsupportedReward
            from support_items import catalog
            spec = catalog()[0]
            definition = spec['runes'].get(str(tid))
            if not definition:raise UnsupportedReward('Unsupported module')
            category = definition['Kind']
            slot, limit_key = {'ordinary': (5, 'BaseRuneInventorySlot'), 'trigger': (7, 'BaseTriggerRuneInventorySlot'),
                               'ancestor': (8, 'BaseAncestorRuneInventorySlot')}[category]
            limit = next((r['MaxCount'] for r in self.read('inventory_slots')['DataList'] if r['InventoryType'] == slot), None)
            if limit is None:limit = spec['limits'][limit_key]
            inventory = self.read('support_inventory')
            def occupied():
                return sum(r['WareHouseType'] == 0 for group in inventory['Runes']
                           if spec['runes'].get(str(group['Tid']), {}).get('Kind') == category for r in group['Items'])
            before = occupied()
            self.grant(kind, tid, count, level, enchant=enchant, ancestor_sections=ancestor_sections)
            if occupied() > max(before, limit):raise InventoryFull('Module inventory is full')
            return
        if kind == 5:
            owned = self.db.execute('SELECT template_id FROM characters WHERE account_uid=?', (self.uid,)).fetchall()
            if not any(r[0] == tid for r in owned) and len(owned) >= slot_record(self, 3)['MaxCount']:
                raise InventoryFull('Character slots are full')
        if kind == 7:
            maximum = by_id('M1CustomizingItemData')[tid]['MaxStackCount']
            if self.cosmetic_count(tid) + count > maximum:raise InventoryFull('Cosmetic is already owned or stack is full')
        self.grant(kind, tid, count, level, quality_group=quality_group, enchant=enchant,
                   ancestor_sections=ancestor_sections, package_grant=self.grant_claim)

    def grant_with_receipt(self, kind, tid, count, level=0, *, quality_group=None):
        start = len(self.created)
        self.grant(kind, tid, count, level, quality_group=quality_group)
        uids = []
        for entry in self.created[start:]:
            item_box = entry['Box']
            if item_box['Type'] == kind and 'Uid' in item_box['Value']:
                uids.append(dict(Type=kind, Uid=item_box['Value']['Uid']))
        return dict(ReciveType=0, ItemTid=dict(Type=kind, TemplateId=tid), Count=count, Level=level, ItemUids=uids)

    def grant(self,kind,tid,count=1,level=0,*,quality_group=None,initialize_equipment=True,enchant=0,ancestor_sections=(),package_grant=None):
        if type(count) is not int or not 0<count<=MAX_I64:raise ValueError('Invalid item reward count')
        if getattr(self,'shop_purchase',False):
            from shop_rewards import check_purchase_reward
            check_purchase_reward(self,kind,tid,count)
        if kind in (5,12):
            from interaction_research import grant_result
            paid=getattr(self,'shop_purchase',False)
            self.shop_purchase=False  # Default skins are initialization, not paid rewards.
            try:grant_result(self,kind,tid,count,level)
            finally:self.shop_purchase=paid
            return
        if kind==4:
            # Ordinary, trigger and ancestor runes live in three client tables
            # but share one inventory collection; resolve the actual owning table.
            table=next((t for t in ('M1RuneData','M1TriggerRuneData','M1AncestorRuneData')
                        if tid in by_id(t)),'M1RuneData')
        else:
            table={1:'M1CurrencyData',2:'M1EquipmentData',3:'M1ConsumableItemData',4:'M1RuneData',7:'M1CustomizingItemData',8:'M1TitleData',9:'M1RecordData',13:'M1MedalData',15:'M1CollectibleItemData',16:'M1VehicleData'}.get(kind)
        if table is None or tid not in by_id(table):raise ValueError('Missing reward template')
        if type(enchant) is not int or enchant<0 or (enchant and kind!=4):
            raise ValueError('Unsupported reward enhancement')
        if kind==4 and enchant not in {v['EnchantLevel'] for v in by_id(table)[tid]['DetailDataList']}:
            raise ValueError('Module reward enhancement outside native range')
        if kind==1:self.currency(tid,count);return
        if kind==3 and by_id(table)[tid]['HowToUse']==3:
            from consumable_rewards import immediate
            if immediate(self,tid,count,ancestor_sections=ancestor_sections,grant=package_grant):return
        if kind==8:
            titles=self.read('title_inventory')['GainTitles']
            if not any(r['Id']==tid for r in titles):
                titles.append(dict(Id=tid));self.created.append(box(8,dict(Tid=tid)))
            return
        if kind==13:
            medals=self.read('medal_inventory')['MedalInfos'];data=by_id(table)[tid]
            if not any(r['Tid']==tid for r in medals):
                from network_expansion import ticks
                duration=data['UsePeriod'];now=ticks()
                row=dict(Tid=tid,Level=min(r['Level'] for r in data['Medal']),bPeriod=duration>0,RemainTimeSec=duration,ExpireTime=now+duration*10000000 if duration else 0)
                medals.append(row);self.created.append(box(13,row))
            return
        if kind==15:
            inv=self.read('material_inventory');cap=by_id(table)[tid]['MaxCapacity']
            owned=sum(1 for x in inv['Collectibles'] if x['Tid']==tid)
            for _ in range(min(count,max(0,cap-owned))):
                row=dict(Uid=self.allocate(),Tid=tid)
                inv['Collectibles'].append(row);self.created.append(box(15,row))
        elif kind in (3,9):
            inv=self.read('material_inventory');key={3:'Consumables',9:'RecordInfos'}[kind]
            row=next((x for x in inv[key] if x['Tid']==tid),None)
            if kind==3:
                created=row is None
                if row is None:row=dict(Uid=self.allocate(),Tid=tid,Count=0);inv[key].append(row)
                row['Count']+=count
                if row['Count']>MAX_I64:raise ValueError('Consumable overflow')
                (self.created if created else self.updated).append(box(kind,row))
            elif row is None:
                row=dict(Tid=tid)
                inv[key].append(row);self.created.append(box(kind,row))
        elif kind==4:
            from support_items import catalog,initialize_special_rune
            definition=catalog()[0]['runes'][str(tid)]
            inv=self.read('support_inventory');group=next((g for g in inv['Runes'] if g['Tid']==tid),None)
            if group is None:group=dict(Tid=tid,Items=[]);inv['Runes'].append(group)
            # Rewards stack only with the same configured enhancement level.
            while count:
                # Special cards have per-instance polarity/options. Stacking
                # a new drop onto an existing card loses its identity.
                stack_limit=1 if definition['Kind'] in ('ancestor','trigger') else 32767
                row=next((r for r in group['Items'] if r['Enchant']==enchant and r['WareHouseType']==0 and r['StackCount']<stack_limit),None)
                created=row is None
                if row is None:
                    row=dict(Uid=self.allocate(),Enchant=enchant,EquipCount=0,StackCount=0,WareHouseType=0);group['Items'].append(row)
                    info=dict(RuneUid=row['Uid'],TagStatus=0);inv['RuneAdditionalInfos'].append(info)
                    self.extra.setdefault('RuneAdditionalInfos',[]).append(info)
                for field,values in initialize_special_rune(inv,definition,row['Uid'],ancestor_sections=ancestor_sections).items():
                    if field=='AncestorRuneOptionInfos':
                        # Notification 150 uses full option structs. The login
                        # inventory uses compact Index/Tid/StatValue records.
                        from ancestor_reroll import wire_options
                        values=[dict(RuneUid=v['RuneUid'],Options=wire_options(v['Options'])) for v in values]
                    elif field=='TriggerRuneOptionInfos':
                        values=[dict(RuneUid=v['RuneUid'],RandomOptions=[dict(RandomOptionIndex=o['Index'],
                            RandomOptionValue=dict(Value=o['StatValue'])) for o in v['RandomOptions']]) for v in values]
                    self.extra.setdefault(field,[]).extend(values)
                amount=min(count,stack_limit-row['StackCount']);row['StackCount']+=amount;count-=amount
                (self.created if created else self.updated).append(box(4,dict(row,Tid=tid)))
        elif kind==2:
            inv=self.read('equipment_inventory');data=by_id(table)[tid]
            # A zero-level tutorial gift has no explicit level override. Local
            # creation uses this item's first configured level, never level 0.
            if level==0:level=min(r['Level'] for r in data['Lv'])
            if count>4096 or level not in {r['Level'] for r in data['Lv']}:raise ValueError('Equipment reward level/count outside native range')
            for _ in range(count):
                row=dict(Uid=self.allocate(),Tid=tid,CreateDate=int(time.time()),Level=level,TagStatus=0,WareHouseType=0,Quality=0)
                if initialize_equipment:
                    from equipment_rewards import initialize
                    initialize(self,row,quality_group)
                inv['Equipments'].append(row);self.created.append(box(2,row))
                # Only a newly acquired item earns progress. Roll this weapon
                # against the previous floor; later items see the increased floor.
                from weapon_quality import acquired
                acquired(self,tid)
                if data['CategoryType']==3:
                    info=dict(EquipmentUid=row['Uid'],EnchantLevel=0)
                    self.read('gear_growth')['ReactorInfos'].append(info);self.extra.setdefault('ReactorInfos',[]).append(info)
            if data['CategoryType'] in (1,2) and not any(r['Tid']==tid for r in inv['WeaponProficiencies']):
                info=dict(Tid=tid,Level=1,Exp=0,IsReset=False);inv['WeaponProficiencies'].append(info)
                self.extra.setdefault('WeaponProficiencies',[]).append(info)
            if data['CategoryType'] in (1,2):
                from initial_profile import ensure_owner
                from interaction_cosmetics import initialize_owned_weapon_skins
                ensure_owner(self,2,tid)
                initialize_owned_weapon_skins(self,(tid,))
            return row
        elif kind==7:
            rows=self.read('customize_inventory')['GainItems'];row=next((r for r in rows if r['Tid']==tid),None)
            maximum=by_id('M1CustomizingItemData')[tid]['MaxStackCount']
            if row is None:
                row=dict(Tid=tid,EvolutionIdx=0,EvolutionComplete=0,StackCount=min(count,maximum))
                rows.append(row);self.created.append(box(7,row))
            elif maximum>1:
                old=row['StackCount'];row['StackCount']=min(maximum,old+count)
                if row['StackCount']!=old:self.updated.append(box(7,row))
        elif kind==16:
            from support_items import initialize_vehicle
            initialize_vehicle(self, by_id(table)[tid], level)

    def flush(self,*,notify=True):
        from storage import Store, store_collection_json
        if 'equipment_inventory' in self.values and self.values['equipment_inventory']!=self.original['equipment_inventory']:
            from weapon_progress import highest_weapon_level
            highest_weapon_level(self)
        if getattr(self,'progress_capacity_dirty',False) or self.extra.get('WeaponProficiencies') or any(v['Box']['Type']==5 for v in self.created+self.updated):
            from initial_profile import refresh_progress_capacity
            refresh_progress_capacity(self)
        changed=bool(self.created or self.updated or self.deleted or self.currencies or self.extra)
        if changed:self.read('inventory_revision')['InventoryRevision']+=1
        for key,value in self.values.items():
            if value==self.original[key]:continue
            value=Store._collection_value(self.uid,key,value)
            store_collection_json(self.db, self.uid, key, json.dumps(value, ensure_ascii=False, separators=(',', ':')))
        if not notify:return []  # Offline GM loads a fresh snapshot next login.
        if not changed:return list(self.effect_notices)
        schema=notice_schema();value=project(schema,dict(AccountUId=self.uid,InventoryRevision=self.values['inventory_revision']['InventoryRevision'],Reason=self.reason,
            CreatedItems=self.created,UpdatedItems=self.updated,DeletedItems=self.deleted,Currencies=list(self.currencies.values()),**self.extra))
        return [(150,encode(schema,value))]+list(self.effect_notices)

def supported_quest(q):
    season_xp = int(q['RewardSeasonExp'])
    if q['QuestType'] not in (0,2,3,7,10,11,12,13,14,21,22) or int(q['RewardEigenfactorExp']):return False
    if q['QuestType'] == 2:
        if (q['RewardAdvanced'] or q['RewardCurrencies'] or q['OutgoingMailId'] or
                any(int(q[key]) for key in ('RewardCharacterExp','RewardMasteryExp','RewardSeasonExp'))):
            return False
        if any(r['Item']['Type'] not in (1,2,3,7) for r in q['RewardItems']):
            return False
    if q['RewardAdvanced']:
        from experience_rewards import UnsupportedReward
        from quest_advanced_rewards import reward_rows
        if q['QuestType'] != 14:return False
        try:reward_rows(q['TemplateId'])
        except UnsupportedReward:return False
    if q['OutgoingMailId']:
        from mailbox_actions import narrative_template
        if narrative_template(q) is None:return False
    if season_xp < 0 or (q['QuestType'] == 11) != (season_xp > 0):return False
    for item in q['RewardItems']:
        ref=item['Item']['Reference']
        if item['Item']['Type'] not in (1,2,3,4,7,9,15,16) or not ref or not ref.get('lookup_verified') or ref['TemplateId'] not in by_id(ref['ClassName']):return False
        if item['Amount']<=0:return False
    return all(r['Type'] in by_id('M1CurrencyData') and r['Amount']>=0 for r in q['RewardCurrencies'])

def settle_items(db,uid,q,*,quest_snapshot=None):
    inventory=InventoryTransaction(db,uid,2)
    if q['QuestType'] == 2:
        from challenge_progress import deliver_event_reward
        deliver_event_reward(inventory, q)
        return inventory.flush()
    if q['QuestType'] == 11:
        from experience_rewards import UnsupportedReward
        from instance_completion import grant_season_exp, season_at, season_unlocked
        from protocol import utc_ticks
        season = season_at(utc_ticks())
        if season is None or not any(ref['TemplateId'] == q['TemplateId'] for ref in season['SeasonQuestIdList']):
            raise UnsupportedReward('Quest does not belong to the active season')
        if not season_unlocked(inventory, season, quest_snapshot=quest_snapshot):
            raise UnsupportedReward('Season experience is locked')
        notice = grant_season_exp(inventory, season, int(q['RewardSeasonExp']))
        inventory.effect_notices.append(notice)
    if q['OutgoingMailId']:
        from experience_rewards import UnsupportedReward
        from mailbox_actions import deliver_quest_mail, narrative_template
        template = narrative_template(q)
        if template is None:raise UnsupportedReward('Unsupported quest mail template')
        deliver_quest_mail(inventory, q, template)
    inventory.progress_capacity_dirty=int(q.get("RewardCharacterExp",0))>0
    for row in q['RewardCurrencies']:
        if row['Amount']:inventory.currency(row['Type'],row['Amount'])
    for row in q['RewardItems']:
        kind = row['Item']['Type']
        inventory.grant(kind, row['Item']['Reference']['TemplateId'], row['Amount'], row['Level'],
                        enchant=row['Level'] if kind == 4 else 0)
    if q['RewardAdvanced']:
        from quest_advanced_rewards import grant
        grant(inventory, q['TemplateId'])
    return inventory.flush()
