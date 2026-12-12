"""Explicitly selected, copy-only V71 import; never reset or edit a source save."""
from collections import Counter
from contextlib import closing, contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parent

def move_directory(source,target):
    # A freshly closed SQLite directory may still be held briefly by an indexer.
    for attempt in range(30):
        try:source.rename(target);return
        except PermissionError:
            if attempt==29:raise
            time.sleep(0.1)

def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def source_file(value):
    from offline_entry import local_path
    path=local_path(value)
    if not path.is_file() or path.suffix.lower()!='.sqlite3':
        raise ValueError('请选择要导入的 characters.sqlite3 文件，无需旧账号目录。')
    return path

def _source_stat(path):
    try:
        info=path.stat();return (info.st_size,info.st_mtime_ns)
    except FileNotFoundError:return None
    except OSError as exc:raise ValueError('无法只读读取旧档文件，原档未改动。') from exc

def _source_read(path):
    # A read-only SQLite connection may change/create the source SHM. Instead,
    # hold raw read handles that deny both write and delete, including existing
    # launcher.lock files. A stale sidecar/lock filename alone is not occupancy.
    if os.name!='nt':raise ValueError('此旧档安全读取入口仅支持 Windows。')
    import ctypes
    from ctypes import wintypes
    import msvcrt
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    close=kernel.CloseHandle;close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
    name=str(path)
    if not name.startswith('\\\\?\\'):
        name='\\\\?\\UNC\\'+name[2:] if name.startswith('\\\\') else '\\\\?\\'+name
    handle=create(name,0x80000000,1,None,3,0x08000000,None)
    if handle==ctypes.c_void_p(-1).value:
        error=ctypes.get_last_error()
        if error in (32,33):raise ValueError('旧进度仍在使用，请正常关闭旧版游戏和启动器后重试。')
        raise ValueError('无法只读读取旧档文件，原档未改动。') from ctypes.WinError(error)
    try:fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except Exception:close(handle);raise
    try:return os.fdopen(fd,'rb')
    except Exception:os.close(fd);raise

@contextmanager
def source_snapshot(source):
    source=Path(source).resolve(strict=True)
    paths={'main':source,'wal':Path(str(source)+'-wal'),'shm':Path(str(source)+'-shm'),
           'save_lock':source.parent/'launcher.lock'}
    if source.parent.parent.name=='saves':paths['root_lock']=source.parent.parent.parent/'launcher.lock'
    state={name:_source_stat(path) for name,path in paths.items()}
    if state['main'] is None:raise ValueError('旧档文件已不存在，请重新选择。')
    with ExitStack() as stack:
        handles={name:stack.enter_context(_source_read(paths[name])) for name,info in state.items() if info is not None}
        if state!={name:_source_stat(path) for name,path in paths.items()}:
            raise ValueError('旧档读取期间发生变化，请稍后重新读取。')
        def fingerprint():
            result={}
            for name,stream in handles.items():
                stream.seek(0);info=_source_stat(paths[name])
                if info is None:raise ValueError('旧档读取期间发生变化，请稍后重新读取。')
                result[name]=dict(bytes=info[0],mtime_ns=info[1],sha256=hashlib.file_digest(stream,'sha256').hexdigest())
            return result
        before=fingerprint()
        private=ROOT/'data';private.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='legacy-read-',dir=private) as directory:
            view=Path(directory)/'source.sqlite3'
            for name,suffix in (('main',''),('wal','-wal'),('shm','-shm')):
                if name not in handles:continue
                stream=handles[name];stream.seek(0)
                with Path(str(view)+suffix).open('xb') as output:shutil.copyfileobj(stream,output,1024*1024)
                if digest(Path(str(view)+suffix))!=before[name]['sha256']:
                    raise ValueError('旧档读取期间发生变化，请稍后重新读取。')
            metadata={name:dict(before[name]) if name in before else None for name in ('main','wal','shm')}
            try:yield view,metadata
            finally:
                if before!=fingerprint() or state!={name:_source_stat(path) for name,path in paths.items()}:
                    raise ValueError('旧档读取期间发生变化，请稍后重新读取。')

def backup(source,target,*,source_files=None):
    source,target=Path(source),Path(target)
    if source.resolve()==target.resolve():raise ValueError('备份目标不能覆盖旧档原文件。')
    with source_snapshot(source) as (view,metadata):
        target.parent.mkdir(parents=True,exist_ok=True)
        # Only the owned raw copy is ever opened by SQLite. Normal WAL handling
        # includes committed frames; immutable=1 would silently omit them.
        with closing(sqlite3.connect(view.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('旧存档完整性检查未通过，原档未改动。')
        if source_files is not None:source_files.update(metadata)
    return metadata['main']['sha256']

def rows(path):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        return {name:db.execute('SELECT * FROM "'+name+'"').fetchall() for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

def selection_fingerprint(files):
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def verify_world_copy(staging,save,uid,name):
    """Run mutating runtime preparation only on a disposable compatibility copy."""
    from storage import Store
    from world_snapshot import build_world_snapshot
    from world_compat_782063 import FreshWorldProfile782063,CLIENT_SHA256
    with tempfile.TemporaryDirectory(prefix='import-check-',dir=staging.parent) as directory:
        probe=Path(directory)
        probe_save=probe/save.relative_to(staging)
        probe_save.parent.mkdir(parents=True)
        with closing(sqlite3.connect(save.as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(probe_save)) as dst:
            src.backup(dst)
        # Both records bind relative paths. Preserve their bytes and evidence;
        # the regular profile validator must still accept the independent copy.
        for filename in ('migration-receipt.json','world-profile-782063.json'):
            shutil.copyfile(staging/filename,probe/filename)
        store=Store(probe_save)
        profile=FreshWorldProfile782063(store,probe/'world-profile-782063.json',verified_game_sha256=CLIENT_SHA256)
        snapshot=build_world_snapshot(store,{'AccountUid':uid,'Name':name},610000001,entered=False)
        profile.project(snapshot,{'AccountUid':uid,'Name':name})

def prepare_progress_copy(path):
    """Upgrade only an owned copy, without running Store's gameplay repairs."""
    from storage import _execute_schema
    from app_paths import resource_text
    with closing(sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        with db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                raise ValueError('角色存档完整性检查未通过，原档未改动。')
            version=db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (22,23):
                raise ValueError(f'暂不支持这份角色存档的数据库格式（{version}）；当前支持 22、23，原档未改动。')
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('角色存档的数据关联检查未通过，原档未改动。')
            if version==23:return version
            layout=[(row[1],row[2].upper(),row[3],row[5]) for row in db.execute('PRAGMA table_info(account_collections)')]
            expected=[('account_uid','INTEGER',1,1),('collection_key','TEXT',1,2),
                      ('value_json','TEXT',1,0),('revision','INTEGER',1,0),('updated_at','TEXT',1,0)]
            if layout!=expected:
                raise ValueError('这份旧档的表结构与格式 22 不匹配，无法安全升级；原档未改动。')
            def preserved_rows():
                names=[name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                return {name:Counter(db.execute('SELECT * FROM "'+name.replace('"','""')+'"').fetchall()) for name in names}
            before=preserved_rows()
            try:
                # The existing v23 migration expands one collection constraint;
                # it must preserve every existing table and every stored value.
                _execute_schema(db,resource_text('migration_023.sql'))
                if before!=preserved_rows():
                    raise ValueError('旧档格式升级改动了角色进度，已停止导入；原档未改动。')
                if db.execute('PRAGMA user_version').fetchone()[0]!=23 or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                    raise ValueError('旧档格式升级后的校验未通过，原档未改动。')
                if db.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('旧档格式升级后的数据关联检查未通过，原档未改动。')
            except sqlite3.Error as exc:
                raise ValueError('这份旧档的表结构与格式 22 不匹配，无法安全升级；原档未改动。') from exc
    return version


def read_progress(path):
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise ValueError('角色存档完整性检查未通过，原档未改动。')
        version=db.execute('PRAGMA user_version').fetchone()[0]
        if version!=23:
            raise ValueError(f'角色存档副本尚未转换到格式 23（当前 {version}），已停止导入；原档未改动。')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('角色存档的数据关联检查未通过，原档未改动。')
        game=db.execute('SELECT uid,name,created_at FROM accounts').fetchall()
        if len(game)!=1:raise ValueError('角色存档必须只包含一个游戏账号。')
        uid,name,created=game[0]
        if type(uid) is not int or not isinstance(name,str) or not name:
            raise ValueError('角色存档的游戏账号记录无效。')
        count=db.execute('SELECT COUNT(*) FROM characters WHERE account_uid=?',(uid,)).fetchone()[0]
        selected=db.execute('SELECT c.level FROM characters c JOIN account_character_selection s ON s.character_uid=c.uid AND s.account_uid=c.account_uid WHERE c.account_uid=?',(uid,)).fetchone()
        gold=db.execute('SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=1',(uid,)).fetchone()
    return dict(game_uid=uid,game_name=name,account_created_at=created,character_count=count,
                selected_level=selected[0] if selected else 0,gold=gold[0] if gold else 0)

def candidates(value):
    source=source_file(value)
    with source_snapshot(source) as (view,files):
        source_schema=prepare_progress_copy(view)
        info=read_progress(view)
    return [dict(info,path=str(source),file_name=source.name,source_fingerprint=selection_fingerprint(files),
                 source_schema_user_version=source_schema)]

def migrate(value,expected_game_name='',source_fingerprint=''):
    from offline_entry import preferences,verified_game,inspect_profile,save_launcher_settings
    from local_licensing import LocalLicenseClient
    from world_compat_782063 import CLIENT_SHA256
    source=source_file(value)
    if source.is_relative_to(ROOT/'data'):
        raise ValueError('请选择本包存档目录以外的角色文件；原档不会被移动或覆盖。')
    prefs=preferences(require_save=False);verified_game(prefs['game'])
    if not expected_game_name or not re.fullmatch('[0-9a-f]{64}',source_fingerprint):
        raise ValueError('请先选择角色存档并核对游戏内名字和进度，再确认导入。')
    staging=ROOT/'data'/('import-pending-'+uuid.uuid4().hex)
    staging.mkdir(parents=True,exist_ok=False)
    snapshot=staging/'selected-progress.sqlite3'
    game_files={};game_hash=backup(source,snapshot,source_files=game_files)
    if selection_fingerprint(game_files)!=source_fingerprint:
        raise ValueError('所选文件在确认后发生变化，请重新选择并核对；当前进度未切换。')
    source_schema=prepare_progress_copy(snapshot)
    chosen=read_progress(snapshot)
    uid,name,created,count=(chosen[key] for key in ('game_uid','game_name','account_created_at','character_count'))
    if name!=expected_game_name:raise ValueError('所选进度的游戏内名字不一致，未导入。')
    before=rows(snapshot)
    client=LocalLicenseClient(ROOT/'backend',staging)
    try:
        # No launcher credentials exist in a standalone character file. Use
        # the existing local API to create a separate identity, then replace
        # only its newly generated game DB with the selected consistent copy.
        client.login('Imported_'+secrets.token_hex(5),secrets.token_urlsafe(32))
        aid,username=client.account.account_id,client.account.username
        save=client.accounts.save_path(client.account)
        with closing(sqlite3.connect(snapshot)) as src,closing(sqlite3.connect(save)) as dst:src.backup(dst)
        snapshot.unlink()
        client.validate_local()
    finally:client.close()
    receipt=dict(schema='tfd.single-file-import-receipt.v3',account_id=aid,game_uid=uid,
        source_game_sha256=game_hash,source_game_files=game_files,
        source_schema_user_version=source_schema,imported_schema_user_version=23,
        password_verified=False,password_recorded=False,selection_confirmed=True,
        source_launcher_account_imported=False,local_launcher_account_created=True,
        selection_method='explicit-character-file',selected_account_id=aid,original_rows_preserved=True,initial_character_count=count,
        confirmed_game_name=name,source_file=source.name,selected_level=chosen['selected_level'],gold=chosen['gold'])
    receipt_path=staging/'migration-receipt.json'
    receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    record=dict(schema='tfd.imported-world-profile782063.v1',purpose='v71-single-file-import',
        path_format='relative-to-manifest-parent-v1',data_root='.',protocol_revision=782063,
        client_sha256=CLIENT_SHA256,prepared_by='V71.single-file-selection/sqlite-backup',
        account_id=aid,username=username,game_username=name,game_uid=uid,account_created_at=created,
        store_path='saves/'+aid+'/characters.sqlite3',initial_character_count=count,
        initial_schema_user_version=23,original_account_imported=True,password_or_ticket_recorded=False,
        migration_receipt_sha256=digest(receipt_path))
    manifest=staging/'world-profile-782063.json'
    manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    client=LocalLicenseClient(ROOT/'backend',staging)
    try:
        client.restore();client.validate_local()
        if client.account.account_id!=aid:raise ValueError('导入副本的本地账号不一致，已停止切换。')
        verify_world_copy(staging,save,uid,name)
        if before!=rows(save):raise ValueError('兼容检查改动了原角色进度，已停止切换。')
        profile_info=inspect_profile(staging)
        save_launcher_settings(profile_info,prefs['game'])
    finally:client.close()
    # Only the validated independent copy is promoted. Existing progress is
    # archived and machine client caches remain outside this directory.
    target=ROOT/'data/launcher';archived=None
    if target.exists():
        if any(target.iterdir()):
            backups=ROOT/'data/launcher-backups';backups.mkdir(exist_ok=True)
            archived=backups/('before-import-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
            move_directory(target,archived)
        else:target.rmdir()
    try:move_directory(staging,target)
    except Exception:
        if archived is not None and not target.exists():move_directory(archived,target)
        raise
    result=inspect_profile(target)
    if result['account_id']!=aid or result['characters']!=count:raise ValueError('导入后的目录回读不一致。')
    return dict(result,imported=True,previous_save_backup=str(archived) if archived else '',game_started=False,
                world_payload_compatible=True,original_rows_preserved=True)
