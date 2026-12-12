"""SQLite character snapshots and local emulator sessions."""
from contextlib import contextmanager
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
import hashlib
import secrets
import time

SCHEMA_VERSION = 23

class Conflict(Exception):
    pass

class Missing(Exception):
    pass

def integer(value, name, maximum=9223372036854775807):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f'{name} must be an integer between 0 and {maximum}')
    return value

def _execute_schema(db, script):
    """Execute our SQL statements without executescript's implicit COMMIT.

    Holding BEGIN IMMEDIATE across the version check and every statement keeps
    concurrent first logins and upgrades from observing a partly created save.
    sqlite3.complete_statement also handles trigger bodies and quoted semicolons.
    """
    statement = ''
    for char in script:
        statement += char
        if char == ';' and sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ''
    if statement.strip():
        db.execute(statement)


def selected_player(db, account_uid):
    return db.execute(
        'SELECT c.uid,c.template_id,c.level,c.exp,c.max_level,c.reset_count,c.revision '
        'FROM account_character_selection s JOIN characters c '
        'ON c.uid=s.character_uid AND c.account_uid=s.account_uid WHERE s.account_uid=?',
        (account_uid,)).fetchone()


def encode_collection_json(value):
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    if len(encoded.encode('utf-8')) > 1048576:
        raise ValueError('Collection exceeds 1 MiB')
    return encoded


def store_collection_json(db, account_uid, key, encoded, *, revision=None):
    db.execute("""INSERT INTO account_collections(account_uid,collection_key,value_json,revision)
        VALUES(:uid,:key,:value,COALESCE(:revision,1)) ON CONFLICT(account_uid,collection_key) DO UPDATE SET
        value_json=excluded.value_json,revision=COALESCE(:revision,account_collections.revision+1),
        updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
        dict(uid=account_uid, key=key, value=encoded, revision=revision))


def collection_access(store, db, account_uid, *, skip_unchanged=True):
    from collection_schemas import initial_collection

    def read(key):
        row = db.execute('SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key=?',
                         (account_uid, key)).fetchone()
        value = json.loads(row[0]) if row else initial_collection(key)
        if key == 'rune_loadouts':
            value['AccountUid'] = account_uid
        return value

    def write(key, value):
        value = store._collection_value(account_uid, key, value)
        if skip_unchanged and read(key) == value:
            return False
        encoded = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
        store_collection_json(db, account_uid, key, encoded)
        return True

    return read, write


@lru_cache(maxsize=4)
def _equipment_wire_size(fields, rows):
    """Memoize only immutable, complete equipment rows; never retain mutable state.

    Equipment fields are integers, so their native round trip is lossless.
    Proficiency EXP changes far more often than these rows. Four entries bound
    retained keys to at most four inventories of the native 4096-row limit.
    """
    from wire_schemas import encode
    schema = [('Equipments', ('array', list(fields)))]
    names = [name for name, _ in fields]
    return len(encode(schema, {'Equipments': [dict(zip(names, row)) for row in rows]},
                      context='collection.equipment_inventory'))


def _canonical_equipment(schema, value):
    """Reuse wire validation of unchanged integer rows, not inventory validation."""
    from wire_schemas import encode, parse
    from inventory_schemas import EQUIPMENT
    # Other shapes/types still use the complete native codec and its errors.
    # Checking exact int avoids bool/int equality collisions in the cache key.
    fields = tuple(EQUIPMENT)
    names = tuple(name for name, _ in fields)
    name_set = set(names)
    kinds = {'i32', 'i64', 'raw32', 'u8'}
    if (type(value) is dict and set(value) == {name for name, _ in schema}
            and schema[0] == ('Equipments', ('array', EQUIPMENT))
            and all(kind in kinds for _, kind in fields)
            and type(value['Equipments']) is list and len(value['Equipments']) <= 4096):
        rows = value['Equipments']
        if all(type(row) is dict and set(row) == name_set
               and all(type(row[name]) is int for name in names) for row in rows):
            frozen = tuple(tuple(row[name] for name in names) for row in rows)
            size = _equipment_wire_size(fields, frozen)
            rest = schema[1:]
            wire = encode(rest, {name: value[name] for name, _ in rest},
                          context='collection.equipment_inventory')
            # value has already been detached by migrate. Rows are lossless ints;
            # all ownership, duplicates, wearing references and ranges below run.
            return dict(Equipments=[dict(zip(names, row)) for row in frozen],
                        **parse(rest, wire)), size + len(wire)
    wire = encode(schema, value, context='collection.equipment_inventory')
    return parse(schema, wire), len(wire)


@lru_cache(maxsize=8192)
def _cosmetic_item_wire_size(fields, values):
    # Cache native validation for up to two inventories of integer-only rows.
    # The key includes the schema and all field values, including the stock.
    from wire_schemas import encode
    row = {name: value for (name, _), value in zip(fields, values)}
    return len(encode(fields, row, context='collection.customize_inventory.GainItems'))


def _canonical_customization(schema, value):
    from collection_schemas import CUSTOMIZE_ITEM
    from protocol import signed
    from wire_schemas import encode, parse

    field = ('GainItems', ('array', CUSTOMIZE_ITEM))
    fields = tuple(CUSTOMIZE_ITEM)
    names = tuple(name for name, _ in fields)
    keys = set(names)
    items = value.get('GainItems')
    if (field in schema and all(kind in ('raw32', 'i32') for _, kind in fields)
            and type(items) is list and len(items) <= 4096):
        detached = []
        size = len(signed(len(items)))
        for item in items:
            if type(item) is not dict or item.keys() != keys:
                break
            values = tuple(item[name] for name in names)
            if not all(type(number) is int for number in values):
                break  # Bool compares equal to int; never admit it to the cache.
            size += _cosmetic_item_wire_size(fields, values)
            detached.append(dict(zip(names, values)))
        else:
            other = dict(value)
            del other['GainItems']
            rest = [entry for entry in schema if entry != field]
            wire = encode(rest, other, context='collection.customize_inventory')
            size += len(wire)
            if size > 1048576:
                raise ValueError('Collection exceeds 1 MiB')
            canonical = parse(rest, wire)
            canonical['GainItems'] = detached
            return {name: canonical[name] for name, _ in schema}, size
    wire = encode(schema, value, context='collection.customize_inventory')
    if len(wire) > 1048576:
        raise ValueError('Collection exceeds 1 MiB')
    return parse(schema, wire), len(wire)


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version == 0:
                if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                    raise ValueError('Refusing to initialize an unrecognized database')
                from app_paths import resource_text
                schema = resource_text('schema.sql')
                _execute_schema(db, schema)
            elif version in range(1, SCHEMA_VERSION):
                # SQLite backup includes committed WAL pages; preserve the original
                # save before any schema migration, including failed migrations.
                from local_settings import SAVE_BACKUPS
                if SAVE_BACKUPS:
                    self.backup(self.path.parent / 'schema-backups' /
                                f'{self.path.stem}-v{version}-{time.time_ns()}-{secrets.token_hex(4)}.sqlite3')
                for target in range(version + 1, SCHEMA_VERSION + 1):
                    from app_paths import resource_text
                    migration = resource_text(f'migration_{target:03d}.sql')
                    _execute_schema(db, migration)
            elif version != SCHEMA_VERSION:
                raise ValueError(f'Unsupported database schema version: {version}')
            db.commit()
            db.execute('PRAGMA journal_mode=WAL')
            from quest_catalog import repair_stored_layouts
            db.execute('BEGIN IMMEDIATE')
            pending = repair_stored_layouts(db)
        # Use the normal quest transaction for rewards, flags, tracking and world access.
        # No client is attached yet. Its initial snapshots will contain the committed XP.
        for account_uid, requests in pending.items():
            self.advance_quests(account_uid, requests, rewards_enabled=True)

    @contextmanager
    def connection(self):
        from request_performance import current, TimedConnection
        from sqlite_diagnostics import explain
        metrics=current();started=time.perf_counter();db=None
        try:
            db=sqlite3.connect(self.path,timeout=10,
                factory=TimedConnection if metrics is not None else sqlite3.Connection)
            if metrics is not None:
                metrics['db_connections']+=1
                metrics['db_open_ms']+=(time.perf_counter()-started)*1000
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=10000')
            with db:yield db
        except sqlite3.Error as exc:
            error=explain(exc,self.path)
            if error is exc:raise
            raise error from exc
        finally:
            if db is not None:db.close()

    @contextmanager
    def keep_open(self):
        """Retain WAL between requests, without holding a transaction or write lock.

        SQLite checkpoints/removes WAL when its last connection closes. A running
        service keeps one idle reader attached so each equipment change only needs
        its normal durable commit. FULL synchronous and automatic checkpoints stay
        unchanged; shutdown closes this handle after all inventory work drains.
        """
        with self.connection() as db:
            db.execute('SELECT uid FROM accounts LIMIT 1').fetchall()
            yield

    def create_account(self, name):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64:
            raise ValueError('Name must contain 1..64 nonblank characters')
        try:
            with self.connection() as db:
                cur = db.execute('INSERT INTO accounts(name) VALUES(?)', (name.strip(),))
                return {'AccountUid': cur.lastrowid, 'Name': name.strip()}
        except sqlite3.IntegrityError as e:
            raise Conflict('Account name already exists') from e

    def create_character(self, account_uid, template_id):
        integer(account_uid, 'AccountUid')
        integer(template_id, 'Tid.Id', 2147483647)
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            cur = db.execute('INSERT INTO characters(account_uid,template_id) VALUES(?,?)',
                             (account_uid, template_id))
            db.execute('''INSERT INTO account_character_selection VALUES(?,?)
                ON CONFLICT(account_uid) DO NOTHING''',(account_uid,cur.lastrowid))
            return self._read(db, cur.lastrowid)

    def local_account(self, name='LocalPlayer'):
        """Single-player identity is local, independent of platform credentials."""
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64:
            raise ValueError('Name must contain 1..64 nonblank characters')
        name = name.strip()
        with self.connection() as db:
            db.execute('INSERT INTO accounts(name) VALUES(?) ON CONFLICT(name) DO NOTHING', (name,))
            row = db.execute('SELECT uid,name FROM accounts WHERE name=?', (name,)).fetchone()
            return {'AccountUid': row['uid'], 'Name': row['name']}

    def load_mastery(self, account_uid):
        """Return persisted account mastery, shared by login and world snapshots."""
        integer(account_uid, 'AccountUid')
        with self.connection() as db:
            row = db.execute('SELECT level,exp,revision FROM account_mastery WHERE account_uid=?',
                             (account_uid,)).fetchone()
            if row is None:
                raise Missing('Account mastery not found')
            return {'Level': row['level'], 'Exp': row['exp'], 'Revision': row['revision']}

    def create_default_player_set(self, account_uid, default_set_id):
        """Atomically create the selected starter once; retries never grant again."""
        from character_creation import STARTER_SETS, starter_inventory
        integer(account_uid, 'AccountUid')
        integer(default_set_id, 'DefaultPlayerSetId', 2147483647)
        if default_set_id not in STARTER_SETS:
            raise ValueError('Unknown initial descendant set')
        template_id = STARTER_SETS[default_set_id]['character_tid']
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            characters = db.execute('SELECT uid,template_id,state_json FROM characters WHERE account_uid=?',
                                    (account_uid,)).fetchall()
            if characters:
                # A retry for the same committed initial choice is idempotent,
                # even if other characters are acquired in a later session.
                matching = [r for r in characters if r['template_id'] == template_id and
                            json.loads(r['state_json']).get('InitialDefaultPlayerSetId') == default_set_id]
                if len(matching) != 1:
                    raise ValueError('Initial descendant already chosen')
                return {'Character': self._read(db, matching[0]['uid']), 'Created': False}
            existing = db.execute("SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key='equipment_inventory'",
                                  (account_uid,)).fetchone()
            if existing and any(self._collection_value(account_uid, 'equipment_inventory', json.loads(existing[0])).values()):
                raise ValueError('Initial creation cannot replace existing equipment')
            inventory = self._collection_value(account_uid, 'equipment_inventory', starter_inventory(default_set_id))
            cur = db.execute('INSERT INTO characters(account_uid,template_id,state_json) VALUES(?,?,?)',
                             (account_uid, template_id, json.dumps({'InitialDefaultPlayerSetId': default_set_id})))
            uid = cur.lastrowid
            db.execute('INSERT INTO account_character_selection(account_uid,character_uid) VALUES(?,?)',
                       (account_uid, uid))
            store_collection_json(db, account_uid, 'equipment_inventory', json.dumps(inventory, separators=(',', ':')))
            from initial_profile import initialize
            from inventory_transactions import InventoryTransaction
            tx=InventoryTransaction(db,account_uid);initialize(tx);tx.flush()
            from full_profile import apply_pending
            apply_pending(self, db, account_uid)
            from full_gear import apply_pending as apply_gear
            apply_gear(self, db, account_uid)
            from support_items import apply_pending as apply_support
            apply_support(self, db, account_uid)
            from interaction_inventory import repair as repair_interactions
            repair_interactions(self, db, account_uid)
            return {'Character': self._read(db, uid), 'Created': True}

    def enable_full_profile(self, account_uid):
        from full_profile import enable
        return enable(self, account_uid)

    def load_currencies(self, account_uid):
        from full_profile import currencies
        integer(account_uid, 'AccountUid')
        return currencies(self, account_uid)

    def issue_session(self, account_uid, ttl=86400):
        integer(account_uid, 'AccountUid'); integer(ttl, 'TTL', 604800)
        if ttl == 0: raise ValueError('TTL must be positive')
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode('ascii')).hexdigest()
        now = int(time.time())
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            db.execute('DELETE FROM local_sessions WHERE expires_at<=?', (now,))
            db.execute('INSERT INTO local_sessions VALUES(?,?,?)', (digest, account_uid, now + ttl))
        return token

    def resolve_session(self, token, *, record_event_login=False):
        account, _ = self.open_game_session(token, record_event_login=record_event_login)
        return account

    def open_game_session(self, token, *, record_event_login):
        if not isinstance(token, str) or not 1 <= len(token) <= 256:
            raise Missing('Local session not found or expired')
        digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
        with self.connection() as db:
            if record_event_login:
                db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT a.uid,a.name,a.created_at FROM local_sessions s
                JOIN accounts a ON a.uid=s.account_uid WHERE s.token_hash=? AND s.expires_at>?''',
                (digest, int(time.time()))).fetchone()
            if row is None: raise Missing('Local session not found or expired')
            play_session = None
            if record_event_login:
                from dormant_quests import begin_session
                from offline_calendar import record_game_login
                from protocol import utc_ticks
                now = utc_ticks()
                record_game_login(db, row['uid'], row['created_at'], now)
                play_session = begin_session(db, row['uid'], now)
            return {'AccountUid': row['uid'], 'Name': row['name']}, play_session

    @staticmethod
    def _read(db, uid):
        r = db.execute('SELECT * FROM characters WHERE uid=?', (uid,)).fetchone()
        if r is None:
            raise Missing('Character not found')
        return {'Uid':r['uid'], 'AccountUid':r['account_uid'], 'Tid':{'Id':r['template_id']},
                'Exp':r['exp'], 'Level':r['level'], 'MaxLevel':r['max_level'],
                'ResetCount':r['reset_count'], 'State':json.loads(r['state_json']),
                'Revision':r['revision'], 'UpdatedAt':r['updated_at']}

    def read(self, uid):
        integer(uid, 'Uid')
        with self.connection() as db:
            return self._read(db, uid)

    def list_characters(self, account_uid):
        integer(account_uid, 'AccountUid')
        with self.connection() as db:
            ids = [r[0] for r in db.execute('SELECT uid FROM characters WHERE account_uid=? ORDER BY uid', (account_uid,))]
            return [self._read(db, uid) for uid in ids]

    @staticmethod
    def _collection_value(account_uid, key, value):
        from collection_schemas import COLLECTION_SCHEMAS
        from wire_schemas import encode, parse
        if key not in COLLECTION_SCHEMAS:
            raise ValueError('Unknown account collection')
        from client_state_migration import migrate, with_customization_defaults
        if key == 'customize_inventory':
            # Canonicalization below validates the full collection and returns
            # detached rows. Its only legacy default is a top-level field.
            value = with_customization_defaults(value)
        else:
            value=migrate(key,value)
        schema = COLLECTION_SCHEMAS[key]
        if key == 'equipment_inventory':
            value, wire_size = _canonical_equipment(schema, value)
        elif key == 'customize_inventory':
            value, wire_size = _canonical_customization(schema, value)
        else:
            wire = encode(schema, value, context='collection.'+key)
            wire_size = len(wire)
        if wire_size > 1048576:
            raise ValueError('Collection exceeds 1 MiB')
        if key not in ('equipment_inventory', 'customize_inventory'):
            # Canonicalize native float32 values before saving/comparing revisions.
            value = parse(schema, wire)
        if key in ('inventory_slots','boost_effects'):
            if any(row['AccountUid'] != account_uid for row in value['DataList']):
                raise ValueError('Collection entry belongs to another account')
        if key == 'inventory_revision':integer(value['InventoryRevision'],'InventoryRevision',2147483647)
        if key == 'active_user_type':integer(value['ActiveUserType'],'ActiveUserType',4)
        from progression_schemas import validate_progression
        validate_progression(key,value)
        from inventory_schemas import validate_inventory
        validate_inventory(account_uid,key,value)
        from rune_schemas import validate_runes
        validate_runes(account_uid,key,value)
        from support_items import validate_support
        validate_support(key,value)
        from shop_research_schemas import validate_shop_research
        validate_shop_research(account_uid,key,value)
        return value

    def load_collection(self, account_uid, key):
        from collection_schemas import initial_collection,ACCOUNT_SCOPED_COLLECTIONS
        integer(account_uid, 'AccountUid')
        if key == 'quest_info':
            # Repair legacy daily rows through the same validated transaction
            # used by quest updates before exposing them to native conditions.
            self._change_quests(account_uid, lambda value, db: {})
        initial = initial_collection(key)
        if key in ACCOUNT_SCOPED_COLLECTIONS:initial['AccountUid'] = account_uid
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():
                raise Missing('Account not found')
            row = db.execute('SELECT value_json,revision,updated_at FROM account_collections '
                             'WHERE account_uid=? AND collection_key=?',(account_uid,key)).fetchone()
            value = self._collection_value(account_uid,key,json.loads(row[0])) if row else initial
            return {'AccountUid':account_uid,'Collection':key,'Value':value,
                    'Revision':row['revision'] if row else 0,
                    'UpdatedAt':row['updated_at'] if row else None}

    @staticmethod
    def db_legacy_season(db,account_uid,key):
        row=db.execute('SELECT value_json FROM account_collections WHERE account_uid=? AND collection_key=?',(account_uid,key)).fetchone()
        if row:
            from client_state_migration import migrate
            migrate(key,json.loads(row[0]),db=db,uid=account_uid)

    def save_collection(self, account_uid, key, expected_revision, value):
        integer(account_uid,'AccountUid');integer(expected_revision,'ExpectedRevision')
        value = self._collection_value(account_uid,key,value)
        encoded = encode_collection_json(value)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():
                raise Missing('Account not found')
            row = db.execute('SELECT revision FROM account_collections WHERE account_uid=? AND collection_key=?',
                             (account_uid,key)).fetchone()
            revision = row[0] if row else 0
            if key=='season_info':
                old=self.db_legacy_season(db,account_uid,key)
            if revision != expected_revision:
                raise Conflict('Collection changed; reload before saving')
            store_collection_json(db, account_uid, key, encoded, revision=revision + 1)
            timestamp = db.execute('SELECT updated_at FROM account_collections WHERE account_uid=? AND collection_key=?',
                                   (account_uid,key)).fetchone()[0]
            return {'AccountUid':account_uid,'Collection':key,'Value':value,
                    'Revision':revision+1,'UpdatedAt':timestamp}

    def update_agit(self, account_uid, *, option=None, public_setting=None):
        """Serialize client changes with management writes in one SQL transaction.

        Options are merged by native Type. Local offline rules accept the five
        recovered option types and the three native access values. No inventory
        rewards or housing unlocks are implied by saving these preferences.
        """
        from collection_schemas import AGIT_OPTION
        from wire_schemas import encode, parse
        integer(account_uid,'AccountUid')
        if (option is None)==(public_setting is None):
            raise ValueError('Provide exactly one Agit change')
        if option is not None:
            option=parse(AGIT_OPTION,encode(AGIT_OPTION,option))
            types=[row['Type'] for row in option['Values']]
            if len(types)!=len(set(types)) or any(t not in range(5) for t in types):
                raise ValueError('Unknown or duplicate Agit option type')
        if public_setting is not None:
            integer(public_setting,'PublicSetting',2)

        def change(value, db):
            if option is not None:
                entries={entry['Type']:entry for entry in value['Option']['Values']}
                entries.update({entry['Type']:entry for entry in option['Values']})
                value['Option']['Values']=[entries[t] for t in sorted(entries)]
            else:value['PublicSetting']=public_setting
            return {'Value': value}

        return self._change_collection(account_uid, 'agit_inventory', change)

    def start_quests(self, account_uid, ids, *, before_commit=None):
        """Commit native quest starts atomically, preserving all existing progress.

        Only newly created or still-initial active quests are acknowledged.
        1440ac570 resets client condition counters on an acknowledgement, so
        completed or advanced entries must never be echoed as fresh starts.
        Main and side quest prerequisites come from the verified client catalog.
        """
        from quest_catalog import catalog,initial_quest,quest_info_by_id
        from gameplay_catalog import quests, recheck_active_prerequisites, retired_quest, story_start_allowed
        integer(account_uid,'AccountUid')
        if not isinstance(ids,list) or len(ids)>4096:raise ValueError('Invalid quest batch size')
        if any(type(tid) is not int for tid in ids):
            raise ValueError('Unknown quest template')
        ids=list(dict.fromkeys(ids))
        known=catalog()
        known_ids=[tid for tid in ids if tid in known]
        unknown_ids=[tid for tid in ids if tid not in known]
        if unknown_ids and not known_ids:
            raise ValueError('Unknown quest template')

        def change(value, db):
            event_ids = {tid for tid in known_ids if known[tid][0] == 2}
            issued_events = set()
            if event_ids:
                from challenge_progress import sync_requested_events
                event_ids, issued_events = sync_requested_events(db, account_uid, value, event_ids, create=True)
            special_ids = None
            if any(known[tid][0] == 18 for tid in known_ids):
                from command_orders import sync, PERIOD_FEATURE
                from session_state import write as write_feature
                special_ids, period, prior_periods = sync(db, account_uid, value)
            groups={group['QuestType']:group for group in value['QuestGroups']}
            existing=quest_info_by_id(value)
            selected = selected_player(db, account_uid)
            character_level = selected['level'] if selected else 1
            mastery=db.execute('SELECT level,exp FROM account_mastery WHERE account_uid=?',(account_uid,)).fetchone()
            mastery_level=mastery['level']
            accepted=[];created=[]
            beginner_ids = None
            dormant_ids = None
            for tid in known_ids:
                template = quests()[tid]
                if retired_quest(template):
                    continue
                kind,initial=initial_quest(tid)
                if kind == 5:
                    from challenge_progress import allowed
                    if not allowed(db, account_uid, tid, existing):
                        continue
                if kind == 2:
                    if tid not in event_ids:
                        continue
                    if tid in issued_events:
                        created.append(tid)
                        accepted.append(tid)
                        continue
                if kind == 14:
                    if beginner_ids is None:
                        from account_feedback_actions import active_beginner_quests
                        beginner_ids = active_beginner_quests(db, account_uid)
                    if tid not in beginner_ids:
                        continue
                if kind == 21:
                    if dormant_ids is None:
                        from dormant_quests import FEATURE, milestones
                        from session_state import read
                        cycle = read(db, account_uid, FEATURE, 0, None)
                        dormant_ids = milestones().keys() - set(cycle['paid']) if cycle else set()
                    if tid not in dormant_ids:
                        continue
                if kind == 18 and tid not in special_ids:
                    continue
                if kind in (17, 18) and any(q['QuestId'] != tid and q['CompleteState'] == 0
                                           for q in groups.get(kind, {}).get('QuestInfos', ())):
                    continue
                if tid not in existing or recheck_active_prerequisites(template):
                    if not story_start_allowed(template, existing, character_level=character_level, mastery_level=mastery_level,
                                               mastery_exp=mastery['exp'], character_tid=selected['template_id'] if selected else None):
                        continue
                if tid in existing:
                    previous=existing[tid]
                    if kind in (17,18) and previous['CompleteState']==2:
                        from runtime_content import by_id
                        definition=by_id('M1CommandQuestData').get(tid)
                        prior = prior_periods.get(tid) if kind == 18 else None
                        new_period = prior is not None and prior[2] <= period[1]
                        if definition and (new_period or previous['PlayCount'] < definition['PlayableMaxCount']):
                            initial['PlayCount'] = 0 if new_period else previous['PlayCount']
                            previous.clear();previous.update(initial)
                            created.append(tid);accepted.append(tid)
                    elif previous==(dict(initial,PlayCount=previous['PlayCount']) if kind in (2,17,18) else initial):accepted.append(tid)
                    continue
                if kind not in groups:
                    groups[kind]={'QuestType':kind,'QuestInfos':[]};value['QuestGroups'].append(groups[kind])
                groups[kind]['QuestInfos'].append(initial);existing[tid]=initial
                created.append(tid);accepted.append(tid)
            if special_ids is not None:
                for tid in created:
                    if tid in special_ids and known[tid][0] == 18 and prior_periods.get(tid) != period:
                        write_feature(db, account_uid, PERIOD_FEATURE, tid, period)
            return {'Accepted': accepted, 'Created': created, 'Unknown': unknown_ids}

        return self._change_quests(account_uid, change, before_commit=before_commit)

    def _change_collection(self, account_uid, key, change, *, after_write=None):
        from copy import deepcopy
        from collection_schemas import initial_collection
        integer(account_uid, 'AccountUid')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            row = db.execute('SELECT value_json,revision FROM account_collections '
                             'WHERE account_uid=? AND collection_key=?', (account_uid, key)).fetchone()
            old = self._collection_value(account_uid, key, json.loads(row[0])) if row else initial_collection(key)
            value = deepcopy(old)
            result = change(value, db)
            value = self._collection_value(account_uid, key, value)
            encoded = encode_collection_json(value)
            changed = value != old
            revision = (row['revision'] if row else 0) + int(changed)
            if changed:
                store_collection_json(db, account_uid, key, encoded, revision=revision)
            if after_write is not None:
                after_write(db, result)
            return dict(result, Revision=revision, Changed=changed)

    def _change_quests(self, account_uid, change, *, settle_unlocks=False, before_commit=None):
        def guarded(value, db):
            from challenge_progress import reconcile_daily
            reconcile_daily(value, db, account_uid)
            result = change(value, db)
            reconcile_daily(value, db, account_uid)
            return result

        def after_write(db, result):
            if settle_unlocks:
                from world_progress import unlock_completed
                result.setdefault('Notices', []).extend(unlock_completed(db, account_uid, result['Completed']))
            if before_commit is not None:
                before_commit(db)

        return self._change_collection(account_uid, 'quest_info', guarded,
                                       after_write=after_write if settle_unlocks or before_commit is not None else None)

    def advance_quests(self, account_uid, requests, *, rewards_enabled=False, force_complete=False, before_commit=None, play_samples=()):
        """Apply native local-client deltas using recovered target counts.

        Positive deltas are capped at each target (explicit local rule). A
        completed achievement awaits reward claim, matching 144480670. Auto
        XP rewards require the launcher's verified native state delivery path.
        Command quests await their native selectable-reward claim request.
        Client-side event/subcondition selection remains the event authority.
        """
        import copy
        from quest_catalog import REDUCED_BATTLEFIELDS, conditions
        from gameplay_catalog import recheck_active_prerequisites, retired_quest
        from world_progress import supported as unlock_supported
        from experience_rewards import supported as reward_supported,settle,UnsupportedReward
        if type(rewards_enabled) is not bool:raise ValueError('Invalid reward capability')
        if type(force_complete) is not bool or (force_complete and len(requests)!=1):raise ValueError('Invalid force completion batch')
        from progression_schemas import QUEST_INCREMENT_LIST
        from wire_schemas import encode,parse
        requests=parse(QUEST_INCREMENT_LIST,encode(QUEST_INCREMENT_LIST,{'requests':requests}))['requests']
        templates=conditions()
        for r in requests:
            integer(r['incCount'],'incCount',2147483647);integer(r['paramIndex'],'paramIndex',511)
            if r['questTid'] in templates and r['paramIndex']>=len(templates[r['questTid']]['CompleteConditions']):
                raise ValueError('Quest parameter index is outside its template')
        def change(value,db):
            special_ids = None
            if any(templates.get(r['questTid'], {}).get('QuestType') == 18 for r in requests):
                from command_orders import sync
                special_ids, _, _ = sync(db, account_uid, value)
            quests={q['QuestId']:(g['QuestType'],q) for g in value['QuestGroups'] for q in g['QuestInfos']}
            dormant_state = None
            dormant_paid = False
            if any(templates.get(r['questTid'], {}).get('QuestType') == 21 for r in requests):
                from dormant_quests import elapsed, milestones, FEATURE
                from session_state import write
                dormant_state, played_minutes = elapsed(db, account_uid, play_samples)
            responses=[];completed=[];character_changes={};notices=[]
            beginner_ids = None
            prerequisite_progress = None
            selected_tid = None
            if any(templates.get(r['questTid'], {}).get('RequiredCharacterIds') for r in requests):
                selected = selected_player(db, account_uid)
                selected_tid = selected['template_id'] if selected else None
            event_ids = {r['questTid'] for r in requests if r['questTid'] in quests and quests[r['questTid']][0] == 2}
            if event_ids:
                from challenge_progress import sync_requested_events
                event_ids, _ = sync_requested_events(db, account_uid, value, event_ids, create=False)
            for r in requests:
                tid,index,delta=r['questTid'],r['paramIndex'],r['incCount']
                result={'reason':1,'Param':{'Count':0,'Complete':False},'CompleteAll':False}
                responses.append(result)
                if tid not in templates:result['reason']=4;continue
                if tid not in quests:result['reason']=2;continue
                kind,q=quests[tid];template=templates[tid]
                if kind!=template['QuestType']:result['reason']=5;continue
                if kind == 2 and tid not in event_ids:
                    result['reason'] = 7
                    continue
                if kind in (5,6,15,16):
                    from challenge_progress import allowed
                    if not allowed(db,account_uid,tid,{k:v for k,(_,v) in quests.items()}):result['reason']=7;continue
                # Completed records retain their historical objective layout
                # across client updates and must not be settled a second time.
                if q['CompleteState']!=0:
                    result.update(reason=3,CompleteAll=True)
                    if index<len(q['QuestParams']):result['Param']=copy.deepcopy(q['QuestParams'][index])
                    continue
                if retired_quest(template) or (kind == 18 and tid not in special_ids):
                    result['reason'] = 7
                    continue
                if kind == 14:
                    if beginner_ids is None:
                        from account_feedback_actions import active_beginner_quests
                        beginner_ids = active_beginner_quests(db, account_uid, for_progress=True)
                    if tid not in beginner_ids:
                        result['reason'] = 7
                        continue
                if recheck_active_prerequisites(template):
                    from gameplay_catalog import named_quest_completed, story_start_allowed
                    if prerequisite_progress is None:
                        prerequisite_progress = {key: entry for key, (_, entry) in quests.items()}
                    if not story_start_allowed(template, prerequisite_progress, character_tid=selected_tid):
                        result['reason'] = 7
                        continue
                    objective = template['CompleteConditions'][index]
                    if template['RequiredCharacterIds'] and objective['Type'] == 1 and delta > 0:
                        params = objective['Params']
                        if len(params) != 2 or params[0] != 'Id' or not named_quest_completed(prerequisite_progress, params[1]):
                            result['reason'] = 7
                            continue
                if len(q['QuestParams'])!=len(template['CompleteConditions']):raise ValueError('Stored quest conditions disagree with template')
                param=q['QuestParams'][index];result['Param']=copy.deepcopy(param)
                target=template['CompleteConditions'][index]['Count']
                updated={'Count':max(param['Count'],min(target,param['Count']+delta)),'Complete':False}
                if tid in REDUCED_BATTLEFIELDS and not param['Complete'] and param['Count'] > target:
                    updated['Count'] = target
                if kind == 21:
                    if dormant_state is None or tid not in milestones() or tid in dormant_state['paid'] or force_complete:
                        result['reason'] = 7
                        continue
                    if delta > 0:
                        updated['Count'] = max(param['Count'], min(target, played_minutes))
                if kind == 16:
                    from challenge_progress import daily_bonus_progress
                    try:
                        limit = daily_bonus_progress(db, account_uid, tid,
                                                     {key: entry for key, (_, entry) in quests.items()})
                    except UnsupportedReward:
                        result['reason'] = 7
                        continue
                    if limit is not None:
                        # Cap before settlement and before copying the response;
                        # stale client deltas cannot advance today's bonus.
                        updated['Count'] = min(updated['Count'], limit)
                updated['Complete']=updated['Count']>=target
                all_done=all((updated if i==index else p)['Complete'] for i,p in enumerate(q['QuestParams']))
                if force_complete:
                    from gameplay_catalog import forced_finish_allowed
                    mastery=db.execute('SELECT level FROM account_mastery WHERE account_uid=?',(account_uid,)).fetchone()
                    if not forced_finish_allowed(template,{key:row for key,(_,row) in quests.items()},
                                                 mastery_level=mastery['level'] if mastery else None):
                        result['reason']=7;continue
                    updated={'Count':target,'Complete':True};all_done=True
                if all_done:
                    if not unlock_supported(tid):
                        result['reason']=7;continue
                    if kind in (5,6,15,16):
                        from challenge_progress import settle as settle_challenge
                        if template['HasCompletionRewards']:result['reason']=7;continue
                        db.execute('SAVEPOINT challenge_reward_delivery')
                        try:challenge_notices=settle_challenge(db,account_uid,tid,{k:v for k,(_,v) in quests.items()})
                        except (UnsupportedReward,ValueError,KeyError):
                            db.execute('ROLLBACK TO challenge_reward_delivery');db.execute('RELEASE challenge_reward_delivery')
                            result['reason']=7;continue
                        db.execute('RELEASE challenge_reward_delivery');notices.extend(challenge_notices)
                    if kind not in (8,17,18) and template['HasCompletionRewards']:
                        if not reward_supported(tid):
                            result['reason']=7;continue
                        db.execute('SAVEPOINT quest_reward_delivery')
                        try:
                            updates,reward_notices=settle(db,account_uid,tid,quest_snapshot=value)
                            # Max-level characters can complete item/currency/XP
                            # quests even while the world XP bridge is loading.
                            # A real level/EXP change still needs that delivery.
                            if updates and not rewards_enabled:
                                raise UnsupportedReward('Character delivery not ready')
                        except UnsupportedReward:
                            db.execute('ROLLBACK TO quest_reward_delivery')
                            db.execute('RELEASE quest_reward_delivery')
                            result['reason']=7;continue
                        db.execute('RELEASE quest_reward_delivery')
                        character_changes.update((state['Uid'],state) for state in updates)
                        notices.extend(reward_notices)
                q['QuestParams'][index]=updated;result['Param']=copy.deepcopy(updated);result['CompleteAll']=all_done
                if force_complete:q['QuestParams']=[{'Count':c['Count'],'Complete':True} for c in template['CompleteConditions']]
                if all_done:
                    if kind == 21:
                        dormant_state['paid'].append(tid)
                        dormant_paid = True
                    q['CompleteState']=1 if kind in (8,17,18) else 2;q['PlayCount']+=1;completed.append(tid)
                    value['TracingQuestInfos']=[t for t in value['TracingQuestInfos'] if t['QuestTId']!=tid]
            if dormant_paid:
                write(db, account_uid, FEATURE, 0, dormant_state)
            return {'Responses':responses,'Completed':completed,'CharacterChanges':list(character_changes.values()),'Notices':notices}
        return self._change_quests(account_uid,change,settle_unlocks=True,before_commit=before_commit)

    def load_unlocked_fields(self, account_uid):
        from world_progress import load
        integer(account_uid,'AccountUid')
        with self.connection() as db:
            # Repair missing baseline camps once, together with the read snapshot.
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():raise Missing('Account not found')
            value,revision=load(db,account_uid)
            return {'Value':value,'Revision':revision}

    def mark_field_entered(self, account_uid, map_id, *, map_sub_data=None):
        from world_progress import mark_entered
        integer(account_uid,'AccountUid');integer(map_id,'MapTemplateId',2147483647)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():raise Missing('Account not found')
            return mark_entered(db,account_uid,map_id,map_sub_data=map_sub_data)

    def cancel_quest(self, account_uid, tid, *, before_commit=None):
        """Cancel an active quest atomically; completed rewards cannot be reset."""
        from quest_catalog import catalog
        from gameplay_catalog import quests, retired_quest
        integer(tid,'QuestTid',2147483647)
        if tid not in catalog():raise ValueError('Unknown quest template')
        def change(value,db):
            found=next((q for g in value['QuestGroups'] for q in g['QuestInfos'] if q['QuestId']==tid),None)
            if found is None:return {'Cancelled':True}
            if found['CompleteState']!=0 or retired_quest(quests()[tid]):return {'Cancelled':False}
            command = None
            if catalog()[tid][0] in (17,18):
                from runtime_content import by_id
                command = by_id('M1CommandQuestData')[tid]
                if not command['IsCancelable']:
                    return {'Cancelled':False}
            from command_orders import cancel_active
            cancel_active(value, found, command)
            return {'Cancelled':True}
        return self._change_quests(account_uid,change,before_commit=before_commit)

    def track_quest(self, account_uid, tid, tracking_type, enable=True):
        """Persist one-way tracking intent; native reload validates path guides."""
        from quest_catalog import catalog,quest_info_by_id
        from gameplay_catalog import quests as quest_templates, retired_quest
        integer(tid,'QuestTid',2147483647);integer(tracking_type,'TrackingType',1)
        if type(enable) is not bool or tid not in catalog():raise ValueError('Invalid tracking request')
        kind=catalog()[tid][0]
        if enable and retired_quest(quest_templates()[tid]):raise ValueError('Quest is retired')
        def bucket(t):
            if t in (0,10):return 0
            if t in (3,13,17,18):return 3
            if t==14:return 14
            return None
        def change(value,db):
            quests=quest_info_by_id(value)
            if enable and (tid not in quests or quests[tid]['CompleteState']!=0):raise ValueError('Quest is not active')
            entries={r['QuestTId']:r for r in value['TracingQuestInfos']}
            if enable:
                group=bucket(kind)
                if group is not None:
                    entries={key:r for key,r in entries.items() if key==tid or bucket(r['QuestType'])!=group}
                if tracking_type==1:
                    for r in entries.values():r['TracingInfo']&=1
                entry=entries.setdefault(tid,{'QuestTId':tid,'QuestType':kind,'TracingInfo':0})
                entry['TracingInfo']|=3 if tracking_type==1 else 1
            elif tid in entries:
                entries[tid]['TracingInfo']&=1 if tracking_type==1 else 0
            value['TracingQuestInfos']=[entries[key] for key in sorted(entries) if entries[key]['TracingInfo']]
            return {}
        return self._change_quests(account_uid,change)

    def load_filter(self, account_uid, key):
        integer(account_uid, 'AccountUid')
        if key not in ('junk_item_filter', 'junk_ancestor_filter'):
            raise ValueError('Unknown filter preference')
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            row = db.execute('SELECT value_json FROM account_preferences WHERE account_uid=? AND preference_key=?',
                             (account_uid,key)).fetchone()
            # A persisted row is authoritative, including saves from older builds
            # which echoed the request's default-false flag.
            return dict(json.loads(row[0]),HasSavedJunkFilter=True) if row else {'HasSavedJunkFilter':False, 'KeyValues':[]}

    def selected_character(self, account_uid):
        integer(account_uid,'AccountUid')
        with self.connection() as db:
            row=db.execute('SELECT character_uid FROM account_character_selection WHERE account_uid=?',
                           (account_uid,)).fetchone()
            return row[0] if row else 0

    def select_character(self, account_uid, uid):
        integer(account_uid,'AccountUid');integer(uid,'Uid')
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM characters WHERE uid=? AND account_uid=?',(uid,account_uid)).fetchone():
                raise Missing('Character not owned by account')
            db.execute('''INSERT INTO account_character_selection VALUES(?,?)
                ON CONFLICT(account_uid) DO UPDATE SET character_uid=excluded.character_uid''',(account_uid,uid))

    def save_filter(self, account_uid, key, value):
        integer(account_uid, 'AccountUid')
        from wire_schemas import JUNK_ITEM_FILTER, JUNK_ANCESTOR_FILTER, encode
        schemas = {'junk_item_filter':JUNK_ITEM_FILTER,'junk_ancestor_filter':JUNK_ANCESTOR_FILTER}
        if key not in schemas: raise ValueError('Unknown filter preference')
        encode(schemas[key],value)  # Validate before beginning the SQL write.
        value=dict(value,HasSavedJunkFilter=True)
        encoded = json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if len(encoded.encode('utf-8')) > 1048576: raise ValueError('Filter exceeds 1 MiB')
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?', (account_uid,)).fetchone():
                raise Missing('Account not found')
            db.execute('''INSERT INTO account_preferences(account_uid,preference_key,value_json) VALUES(?,?,?)
                ON CONFLICT(account_uid,preference_key) DO UPDATE SET value_json=excluded.value_json''',
                (account_uid,key,encoded))

    def load_option_preset(self, account_uid, category, index=None):
        integer(account_uid,'AccountUid');integer(category,'Category',2147483647)
        if index is not None: integer(index,'LoadoutIndex',2147483647)
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():
                raise Missing('Account not found')
            if index is None:
                selected=db.execute('SELECT loadout_index FROM option_preset_selection WHERE account_uid=? AND category=?',
                                    (account_uid,category)).fetchone()
                index=selected[0] if selected else 0
            row=db.execute('SELECT value_json FROM option_presets WHERE account_uid=? AND category=? AND loadout_index=?',
                           (account_uid,category,index)).fetchone()
            return json.loads(row[0]) if row else {'LoadoutIndex':index,'PrologueFinished':False,'FeatureList':[]}

    def save_option_preset(self, account_uid, category, value):
        from wire_schemas import OPTION_PRESET,encode
        integer(account_uid,'AccountUid');integer(category,'Category',2147483647)
        encode(OPTION_PRESET,value);integer(value['LoadoutIndex'],'LoadoutIndex',2147483647)
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():
                raise Missing('Account not found')
            previous=db.execute('''SELECT value_json FROM option_presets
                WHERE account_uid=? AND category=? AND loadout_index=?''',
                (account_uid,category,value['LoadoutIndex'])).fetchone()
            # 3454 arrives in batches of changed features, not a complete snapshot.
            # Preserve other Type values and serialize the merge in one transaction.
            features={f['Type']:f for f in json.loads(previous[0])['FeatureList']} if previous else {}
            features.update({f['Type']:f for f in value['FeatureList']})
            merged=dict(value,FeatureList=[features[k] for k in sorted(features)])
            encode(OPTION_PRESET,merged)
            encoded=json.dumps(merged,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            if len(encoded.encode('utf-8'))>1048576: raise ValueError('Preset exceeds 1 MiB')
            db.execute('''INSERT INTO option_presets VALUES(?,?,?,?)
                ON CONFLICT(account_uid,category,loadout_index) DO UPDATE SET value_json=excluded.value_json''',
                (account_uid,category,value['LoadoutIndex'],encoded))

    def select_option_preset(self, account_uid, category, index):
        integer(account_uid,'AccountUid');integer(category,'Category',2147483647);integer(index,'LoadoutIndex',2147483647)
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM accounts WHERE uid=?',(account_uid,)).fetchone():
                raise Missing('Account not found')
            db.execute('''INSERT INTO option_preset_selection VALUES(?,?,?)
                ON CONFLICT(account_uid,category) DO UPDATE SET loadout_index=excluded.loadout_index''',
                (account_uid,category,index))

    def save(self, uid, expected_revision, record):
        integer(uid, 'Uid'); integer(expected_revision, 'ExpectedRevision')
        if not isinstance(record, dict):
            raise ValueError('Character must be an object')
        allowed = {'Uid','AccountUid','Tid','Exp','Level','MaxLevel','ResetCount','State','Revision','UpdatedAt'}
        if set(record) - allowed:
            raise ValueError('Unknown top-level fields; place extra data inside State')
        if 'Uid' in record and integer(record['Uid'], 'Uid') != uid:
            raise ValueError('Uid cannot change')
        tid = record.get('Tid')
        if not isinstance(tid, dict) or set(tid) != {'Id'}:
            raise ValueError('Tid must be an object containing only Id')
        values = [integer(tid['Id'], 'Tid.Id',2147483647), integer(record.get('Exp'),'Exp')]
        values += [integer(record.get(k),k,2147483647) for k in ['Level','MaxLevel','ResetCount']]
        state = record.get('State',{})
        if not isinstance(state,dict):
            raise ValueError('State must be an object')
        encoded = json.dumps(state,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if len(encoded.encode('utf-8')) > 1048576:
            raise ValueError('State exceeds 1 MiB')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            current = self._read(db,uid)
            if 'AccountUid' in record and integer(record['AccountUid'],'AccountUid') != current['AccountUid']:
                raise ValueError('AccountUid cannot change')
            if current['Revision'] != expected_revision:
                raise Conflict(f'Stale revision; current revision is {current["Revision"]}')
            db.execute("""UPDATE characters SET template_id=?,exp=?,level=?,max_level=?,reset_count=?,
                state_json=?,revision=revision+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE uid=?""", (*values,encoded,uid))
            return self._read(db,uid)

    def backup(self,destination):
        target=Path(destination).resolve()
        target.parent.mkdir(parents=True,exist_ok=True)
        # Exclusive creation avoids overwriting an existing database or the source.
        with target.open('xb'):
            pass
        dest=sqlite3.connect(target)
        try:
            with self.connection() as source:
                source.backup(dest)
        finally:
            dest.close()
        return str(target)
