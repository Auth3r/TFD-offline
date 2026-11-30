"""Persist native void-battle risk presets; preserve earned unlocks and rewards."""
from copy import deepcopy
from runtime_content import by_id,by_name
from interaction_inventory import Reject


def risk_definition(battle):
    ref = battle.get('VoidBattleRiskModeDataId')
    return by_name('M1VoidBattleRiskModeData', False).get(ref['RowName']) if ref else None


def selection_cost(definition, selected, unlocked=None):
    groups = definition['SlotGroup']
    slots = by_id('M1VoidBattleRiskModeSlotData')
    seen = set()
    spent = 0
    for item in sorted(selected, key=lambda item: item['GroupIndex']):
        index, flags = item['GroupIndex'], item['SlotFlag']
        required = item['useRequiredSlot']
        if index in seen or not 0 <= index < len(groups):
            raise Reject(3, 'Invalid or duplicate risk group')
        seen.add(index)
        group = groups[index]
        if flags and not required:
            raise Reject(3, 'Normal risk slots require their mandatory slot')
        if flags < 0 or flags >> len(group['NormalSlot']):
            raise Reject(3, 'Invalid risk selection')
        if unlocked is not None and index > unlocked and (required or flags):
            raise Reject(3, 'Risk group has not been unlocked')
        required_slot = group['RequiredSlot']
        if required and required_slot['UnlockRiskCost'] > spent:
            raise Reject(3, 'Required risk slot cost has not been reached')
        spent += sum(slots[slot['Id']['TemplateId']]['RiskCost'] for bit, slot in enumerate(group['NormalSlot'])
                     if flags & (1 << bit))
        if required:
            spent += slots[required_slot['Id']['TemplateId']]['RiskCost']
        if group['LimitRiskCost'] and spent > group['LimitRiskCost']:
            raise Reject(3, 'Risk selection exceeds group cost')
    return spent


def world_risk_cost(definition, context, *, unlocked=None):
    # The accepted reservation supplies these selections. A reward request cannot set them.
    slots = context.get('instance_attributes', {}).get('Modifier', {}).get('RiskModeModifiers', [])
    if slots and not context.get('native_risk', {}).get('applied'):
        raise Reject(3, 'Native risk rules have not been initialized for this world')
    return selection_cost(definition, slots, unlocked) if slots else 0


def record_clear(tx, battle, context):
    definition = risk_definition(battle)
    if definition is None:
        return
    from instance_queries import risk_info
    from protocol import ProtocolError
    from session_state import write
    tid = battle['TemplateId']
    value = risk_info(tid, tx.db, tx.uid)
    try:
        points = world_risk_cost(definition, context, unlocked=value['UnlockGroupIndex'])
    except Reject as exc:
        raise ProtocolError('Risk selection does not match the unlocked groups for this account') from exc
    if points == 0:
        # The existing first-clear receipt establishes eligibility for group zero.
        return
    reached = max(index for index, group in enumerate(definition['SlotGroup'])
                  if group['RequiredSlot']['UnlockRiskCost'] <= points)
    if reached > value['UnlockGroupIndex']:
        value['UnlockGroupIndex'] = reached
        write(tx.db, tx.uid, 'void_risk', tid, value)


def claim_reward(tx, tid, index):
    from instance_queries import first_cleared, risk_info
    from inventory_transactions import InventoryFull
    from session_state import write
    battle = by_id('M1VoidBattleData').get(tid)
    definition = risk_definition(battle) if battle else None
    if definition is None or not 0 <= index < len(definition['SlotGroup']):
        raise Reject(2, 'Unknown risk reward group')
    value = risk_info(tid, tx.db, tx.uid)
    bit = 1 << index
    if value['UnlockRewardFlag'] & bit:
        raise Reject(7, 'Risk reward already claimed')
    if index > value['UnlockGroupIndex'] or not first_cleared(tx.db, tx.uid, tid):
        raise Reject(6, 'Required risk group has not been cleared')
    try:
        for row in definition['SlotGroup'][index]['UnlockReward']:
            reward = row['RewardItem']
            item = reward['Item']
            tx.grant_claim(item['Type'], item['Reference']['TemplateId'], reward['Amount'])
    except InventoryFull as exc:
        raise Reject(8, 'Inventory cannot hold the risk reward') from exc
    value['UnlockRewardFlag'] |= bit
    write(tx.db, tx.uid, 'void_risk', tid, value)


def save(value, request, tid):
    loadout = next((row for row in value['LoadoutList'] if row['LoadoutIndex'] == request['LoadoutIndex']), None)
    if loadout is None:
        raise Reject(3, 'Risk loadout index out of range')
    definition = risk_definition(by_id('M1VoidBattleData')[tid])
    if definition is None:
        raise Reject(3, 'Battle has no risk definition')
    selection_cost(definition, request['SlotList'], value['UnlockGroupIndex'])
    loadout['SlotList'] = deepcopy(request['SlotList'])


def rename(value,index,name):
    row=next((r for r in value['LoadoutList'] if r['LoadoutIndex']==index),None)
    if row is None:raise Reject(3,'Risk loadout index out of range')
    if not isinstance(name,str) or len(name)>64 or any(ord(c)<32 for c in name):raise Reject(3,'Invalid loadout name')
    row['LoadoutName']=name
