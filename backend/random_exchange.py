"""Random exchange shop: checked costs, limits and fully initialized rewards."""
from copy import deepcopy
from runtime_content import by_id
from consumable_rewards import package_choices, grant_package_entry
from interaction_inventory import Reject
from ancestor_reroll import payment
from session_inventory import purchase_period
from network_expansion import ticks

def buy(tx,req,rng,now=None):
    now=ticks() if now is None else now;t=req['RandomShopTid']['Id'];count=req['Count']
    shop=by_id('M1RandomShopData').get(t)
    if not shop or shop['bHide'] or not 1<=count<=100:raise Reject(2,'Unknown exchange or invalid count')
    if int(shop['StartTime'])>now or int(shop['EndTime']) and now>=int(shop['EndTime']):raise Reject(2,'Exchange is outside its opening period')
    history=tx.read('random_shop_purchases')['DataList'];saved=next((r for r in history if r['ProductTid']==t),None)
    previous=saved['BuyCount'] if saved and purchase_period(shop,saved['BuyDate'])==purchase_period(shop,now) else 0
    if shop['BuyableCount'] and previous+count>shop['BuyableCount']:raise Reject(9,'Exchange limit reached')
    choices=package_choices(shop['PackageGroupId'])
    if not choices:raise Reject(2,'Exchange has no reward pool')
    costs=deepcopy(shop['RequiredItems'])
    for c in costs:c['Amount']=str(int(c['Amount'])*count)
    payment(tx,costs);items=[];quality=(shop.get('T4WeaponQualityGroup') or {}).get('TemplateId')
    weights = [row['Ratio'] for row in choices]
    for _ in range(count):
        part=rng.choices(choices,weights=weights,k=1)[0]
        items.append(grant_package_entry(tx, part, rng, quality_group=quality))
    if saved is None:saved=dict(ProductTid=t,BuyCount=0,BuyDate=0);history.append(saved)
    saved.update(BuyCount=previous+count,BuyDate=now)
    return dict(reason=1,items=items,BuyCount=saved['BuyCount'])
