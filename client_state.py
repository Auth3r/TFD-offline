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
    base=_checked(root/'data/client/773919')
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
        receipt.write_text(json.dumps({'version':1,'client_revision':773919,'account_data_separate':True},indent=2)+'\n',encoding='utf8')
    return dict(user=user,profile=windows,local=windows/'AppData/Local',roaming=windows/'AppData/Roaming',temp=temp,adopted_files=copied)

def environment(state):
    return {'USERPROFILE':state['profile'],'APPDATA':state['roaming'],'LOCALAPPDATA':state['local'],'TEMP':state['temp'],'TMP':state['temp']}
