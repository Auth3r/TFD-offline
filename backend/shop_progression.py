"""Battle-pass shop eligibility, evaluated against saved level and purchases."""
from runtime_content import by_id
from interaction_inventory import Reject
from network_expansion import period_active


def check(tx,shop,product,owned,now):
    matches=[(b,d) for b in by_id('M1BattlePassData').values() for d in b['DetailList']
             if d['ShopData']['TemplateId']==shop['TemplateId']]
    definition=by_id('M1BattlePassProductData').get(product['TemplateId'])
    if not matches:
        if product['RequiredLevel'] or product['RequiredPage'] or definition:
            raise Reject(17,'Product has no configured progression owner')
        return
    active=[b for b,d in matches if period_active(b['PeriodAdminData'],now)]
    if len(active)!=1:raise Reject(17,'Battle pass is outside its season')
    from observed_rpc import battle_pass
    state=next(b for b in battle_pass(tx,now)['Bundles'] if b['BattlePassId']['Id']==active[0]['TemplateId'])
    if state['Level']<product['RequiredLevel']:raise Reject(17,'Battle pass level requirement is not met')
    if definition and definition['Premium'] and not state['PremiumGrade']:raise Reject(17,'Premium battle pass reward is not unlocked')
    if product['RequiredPage']:
        products=by_id('M1ProductData');history={h['ProductTid']:h['BuyCount'] for h in owned}
        required=[products[p['TemplateId']] for p in shop['Items'] if p['TemplateId']!=product['TemplateId']
                  and products[p['TemplateId']]['Page']==product['RequiredPage'] and not products[p['TemplateId']]['RequiredPage']]
        if not required or any(history.get(p['TemplateId'],0)<max(1,p['BuyableCount']) for p in required):
            raise Reject(17,'Other rewards on the required page have not been claimed')
