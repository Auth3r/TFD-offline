"""Inventory-use consumables with atomic consumption and native effect notices."""
import random
from runtime_content import by_id
from interaction_inventory import Reject,consume
from network_expansion import ticks
from consumable_rewards import grant_package, grant_selection, immediate


def apply(tx,proc,req,rng=None,now=None):
    rng=rng or random.SystemRandom();now=ticks() if now is None else now
    count=req['Count'];inventory=tx.read('material_inventory')['Consumables']
    item=next((r for r in inventory if r['Uid']==req['ConsumableUid']),None)
    if not item:raise Reject(5,'Consumable not owned')
    if not 0<count<=9999 or item['Count']<count:raise Reject(5,'Invalid consumable amount')
    tid=item['Tid'];definition=by_id('M1ConsumableItemData')[tid]
    # Older GM profiles stored immediate-use wrappers as ordinary inventory.
    # Redeem those existing wrappers once; new grants still apply immediately.
    if definition['HowToUse']==3 and proc==103:
        if not immediate(tx,tid,count):raise Reject(3,'Immediate consumable has no configured effect')
        consume(tx,tid,count)
        return 1,[]
    if definition['HowToUse']!=2:raise Reject(3,'Item is used by its dedicated gameplay action')
    notices=[];selection=by_id('M1ItemSelectBoxData').get(tid)
    if proc==135:
        if not selection:raise Reject(3,'Item is not a selection box')
        unit=next((u for u in selection['Units'] if u['Index']==req['SelectBoxIndex']),None)
        if not unit or selection['bOpenSingleAtOnce'] and count!=1:raise Reject(3,'Invalid selection box choice')
        grant_selection(tx, selection, unit, count)
    elif selection:raise Reject(3,'Choose a reward before opening this box')
    elif tid in by_id('M1BoostItemData'):
        from boost_effects import activate
        notices.append(activate(tx,tid,count,now))
    elif not grant_package(tx, tid, count, rng):
        if tid not in by_id('M1ExpGrantItemData'):
            raise Reject(3, 'No inventory-use effect for this item')
        # The direct bag shortcut identifies only the selected descendant.
        # Weapon/fellow selection is provided by native procedure 139.
        from interaction_modules import exp
        result=exp(tx,dict(ItemTid=dict(Type=17,TemplateId=0),ResourceInfo=dict(Items=[dict(Tid=dict(Id=tid),Count=count)])))
        return result,getattr(tx,'progress_notices',[])
    consume(tx,tid,count)
    return 1,notices
