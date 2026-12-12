'''Portable fresh-account profile for the explicitly selected tester save root.

This module admits only accounts created once by the bundled local identity API.
Existing V71 accounts require a separately declared, identity-bound import receipt.
Gameplay rows are retained; new native tail fields are projected without altering old values.
'''
from copy import deepcopy
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
import stat

from protocol import ProtocolError

PROTOCOL_REVISION = 773919
CLIENT_SHA256 = '59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'
BACKEND = Path(__file__).absolute().parent
MANIFEST_NAME = 'world-profile-773919.json'
PATH_FORMAT = 'relative-to-manifest-parent-v1'
ROW_KEYS = {'VehicleId', 'SelectedLoadoutIndex', 'BuyLoadoutSlotCount', 'Infos'}
# A game nickname is mutable profile data, not the local account identity.
MUTABLE_ACCOUNT_NAME = True


def checked_path(value, *, exists=False):
    path = Path(value)
    if not path.is_absolute() or '..' in path.parts:
        raise ProtocolError('Tester profile requires an explicit absolute path')
    for current in (path, *path.parents):
        try:
            attributes = current.lstat().st_file_attributes
        except FileNotFoundError:
            continue
        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ProtocolError('Tester profile path contains a reparse point')
    return path.resolve(strict=exists)


def scoped_paths(data_root, manifest_path, purpose, *, manifest_name=MANIFEST_NAME):
    if purpose != 'tester-local':
        raise ProtocolError('Unknown tester profile purpose')
    data = checked_path(data_root, exists=True)
    manifest = checked_path(manifest_path)
    backend = checked_path(BACKEND, exists=True)
    if backend.name != 'backend':
        raise ProtocolError('Tester profile requires the bundled backend')
    bundle = backend.parent
    reserved = (backend, bundle/'runtime', bundle/'app', bundle/'adapter', bundle/'config')
    if not data.is_dir() or data == bundle or any(data.is_relative_to(root) or root.is_relative_to(data) for root in reserved):
        raise ProtocolError('Tester data root overlaps installation files')
    if manifest != data / manifest_name:
        raise ProtocolError('Tester profile manifest must belong to the selected data root')
    return data, manifest


def require_target(verified_game_sha256):
    if not isinstance(verified_game_sha256, str) or verified_game_sha256.lower() != CLIENT_SHA256:
        raise ProtocolError('World profile requires the verified773919 game digest')


def prepare_fresh_account(source_root, data_root, manifest_path, *, verified_game_sha256, purpose):
    return _prepare_fresh_account(source_root, data_root, manifest_path,
        verified_game_sha256=verified_game_sha256, purpose=purpose, profile_type=FreshWorldProfile773919)


def _prepare_fresh_account(source_root, data_root, manifest_path, *, verified_game_sha256, purpose, profile_type):
    '''Create once through the existing local identity API, preserving every ownership check.'''
    profile_type.require_target(verified_game_sha256)
    data, manifest_path = scoped_paths(data_root, manifest_path, purpose, manifest_name=profile_type.manifest_name)
    source = checked_path(source_root, exists=True)
    if source != checked_path(BACKEND, exists=True):
        raise ProtocolError('Fresh account source is not this bundled backend')
    if any(data.iterdir()):
        raise ProtocolError('Tester data root must be empty; existing or partial progress is not reset')
    from launcher_accounts import InstanceLock
    from local_licensing import LocalLicenseClient
    lock = InstanceLock(data)
    client = None
    try:
        if any(path.name != 'launcher.lock' for path in data.iterdir()):
            raise ProtocolError('Tester data root changed during preparation')
        client = LocalLicenseClient(source, data)
        client.login('OfflinePlayer_' + secrets.token_hex(5), secrets.token_urlsafe(32))
        if client.account.created is not True:
            raise ProtocolError('Tester profile did not create a fresh account')
        store = client.accounts.open_save(client.account, repair=False)
        with store.connection() as db:
            rows = db.execute('SELECT uid,name,created_at FROM accounts').fetchall()
            schema = db.execute('PRAGMA user_version').fetchone()[0]
        if len(rows) != 1 or schema != 23 or store.list_characters(rows[0]['uid']):
            raise ProtocolError('Tester profile must begin with zero characters')
        aid = client.account.account_id
        expected = data / 'saves' / aid / 'characters.sqlite3'
        if checked_path(store.path, exists=True) != expected:
            raise ProtocolError('New tester Store is outside its selected root')
        record = {'schema': profile_type.fresh_record_schema, 'purpose': purpose,
            'path_format': PATH_FORMAT, 'data_root': '.',
            'protocol_revision': profile_type.protocol_revision, 'client_sha256': profile_type.client_sha256,
            'prepared_by': 'LocalLicenseClient.login/new-account',
            'account_id': aid, 'username': client.account.username,
            'game_uid': rows[0]['uid'], 'account_created_at': rows[0]['created_at'],
            'store_path': 'saves/' + aid + '/characters.sqlite3',
            'initial_character_count': 0, 'initial_schema_user_version': 23,
            'original_account_imported': False, 'password_or_ticket_recorded': False,
            'created_utc': datetime.now(timezone.utc).isoformat()}
        with manifest_path.open('x', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        return record
    finally:
        try:
            if client is not None:
                client.close()
        finally:
            lock.close()


class FreshWorldProfile773919:
    protocol_revision = PROTOCOL_REVISION
    client_sha256 = CLIENT_SHA256
    manifest_name = MANIFEST_NAME
    fresh_record_schema = 'tfd.fresh-world-profile773919.v1'
    imported_record_schema = 'tfd.imported-world-profile773919.v1'

    @classmethod
    def require_target(cls, verified_game_sha256):
        if not isinstance(verified_game_sha256, str) or verified_game_sha256.lower() != cls.client_sha256:
            raise ProtocolError(f'World profile requires the verified{cls.protocol_revision} game digest')

    def __init__(self, store, manifest_path, *, verified_game_sha256):
        self.require_target(verified_game_sha256)
        path = checked_path(manifest_path, exists=True)
        data, expected_manifest = scoped_paths(path.parent, path, 'tester-local', manifest_name=self.manifest_name)
        raw = path.read_bytes()
        if len(raw) > 65536:
            raise ProtocolError('Tester profile manifest is too large')
        record = json.loads(raw.decode('utf-8-sig'))
        imported=record.get('schema')==self.imported_record_schema
        selected_import=imported and record.get('purpose')=='v71-selected-save-import'
        single_file_import=imported and record.get('purpose')=='v71-single-file-import'
        if (path != expected_manifest or record.get('schema') not in (self.fresh_record_schema,self.imported_record_schema)
                or record.get('purpose') != ('v71-single-file-import' if single_file_import else 'v71-selected-save-import' if selected_import else 'v71-password-verified-import' if imported else 'tester-local')
                or record.get('path_format') != PATH_FORMAT or record.get('data_root') != '.'):
            raise ProtocolError('Tester profile origin or relative path format mismatch')
        if (record.get('protocol_revision') != self.protocol_revision or record.get('client_sha256') != self.client_sha256
                or record.get('prepared_by') != ('V71.single-file-selection/sqlite-backup' if single_file_import else 'V71.explicit-selection/sqlite-backup' if selected_import else 'V71.password-verified/sqlite-backup' if imported else 'LocalLicenseClient.login/new-account')
                or type(record.get('initial_character_count')) is not int or (record.get('initial_character_count') < 0 if imported else record.get('initial_character_count') != 0)
                or record.get('initial_schema_user_version') != 23
                or record.get('original_account_imported') is not imported
                or record.get('password_or_ticket_recorded') is not False):
            raise ProtocolError(f'Account is not a declared fresh{self.protocol_revision} tester profile')
        if imported:
            receipt_path=checked_path(data/'migration-receipt.json',exists=True)
            receipt_raw=receipt_path.read_bytes()
            receipt=json.loads(receipt_raw)
            if (hashlib.sha256(receipt_raw).hexdigest()!=record.get('migration_receipt_sha256')
                    or receipt.get('schema')!=('tfd.single-file-import-receipt.v3' if single_file_import else 'tfd.v71-selected-import-receipt.v2' if selected_import else 'tfd.v71-import-receipt.v1')
                    or receipt.get('password_verified') is not (False if selected_import or single_file_import else True) or receipt.get('password_recorded') is not False
                    or receipt.get('original_rows_preserved') is not True
                    or receipt.get('account_id')!=record.get('account_id') or receipt.get('game_uid')!=record.get('game_uid')
                    or receipt.get('initial_character_count')!=record.get('initial_character_count')
                    or receipt.get('confirmed_game_name')!=record.get('game_username')):
                raise ProtocolError('Imported profile does not have a matching migration receipt')
            if selected_import and (receipt.get('selection_confirmed') is not True
                    or receipt.get('selection_method')!='explicit-local-save'
                    or receipt.get('selected_account_id')!=record.get('account_id')
                    or any(not isinstance(receipt.get(key),str) or not re.fullmatch('[0-9a-f]{64}',receipt[key])
                           for key in ('source_account_sha256','source_game_sha256'))):
                raise ProtocolError('Imported profile does not have an explicit local save selection')
            if single_file_import and (receipt.get('selection_confirmed') is not True
                    or receipt.get('selection_method')!='explicit-character-file'
                    or receipt.get('selected_account_id')!=record.get('account_id')
                    or receipt.get('source_launcher_account_imported') is not False
                    or receipt.get('local_launcher_account_created') is not True
                    or 'source_account_sha256' in receipt
                    or not isinstance(receipt.get('source_game_sha256'),str)
                    or not re.fullmatch('[0-9a-f]{64}',receipt['source_game_sha256'])):
                raise ProtocolError('Single-file import requires an explicit file selection and new local identity')
        aid = record.get('account_id')
        if not isinstance(aid, str) or not re.fullmatch('[0-9a-f]{32}', aid):
            raise ProtocolError('Tester account identity is invalid')
        relative_store = 'saves/' + aid + '/characters.sqlite3'
        expected = data / 'saves' / aid / 'characters.sqlite3'
        if (record.get('store_path') != relative_store
                or checked_path(expected, exists=True) != expected
                or checked_path(store.path, exists=True) != expected):
            raise ProtocolError('Tester profile does not own this Store')
        self.manifest_path = path
        self.manifest_sha256 = hashlib.sha256(raw).hexdigest()
        self.store_path, self.record = expected, record
        from wire_schemas import private_world_response_schema
        self.schema = private_world_response_schema(protocol_revision=self.protocol_revision, client_sha256=verified_game_sha256)
        self.bind(store)

    def bind(self, store):
        if checked_path(store.path, exists=True) != self.store_path:
            raise ProtocolError('Tester profile Store changed')
        with closing(sqlite3.connect(self.store_path.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            rows = db.execute('SELECT uid,name,created_at FROM accounts').fetchall()
            version = db.execute('PRAGMA user_version').fetchone()[0]
        identity = (self.record.get('game_uid'), self.record.get('account_created_at'))
        stored_identity = [(row[0], row[2]) for row in rows]
        if type(identity[0]) is not int or stored_identity != [identity] or version != 23:
            raise ProtocolError('Tester account identity or schema changed')

    def project(self, snapshot, account):
        if account.get('AccountUid') != self.record['game_uid'] or snapshot.get('Account', {}).get('AccountUid') != self.record['game_uid']:
            raise ProtocolError('World snapshot belongs to a different fresh account')
        original = deepcopy(snapshot)
        projected = deepcopy(snapshot)
        rows = projected['Account']['Inventory']['VehiclePartsInfos']
        if not isinstance(rows, list):
            raise ProtocolError('Vehicle parts must be an explicit array')
        for row in rows:
            if not isinstance(row, dict) or set(row) not in (ROW_KEYS, ROW_KEYS | {'Native18Groups'}):
                raise ProtocolError('Unknown vehicle parts structure in fresh profile')
            if 'Native18Groups' not in row:
                # Both pinned profiles restore the proved M1VehicleLoadoutInfo groups by loadout index.
                # Project the saved slots into that view, preserving the legacy Infos.
                groups = {}
                for part in row['Infos']:
                    index = part['LoadoutIndex']
                    group = groups.setdefault(index, dict(
                        Native00=index, Native08=part['LoadoutName'], Native18Parts=[]))
                    group['Native18Parts'].append(part.copy())
                row['Native18Groups'] = list(groups.values())
        from wire_schemas import encode
        encode(self.schema, projected)  # Strict supplied tails and every old field.
        restored = deepcopy(projected)
        for before, row in zip(original['Account']['Inventory']['VehiclePartsInfos'], restored['Account']['Inventory']['VehiclePartsInfos']):
            if 'Native18Groups' not in before:
                row.pop('Native18Groups')
        if snapshot != original or restored != original:
            raise ProtocolError('World profile changed existing snapshot fields')
        return projected
