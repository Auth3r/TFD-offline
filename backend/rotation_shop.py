"""ETA reference offers transcribed from supplied official-server screenshots.

Only fully visible, locally resolved products are included: 12 invasion,
12 material-exchange and 11 intercept offers. The remaining visible skin bundle
and cropped rows are not recovered. This is a fixed screenshot reference, not a
live-service feed or a complete historical catalog. The same list opens every
Friday 00:00 UTC through Monday 00:00 UTC, with saved weekly purchase limits.
"""
from copy import deepcopy
from functools import lru_cache
from runtime_content import by_id, rows
from interaction_inventory import Reject

ANCHOR_MS=1704412800000 # 2024-01-05 00:00 UTC, Friday.
WEEK_MS=7*86400000
OPEN_SECONDS=3*86400
SCHEDULE_ID=193791001
SHOP_BASE=193791010
PRODUCT_BASE=193810000

# (native item kind, item template, amount, voucher price, weekly limit).
# These values cover the complete visible rows in the member-supplied reference
# screenshots. +2 slots use a native +2 definition once, not a guessed server SKU.
OFFERS=(
    ((3,264015020,1,60,1),(3,261511013,40,15,7),
     (3,261521205,200,6,5),(3,262020204,12,4,5),
     (3,262020203,12,4,5),(3,262020202,36,4,5),
     (3,262020201,72,4,5),(3,261021176,13000,4,5),
     (3,261021175,10000,4,5),(3,262020002,1,3,10),
     (3,262060001,8,3,5),(3,262060003,80,3,5)),
    ((3,264015020,1,60,1),(3,264015002,1,60,1),
     (3,261511013,40,15,5),(3,261521205,200,6,5),
     (3,262020204,12,4,5),(3,262020203,12,4,5),
     (3,262020202,36,4,5),(3,262020201,72,4,5),
     (3,261021176,13000,4,5),(3,261021175,10000,4,5),
     (3,262060001,8,3,5),(3,262060003,80,3,5)),
    ((1,1,300000,2,300),(1,4,30000,2,300),
     (3,261521205,200,6,300),(3,261511012,250,6,300),
     (3,261021176,13000,4,300),(3,261021175,10000,4,300),
     (3,263503006,20,3,90),(3,262060001,8,3,300),
     (3,262060003,80,3,300),(3,263060050,1,150,5),
     (3,263080002,10,10,300)),
)


def item_definition(kind,tid):
    table={1:'M1CurrencyData',3:'M1ConsumableItemData'}.get(kind)
    if table is None:raise ValueError('Unresolved ETA item kind')
    value=by_id(table)[tid]
    if not value['lookup_verified'] or not value['RowName']:
        raise ValueError('Unverified ETA item identity')
    return table,value


@lru_cache(maxsize=1)
def catalog():
    original=by_id('M1ProductData');materials=by_id('M1ConsumableItemData')
    template=original[185000042]
    if template['Type']!=0 or len(template['Items'])!=1:
        raise ValueError('ETA single-item template is unavailable')
    # Reject collisions with real content or the retired P7 eight-week catalog.
    retired={193790001,*range(193790010,193790034)}
    retired.update(193800000+c*1000+i for c,n in enumerate((32,3,3)) for i in range(1,n+1))
    existing=set(original)|set(by_id('M1CommonShopData'))|retired
    existing.update(r['TemplateId'] for r in rows('M1RotationShopScheduleData',False)
                    if type(r.get('TemplateId')) is int)
    identifiers={SCHEDULE_ID,*range(SHOP_BASE,SHOP_BASE+len(OFFERS))}
    identifiers.update(PRODUCT_BASE+c*1000+i for c,offers in enumerate(OFFERS) for i in range(1,len(offers)+1))
    if len(identifiers)!=1+len(OFFERS)+sum(map(len,OFFERS)) or identifiers&existing:
        raise ValueError('ETA reference identifier collision')
    products={};groups=[]
    for category,offers in enumerate(OFFERS):
        ids=[]
        for kind,item_tid,amount,price,limit in offers:
            if any(type(v) is not int or not 0<v<=2147483647 for v in (item_tid,amount,price,limit)):
                raise ValueError('Invalid ETA reference offer')
            table,item=item_definition(kind,item_tid)
            row=deepcopy(template);tid=PRODUCT_BASE+category*1000+len(ids)+1
            coin=263040001+category
            item_definition(3,coin)
            row.update(TemplateId=tid,Type=0,RowName='OfflineETA_'+str(tid),
                PriceType=dict(Type=3,Id=materials[coin]['RowName'],Reference=dict(TemplateId=coin,lookup_verified=True)),
                GroupId='',Page=0,SortId=len(ids),RequiredLevel=0,RequiredPage=0,
                StartTime='0',EndTime='0',BuyableCount=limit,
                ResetType=2,ResetDayOfWeek=5,ResetHour=0,RepeatCount=[],TicketInfos=[],
                bHide=False,bShowLimitedWarning=True,bEnableCountBar=True,
                StringId='None',WarningStringId='None',BGId='None',
                UIData=dict(IconPath=deepcopy(item['UIData']['IconPath']),
                    IconBigPath=deepcopy(item['UIData']['IconBigPath']),
                    DetailImagePath=deepcopy(template['UIData']['DetailImagePath'])),
                DiscountPeriodData=dict(Type=0,StartTime='0',EndTime='0'))
            part=row['Items'][0]
            part.update(Item=dict(Type=kind,Id=item['RowName'],Reference=dict(
                    ClassName=table,RowName=item['RowName'],TemplateId=item_tid,lookup_verified=True)),
                Amount=amount,PriceAmount=price,StringId='None',BGId='None',SortId=0,
                DiscountPriceAmount=0,PeriodicDiscountPriceAmount=0,PlatformType=0,
                RestrictionCountryData=None)
            products[tid]=row;ids.append(tid)
        groups.append(ids)
    shops={}
    for category,ids in enumerate(groups):
        shop_id=SHOP_BASE+category
        shops[shop_id]=dict(TemplateId=shop_id,CategoryType=15+category,
            ShopGroupCategoryId='Rotation'+chr(65+category),ShopType=0,
            Items=[dict(TemplateId=t) for t in ids],Mail=dict(TemplateId=712000031))
    return products,shops,[list(shops)]


def period(stamp):
    ms=(stamp-621355968000000000)//10000
    week=max(0,(ms-ANCHOR_MS)//WEEK_MS)
    return week,0<=ms-(ANCHOR_MS+week*WEEK_MS)<OPEN_SECONDS*1000


def resolve(shop_id,product_id,stamp):
    products,shops,rotations=catalog()
    if shop_id not in shops and product_id not in products:return None
    week,opened=period(stamp)
    if not opened:raise Reject(17,'ETA-0 is outside its scheduled opening hours')
    if shop_id not in rotations[week%len(rotations)]:raise Reject(17,'ETA-0 shop belongs to another rotation')
    return shops.get(shop_id),products.get(product_id)


def bridge_catalog():
    products,shops,rotations=catalog()
    return dict(anchor_ms=ANCHOR_MS,week_ms=WEEK_MS,open_seconds=OPEN_SECONDS,
        schedule_id=SCHEDULE_ID,products=list(products.values()),shops=list(shops.values()),rotations=rotations)
