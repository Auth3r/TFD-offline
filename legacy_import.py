"""Password-verified, copy-only V71 import; never reset or edit a source save."""
from contextlib import closing, contextmanager, ExitStack
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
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

def source_root(value):
    from offline_entry import local_path
    path=local_path(value)
    candidates=[p for p in (path,path/'data/launcher',path/'launcher') if (p/'launcher-accounts.sqlite3').is_file()]
    if len(candidates)!=1:raise ValueError('请选择旧版文件夹或其中的 data\\launcher 文件夹。')
    return candidates[0]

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

def candidates(value):
    source=source_root(value);auth=source/'launcher-accounts.sqlite3'
    result=[]
    with source_snapshot(auth) as (view,_):
        with closing(sqlite3.connect(view.as_uri()+'?mode=ro',uri=True)) as db:accounts=db.execute('SELECT account_id,username FROM launcher_accounts').fetchall()
    for aid,username in accounts:
        if not re.fullmatch('[0-9a-f]{32}',aid):continue
        for path in sorted((source/'saves'/aid).glob('characters*.sqlite3')):
            with source_snapshot(path) as (view,_):
                with closing(sqlite3.connect(view.as_uri()+'?mode=ro',uri=True)) as db:
                    if db.execute('PRAGMA user_version').fetchone()[0]!=23:continue
                    game=db.execute('SELECT uid,name FROM accounts').fetchall()
                    if len(game)!=1:continue
                    uid,name=game[0]
                    count=db.execute('SELECT COUNT(*) FROM characters WHERE account_uid=?',(uid,)).fetchone()[0]
                    selected=db.execute('SELECT c.level FROM characters c JOIN account_character_selection s ON s.character_uid=c.uid AND s.account_uid=c.account_uid WHERE c.account_uid=?',(uid,)).fetchone()
                    gold=db.execute('SELECT amount FROM account_currencies WHERE account_uid=? AND currency_type=1',(uid,)).fetchone()
                    result.append(dict(path=str(path),file_name=path.name,account_id=aid,account_username=username,game_name=name,character_count=count,selected_level=selected[0] if selected else 0,gold=gold[0] if gold else 0))
    if not result:raise ValueError('未发现可导入的 V71 进度。')
    return result

def migrate(value,username,password,save_file='',expected_game_name=''):
    from offline_entry import preferences,verified_game,inspect_profile,save_launcher_settings
    from launcher_accounts import Account,derive,password_bytes,normalize_username
    from local_licensing import LocalLicenseClient
    from storage import Store
    from world_snapshot import build_world_snapshot
    from world_compat_773919 import FreshWorldProfile773919,CLIENT_SHA256
    source=source_root(value)
    if source==ROOT/'data/launcher' or source.is_relative_to(ROOT/'data'):
        raise ValueError('请选择旧版目录；不会把本包当前存档作为旧档再次导入。')
    prefs=preferences(require_save=False);verified_game(prefs['game'])
    choices=candidates(source)
    selected=[r for r in choices if Path(r['path'])==Path(save_file)] if save_file else choices
    if len(selected)!=1 or not expected_game_name or selected[0]['game_name']!=expected_game_name:
        raise ValueError('请先在进度列表确认游戏内名字、角色等级和金币，再导入；不会按文件名猜测目标存档。')
    chosen=selected[0]
    staging=ROOT/'data'/('import-pending-'+uuid.uuid4().hex)
    staging.mkdir(parents=True,exist_ok=False)
    auth=staging/'launcher-accounts.sqlite3'
    auth_files={};auth_hash=backup(source/'launcher-accounts.sqlite3',auth,source_files=auth_files)
    with closing(sqlite3.connect(auth)) as db:
        db.row_factory=sqlite3.Row
        if db.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('旧账号库版本暂不支持。')
        matches=[dict(r) for r in db.execute('SELECT * FROM launcher_accounts') if not username.strip() or normalize_username(r['username'])[1]==normalize_username(username)[1]]
        if len(matches)!=1:raise ValueError('旧账号不存在或不唯一，原档未改动。')
        old=matches[0];aid=old['account_id']
        if chosen['account_id']!=aid:raise ValueError('所选进度不属于这个旧账号。')
        if not re.fullmatch('[0-9a-f]{32}',aid):raise ValueError('旧账号标识无效。')
        if not hmac.compare_digest(derive(password_bytes(password),old['salt']),old['password_hash']):raise ValueError('旧账号或密码不正确，原档未改动。')
        # Preserve the selected account ID, password salt/hash and creation time.
        # Only the old online lookup key is normalized for the local login API.
        db.execute('DELETE FROM online_account_links WHERE local_account_id<>?',(aid,))
        db.execute('DELETE FROM launcher_accounts WHERE account_id<>?',(aid,))
        db.execute('UPDATE launcher_accounts SET username_key=? WHERE account_id=?',(normalize_username(old['username'])[1],aid))
        db.commit()
    original=Path(chosen['path'])
    save=staging/'saves'/aid/'characters.sqlite3'
    game_files={};game_hash=backup(original,save,source_files=game_files)
    before=rows(save)
    with closing(sqlite3.connect(save)) as db:
        if db.execute('PRAGMA user_version').fetchone()[0]!=23:raise ValueError('这份旧档的角色库版本暂不支持。')
        accounts=db.execute('SELECT uid,name,created_at FROM accounts').fetchall()
        if len(accounts)!=1:raise ValueError('旧角色库中存在多个游戏账号，已停止导入。')
        uid,name,created=accounts[0]
        if name!=expected_game_name:raise ValueError('所选进度的游戏内名字发生变化，未导入。')
        count=db.execute('SELECT COUNT(*) FROM characters WHERE account_uid=?',(uid,)).fetchone()[0]
    # Retain native client preferences/saves if the old per-account folder has them.
    for item in original.parent.rglob('*'):
        if item.is_file() and item.suffix.lower() in ('.sav','.ini'):
            destination=save.parent/item.relative_to(original.parent)
            destination.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(item,destination)
    receipt=dict(schema='tfd.v71-import-receipt.v1',account_id=aid,game_uid=uid,
        source_account_sha256=auth_hash,source_game_sha256=game_hash,
        source_account_files=auth_files,source_game_files=game_files,
        password_verified=True,password_recorded=False,original_rows_preserved=True,initial_character_count=count,
        confirmed_game_name=name,source_file=original.name,selected_level=chosen['selected_level'],gold=chosen['gold'])
    receipt_path=staging/'migration-receipt.json'
    receipt_path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    record=dict(schema='tfd.imported-world-profile773919.v1',purpose='v71-password-verified-import',
        path_format='relative-to-manifest-parent-v1',data_root='.',protocol_revision=773919,
        client_sha256=CLIENT_SHA256,prepared_by='V71.password-verified/sqlite-backup',
        account_id=aid,username=old['username'],game_username=name,game_uid=uid,account_created_at=created,
        store_path='saves/'+aid+'/characters.sqlite3',initial_character_count=count,
        initial_schema_user_version=23,original_account_imported=True,password_or_ticket_recorded=False,
        migration_receipt_sha256=digest(receipt_path))
    manifest=staging/'world-profile-773919.json'
    manifest.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    client=LocalLicenseClient(ROOT/'backend',staging)
    try:
        # Credentials were verified against the original salt/hash above. Restore
        # that same identity without the new-account repair/seeding path.
        client._accept(Account(aid,old['username']))
        client.validate_local()
        if client.account.account_id!=aid:raise ValueError('旧档导入没有恢复原账号，已停止切换。')
        store=Store(save)
        profile=FreshWorldProfile773919(store,manifest,verified_game_sha256=CLIENT_SHA256)
        snapshot=build_world_snapshot(store,{'AccountUid':uid,'Name':name},610000001,entered=False)
        projected=profile.project(snapshot,{'AccountUid':uid,'Name':name})
        after=rows(save)
        if before!=after:raise ValueError('兼容检查改动了原角色进度，已停止切换。')
        profile_info=inspect_profile(staging)
        save_launcher_settings(profile_info,prefs['game'])
    finally:client.close()
    # Promote only after authentication, strict wire encoding and data comparison.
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
