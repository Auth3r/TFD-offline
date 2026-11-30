"""Preserve database errors and make disk failures actionable without touching saves."""
import shutil
import sqlite3
from pathlib import Path


def explain(exc,path):
    if not isinstance(exc,sqlite3.Error):return exc
    code=getattr(exc,'sqlite_errorcode',0)
    if code&255 not in (sqlite3.SQLITE_IOERR,sqlite3.SQLITE_FULL,sqlite3.SQLITE_READONLY,sqlite3.SQLITE_CANTOPEN):return exc
    name=getattr(exc,'sqlite_errorname','SQLITE_ERROR')
    folder=Path(path).resolve().parent
    space=''
    try:space=f'；磁盘剩余 {shutil.disk_usage(folder).free//(1024*1024)} MB'
    except OSError:pass
    if code&255==sqlite3.SQLITE_FULL:hint='磁盘空间不足，请释放空间后重试。'
    elif code&255==sqlite3.SQLITE_READONLY:hint='账号或存档目录不可写，请检查文件只读属性和目录权限。'
    else:hint='本地数据库读写失败，请退出游戏和启动器，检查目录权限、磁盘空间及安全软件拦截后重试。'
    error=OSError(f'{hint}\n数据库：{Path(path).name}\n目录：{folder}{space}\n错误：{name} ({code})\n请保留存档及其 -wal、-shm 文件。')
    error.sqlite_errorcode=code;error.sqlite_errorname=name;error.database_path=str(Path(path).resolve())
    return error
