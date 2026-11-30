"""Content access: released clients read sealed local data after license validation."""
from functools import lru_cache
from pathlib import Path
import sys
from app_paths import IS_COMPILED, RESOURCE_DIR, OPEN_SOURCE
from licensing_core import LicenseError

DATABASE=RESOURCE_DIR/'evidence/client-update-20261117/content-catalog.sqlite3'
_remote=None


def clear_caches():
    if _remote is not None:
        clear=getattr(_remote,'clear',None)
        if clear:clear()
    if IS_COMPILED:
        from embedded_text import APPLICATION_MODULES
        names=APPLICATION_MODULES
    else:names={p.stem for p in RESOURCE_DIR.glob('*.py') if not p.name.startswith('test_')}
    for module in tuple(sys.modules.values()):
        if getattr(module,'__name__',None) not in names:continue
        for value in tuple(vars(module).values()):
            if isinstance(value,type):continue
            reset=getattr(value,'cache_clear',None)
            if callable(reset):reset()


def bind_remote(client):
    global _remote
    from content_remote import RemoteContent
    clear_caches();_remote=RemoteContent(client)
    return _remote


def bind_authorized(client):
    global _remote
    from content_local import LocalContent
    unbind()
    _remote=LocalContent(client)
    if IS_COMPILED and not OPEN_SOURCE:
        from native_guard import bind
        bind(client._native)
    return _remote


def unbind():
    global _remote
    if IS_COMPILED and not OPEN_SOURCE:
        from native_guard import unbind as native_unbind
        native_unbind()
    if _remote is not None:
        clear=getattr(_remote,'clear',None)
        if clear:clear()
    _remote=None;clear_caches()


def provider():
    if _remote is not None:
        _remote.client.validate_local()
        return _remote
    if IS_COMPILED and not OPEN_SOURCE:raise LicenseError('请先登录并验证授权。')
    return local_database(str(DATABASE))


@lru_cache(maxsize=1)
def local_database(path):
    if IS_COMPILED and not OPEN_SOURCE:raise LicenseError('单文件客户端不提供本地内容数据库。')
    from content_database import ContentDatabase
    return ContentDatabase(path)


def check_connection():
    current=provider()
    return current.info() if _remote is not None else current.info


def rows(table,require_lookup=True):
    provider()
    return _rows(table,require_lookup)


@lru_cache(maxsize=80)
def _rows(table,require_lookup):
    return _load_rows(table,require_lookup)


def _load_rows(table,require_lookup):
    current=provider()
    if _remote is not None:return current.rows(table,require_lookup)
    result=tuple(current.iter_rows(table,require_lookup))
    if len({r['RowName'] for r in result})!=len(result):raise ValueError('Duplicate captured row names')
    return result


def by_id(table):
    provider()
    return _by_id(table)


@lru_cache(maxsize=80)
def _by_id(table):
    return _index_by_id(table,rows(table))


def transient_by_id(table):
    """Read a one-time projection input without retaining its full source table.

    The caller owns the result. Hot gameplay lookups continue to use by_id().
    Authorization, row verification and duplicate-ID rejection are unchanged.
    """
    return _index_by_id(table,_load_rows(table,True))


def _index_by_id(table,values):
    result={r['TemplateId']:r for r in values}
    if len(result)!=len(values):raise ValueError('Nonunique template ids: '+table+'; use by_name() to retain every native row')
    return result

def by_name(table, require_lookup=True):
    """Use the native FName identity for tables whose TemplateIds collide."""
    provider()
    return _by_name(table, require_lookup)


@lru_cache(maxsize=80)
def _by_name(table, require_lookup):
    values=rows(table, require_lookup);result={r['RowName']:r for r in values}
    if not all(result) or len(result)!=len(values):raise ValueError('Nonunique/missing row names: '+table)
    return result


def labels(keys):
    current=provider();keys=list(dict.fromkeys(k for k in keys if k))
    from client_localization import labels as local_labels
    result=local_labels(keys)
    missing=[k for k in keys if k not in result]
    if _remote is not None:result.update(current.labels(missing))
    else:
        for offset in range(0,len(missing),256):result.update(current.labels(missing[offset:offset+256]))
    return result


def asset_bytes(name):
    provider()
    return _asset_bytes(name)


@lru_cache(maxsize=0)
def _asset_bytes(name):
    # Catalog consumers cache the parsed object. Keeping the full JSON bytes
    # as well doubles residency; never put decrypted assets in a second cache.
    current=provider()
    if _remote is not None:return current.asset_bytes(name)
    path,_,_=current.asset_meta(name)
    return path.read_bytes()


rows.cache_clear=_rows.cache_clear
by_id.cache_clear=_by_id.cache_clear
by_name.cache_clear=_by_name.cache_clear
asset_bytes.cache_clear=_asset_bytes.cache_clear

def quest_projection(row):
    result=dict(row,QuestType=row['Type'],ConditionGroupType=row['CompleteConditionGroupInfo']['Type'])
    return result

def map_projection(row):
    return dict(row,AssetName=row['Level']['AssetPath']['AssetName'],
        BattleZones=[{'Reference':r} for r in row['BattleZones']])
