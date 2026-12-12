"""Current-season entitlements from the client's existing PremiumInfo rules."""
from collections import Counter
from runtime_content import by_id
from network_expansion import period_active,ticks


def active_passes(tx,now):
    from offline_calendar import enabled
    if enabled():return
    catalog=by_id('M1BattlePassData')
    for state in tx.read('battle_pass_seasons')['Bundles']:
        data=catalog.get(state['BattlePassId']['Id'])
        if data and state['PremiumGrade'] and period_active(data['PeriodAdminData'],now):
            yield state,data


def offers(tx,now):
    for state,data in active_passes(tx,now):
        for offer in data['PremiumInfo']:
            if 0<offer['PremiumGrade']<=state['PremiumGrade']:yield offer


def sync_slots(tx,now=None):
    """Replace the seasonal contribution, retaining permanent/paid capacity."""
    from session_inventory import slot_record
    from session_rpc_schemas import schema
    from wire_schemas import encode
    now=ticks() if now is None else now
    wanted=Counter()
    for offer in offers(tx,now):
        for row in offer['SlotExpand']:wanted[row['Type']]+=row['Count']
    rows=tx.read('inventory_slots')['DataList']
    kinds=set(wanted)|{r['InventoryType'] for r in rows if r.get('ExpandCountByBattlePass',0)}
    for kind in sorted(kinds):
        row=slot_record(tx,kind);old=row.get('ExpandCountByBattlePass',0);new=wanted[kind]
        if old==new:continue
        row['MaxCount']=max(0,row['MaxCount']-old)+new
        row['ExpandCountByBattlePass']=new
        tx.effect_notices.append((155,encode(schema('M1InventorySlotCount'),row)))


def research_limit(tx,now):
    from interaction_inventory import singleton
    return singleton('M1ResearchMiscData')['ResearchMaxCount']+sum(r['ResearchMaxCount'] for r in offers(tx,now))


def research_allowed(tx,data,now):
    cond=data.get('Condition')
    rule=cond.get('BattlePass') if isinstance(cond,dict) else data.get('BattlePassPremium')
    if not rule:return True
    grade=rule['PremiumGrade']
    if not grade:return True
    seasons={r['TemplateId'] for r in rule['BattlePassId']}
    return any(state['PremiumGrade']>=grade and (not seasons or bp['TemplateId'] in seasons)
               for state,bp in active_passes(tx,now))


def refresh_slots(store,uid):
    from inventory_transactions import InventoryTransaction
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE');tx=InventoryTransaction(db,uid)
        sync_slots(tx);tx.flush(notify=False)
