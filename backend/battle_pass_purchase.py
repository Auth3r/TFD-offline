"""Atomic local battle-pass purchases using the captured season configuration."""
from inventory_transactions import InsufficientBalance
from runtime_content import by_id
from network_expansion import period_active
from equipment_decompose import Rejected


def spend(tx,resource,amount):
    ref=resource.get('Reference') if resource else None
    if not ref or resource['Type']!=1 or ref['TemplateId'] not in by_id('M1CurrencyData'):
        raise Rejected(7,'Unsupported purchase currency')
    if type(amount) is not int or amount<=0:raise Rejected(5,'Invalid purchase price')
    tid=ref['TemplateId']
    try:
        tx.currency(tid, -amount)
    except InsufficientBalance as exc:
        raise Rejected(6, 'Insufficient purchase currency') from exc


def purchase(tx,proc,request,now):
    from observed_rpc import battle_pass
    tid=request['BattlePassTid' if proc in (2103,2111) else 'BattlePassId']['Id']
    data=by_id('M1BattlePassData').get(tid)
    if not data:raise Rejected(2,'Unknown battle-pass season')
    if not period_active(data['PeriodAdminData'],now):
        raise Rejected(14 if data.get('AdjustmentTimeData') and period_active(data['AdjustmentTimeData'],now) else 2,'Inactive battle-pass season')
    battle_pass(tx,now)
    state=next(v for v in tx.read('battle_pass_seasons')['Bundles'] if v['BattlePassId']['Id']==tid)
    if proc in (2103,2111):
        grade=1 if proc==2103 else 2
        if state['PremiumGrade']>=grade:raise Rejected(3,'Pass grade already owned')
        offers={v['PremiumGrade']:v for v in data['PremiumInfo']}
        # PremiumInfo prices are incremental tiers. Upgrading an owned Premium
        # pays only Ultimate's increment; direct Ultimate also includes Premium.
        for target in range(state['PremiumGrade']+1,grade+1):
            offer=offers.get(target)
            if offer is None:raise Rejected(5,'Pass grade unavailable for this season')
            spend(tx,offer['Cost']['Resource'],offer['Cost']['Amount'])
            for reward in offer['PremiumRewardItemList']:
                item=reward['RewardItem'];ref=item.get('Reference')
                if not ref or not ref.get('lookup_verified'):raise Rejected(5,'Missing premium reward')
                tx.grant(item['Type'],ref['TemplateId'],reward['Count'],reward['Level'])
        state['PremiumGrade']=grade
        from battle_pass_benefits import sync_slots
        sync_slots(tx,now)
        if request['BundleBuy']:
            return purchase(tx,2104,dict(BattlePassId=dict(Id=tid),BundleBuy=True,Count=0),now)
        return []
    bundle=request['BundleBuy']
    if bundle and state['LevelUpgrade']:raise Rejected(9,'Level bundle already purchased')
    count=data['BundleUnitCount'] if bundle else request['Count']
    if type(count) is not int or count<=0:raise Rejected(5,'Invalid level quantity')
    from battle_pass_rewards import level_notice, levels, ordinary_level_cap, total_exp
    level_rows = levels(tid)
    by_level = {row['Level']: row for row in level_rows}
    # Premium-exclusive bonus levels are earned after the ordinary reward track;
    # they must not extend the paid level-purchase range.
    ceiling = ordinary_level_cap(level_rows)
    before=state['Level'];after=before+count
    if before>=ceiling:raise Rejected(11,'Purchase track already complete')
    if after>ceiling or before not in by_level or after not in by_level:raise Rejected(8,'Purchased levels exceed the track')
    price=data['LevelUpResourceAmount']*count
    if bundle:
        discount=data['BundleDiscountRate']
        if not 0<=discount<=10000:raise Rejected(5,'Invalid bundle discount')
        price=(price*(10000-discount)+9999)//10000
    spend(tx,data['LevelUpResource'],price)
    previous_exp=total_exp(state)
    state['Level']=after
    state['RewardMaxLevel']=max(state['RewardMaxLevel'],after)
    state['Exp']=previous_exp+by_level[after]['TotalRequiredExp']-by_level[before]['TotalRequiredExp']
    if bundle:state['LevelUpgrade']=True
    return [level_notice(tx.uid, state, reason=1)]
