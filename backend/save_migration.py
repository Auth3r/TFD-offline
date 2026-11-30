"""Import a complete local save into an existing launcher account.

Only character state is transferred. Launcher credentials, online account links,
device identities and authorization sessions are never copied or reassigned.
"""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
import stat
import tempfile
import time

from launcher_accounts import Account
from storage import SCHEMA_VERSION


@dataclass(frozen=True)
class SaveSource:
    path: Path
    name: str = ''
    characters: int = 0
    uid: int = 0
    error: str = ''


@dataclass(frozen=True)
class MigrationPlan:
    source: SaveSource
    target: Account
    destination: Path
    source_stamp: tuple
    target_stamp: tuple
    replaces_existing: bool


def _stamp(path):
    values=[]
    for item in (path,Path(str(path)+'-wal')):
        try:
            s=item.stat()
            # A read-only connection can create an empty WAL; a later reader may
            # remove it. This is not a committed save change.
            values.append(None if item!=path and s.st_size==0 else (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns))
        except FileNotFoundError:values.append(None)
    return tuple(values)


def _read(path):
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA trusted_schema=OFF')
    return db


def inspect_save(path):
    """Read metadata without invoking Store (which can migrate/repair a save)."""
    try:
        with closing(_read(path)) as db:
            version=db.execute('PRAGMA user_version').fetchone()[0]
            if not 1<=version<=SCHEMA_VERSION:raise ValueError('存档版本不兼容')
            accounts=db.execute('SELECT uid,name FROM accounts').fetchall()
            if len(accounts)!=1:raise ValueError('需要单账号存档；此文件包含多个账号或没有账号')
            uid,name=accounts[0]
            count=db.execute('SELECT count(*) FROM characters WHERE account_uid=?',(uid,)).fetchone()[0]
            return SaveSource(path,str(name),count,int(uid))
    except (sqlite3.Error,OSError,ValueError) as exc:
        return SaveSource(path,error=str(exc))


class SaveMigration:
    def __init__(self,accounts,application_dir,can_write):
        self.accounts=accounts;self.application_dir=Path(application_dir).resolve();self.can_write=can_write

    def _guard(self):
        if not self.can_write():raise ValueError('请先停止游戏，并保持当前账号登录后再迁移。')

    def _checked(self,path):
        path=Path(os.path.abspath(path))
        bases=(self.application_dir,self.accounts.root)
        base=next((b for b in bases if path.is_relative_to(b)),None)
        if base is None:raise ValueError('只能选择当前启动器目录内的存档。')
        for part in (path,*path.parents):
            if part==base:break
            try:s=part.lstat()
            except FileNotFoundError:continue
            if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
                raise ValueError('存档路径包含链接或目录联接，请使用普通本地目录。')
        return path

    def targets(self):
        with self.accounts.connection() as db:
            rows=db.execute('SELECT account_id,username FROM launcher_accounts ORDER BY last_login DESC,username,account_id').fetchall()
        return [Account(r[0],r[1]) for r in rows]

    def sources(self):
        app=self.application_dir;root=self.accounts.root
        candidates=[app/'characters.sqlite3',app/'data/characters.sqlite3',root/'characters.sqlite3']
        for folder in dict.fromkeys((root/'saves',app/'data/launcher/saves',app/'saves')):
            try:
                self._checked(folder)
                if folder.is_dir():
                    for index,child in enumerate(sorted(folder.iterdir())):
                        if index>=1000:break
                        candidates.append(child/'characters.sqlite3')
            except (OSError,ValueError):continue
        result=[];seen=set()
        for candidate in candidates:
            try:
                path=self._checked(candidate)
                if not path.is_file():continue
                key=str(path).casefold()
                if key in seen:continue
                seen.add(key);result.append(inspect_save(path))
            except (OSError,ValueError):continue
        return result

    def plan(self,source,target):
        self._guard()
        path=self._checked(source.path)
        # Do not accept an arbitrary path passed by a stale or forged UI row.
        if path not in {s.path for s in self.sources()}:raise ValueError('来源存档已不在扫描列表，请刷新后重新选择。')
        current=inspect_save(path)
        if current.error:raise ValueError('来源存档不可迁移：'+current.error)
        destination=self._checked(self.accounts.save_path(target))
        if destination==path or (destination.exists() and os.path.samefile(path,destination)):
            raise ValueError('来源与目标是同一份存档，无需迁移。')
        return MigrationPlan(current,target,destination,_stamp(path),_stamp(destination),destination.exists())

    @staticmethod
    def _backup(source,destination):
        deadline=time.monotonic()+10
        def progress(status,remaining,total):
            if status!=sqlite3.SQLITE_DONE and time.monotonic()>deadline:raise ValueError('存档正被占用或读取超时，请关闭占用程序后重试。')
        source.backup(destination,pages=256,progress=progress,sleep=.05)

    def execute(self,plan,*,replace=False):
        self._guard()
        current=self.plan(plan.source,plan.target)
        if current!=plan:raise ValueError('存档或目标账号已变化，请刷新后重新确认。')
        if plan.replaces_existing and not replace:raise ValueError('目标已有存档，请先确认整份替换。')
        source=plan.source.path;destination=plan.destination
        # Staging is disposable, not a persistent save backup. Original source
        # is retained. SQLite's backup transaction atomically installs all pages
        # including WAL data, avoiding file replacement with stale WAL sidecars.
        temporary=self.accounts.root/'migration-temp';temporary.mkdir(exist_ok=True)
        self._checked(temporary)
        with tempfile.TemporaryDirectory(prefix='import-',dir=temporary) as folder:
            stage=Path(folder)/'characters.sqlite3'
            with closing(_read(source)) as incoming,closing(sqlite3.connect(stage)) as output:self._backup(incoming,output)
            if _stamp(source)!=plan.source_stamp:raise ValueError('来源存档仍在变化，请停止游戏并刷新列表。')
            with closing(sqlite3.connect(stage)) as db:
                if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('来源存档完整性检查失败。')
            from storage import Store
            store=Store(stage)
            with store.connection() as db:
                db.execute('UPDATE accounts SET name=? WHERE uid=?',(plan.target.username,plan.source.uid))
                db.execute('DELETE FROM local_sessions')
                if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('来源存档包含无效关联，未写入目标。')
                from gm_safety import validate_login
                validation=validate_login(store,db,plan.source.uid)
            self._guard()
            self._checked(source);self._checked(destination)
            if self.accounts.save_path(plan.target)!=destination or _stamp(destination)!=plan.target_stamp:
                raise ValueError('目标存档已变化，请刷新后重新确认。')
            destination.parent.mkdir(parents=True,exist_ok=True)
            created=not destination.exists()
            try:
                with closing(_read(stage)) as incoming,closing(sqlite3.connect(destination,timeout=1)) as output:
                    self._backup(incoming,output)
            except Exception:
                if created:
                    for path in (destination,Path(str(destination)+'-wal'),Path(str(destination)+'-shm')):
                        self._checked(path).unlink(missing_ok=True)
                raise
        return {'目标账号':plan.target.username,'角色数':validation['character_count'],
                '来源存档':str(source),'目标存档':str(destination),'来源已保留':True,
                '说明':'完整存档已迁入目标账号，下次进入游戏生效；授权与设备绑定保持原样。'}
