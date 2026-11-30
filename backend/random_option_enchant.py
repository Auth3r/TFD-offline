"""Native reactor/component option enhancement; each item retains its own count.

Pinned client: 143ce3610 selects the cost tier, 144ab78b0 multiplies it by
unfinished options, and 144ab83b0 clamps signed increments to BaseStat bounds.
"""
import random
from runtime_content import rows, by_id, by_name
from interaction_inventory import Reject, equipment, consume, singleton, scaled, option_slots
from session_state import read, write

FEATURE = 'random_option_enchant_count'


def definition(item):
    data = by_id('M1EquipmentData').get(item['Tid'])
    rule = next((r for r in rows('M1ItemOptionEnchantData', False)
                 if data and r['EquipCategory'] == data['CategoryType']), None)
    if rule is None:
        raise Reject(3, 'Equipment category cannot enhance random options')
    return data, rule


def count(tx, item):
    value = read(tx.db, tx.uid, FEATURE, item['Uid'], 0)
    if type(value) is not int or not 0 <= value < 2147483647:
        raise Reject(4, 'Invalid saved option enhancement count')
    return value


def candidates(tx, item, data):
    entry = next((r for r in tx.read('gear_growth')['RandomOptions']
                  if r['EquipmentUid'] == item['Uid']), None)
    if entry is None:
        raise Reject(4, 'Equipment has no random options')
    occupied = option_slots(entry, reason=4)
    if not occupied or entry['OptionIndexBitFlags'] <= 0:
        raise Reject(4, 'Invalid random option slot mask')
    level = next((r for r in data['Lv'] if r['Level'] == item['Level']), None)
    group_ref = (level or {}).get('RandomOptionGroupId') or {}
    group = by_id('M1RandomOptionGroupData').get(group_ref.get('TemplateId'))
    allowed = {r['OptionId']['TemplateId'] for r in group['Elements']} if group else set()
    options = by_id('M1ItemOptionData'); result = []
    for index, value in occupied.items():
        rule = options.get(value['Tid'])
        if rule is None or rule['OptionType'] != 1 or value['Tid'] not in allowed:
            raise Reject(4, 'Option does not belong to this equipment level')
        stat = rule['BaseStat']; lo, hi = scaled(stat['StatValueMin']), scaled(stat['StatValueMax'])
        current = value['StatValue']
        if type(current) is not int or not lo <= current <= hi:
            raise Reject(4, 'Saved option value is outside native bounds')
        target = lo if lo < 0 else hi
        if current == target:
            continue
        low, high = scaled(rule['EnchantValueLow']), scaled(rule['EnchantValueHigh'])
        if not (low < 0 and high <= low if lo < 0 else 0 < low <= high):
            raise Reject(4, 'Option has no valid native enhancement increments')
        result.append((index, value, target, low, high))
    return result


def costs(rule, attempts, unfinished):
    tiers = rule['CountCost']
    if not tiers:
        raise Reject(4, 'Missing enhancement cost tiers')
    tier = next((r for r in tiers if r['EnchantCount'] == attempts),
                max(tiers, key=lambda r: r['EnchantCount']))
    materials = by_name('M1ConsumableItemData')
    result = {}
    for row in tier['Cost']:
        if row['ItemType'] != 3 or row['Id'] not in materials:
            raise Reject(4, 'Unknown enhancement cost item')
        amount = int(row['Amount']) * unfinished
        if amount <= 0 or amount > (1 << 63) - 1:
            raise Reject(4, 'Invalid enhancement cost')
        tid = materials[row['Id']]['TemplateId']
        result[tid] = result.get(tid, 0) + amount
    return result


def apply(tx, proc, req, rng=None):
    item = equipment(tx, req['EquipmentUid']); data, rule = definition(item)
    attempts = count(tx, item)
    if proc == 136:
        return attempts, []
    if proc != 137:
        raise Reject(3, 'Invalid enhancement procedure')
    pending = candidates(tx, item, data)
    if not pending:
        raise Reject(5, 'All random options are already at their native limit')
    payment = costs(rule, attempts, len(pending))
    stock = {r['Tid']: r['Count'] for r in tx.read('material_inventory')['Consumables']}
    if any(stock.get(t, 0) < n for t, n in payment.items()):
        raise Reject(8, 'Insufficient random option enhancement material')
    probability = singleton('M1ItemOptionEnchantMiscData')['OptionEnchantHighRate']
    if not 0 <= probability <= 10000:
        raise Reject(4, 'Invalid native high-success probability')
    rng = rng or random.SystemRandom(); results = []
    for index, option, target, low, high in pending:
        success_high = rng.randrange(10000) < probability
        new = option['StatValue'] + (high if success_high else low)
        new = max(target, new) if low < 0 else min(target, new)
        option['StatValue'] = new
        tx.extra.setdefault('UpdatedRandomOptions', []).append(dict(
            EquipmentUid=item['Uid'], Index=index, Tid=dict(Id=option['Tid']), StatValue=dict(Value=new)))
        results.append(dict(SuccessHigh=success_high, SlotIndex=index, StatValue=dict(Value=new)))
    for tid, amount in payment.items():
        consume(tx, tid, amount)
    write(tx.db, tx.uid, FEATURE, item['Uid'], attempts + 1)
    return dict(Reason=1, EnchantCount=attempts + 1, Results=results), []
