"""Assign a globally unique game account ID while retaining all save contents.

Launcher credentials/account IDs are in a separate database and never touched.
Call only while holding the existing save InstanceLock, before starting a game.
"""
from __future__ import annotations
import json
import re
import secrets
import time
from storage import integer


def _identifier(value):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value):
        raise ValueError('Unsupported save table or column name')
    return '"' + value + '"'


def _owners(value, previous, current):
    if isinstance(value, list):
        return [_owners(item, previous, current) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            owner = key.replace('_', '').lower().endswith('accountuid')
            if owner and type(item) is int and item == previous:
                result[key] = current
            elif owner and isinstance(item, str) and item == str(previous):
                result[key] = str(current)
            else:
                result[key] = _owners(item, previous, current)
        return result
    return value


def _notice_schema(procedure):
    # Durable reward receipts contain encoded notifications as well as JSON.
    # Rebinding only JSON would replay a notice addressed to the old account.
    from wire_schemas import BOOST_EFFECTS
    from experience_rewards import MASTERY_EXP_NOTICE
    from rune_schemas import RUNE_LOADOUT
    from weapon_quality import QUALITY_NOTICE
    from focus_rewards import COMPLETE, PROGRESS
    if procedure == 150:
        from item_box_schemas import notice_schema
        return notice_schema()
    if procedure == 155:
        from session_rpc_schemas import schema
        return schema('M1InventorySlotCount')
    fixed = {154: BOOST_EFFECTS[0][1][1], 304: QUALITY_NOTICE,
             450: RUNE_LOADOUT, 1201: MASTERY_EXP_NOTICE,
             3103: COMPLETE, 3104: PROGRESS}
    if procedure in fixed:
        return fixed[procedure]
    if procedure in (2904, 3302):
        from observed_rpc_schemas import schema
        return schema({2904: 'M1SeasonExpNoti', 3302: 'M1EigenfactorExpNoti'}[procedure])
    if procedure in (3206, 3207):
        from interaction_schemas import schema
        return schema({3206: 'M1TuningPointAddNoti', 3207: 'M1TuningInfoUpdateNoti'}[procedure])
    raise ValueError('Unsupported saved notification during account rebinding: ' + str(procedure))


def _receipts(value, previous, current):
    from wire_schemas import encode, parse
    if isinstance(value, list):
        return [_receipts(item, previous, current) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key.lower() != 'notices':
            result[key] = _receipts(item, previous, current)
            continue
        if not isinstance(item, list):
            raise ValueError('Invalid saved notification list')
        rewritten = []
        for row in item:
            if (not isinstance(row, list) or len(row) != 2 or type(row[0]) is not int
                    or not isinstance(row[1], str)):
                raise ValueError('Invalid saved notification')
            procedure, encoded = row
            schema = _notice_schema(procedure)
            raw = bytes.fromhex(encoded)
            data = parse(schema, raw)
            if encode(schema, data) != raw:
                raise ValueError('Noncanonical saved notification')
            data = _owners(data, previous, current)
            rewritten.append([procedure, encode(schema, data).hex()])
        result[key] = rewritten
    return result


def bind_uid(store, network_uid):
    integer(network_uid, 'Network account UID')
    if network_uid == 0:
        raise ValueError('Network account UID must be positive')
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        accounts = db.execute('SELECT uid FROM accounts').fetchall()
        if len(accounts) != 1:
            raise ValueError('Multiplayer identity requires a single-account save')
        previous = accounts[0][0]
        if previous == network_uid:
            return dict(changed=False, account_uid=network_uid, backup=None)
        if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Save ownership links are invalid')
        tables = []
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            table = _identifier(row[0])
            columns = {r['name']: r for r in db.execute('PRAGMA table_info(' + table + ')')}
            for fk in db.execute('PRAGMA foreign_key_list(' + table + ')'):
                if fk['table'] == 'accounts' and (fk['from'] != 'account_uid' or fk['to'] != 'uid'):
                    raise ValueError('Unsupported account ownership column')
            if 'account_uid' in columns:
                tables.append((table, [name for name in columns if name.endswith('_json')]))
        # The outer transaction owns the writer lock. backup opens a separate
        # reader and captures the committed state before any update below.
        backup = store.path.parent / 'identity-backups' / (str(time.time_ns()) + '-' + secrets.token_hex(4) + '.sqlite3')
        store.backup(backup)
        db.execute('PRAGMA defer_foreign_keys=ON')
        for table, columns in tables:
            for column in columns:
                field = _identifier(column)
                for row in db.execute('SELECT rowid,' + field + ' FROM ' + table + ' WHERE account_uid=?', (previous,)).fetchall():
                    if row[1] is None:
                        continue
                    original = json.loads(row[1])
                    updated = _receipts(_owners(original, previous, network_uid), previous, network_uid)
                    if updated != original:
                        db.execute('UPDATE ' + table + ' SET ' + field + '=? WHERE rowid=?',
                                   (json.dumps(updated, ensure_ascii=False, separators=(',', ':')), row[0]))
            db.execute('UPDATE ' + table + ' SET account_uid=? WHERE account_uid=?', (network_uid, previous))
        db.execute('UPDATE accounts SET uid=? WHERE uid=?', (network_uid, previous))
        # Local login sessions are ephemeral and must never outlive rebinding.
        db.execute('DELETE FROM local_sessions')
        if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Multiplayer account rebinding failed its ownership check')
    return dict(changed=True, previous_uid=previous, account_uid=network_uid, backup=str(backup))
