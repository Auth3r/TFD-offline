"""Local launcher credentials and physical per-account save isolation."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import time
import unicodedata
from storage import Store


class LoginError(ValueError):
    pass


@dataclass(frozen=True)
class Account:
    account_id: str
    username: str
    created: bool = False


def normalize_username(value):
    if not isinstance(value, str):
        raise LoginError('请输入账号。')
    value = unicodedata.normalize('NFKC', value.strip())
    if not 3 <= len(value) <= 32 or not all(c.isalnum() or c in '_-.' for c in value):
        raise LoginError('账号需为 3–32 个字母、数字、汉字或 _ - .，不能含空格。')
    return value, value.casefold()


def password_bytes(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise LoginError('密码需为 8–128 个字符。')
    if '\x00' in password or password.isspace():
        raise LoginError('密码不能只含空格或含空字符。')
    return password.encode('utf-8')


def derive(password, salt):
    return hashlib.scrypt(password, salt=salt, n=32768, r=8, p=1,
                          maxmem=64 * 1024 * 1024, dklen=32)


class Accounts:
    def __init__(self, directory):
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'launcher-accounts.sqlite3'
        with self.connection() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 1):
                raise LoginError('账号数据库版本不兼容，请使用匹配的启动器。')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS launcher_accounts (
                    account_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    username_key TEXT NOT NULL UNIQUE,
                    salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    failed_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    last_login INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS online_account_links (
                    remote_identity TEXT PRIMARY KEY,
                    local_account_id TEXT NOT NULL UNIQUE
                );
                PRAGMA user_version=1;
            ''')
            db.execute('PRAGMA journal_mode=WAL')

    @contextmanager
    def connection(self):
        from sqlite_diagnostics import explain
        db=None
        try:
            db=sqlite3.connect(self.path,timeout=15)
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=15000')
            with db:yield db
        except sqlite3.Error as exc:
            error=explain(exc,self.path)
            if error is exc:raise
            raise error from exc
        finally:
            if db is not None:db.close()

    def login(self, username, password):
        display, key = normalize_username(username)
        raw = password_bytes(password)
        error = None
        result = None
        now = int(time.time())
        with self.connection() as db:
            # Serializes simultaneous first logins; never overwrite a password.
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM launcher_accounts WHERE username_key=?', (key,)).fetchone()
            if row is None:
                salt = secrets.token_bytes(16)
                account_id = secrets.token_hex(16)
                db.execute('''INSERT INTO launcher_accounts
                    (account_id,username,username_key,salt,password_hash,created_at,last_login)
                    VALUES(?,?,?,?,?,?,?)''', (account_id, display, key, salt, derive(raw, salt), now, now))
                result = Account(account_id, display, True)
            elif row['locked_until'] > now:
                error = LoginError(f"密码连续错误，请在 {row['locked_until'] - now} 秒后重试。")
            elif not hmac.compare_digest(derive(raw, row['salt']), row['password_hash']):
                failures = row['failed_attempts'] + 1
                db.execute('UPDATE launcher_accounts SET failed_attempts=?,locked_until=? WHERE account_id=?',
                           (failures, now + 30 if failures >= 5 else 0, row['account_id']))
                error = LoginError('账号已存在，密码错误。没有创建重复账号。')
            else:
                db.execute('UPDATE launcher_accounts SET failed_attempts=0,locked_until=0,last_login=? WHERE account_id=?',
                           (now, row['account_id']))
                result = Account(row['account_id'], row['username'])
        if error:
            raise error
        self.open_save(result)
        return result

    def save_path(self, account):
        if not isinstance(account, Account) or not re.fullmatch('[0-9a-f]{32}', account.account_id):
            raise LoginError('账号标识无效。')
        with self.connection() as db:
            row = db.execute('SELECT username FROM launcher_accounts WHERE account_id=?',
                             (account.account_id,)).fetchone()
        if row is None or row[0] != account.username:
            raise LoginError('账号不存在。')
        path = self.root / 'saves' / account.account_id / 'characters.sqlite3'
        if not path.resolve().is_relative_to(self.root / 'saves'):
            raise LoginError('存档目录无效。')
        return path

    def authorized(self, issuer, remote_id, name, password):
        """Called only after a freshly verified server login; keep save IDs stable."""
        display, key = normalize_username(name)
        identity = hashlib.sha256((issuer + ':' + remote_id).encode('utf8')).hexdigest()
        raw = password_bytes(password); now = int(time.time())
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT a.* FROM online_account_links l JOIN launcher_accounts a ON a.account_id=l.local_account_id WHERE l.remote_identity=?', (identity,)).fetchone()
            created = False
            if row is None:
                previous = db.execute('SELECT * FROM launcher_accounts WHERE username_key=?', (key,)).fetchone()
                linked = previous and db.execute('SELECT 1 FROM online_account_links WHERE local_account_id=?', (previous['account_id'],)).fetchone()
                if previous and not linked and hmac.compare_digest(derive(raw,previous['salt']),previous['password_hash']):
                    # An old save is adopted only with proof of its old password.
                    aid=previous['account_id']; display=previous['username']
                else:
                    aid=secrets.token_hex(16); salt=secrets.token_bytes(16); created=True
                    db.execute('INSERT INTO launcher_accounts(account_id,username,username_key,salt,password_hash,created_at,last_login) VALUES(?,?,?,?,?,?,?)',
                        (aid,display,'@online:'+identity,salt,derive(raw,salt),now,now))
                db.execute('INSERT INTO online_account_links VALUES(?,?)',(identity,aid))
            else:
                aid=row['account_id']; display=row['username']
            db.execute('UPDATE launcher_accounts SET last_login=? WHERE account_id=?',(now,aid))
        result=Account(aid,display,created); self.open_save(result); return result

    def restored(self,issuer,remote_id):
        identity=hashlib.sha256((issuer+':'+remote_id).encode('utf8')).hexdigest()
        with self.connection() as db:
            row=db.execute('SELECT a.account_id,a.username FROM online_account_links l JOIN launcher_accounts a ON a.account_id=l.local_account_id WHERE l.remote_identity=?',(identity,)).fetchone()
        if not row: raise LoginError('本地账号记录不存在，请输入账号密码登录一次。')
        result=Account(row['account_id'],row['username']); self.open_save(result,repair=False); return result

    def open_save(self, account, *, repair=True):
        store = Store(self.save_path(account))
        with store.connection() as db:
            rows = db.execute('SELECT uid,name FROM accounts').fetchall()
        if not rows:
            store.local_account(account.username)
        elif len(rows) != 1:
            raise LoginError('这个存档含多个游戏账号，不能作为单账号存档使用。')
        with store.connection() as db:
            uid = db.execute('SELECT uid FROM accounts').fetchone()[0]
        from initial_profile import open_profile
        if repair:open_profile(store,uid)
        return store


class InstanceLock:
    """OS releases the lock after a crash; no stale PID file recovery needed."""
    def __init__(self, directory):
        path = Path(directory) / 'launcher.lock'
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path.open('a+b')
        self.file.seek(0, 2)
        if self.file.tell() == 0:
            self.file.write(b'0'); self.file.flush()
        self.file.seek(0)
        try:
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            self.file.close()
            raise LoginError('启动器已经运行，请使用已打开的窗口。') from exc

    def close(self):
        if not self.file.closed:
            self.file.close()
