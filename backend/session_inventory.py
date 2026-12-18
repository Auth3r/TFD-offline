"""Warehouse transfers and ordinary local-shop purchases from the captured catalog."""
from collections import Counter
from datetime import datetime,timedelta,timezone
from interaction_inventory import Reject,singleton,consume
from runtime_content import by_id
from item_box_schemas import box
from network_expansion import ticks
from session_rpc_schemas import schema
from wire_schemas import encode


def shop_visibility_config():
    """Share ordinary-shop membership and UTC windows with the native UI shim.

    This grants no items and changes no sale windows, prices, country rules or
    purchase checks. Rotation shops keep their separate, disabled native scope.
    """
    import hashlib,json
    from build_info import TARGET_CLIENT_REVISION,TARGET_CLIENT_SHA256,CATALOG_SHA256
    from local_settings import SHOP_COUNTRY_CODE
    products=by_id('M1ProductData');pairs=[];seen=set();windows={};excluded_recharge_count=0;slot_bundles=[]
    slot_items=by_id('M1SlotExpansionItemData');balance=singleton('M1BalanceData')
    character_slot_limit=balance['BaseCharacterSlot']+balance['CharacterIncrementSlotByCash']

    def number(value,maximum):
        if type(value) is not int and not (isinstance(value,str) and value.isascii() and value.isdecimal()):
            raise ValueError('Invalid ordinary shop catalog integer')
        value=int(value)
        if not 0<=value<=maximum:raise ValueError('Ordinary shop catalog integer out of range')
        return value

    for shop_id,shop in sorted(by_id('M1CommonShopData').items()):
        if shop['ShopType']!=1:continue
        shop_id=number(shop_id,2147483647)
        if not shop_id:raise ValueError('Invalid ordinary shop identifier')
        for reference in shop['Items']:
            tid=number(reference['TemplateId'],2147483647)
            if not tid or tid not in products:raise ValueError('Unresolved ordinary shop product')
            if 103400001<=tid<=103400006:
                excluded_recharge_count+=1;continue
            product=products[tid]
            start=number(product['StartTime'],9223372036854775807)
            end=number(product['EndTime'],9223372036854775807)
            key=(shop_id,tid);window=(start,end)
            if key in seen or (end and end<=start):raise ValueError('Duplicate ordinary shop product or invalid sale window')
            if tid in windows and windows[tid]!=window:raise ValueError('Conflicting ordinary shop product window')
            seen.add(key);windows[tid]=window;pairs.append([shop_id,tid,str(start),str(end)])
            if product['Type']==2:
                characters=[];gift_slots=0;other_count=0
                for part in product['Items']:
                    ref=part['Item'];link=ref.get('Reference');amount=part['Amount']
                    if not link or not link.get('lookup_verified') or type(amount) is not int or amount<=0:break
                    kind,template=ref['Type'],link['TemplateId']
                    expansion=slot_items.get(template) if kind==3 else None
                    if kind==5:
                        if amount!=1 or template in characters:break
                        characters.append(template)
                    elif expansion and expansion['HowToUse']==3 and expansion['SlotExpansionType']==2:
                        gift_slots+=expansion['ExpansionCount']*amount
                    else:other_count+=amount
                else:
                    if characters and gift_slots>0 and other_count>0:
                        slot_bundles.append([shop_id,tid,sorted(characters),gift_slots,other_count])
    if not 0<len(pairs)<=10000:raise ValueError('Invalid ordinary shop visibility catalog size')
    pairs.sort();slot_bundles.sort()
    raw=json.dumps(pairs,separators=(',',':'),ensure_ascii=True).encode('ascii')
    return dict(enabled=True,protocol_revision=int(TARGET_CLIENT_REVISION),client_sha256=TARGET_CLIENT_SHA256,
        pairs=pairs,catalog_sha256=hashlib.sha256(raw).hexdigest(),
        catalog_source='M1CommonShopData/M1ProductData',catalog_source_sha256=CATALOG_SHA256,
        character_slot_bundles=slot_bundles,character_slot_limit=character_slot_limit,
        country_code=SHOP_COUNTRY_CODE.upper(),policy_source='session_inventory.purchases/local_settings',
        utc_sale_window=True,excluded_recharge_count=excluded_recharge_count)


def slot_record(tx,inventory_type):
    values=tx.read('inventory_slots')['DataList']
    row=next((v for v in values if v['InventoryType']==inventory_type),None)
    if row is None:
        fields={1:'EquipInventorySlot',2:'WareHouseSlot',6:'PresetSlot',8:'AncestorRuneInventorySlot',9:'TradeNFTFStorageSlot'}
        rank=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()
        base=(by_id('M1MasteryLevelData')[rank[0]][fields[inventory_type]] if inventory_type in fields
              else singleton('M1BalanceData')['BaseCharacterSlot'])
        row=dict(AccountUid=tx.uid,InventoryType=inventory_type,MaxCount=base,ExpandCountByBattlePass=0,ExpandSlotItem=False);values.append(row)
    return row

def warehouse(tx,proc,req):
    wanted=req['ItemUidBoxesInfo']['ItemBoxList']
    if not wanted or len(wanted)>4096:raise Reject(3,'Empty or oversized warehouse transfer')
    if any(v['Type']!=2 for v in wanted):raise Reject(3,'Warehouse target is not equipment')
    ids=[v['Uid'] for v in wanted]
    if len(ids)!=len(set(ids)):raise Reject(3,'Duplicate warehouse item')
    inv=tx.read('equipment_inventory');lookup={v['Uid']:v for v in inv['Equipments']}
    if any(i not in lookup for i in ids):raise Reject(3,'Warehouse item not owned')
    dest=1 if proc==115 else 0
    changed=[lookup[i] for i in ids if lookup[i]['WareHouseType']!=dest]
    if any(v['WareHouseType'] not in (0,1) for v in changed):raise Reject(3,'Invalid warehouse source')
    worn={v['EquipmentUid'] for v in inv['WearingList']}
    if dest and any(v['Uid'] in worn for v in changed):raise Reject(18,'Equipped items cannot be stored')
    inventory_type=2 if dest else 1
    slots=slot_record(tx,inventory_type)
    if changed and sum(v['WareHouseType']==dest for v in inv['Equipments'])+len(changed)>slots['MaxCount']:
        raise Reject(4,'Destination inventory is full')
    for row in changed:
        row['WareHouseType']=dest;tx.updated.append(box(2,row))
    return 1

def expand_slot(tx,definition,count,*,saturate_gift=False):
    kind=definition['SlotExpansionType'];rules=singleton('M1BalanceData')
    mapping={1:(1,'EquipInventorySlot','EquipInventoryIncrementSlotByCash'),
             2:(3,None,'CharacterIncrementSlotByCash'),
             4:(2,'WareHouseSlot','WareHouseIncrementSlotByCash'),
             5:(6,'PresetSlot','PresetIncrementSlotByCash'),
             6:(9,'TradeNFTFStorageSlot','TradeNFTFStorageIncrementSlotByCash')}
    if kind not in mapping:raise Reject(3,'Unknown slot expansion type')
    inventory_type,mastery_field,extra=mapping[kind]
    rank=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()
    base=by_id('M1MasteryLevelData')[rank[0]][mastery_field] if mastery_field else rules['BaseCharacterSlot']
    row=slot_record(tx,inventory_type)
    maximum=base+rules[extra]+row.get('ExpandCountByBattlePass',0)
    if saturate_gift and kind==2:maximum=base+rules[extra]
    target=row['MaxCount']+definition['ExpansionCount']*count
    if target>maximum:
        if not saturate_gift or kind!=2:raise Reject(17,'Inventory expansion limit reached')
        target=maximum
    if saturate_gift and kind==2 and target<=row['MaxCount']:return None
    row.update(MaxCount=target,ExpandSlotItem=True)
    # Native 117 and notification 155 share serializer 144dfe8b0.
    return (155,encode(schema('M1InventorySlotCount'),row))


def purchase_period(product,stamp):
    # EM1ShopResetType: none, daily, weekly, monthly. ResetDayOfWeek uses
    # Unreal's Sunday=0 enum; counters follow the catalog's UTC reset hour.
    kind=product['ResetType']
    if kind==0:return None
    when=datetime(1,1,1,tzinfo=timezone.utc)+timedelta(microseconds=stamp//10)-timedelta(hours=product['ResetHour'])
    if kind==1:return when.date().isoformat()
    if kind==2:return (when.date()-timedelta(days=((when.weekday()+1)%7-product['ResetDayOfWeek'])%7)).isoformat()
    if kind==3:return (when.year,when.month)
    raise Reject(17,'Product rotation period is not configured')


def discount_active(period,now):
    # EM1ProductDiscountType: None=0, Period=1, Permanent=2.
    return period['Type']==2 or period['Type']==1 and int(period['StartTime'])<=now<int(period['EndTime'])

def purchases(tx,req,now=None):
    now=ticks() if now is None else now;requests=req['Bundle']['DataList']
    if not requests or len(requests)>100:raise Reject(3,'Invalid purchase bundle size')
    result=[];notices=[];products=by_id('M1ProductData');shops=by_id('M1CommonShopData')
    owned=tx.read('shop_purchases')['DataList']
    for item in requests:
        shop_id=item['ShopTemplateId']['Id'];tid=item['ProductTid']['Id'];count=item['Count']
        shop=shops.get(shop_id);product=products.get(tid);additional=item['AdditionalData']
        from rotation_shop import resolve as rotation_product
        rotation=rotation_product(shop_id,tid,now)
        if rotation is not None:shop,product=rotation
        if not shop or not product or tid not in {r['TemplateId'] for r in shop['Items']}:raise Reject(3,'Product does not belong to this shop')
        if not 1<=count<=9999:raise Reject(3,'Invalid purchase count')
        ticket=additional['TicketDataId']['Id']
        if ticket and ticket not in {r['TemplateId'] for r in product.get('TicketInfos',[])}:
            raise Reject(3,'Ticket is not valid for this product')
        selections={}
        for choice in additional['SelectorData']:
            selected=choice['SelectorTid']['Id']
            if selected in selections:raise Reject(3,'Duplicate product selector')
            selections[selected]=choice['Index']
        if (int(product['StartTime']) and now<int(product['StartTime'])) or (int(product['EndTime']) and now>=int(product['EndTime'])):
            raise Reject(17,'Product is outside its sale period')
        history=next((v for v in owned if v['ProductTid']==tid),None)
        previous=(history['BuyCount'] if history and purchase_period(product,history['BuyDate'])==purchase_period(product,now) else 0)
        if product['BuyableCount'] and previous+count>product['BuyableCount']:raise Reject(17,'Product purchase limit reached')
        if any(v['ProductionTid']==tid for v in tx.read('shop_restrictions')['ShopRestrictionInfoList']):raise Reject(17,'Product is restricted')
        from shop_progression import check
        check(tx,shop,product,owned,now)
        price=product['PriceType'];cost=0;awards=Counter();selected_rewards=[]
        from shop_rewards import owns_permanent,coupon_cost
        if not product['Items']:raise Reject(3,'Product has no configured items')
        for part in product['Items']:
            ref=part['Item']
            # Native bundle pricing excludes permanently owned parts. Consumable
            # quantities and repeatable paints keep their configured price.
            if product['Type']==2 and ref.get('Reference') and owns_permanent(tx,ref['Type'],ref['Reference']['TemplateId']):continue
            if part['PlatformType']:raise Reject(17,'Product platform restriction')
            restriction=part['RestrictionCountryData']
            if restriction:
                from local_settings import SHOP_COUNTRY_CODE
                rule=by_id('M1RestrictionCountryData').get(restriction['TemplateId'])
                if rule is None:raise Reject(17,'Product country restriction is unavailable')
                if SHOP_COUNTRY_CODE.upper() in rule['CountryCodeList']:raise Reject(17,'Product country restriction')
            part_price=part['PriceAmount']
            if part_price<0:raise Reject(3,'Invalid product price')
            discount=part['DiscountPriceAmount'] if part['DiscountPriceAmount']>0 else 0
            if part['PeriodicDiscountPriceAmount']>0 and discount_active(product['DiscountPeriodData'],now):discount=part['PeriodicDiscountPriceAmount']
            if discount<0 or discount>part_price:raise Reject(3,'Invalid product price')
            unit=part_price-discount
            cost+=unit*count;ref=part['Item'];amount=part['Amount']*count
            if not ref.get('Reference') or amount<=0:raise Reject(3,'Invalid product reward')
            kind,template=ref['Type'],ref['Reference']['TemplateId']
            if kind==10:
                # The local account stores the public currency total; resolve
                # paid/free internal denominations through the captured catalog.
                currencies=[t for t,d in by_id('M1CurrencyData').items() if any(r['TemplateId']==template for r in d['InternalCurrencyList'])]
                if len(currencies)!=1:raise Reject(3,'Unresolved internal purchase currency')
                kind,template=1,currencies[0]
            awards[kind,template]+=amount
        if not awards:raise Reject(17,'All product contents are already owned')
        for template,index in selections.items():
            amount=awards.pop((3,template),0);data=by_id('M1ItemSelectBoxData').get(template)
            unit=next((v for v in data['Units'] if v['Index']==index),None) if data else None
            if not amount or not unit or data['bOpenSingleAtOnce'] and amount!=1:raise Reject(3,'Invalid product selection')
            selected_rewards.append((data,unit,amount))
        cost=coupon_cost(tx,additional['ShopCouponUidBox'],shop,price,cost,count,now,ticket)
        if ticket:
            # Product.TicketInfos defines full-product redemption: one ticket
            # per unit. Consume and initialize the descendant in this transaction;
            # any ownership/slot/grant failure rolls back both operations.
            consume(tx,ticket,count)
        elif cost:
            if price['Type']==1:
                currency=price['Reference']['TemplateId']
                balance=tx.currency_balance(currency, missing=None)
                if balance is None or balance<cost:raise Reject(5,'Insufficient purchase currency')
                tx.currency(currency,-cost)
            elif price['Type']==3:consume(tx,price['Reference']['TemplateId'],cost)
            else:raise Reject(3,'Unsupported purchase payment type')
        expansions={t:by_id('M1SlotExpansionItemData')[t] for k,t in awards
            if k==3 and t in by_id('M1SlotExpansionItemData') and by_id('M1SlotExpansionItemData')[t]['HowToUse']==3}
        # A descendant bundle includes its new slot. Apply that slot before
        # checking the character capacity; the transaction still rolls back all.
        # An effective mixed bundle may include character slots that are no
        # longer useful. Keep its price and other rewards, without exceeding
        # the ordinary expansion cap or treating a pure slot purchase as a gift.
        mixed_gift=product['Type']==2 and bool(selected_rewards or any(
            not (kind==3 and template in expansions) for kind,template in awards))
        for template,expansion in expansions.items():
            gifted=mixed_gift and expansion['SlotExpansionType']==2
            before=slot_record(tx,3)['MaxCount'] if gifted else None
            amount=awards[3,template]
            notice=expand_slot(tx,expansion,amount,saturate_gift=gifted)
            if notice is not None:notices.append(notice)
            if gifted:
                applied=slot_record(tx,3)['MaxCount']-before
                # The slot notice carries the exact final capacity. The item
                # receipt can represent only whole expansion-item units.
                delivered=min(amount,applied//expansion['ExpansionCount'])
                if delivered:awards[3,template]=delivered
                else:awards.pop((3,template),None)
        for (kind,template),amount in awards.items():
            if not (kind==3 and template in expansions):
                if kind not in (1,2,3,4,5,7,8,9,12,13,15,16):raise Reject(3,'Product reward requires a different acquisition operation')
                tx.shop_purchase=True
                try:
                    tx.grant(kind,template,amount)
                except Reject:
                    raise
                except (ValueError,KeyError) as error:
                    raise Reject(3,'Product reward could not be initialized: '+str(error)) from error
                finally:
                    tx.shop_purchase=False
        for data,unit,amount in selected_rewards:
            from consumable_rewards import grant_selection
            tx.shop_purchase=True
            try:
                awards.update(grant_selection(tx, data, unit, amount))
            finally:tx.shop_purchase=False
        if history is None:history=dict(ProductTid=tid,BuyCount=0,BuyDate=now);owned.append(history)
        history.update(BuyCount=previous+count,BuyDate=now)
        result.append(dict(AccountUid=tx.uid,ShopId=dict(Id=shop_id),ProductId=dict(Id=tid),Result=1,
            BuyTime=now,BuyCount=count,AcquireList=[dict(ItemTid=dict(Type=k,TemplateId=t),Count=c) for (k,t),c in awards.items()]))
    return dict(BuyInfoList=result),notices
