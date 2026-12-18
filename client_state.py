"""Machine graphics/cache storage survives account imports and profile backups."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import sqlite3
import uuid
from contextlib import closing

def _checked(path):
    path=Path(path)
    for item in (path,*path.parents):
        if item.is_symlink() or item.is_junction():raise ValueError('客户端设置目录不能使用链接。')
    return path.resolve()

def _copy_missing(source,destination,copied):
    if not source.is_file() or destination.exists():return
    _checked(source);_checked(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    wal=Path(str(source)+'-wal')
    # Driver caches can be SQLite databases. Include any committed WAL pages,
    # never copy lock/shared-memory files or delete the source cache.
    with source.open('rb') as stream:header=stream.read(16)
    temporary=destination.with_name(destination.name+'.adopt-'+uuid.uuid4().hex+'.tmp')
    try:
        if header==b'SQLite format 3\0' and wal.exists() and wal.stat().st_size:
            with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(temporary)) as dst:src.backup(dst)
        else:
            with source.open('rb') as src,temporary.open('xb') as dst:shutil.copyfileobj(src,dst)
            shutil.copystat(source,temporary)
        try:temporary.rename(destination)
        except FileExistsError:return
        copied.append(str(destination))
    finally:temporary.unlink(missing_ok=True)

def prepare_client_state(root,profile):
    root=_checked(root);old=_checked(profile['directory']);aid=profile['account_id']
    if not re.fullmatch('[0-9a-f]{32}',aid):raise ValueError('客户端设置的账号标识无效。')
    base=_checked(root/'data/client/785335')
    user=_checked(base/'accounts'/aid)
    windows=_checked(base/'profile')
    temp=_checked(base/'temp')
    copied=[]
    saved=old/'client/Saved'
    # Only this account's native settings/save files and graphics pipeline cache;
    # launcher credentials, databases, sessions and web cache are not adopted.
    for folder in ('Config','SaveGames','PipelineCaches'):
        source=saved/folder
        if source.is_dir():
            for path in source.rglob('*'):
                if path.is_file() and path.suffix.lower() in ('.ini','.sav','.upipelinecache'):
                    _copy_missing(path,user/'Saved'/path.relative_to(saved),copied)
    if saved.is_dir():
        for path in saved.glob('*.upipelinecache'):_copy_missing(path,user/'Saved'/path.name,copied)
    for parent in ('AppData/Local','local'):
        for cache in ('D3DSCache','AMD/DxCache','AMD/DxcCache'):
            source=old/'profile'/parent/cache
            if source.is_dir():
                for path in source.rglob('*'):
                    if path.is_file() and not path.name.endswith(('-wal','-shm','-journal')):
                        _copy_missing(path,windows/'AppData/Local'/cache/path.relative_to(source),copied)
    for folder in (user,windows/'AppData/Local',windows/'AppData/Roaming',temp):folder.mkdir(parents=True,exist_ok=True)
    receipt=base/'client-state-layout.json'
    if not receipt.exists():
        receipt.write_text(json.dumps({'version':1,'client_revision':785335,'account_data_separate':True},indent=2)+'\n',encoding='utf8')
    return dict(user=user,profile=windows,local=windows/'AppData/Local',roaming=windows/'AppData/Roaming',temp=temp,adopted_files=copied)

def environment(state):
    return {'USERPROFILE':state['profile'],'APPDATA':state['roaming'],'LOCALAPPDATA':state['local'],'TEMP':state['temp'],'TMP':state['temp']}


from contextlib import ExitStack, contextmanager
from types import SimpleNamespace


def _nickname_existing_store(path):
    from storage import Store

    class ExistingStore(Store):
        def __init__(self, path):
            # The caller admitted this existing schema-23 file. The normal Store
            # constructor repairs gameplay state and is intentionally not used.
            self.path = path

        @contextmanager
        def connection(self):
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=rw', uri=True, timeout=10)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('PRAGMA busy_timeout=10000')
                with db:
                    yield db

    return ExistingStore(path)


def rename_profile(root, request, *, local_path, inspect_profile):
    """Use the existing nickname rule and local identity; never rename a login."""
    if (not isinstance(request, dict)
            or set(request) != {'directory', 'expected_uid', 'expected_name', 'new_name'}
            or type(request['expected_uid']) is not int or request['expected_uid'] <= 0
            or not isinstance(request['directory'], str)
            or not isinstance(request['expected_name'], str) or not request['expected_name']
            or not isinstance(request['new_name'], str)):
        raise ValueError('改名请求无效，请重新读取所选存档。')
    directory = local_path(request['directory'])
    if not directory.is_dir():
        raise ValueError('所选存档目录不存在；不会创建替代进度。')

    if not (directory/'world-profile-785335.json').is_file():
        raise ValueError('请先创建并切换到 785335 独立测试档后再改名。')

    from launcher_accounts import InstanceLock, LoginError
    from local_licensing import LocalLicenseClient
    from world_compat_785335 import FreshWorldProfile785335, CLIENT_SHA256
    from gm_bulk import rename
    from gm_safety import backup, validate_login
    from runtime_content import bind_authorized, unbind
    from protocol import Reader, string

    with ExitStack() as stack:
        def lock(folder):
            try:
                held = InstanceLock(folder)
            except LoginError as exc:
                raise ValueError('当前存档正在使用，请停止游戏和其他存档操作后再改名。') from exc
            stack.callback(held.close)

        lock(directory)
        profile = inspect_profile(directory)
        save = local_path(profile['save'])
        lock(save.parent)  # The same per-save lock held by launcher_runtime.run.
        uid = request['expected_uid']
        if profile['uid'] != uid:
            raise ValueError('所选存档的账号已变化，请重新读取后再改名。')

        store = _nickname_existing_store(save)
        protected = {path: path.read_bytes() for path in (
            directory/'world-profile-785335.json', directory/'migration-receipt.json',
            directory/'licensing/local-session.json', directory/'licensing/local-device.json')
            if path.is_file()}
        client = LocalLicenseClient(Path(root)/'backend', directory)
        stack.callback(client.close)
        if not client.restore():
            raise ValueError('当前存档的本地登录记录已失效，请重新选择存档。')
        account = client.account
        if (account is None or account.account_id != profile['account_id']
                or account.username != profile['username']
                or local_path(client.accounts.save_path(account)) != save):
            raise ValueError('本地登录与所选存档不一致，未改名。')
        client.validate_local()
        bind_authorized(client)
        stack.callback(unbind)

        def guard():
            client.validate_local()
            current = inspect_profile(directory)
            if any(current[key] != profile[key] for key in ('directory', 'account_id', 'username', 'save', 'uid')):
                raise ValueError('所选存档的归属已变化，未改名。')
            if any(not path.is_file() or path.read_bytes() != raw for path, raw in protected.items()):
                raise ValueError('存档归属或导入记录已变化，未改名。')
            FreshWorldProfile785335(store, directory/'world-profile-785335.json',
                                   verified_game_sha256=CLIENT_SHA256)

        guard()
        with store.connection() as db:
            row = db.execute('SELECT uid,name,created_at FROM accounts').fetchone()
            identity = tuple(row)
            if row['uid'] != uid or row['name'] != request['expected_name']:
                raise ValueError('昵称已变化，请重新读取当前昵称后再改名。')
        backup_path = backup(store, {'backup_before_edit': True})
        with store.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            guard()
            row = db.execute('SELECT uid,name,created_at FROM accounts').fetchone()
            if tuple(row) != identity:
                raise ValueError('存档在改名前发生变化，请重新读取。')
            result = rename(SimpleNamespace(db=db, uid=uid), request['new_name'])
            name = result['游戏昵称']
            if Reader(string(name)).string() != name:
                raise ValueError('昵称无法按客户端文字格式保存，未改名。')
            # Snapshot validation may lazily add compatibility state. Keep its real
            # wire checks, but discard those side effects so this action edits only name.
            db.execute('SAVEPOINT nickname_projection')
            try:
                validate_login(store, db, uid)
            finally:
                db.execute('ROLLBACK TO nickname_projection')
                db.execute('RELEASE nickname_projection')
            guard()
            row = db.execute('SELECT uid,name,created_at FROM accounts').fetchone()
            if (row['uid'], row['created_at']) != (identity[0], identity[2]) or row['name'] != name:
                raise ValueError('改名后的账号校验未通过，未保存。')
        return dict(profile, old_game_name=result['原游戏昵称'], game_name=name,
                    changed=name != result['原游戏昵称'], backup=backup_path)
