"""Normal acquisition defaults from the pinned client tables; no bonus grants."""
from copy import deepcopy
from runtime_content import by_id
from wire_schemas import defaults
from rune_schemas import RUNE_LOADOUT


def socket_types(owner):
    result={}
    for row in owner['RuneSockets']:
        result.setdefault((row['SubClassType'],row['SocketIndex']),set()).add(row['RuneSocketType'])
    return result


def ensure_owner(tx,kind,tid):
    from support_items import catalog
    spec=catalog()[0];bundle=tx.read('rune_loadouts');bundle['AccountUid']=tx.uid
    owner=next((v for v in bundle['Values'] if v['OwnerTid']==dict(Type=kind,TemplateId=tid)),None)
    if owner is not None:return owner
    sockets=deepcopy(spec['sockets'].get(str(tid),[]))
    if not sockets:raise ValueError('Missing native module socket definition')
    owner=defaults(RUNE_LOADOUT)
    owner.update(AccountUid=tx.uid,OwnerTid=dict(Type=kind,TemplateId=tid),RuneSockets=sockets,
        LoadoutSlots=[dict(LoadoutSlotIndex=i,Version=1,RuneEquips=[]) for i in range(spec['limits']['BaseLoadOutSlot'])])
    bundle['Values'].append(owner);refresh_capacity(tx,owner)
    return owner


def _capacity_refresher(tx,owners):
    """Snapshot inputs for this refresh only; never retain mutable progress on tx."""
    from interaction_inventory import singleton
    mastery=tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()
    rank=by_id('M1MasteryLevelData')[mastery[0] if mastery else 1]
    characters={};proficiencies={}
    if any(o['OwnerTid']['Type']==5 for o in owners):
        for row in tx.db.execute('SELECT template_id,level,max_level FROM characters WHERE account_uid=?',(tx.uid,)):
            characters.setdefault(row[0],(row[1],row[2]))
        character_levels=by_id('M1CharacterLevelData')
    if any(o['OwnerTid']['Type']!=5 for o in owners):
        for row in tx.read('equipment_inventory')['WeaponProficiencies']:
            # Match the previous next(...): duplicate Tids select the first row.
            proficiencies.setdefault(row['Tid'],row)
        proficiency_levels=by_id('M1ProficiencyData')
        reset_level=max(proficiency_levels)
    additional=None

    def refresh(owner):
        nonlocal additional
        kind=owner['OwnerTid']['Type'];tid=owner['OwnerTid']['TemplateId']
        if kind==5:
            row=characters.get(tid)
            if row is None:return
            base=max(rank['RuneCharacterCapacity'],character_levels[max(1,*row)]['RuneCharacterCapacity'])
        else:
            row=proficiencies.get(tid)
            level=reset_level if row and row['IsReset'] else row['Level'] if row else 1
            base=max(rank['RuneWeaponCapacity'],proficiency_levels[level]['WeaponRuneCapacity'])
        if owner['HasAdditionalCapacity']:
            if additional is None:additional=singleton('M1RuneMiscData')
            base+=additional['CharacterAddRuneCapacity' if kind==5 else 'WeaponAddRuneCapacity']
        owner['MaxCapacityBase']=base
    return refresh


def refresh_capacity(tx,owner):
    _capacity_refresher(tx,[owner])(owner)


def refresh_progress_capacity(tx):
    """Publish capacity changes in the same transaction as a live level award."""
    from rune_schemas import loadout_notice
    owners=tx.read('rune_loadouts')['Values']
    if not owners:return
    refresh=_capacity_refresher(tx,owners)
    existing={(o['OwnerTid']['Type'],o['OwnerTid']['TemplateId']) for o in tx.original['rune_loadouts']['Values']}
    published = {notice for notice in tx.effect_notices if notice[0] == 450}
    for owner in owners:
        old=owner['MaxCapacityBase'];refresh(owner)
        if owner['MaxCapacityBase']!=old or (owner['OwnerTid']['Type'],owner['OwnerTid']['TemplateId']) not in existing:
            notice = loadout_notice(owner)
            if notice not in published:tx.effect_notices.append(notice)


def initialize(tx):
    """Fill missing normal state. Existing items, levels and outfits stay owned."""
    from interaction_inventory import singleton
    from gm_inventory import unique
    from grappling_actions import initialize as initialize_grappling
    initialize_grappling(tx)
    chars=tx.db.execute('SELECT template_id FROM characters WHERE account_uid=?',(tx.uid,)).fetchall()
    if not chars:return
    for row in chars:unique(tx,5,row[0])
    equipment=tx.read('equipment_inventory')
    owned_weapons=set()
    for item in equipment['Equipments']:
        data=by_id('M1EquipmentData')[item['Tid']]
        if data['CategoryType'] in (1,2):
            ensure_owner(tx,2,item['Tid']);owned_weapons.add(item['Tid'])
        elif data['CategoryType']==3:
            reactors=tx.read('gear_growth')['ReactorInfos']
            if not any(v['EquipmentUid']==item['Uid'] for v in reactors):
                reactors.append(dict(EquipmentUid=item['Uid'],EnchantLevel=0))
    from interaction_cosmetics import initialize_owned_weapon_skins
    initialize_owned_weapon_skins(tx,owned_weapons)
    # Earlier code replaced a socket's type. Restore only the native base type,
    # keeping every saved player/GM type. Lost older grants cannot be invented.
    from support_items import catalog as support_catalog
    spec=support_catalog()[0]
    from interaction_modules import recost
    for owner in tx.read('rune_loadouts')['Values']:
        keys={(v['SubClassType'],v['SocketIndex'],v['RuneSocketType']) for v in owner['RuneSockets']}
        changed=False
        for v in spec['sockets'].get(str(owner['OwnerTid']['TemplateId']),[]):
            if (v['SubClassType'],v['SocketIndex'],v['RuneSocketType']) not in keys:
                owner['RuneSockets'].append(deepcopy(v));changed=True
        old=owner['MaxCapacityBase'];refresh_capacity(tx,owner)
        if changed or old!=owner['MaxCapacityBase']:recost(tx,owner)
    rank=by_id('M1MasteryLevelData')[tx.db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(tx.uid,)).fetchone()[0]]
    balance=singleton('M1BalanceData')
    limits={1:rank['EquipInventorySlot'],2:rank['WareHouseSlot'],3:balance['BaseCharacterSlot'],
        5:balance['BaseRuneInventorySlot'],6:rank['PresetSlot'],7:balance['BaseTriggerRuneInventorySlot'],8:rank['AncestorRuneInventorySlot']}
    slots=tx.read('inventory_slots')['DataList']
    for kind,count in limits.items():
        if not any(v['InventoryType']==kind for v in slots):
            slots.append(dict(AccountUid=tx.uid,InventoryType=kind,MaxCount=count,ExpandCountByBattlePass=0,ExpandSlotItem=False))


def open_profile(store,uid):
    from inventory_transactions import InventoryTransaction
    from support_items import reconcile_special_runes,reconcile_capacity_costs
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute('SELECT 1 FROM characters WHERE account_uid=?',(uid,)).fetchone():
            # An older launcher may have queued its automatic cheat preset before
            # the player ever chose a starter. No existing inventory is removed.
            for table in ('account_local_profiles','account_local_gear_profiles','account_local_support_profiles'):
                db.execute(f'DELETE FROM {table} WHERE account_uid=? AND applied=0',(uid,))
            return
        tx=InventoryTransaction(db,uid);initialize(tx)
        from interaction_cosmetics import repair_weapon_paints
        from interaction_presets import repair_support_entries
        repair_weapon_paints(tx);repair_support_entries(tx);tx.flush()
        reconcile_special_runes(store,db,uid);reconcile_capacity_costs(store,db,uid)
