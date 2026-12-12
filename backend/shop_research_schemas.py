"""Exact-build shop/research snapshot layouts, separate from purchase/crafting rules."""

SHOP_PURCHASE=[('ProductTid','i32'),('BuyCount','i32'),('BuyDate','ticks')]
SHOP_PURCHASES=[('DataList',('array',SHOP_PURCHASE))]
SHOP_RESTRICTION=[('ProductionTid','i32')]
SHOP_RESTRICTIONS=[('ShopRestrictionInfoList',('array',SHOP_RESTRICTION))]
RESEARCH_JOB=[('TemplateId','raw32'),('RemainTicks','i64'),('ResearchStatus','u8'),
              ('RepeatCount','i32'),('RemainAccelerationTime','i32')]
RESEARCH_STATUS=[('AccountUid','i64'),('ResearchDataTypeList',('array',RESEARCH_JOB))]
RESEARCH_TEMPLATE=[('Id','raw32')]
RESEARCH_BOOKMARKS=[('AccountUid','i64'),('ResearchTemplateIdList',('array',RESEARCH_TEMPLATE))]
ACTIVE_EVENT_RESEARCH_INFO=[('ResearchTid',[('Id','raw32')]),('CompleteCount','i32'),
                            ('IsUserTypeMatched','bool'),('ScheduleTid',[('Id','raw32')])]
ACTIVE_EVENT_RESEARCH_LIST=[('Infos',('array',ACTIVE_EVENT_RESEARCH_INFO))]

SHOP_RESEARCH_COLLECTIONS={
    604:('shop_purchases',SHOP_PURCHASES),
    608:('shop_restrictions',SHOP_RESTRICTIONS),
    701:('research_status',RESEARCH_STATUS),
    710:('research_bookmarks',RESEARCH_BOOKMARKS),
}
RESEARCH_ACCOUNT_COLLECTIONS={'research_status','research_bookmarks'}

def validate_shop_research(account_uid,key,value):
    if key in RESEARCH_ACCOUNT_COLLECTIONS and value['AccountUid']!=account_uid:
        raise ValueError('Research snapshot belongs to another account')
    if key=='shop_purchases':
        rows=value['DataList'];ids=[r['ProductTid'] for r in rows]
        if any(r['ProductTid']<=0 or r['BuyCount']<0 or r['BuyDate']<0 for r in rows):
            raise ValueError('Invalid shop purchase record')
    elif key=='shop_restrictions':
        ids=[r['ProductionTid'] for r in value['ShopRestrictionInfoList']]
    elif key=='research_bookmarks':
        ids=[r['Id'] for r in value['ResearchTemplateIdList']]
    elif key=='research_status':
        rows=value['ResearchDataTypeList'];ids=[r['TemplateId'] for r in rows]
        if any(r['ResearchStatus'] not in (0,1,2,3) or r['RemainTicks']<0 or
               r['RepeatCount']<0 or r['RemainAccelerationTime']<0 for r in rows):
            raise ValueError('Invalid research status record')
    else:return
    if len(ids)!=len(set(ids)) or any(tid<=0 for tid in ids):
        raise ValueError('Duplicate or invalid template identifier')
