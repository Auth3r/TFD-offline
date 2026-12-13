"""Paid acquisition guards, also applied to contents of immediate bundles."""
from interaction_inventory import Reject
from runtime_content import by_id
from inventory_transactions import currency_stack_limit


PERMANENT_COLLECTIONS = {
    8: ('title_inventory', 'GainTitles', 'Id'),
    9: ('material_inventory', 'RecordInfos', 'Tid'),
    12: ('support_inventory', 'FellowInfos', 'Tid'),
    13: ('medal_inventory', 'MedalInfos', 'Tid'),
    16: ('support_inventory', 'Vehicles', 'Tid'),
}


def owns_permanent(tx,kind,tid):
    """Only permanent bundle parts receive the native ownership discount."""
    if kind==5:
        return bool(tx.db.execute('SELECT 1 FROM characters WHERE account_uid=? AND template_id=?',(tx.uid,tid)).fetchone())
    if kind==7:
        definition=by_id('M1CustomizingItemData').get(tid)
        return bool(definition and definition['MaxStackCount']==1 and
            any(r['Tid']==tid and r['StackCount']>0 for r in tx.read('customize_inventory')['GainItems']))
    if kind==15:
        definition=by_id('M1CollectibleItemData').get(tid)
        return bool(definition and definition['MaxCapacity']==1 and
            any(r['Tid']==tid for r in tx.read('material_inventory')['Collectibles']))
    if kind not in PERMANENT_COLLECTIONS:return False
    collection,key,field=PERMANENT_COLLECTIONS[kind]
    return any(r[field]==tid for r in tx.read(collection)[key])


def coupon_cost(tx,uid_box,shop,price,cost,count,now,ticket):
    if not uid_box['Type'] and not uid_box['Uid']:return cost
    if uid_box['Type']!=3 or count!=1 or ticket:raise Reject(3,'Invalid coupon purchase')
    coupon=next((r for r in tx.read('material_inventory')['Consumables'] if r['Uid']==uid_box['Uid'] and r['Count']>0),None)
    data=by_id('M1ShopCouponData').get(coupon['Tid']) if coupon else None
    if not data:raise Reject(3,'Coupon is not owned')
    if int(data['EndTime']) and now>=int(data['EndTime']):raise Reject(17,'Coupon expired')
    discount=data['DiscountItem']
    if (not price.get('Reference') or not discount.get('Reference') or price['Type']!=discount['Type'] or
        price['Reference']['TemplateId']!=discount['Reference']['TemplateId'] or
        shop['ShopGroupCategoryId'] not in data['ShopGroupCategoryList']):raise Reject(17,'Coupon does not apply to this product')
    if cost<data['DiscountThreshold'] or data['DiscountPrice']<=0:raise Reject(17,'Coupon purchase threshold is not met')
    from interaction_inventory import consume
    consume(tx,coupon['Tid'],1)
    return max(0,cost-data['DiscountPrice'])


def check_purchase_reward(tx,kind,tid,count):
    if kind==1:
        definition=by_id('M1CurrencyData').get(tid)
        if definition is None:raise Reject(3,'Unknown purchase currency reward')
        if tx.currency_balance(tid)+count>currency_stack_limit(definition):
            raise Reject(4,'Purchase currency reward would exceed its capacity')
    elif kind==2:
        if not tx.equipment_fits(count):
            raise Reject(4,'Equipment inventory is full')
    elif kind==5:
        if count!=1:raise Reject(17,'A descendant can only be purchased once')
        owned=tx.db.execute('SELECT template_id FROM characters WHERE account_uid=?',(tx.uid,)).fetchall()
        if any(r[0]==tid for r in owned):raise Reject(17,'Descendant already owned')
        from session_inventory import slot_record
        if len(owned)>=slot_record(tx,3)['MaxCount']:raise Reject(4,'Descendant slots are full')
    elif kind==7:
        definition=by_id('M1CustomizingItemData').get(tid)
        if definition is None:raise Reject(3,'Unknown cosmetic')
        if tx.cosmetic_count(tid)+count>definition['MaxStackCount']:raise Reject(17,'Cosmetic already owned or stack limit exceeded')
    elif kind==15:
        definition=by_id('M1CollectibleItemData').get(tid)
        if definition is None:raise Reject(3,'Unknown collectible')
        owned=sum(1 for r in tx.read('material_inventory')['Collectibles'] if r['Tid']==tid)
        if owned+count>definition['MaxCapacity']:raise Reject(17,'Collectible already owned or capacity limit exceeded')
    elif kind in PERMANENT_COLLECTIONS:
        if count!=1 or owns_permanent(tx,kind,tid):
            raise Reject(17,'Permanent item already owned or invalid purchase count')
