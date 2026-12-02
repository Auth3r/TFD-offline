"""Complete player snapshot shared by local entry and multiplayer export.

The caller selects the authenticated account. Exporting a snapshot does not mark
an unvisited destination as entered; the local entry handler opts in explicitly.
"""
from protocol import utc_ticks
from wire_schemas import private_world_snapshot


def populate_world_inventory(account, read_collection, currencies):
    from weapon_quality import wire_state as quality_wire_state
    inventory = account['Inventory']
    inventory['Currencies'] = currencies
    inventory.update(read_collection('material_inventory'))
    account['CombatPowerInfos'] = read_collection('combat_power')['Infos']
    growth = read_collection('gear_growth')
    for key in ('Perks', 'ReactorInfos', 'RandomOptions', 'T4AdditionalInfo'):
        inventory[key] = growth[key]
    account['WeaponStandardQuality'] = quality_wire_state(growth['WeaponStandardQuality'])
    inventory['TitleInfos'] = [dict(Tid=r['Id']) for r in read_collection('title_inventory')['GainTitles']]
    inventory['MedalInfos'] = read_collection('medal_inventory')['MedalInfos']
    inventory.update(read_collection('core_growth'))
    for key, value in read_collection('support_inventory').items():
        if key in inventory:
            inventory[key] = value
        else:
            account[key] = value


def populate_world_progress(account, tx):
    from arche_progress import snapshot as arche_snapshot
    from event_promotions import infos as promotion_infos
    from field_location import restore_zone
    from grappling_actions import initialize as initialize_grappling
    from instance_completion import period_snapshot
    from instance_history import snapshot as clear_snapshot
    from profile_progress import medal_snapshot
    from quest_flags import completed_flags
    from session_state import read
    from weapon_progress import highest_weapon_level

    account['GrapplingHook'] = initialize_grappling(tx)
    account['LastMaxWeaponLevel'] = highest_weapon_level(tx)
    account['CompletedQuestFlags'] = completed_flags(tx.read('quest_info'))
    account['EventPromotionInfos'] = promotion_infos(tx)
    account['EigenfactorInfos'] = arche_snapshot(tx)
    account['PeriodRewardInfo'] = period_snapshot(tx)
    account.update(medal_snapshot(tx))
    account.update(clear_snapshot(tx.db, tx.uid))
    account['VoidVaultCeilingInfos'] = read(tx.db, tx.uid, 'void-vault-ceiling', 0, [])
    restore_zone(tx.db, tx.uid, account)


def build_world_snapshot(store, account, map_template_id, *, entered=False, map_sub_data=None, now_ticks=None):
    if now_ticks is None:
        now_ticks = utc_ticks()
    uid = account['AccountUid']
    def read_collection(key):
        return store.load_collection(uid, key)['Value']

    chars=store.list_characters(uid)
    selected=store.selected_character(account['AccountUid'])
    snapshot=private_world_snapshot(account,chars,selected,
        map_template_id,now_ticks,
        read_collection('equipment_inventory'),
        store.load_mastery(account['AccountUid']))
    populate_world_inventory(snapshot['Account'], read_collection, store.load_currencies(uid))
    from inventory_transactions import InventoryTransaction
    with store.connection() as progress_db:
        progress_tx = InventoryTransaction(progress_db, uid)
        populate_world_progress(snapshot['Account'], progress_tx)
        progress_tx.flush(notify=False)
    if entered:
        store.mark_field_entered(uid, map_template_id, map_sub_data=map_sub_data)
    unlocked_fields = store.load_unlocked_fields(uid)['Value']['UnlockedFields']
    snapshot['Account']['UnlockedFields'] = unlocked_fields
    if entered:
        from world_catalog import catalog
        if catalog()[0].get(map_template_id, {}).get('Type') == 1:
            from field_location import valid
            sub = map_sub_data or {}
            zone = sub.get('BattleZoneId', 0)
            admitted_zones = next((field['BattleZoneId'] for field in unlocked_fields
                                   if field['MapTemplateId'] == map_template_id), ())
            # Keep the accepted entry zone separate from stored travel history.
            snapshot['Account']['LastBattleZoneId'] = (
                zone if sub.get('Type') == 0 and sub.get('Id') == 0
                and sub.get('FieldDifficulty') in (0, 1, 2)
                and valid(map_template_id, zone) and any(item['Id'] == zone for item in admitted_zones)
                else 0
            )
    return snapshot
