"""User-selected local full unlocks, applied once and persisted per account.

The preset is local policy, not an emulation of an official reward. New accounts
remain empty until native 2006 character creation. No story flags are changed.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import secrets
import time

from build_info import CATALOG_SHA256 as CLIENT_SHA256


@lru_cache(maxsize=1)
def catalog():
    from runtime_content import asset_bytes
    raw = asset_bytes('assets/full-profile-catalog.json')
    value = json.loads(raw)
    if value['source_sha256'] != CLIENT_SHA256:
        raise ValueError('Full profile catalog belongs to another client')
    return value, hashlib.sha256(raw).hexdigest()


def character_outfit(player, slot_count):
    return dict(PlayerTid=player['Tid'], SelectedLoadoutSlotIndex=0, MaxLoadoutSlotCount=slot_count,
                ExpendLoadoutSlotCount=0, VisiblePartsOff=False,
                Customizes=[dict(LoadoutSlot=i, EvolutionIdx=0, SkinTid=skin)
                            for i in range(slot_count) for skin in player['DefaultSkins']],
                Options=[dict(LoadoutSlot=i, VisiblePartsOff=False) for i in range(slot_count)])


def enable(store, account_uid):
    """Register the preset; back up an existing character save before applying."""
    from storage import integer, Missing
    integer(account_uid, 'AccountUid')
    spec, digest = catalog()
    with store.connection() as db:
        if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
            raise Missing('Account not found')
        old = db.execute('SELECT * FROM account_local_profiles WHERE account_uid=?', (account_uid,)).fetchone()
        if old and old['profile_id'] == spec['profile_id'] and old['catalog_sha256'] == digest and old['applied']:
            return {'Applied':False, 'AlreadyApplied':True, 'Backup':None}
        has_characters = db.execute('SELECT 1 FROM characters WHERE account_uid=?', (account_uid,)).fetchone()
    backup = None
    from local_settings import SAVE_BACKUPS
    if has_characters and SAVE_BACKUPS:
        backup = store.backup(store.path.parent/'profile-backups'/
                              f'before-full-profile-{time.time_ns()}-{secrets.token_hex(3)}.sqlite3')
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        old = db.execute('SELECT * FROM account_local_profiles WHERE account_uid=?', (account_uid,)).fetchone()
        if old and (old['profile_id'] != spec['profile_id'] or old['catalog_sha256'] != digest):
            raise ValueError('Stored local profile differs from the installed catalog')
        db.execute('INSERT INTO account_local_profiles(account_uid,profile_id,catalog_sha256) VALUES(?,?,?) '
                   'ON CONFLICT(account_uid) DO NOTHING', (account_uid, spec['profile_id'], digest))
        changed = apply_pending(store, db, account_uid)
    return {'Applied':changed, 'AlreadyApplied':False, 'Backup':backup}


def apply_pending(store, db, account_uid):
    """Use the caller's transaction so creation and grants commit together."""
    from storage import collection_access
    profile = db.execute('SELECT * FROM account_local_profiles WHERE account_uid=?', (account_uid,)).fetchone()
    if profile is None or profile['applied']:
        return False
    existing = db.execute('SELECT * FROM characters WHERE account_uid=?', (account_uid,)).fetchall()
    if not existing:
        return False
    spec, digest = catalog()
    if profile['profile_id'] != spec['profile_id'] or profile['catalog_sha256'] != digest:
        raise ValueError('Local unlock catalog changed after profile registration')
    owned = {row['template_id'] for row in existing}
    for player in spec['players']:
        if player['Tid'] not in owned:
            db.execute('INSERT INTO characters(account_uid,template_id,level,max_level) VALUES(?,?,?,?)',
                       (account_uid, player['Tid'], spec['level'], spec['level']))
        else:
            db.execute('UPDATE characters SET level=?,max_level=?,exp=0,revision=revision+1, '
                       "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=? AND template_id=?",
                       (spec['level'], spec['level'], account_uid, player['Tid']))
    db.execute('UPDATE account_mastery SET level=?,exp=?,revision=revision+1 WHERE account_uid=?',
               (spec['mastery_level'], spec['mastery_exp'], account_uid))
    for coin in spec['currencies']:
        db.execute('INSERT INTO account_currencies VALUES(?,?,?) ON CONFLICT(account_uid,currency_type) '
                   'DO UPDATE SET amount=excluded.amount', (account_uid, coin['Type'], coin['Count']))

    read, write = collection_access(store, db, account_uid, skip_unchanged=False)
    inventory = read('customize_inventory')
    by_id = {item['Tid']:item for item in inventory['GainItems']}
    for item in spec['cosmetics']:
        by_id[item['Tid']] = dict(item)
    inventory['GainItems'] = sorted(by_id.values(), key=lambda item:item['Tid'])
    owners = {row['PlayerTid'] for row in inventory['CustomizeCharacters']}
    for player in spec['players']:
        if player['Tid'] in owners:
            continue  # Preserve equipped skins, dyes, visibility and loadout choices.
        inventory['CustomizeCharacters'].append(character_outfit(player, spec['customize_loadouts']))
    write('customize_inventory', inventory)
    titles = read('title_inventory')
    title_ids = {row['Id'] for row in titles['GainTitles']} | set(spec['titles'])
    titles['GainTitles'] = [dict(Id=tid) for tid in sorted(title_ids)]
    write('title_inventory', titles)
    slots = read('inventory_slots')
    by_type = {row['InventoryType']:row for row in slots['DataList']}
    for row in spec['inventory_slots']:
        current = by_type.setdefault(row['InventoryType'], dict(AccountUid=account_uid, ExpandCountByBattlePass=0,ExpandSlotItem=False, **row))
        current['MaxCount'] = max(current['MaxCount'], row['MaxCount'])
    slots['DataList'] = sorted(by_type.values(), key=lambda row:row['InventoryType'])
    write('inventory_slots', slots)
    db.execute("UPDATE account_local_profiles SET applied=1,applied_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE account_uid=?",
               (account_uid,))
    return True


def currencies(store, account_uid):
    with store.connection() as db:
        return currency_rows(db, account_uid)


def currency_rows(db, account_uid):
    return [dict(Type=row['currency_type'], Count=row['amount']) for row in db.execute(
        'SELECT currency_type,amount FROM account_currencies WHERE account_uid=? ORDER BY currency_type',
        (account_uid,))]
