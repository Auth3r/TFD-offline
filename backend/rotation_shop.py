"""ETA-0's explicit offline catalog; not a copy of the live service's offers.

The client ships empty schedule rows. This catalog is shared by the native
display and the transactional purchase handler. Fridays 00:00 UTC through
Mondays 00:00 UTC; eight weekly rotations, with saved weekly purchase limits.
"""
from copy import deepcopy
from functools import lru_cache
from runtime_content import by_id
from interaction_inventory import Reject

ANCHOR_MS=1704412800000 # 2024-01-05 00:00 UTC, Friday.
WEEK_MS=7*86400000
OPEN_SECONDS=3*86400
SCHEDULE_ID=193790001
SHOP_BASE=193790010
PRODUCT_BASE=193800000


@lru_cache(maxsize=1)
def catalog():
    original=by_id('M1ProductData');materials=by_id('M1ConsumableItemData')
    blueprints=[]
    for tid,row in sorted(original.items()):
        if len(row['Items'])!=1:continue
        item=row['Items'][0]['Item'];ref=item.get('Reference')
        data=materials.get(ref['TemplateId']) if ref and item['Type']==3 else None
        if data and data['RowName'].startswith('Research_Weapon_') and data['DecomposeRewards']:
            if data['TemplateId'] not in {original[t]['Items'][0]['Item']['Reference']['TemplateId'] for t in blueprints}:
                blueprints.append(tid)
        if len(blueprints)==32:break
    # Existing material products provide their validated icons and item names.
    source_groups=[blueprints,[185000042,185000043,185000044],
                   [185000088,185000091,185000087]]
    products={};groups=[]
    for category,sources in enumerate(source_groups):
        ids=[]
        for source in sources:
            row=deepcopy(original[source]);tid=PRODUCT_BASE+category*1000+len(ids)+1
            coin=263040001+category
            row.update(TemplateId=tid,Type=0,RowName='OfflineETA_'+str(tid),
                PriceType=dict(Type=3,Id=materials[coin]['RowName'],Reference=dict(TemplateId=coin,lookup_verified=True)),
                GroupId='',Page=0,SortId=len(ids),RequiredLevel=0,RequiredPage=0,
                StartTime='0',EndTime='0',BuyableCount=2 if category==0 else 5,
                ResetType=2,ResetDayOfWeek=5,ResetHour=0,RepeatCount=[],TicketInfos=[],
                bHide=False,bShowLimitedWarning=True,bEnableCountBar=True,
                DiscountPeriodData=dict(Type=0,StartTime='0',EndTime='0'))
            part=row['Items'][0]
            part.update(Amount=1,PriceAmount=30 if category==0 else 100,
                DiscountPriceAmount=0,PeriodicDiscountPriceAmount=0,PlatformType=0,
                RestrictionCountryData=None)
            products[tid]=row;ids.append(tid)
        groups.append(ids)
    shops={};rotations=[]
    for week in range(8):
        week_shops=[]
        for category,ids in enumerate(groups):
            selected=ids[week*4:week*4+4] if category==0 else ids
            shop_id=SHOP_BASE+week*3+category
            shops[shop_id]=dict(TemplateId=shop_id,CategoryType=15+category,
                ShopGroupCategoryId='Rotation'+chr(65+category),ShopType=0,
                Items=[dict(TemplateId=t) for t in selected],Mail=dict(TemplateId=712000031))
            week_shops.append(shop_id)
        rotations.append(week_shops)
    return products,shops,rotations


def period(stamp):
    ms=(stamp-621355968000000000)//10000
    week=max(0,(ms-ANCHOR_MS)//WEEK_MS)
    return week,0<=ms-(ANCHOR_MS+week*WEEK_MS)<OPEN_SECONDS*1000


def resolve(shop_id,product_id,stamp):
    products,shops,rotations=catalog()
    if shop_id not in shops and product_id not in products:return None
    week,opened=period(stamp)
    if not opened:raise Reject(17,'ETA-0 is outside its scheduled opening hours')
    if shop_id not in rotations[week%8]:raise Reject(17,'ETA-0 shop belongs to another rotation')
    return shops.get(shop_id),products.get(product_id)


def bridge_catalog():
    products,shops,rotations=catalog()
    return dict(anchor_ms=ANCHOR_MS,week_ms=WEEK_MS,open_seconds=OPEN_SECONDS,
        schedule_id=SCHEDULE_ID,products=list(products.values()),shops=list(shops.values()),rotations=rotations)
