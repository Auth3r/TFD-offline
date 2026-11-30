"""Settle the captured beginner-path build rewards in the quest transaction."""
from functools import lru_cache

from experience_rewards import UnsupportedReward
from runtime_content import by_id


@lru_cache(maxsize=None)
def reward_rows(quest_id):
    from gameplay_catalog import quests
    quest = quests()[quest_id]
    catalog = by_id('M1AdvancedRewardData')
    result = []
    for ref in quest['RewardAdvanced']:
        row = catalog.get(ref.get('TemplateId')) if ref and ref.get('lookup_verified') else None
        if row is None or row['RowName'] != ref['RowName']:
            raise UnsupportedReward('Missing advanced reward definition')
        item = row['Item']
        target = item['Reference']
        if not target or not target.get('lookup_verified') or target['RowName'] != item['Id']:
            raise UnsupportedReward('Missing advanced reward item')
        kind = item['Type']
        if kind in (2, 3, 4):
            if row['Amount'] <= 0 or (row['AutoEquip'] and (kind != 2 or row['Amount'] != 1)):
                raise UnsupportedReward('Unsupported advanced item grant')
        elif kind in (17, 18):
            if row['Amount'] != 0 or row['AutoEquip']:
                raise UnsupportedReward('Unsupported build reward flags')
        else:
            raise UnsupportedReward('Unknown advanced reward type')
        result.append(row)
    return tuple(result)


def worn_weapons(inventory):
    items = {row['Uid']: row['Tid'] for row in inventory['Equipments']}
    return [(row['SocketIndex'], items[row['EquipmentUid']], row['EquipmentUid'])
            for row in inventory['WearingList'] if row['SocketIndex'] in (0, 1, 2) and row['EquipmentUid'] in items]


def rune_build_owner(tx, definition, selections, weapons):
    from initial_profile import ensure_owner
    from storage import selected_player
    target = definition['Target']
    ref = target['Reference']
    kind, tid = target['Type'], ref['TemplateId']
    if not ref['lookup_verified']:
        raise UnsupportedReward('Unresolved module owner')
    if kind == 5:
        player = selected_player(tx.db, tx.uid)
        players = by_id('M1PlayerData')
        active = players.get(player['template_id']) if player else None
        if active is None or active['Group']['TemplateId'] != players[tid]['Group']['TemplateId']:
            raise UnsupportedReward('Select the descendant for this build')
        tid, instance = player['template_id'], player['uid']
    elif kind == 2:
        instance = weapons.get(tid)
        if instance is None:
            raise UnsupportedReward('Designated build weapon is not equipped')
    else:
        raise UnsupportedReward('Unknown module owner type')
    owner = ensure_owner(tx, kind, tid)
    index = selections.get((kind, instance), 0)
    slot = next((v for v in owner['LoadoutSlots'] if v['LoadoutSlotIndex'] == index), None)
    if slot is None:
        raise UnsupportedReward('Active build loadout slot is not open')
    return owner, slot


def apply_rune_builds(tx, rewards, weapons):
    from initial_profile import refresh_capacity, socket_types
    from interaction_modules import recost
    from rune_schemas import loadout_notice
    from item_box_schemas import box
    from support_items import set_rune_positions, selected_loadouts
    inventory = tx.read('support_inventory')
    bundle = tx.read('rune_loadouts')
    selections = selected_loadouts(inventory)
    items = {(group['Tid'], item['Enchant']): item for group in inventory['Runes']
             for item in reversed(group['Items']) if item['WareHouseType'] == 0 and item['StackCount'] > 0}
    requests = {}
    touched = {}
    for reward in rewards:
        definition = by_id('M1RuneLoadoutProgressionData')[reward['Item']['Reference']['TemplateId']]
        owner, slot = rune_build_owner(tx, definition, selections, weapons)
        key = (owner['OwnerTid']['Type'], owner['OwnerTid']['TemplateId'])
        touched[key] = owner
        steps = sorted(definition['Steps'], key=lambda step: step['Step'])
        count = reward['Level']
        if not 0 < count <= len(steps) or [s['Step'] for s in steps[:count]] != list(range(1, count + 1)):
            raise UnsupportedReward('Module build has an incomplete step sequence')
        sockets = socket_types(owner)
        socket_changes = False
        for step in steps[:count]:
            position = step['RuneSubClassType'], step['Index']
            if step['Type'] == 3:
                owner['HasAdditionalCapacity'] = True
            elif step['Type'] == 2:
                polarity = step['SocketType']
                if position not in sockets or polarity not in range(1, 7) or position[0] == 3:
                    raise UnsupportedReward('Invalid reward socket')
                if polarity not in sockets[position]:
                    sockets[position].add(polarity)
                    owner['RuneSockets'].append(dict(SubClassType=position[0], SocketIndex=position[1], RuneSocketType=polarity))
                    socket_changes = True
            elif step['Type'] == 1:
                ref = step['Rune']
                item = items.get((ref['TemplateId'], step['EnchantLevel'])) if ref and ref['lookup_verified'] else None
                if item is None:
                    raise UnsupportedReward('Build module at configured enhancement is missing')
                positions = requests.setdefault((*key, slot['LoadoutSlotIndex']), (owner, slot, {}))[2]
                if position in positions:
                    raise UnsupportedReward('Duplicate reward socket assignment')
                positions[position] = dict(RuneSubClassType=position[0], SocketIndex=position[1], RuneUid=item['Uid'])
            else:
                raise UnsupportedReward('Unknown module progression step')
        refresh_capacity(tx, owner)
        if socket_changes:
            recost(tx, owner)
    changed = {}
    for owner, slot, positions in requests.values():
        changed.update(set_rune_positions(tx.db, tx.uid, inventory, bundle, owner, slot, list(positions.values())))
    # The grant delta is captured before equipping. Publish final counts for both new and displaced cards.
    pending = set()
    for event in tx.created + tx.updated:
        entry = event['Box']
        if entry['Type'] == 4 and entry['Value']['Uid'] in changed:
            uid = entry['Value']['Uid']
            entry['Value']['EquipCount'] = changed[uid][1]['EquipCount']
            pending.add(uid)
    tx.updated.extend(box(4, dict(row, Tid=tid)) for uid, (tid, row) in changed.items() if uid not in pending)
    tx.effect_notices.extend(loadout_notice(owner) for owner in touched.values())


def apply_tuning_build(tx, reward):
    from arche_tuning import apply, groups, nodes, packed, select
    definition = by_id('M1TuningBoardProgressionData')[reward['Item']['Reference']['TemplateId']]
    group = definition['TargetPlayerGroupId']['TemplateId']
    _, slot = select(tx, group)
    grid = nodes(groups()[group]['BoardId']['TemplateId'])
    numbered = [(n, (row, col)) for col, line in enumerate(definition['NodeGroupList'])
                for row, n in enumerate(line['NodeList']) if n and n <= reward['Level']]
    if sorted(n for n, _ in numbered) != list(range(1, reward['Level'] + 1)):
        raise UnsupportedReward('Tuning build has an incomplete node sequence')
    coords = [p for _, p in sorted(numbered)]
    base = dict(PlayerGroup=dict(Id=group), LoadoutIndex=slot['LoadoutIndex'])
    apply(tx, 3203, base)
    _, notices = apply(tx, 3202, dict(base, Nodes={'Nodes': packed(coords)}, BActivate=True))
    sockets = [p for p in coords if grid[p]['Category'] == 4]
    if len(sockets) != len(definition['JewelId']):
        raise UnsupportedReward('Ambiguous build jewel assignment')
    for (row, col), jewel in zip(sockets, definition['JewelId']):
        _, notices = apply(tx, 3208, dict(base, Row=row, Col=col, JewelTid={'Id': jewel['TemplateId']}))
    tx.effect_notices.extend(notices)


def grant(tx, quest_id):
    from interaction_inventory import Reject
    from support_items import Rejected as RuneRejected, selected_loadouts, select_loadouts
    from switching import EQUIPMENT_SLOT_CATEGORIES, Rejected as EquipmentRejected, equipment_fits_slot, set_equipped_item
    rewards = reward_rows(quest_id)
    rune_builds = []
    tuning_builds = []
    equipment = tx.read('equipment_inventory')
    wearing_before = sorted(worn_weapons(equipment))
    support = tx.read('support_inventory')
    selections_before = selected_loadouts(support)
    new_selections = []
    awarded_weapons = {}
    try:
        for reward in rewards:
            kind = reward['Item']['Type']
            tid = reward['Item']['Reference']['TemplateId']
            level = reward['Level']
            if kind == 17:
                rune_builds.append(reward)
            elif kind == 18:
                tuning_builds.append(reward)
            else:
                item = tx.grant(kind, tid, reward['Amount'], level, enchant=level if kind == 4 else 0)
                if reward['AutoEquip']:
                    slots = [slot for slot in EQUIPMENT_SLOT_CATEGORIES if equipment_fits_slot(tid, slot)]
                    index = reward['SlotIndex']
                    if not 0 <= index < len(slots):
                        raise UnsupportedReward('Invalid reward equipment slot')
                    slot = slots[index]
                    set_equipped_item(equipment, slot, item['Uid'])
                    if slot in (0, 1, 2):
                        awarded_weapons[tid] = item['Uid']
                        old_uid = next((u for s, t, u in wearing_before if s == slot and t == tid), None)
                        if old_uid is None:
                            old_uid = next((u for _, t, u in wearing_before if t == tid), None)
                        selected = selections_before.get((2, old_uid), 0)
                        if selected:
                            new_selections.append(dict(Uid=dict(Type=2, Uid=item['Uid']), SelectedSlotIndex=selected))
        if new_selections:
            tx.effect_notices.append(select_loadouts(tx.uid, support, new_selections))
        if rune_builds:
            apply_rune_builds(tx, rune_builds, awarded_weapons)
        for reward in tuning_builds:
            apply_tuning_build(tx, reward)
    except (Reject, RuneRejected, EquipmentRejected) as exc:
        raise UnsupportedReward(str(exc)) from exc
