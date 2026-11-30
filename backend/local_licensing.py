"""本地授权：不连任何服务器、不校验租约、不需要激活码。

开源版的账号体系只有一层：启动器自己的本地账号库
(`data/launcher-accounts.sqlite3`)。首次输入新账号密码即建号，之后
同一账号密码登录；没有注册码、没有试玩码、没有远端设备绑定。

对外接口与旧的 `launcher_licensing.LicenseClient` 保持一致，启动器
其余代码不需要区分两种实现。
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path

from launcher_accounts import Account, Accounts, LoginError
from licensing_core import PRODUCT, LicenseError, atomic

LOCAL_URL = 'local://offline'
LOCAL_ISSUER = 'tfd-local-open'
SESSION_FILE = 'licensing/local-session.json'
DEVICE_FILE = 'licensing/local-device.json'
# 本地会话有效期，只用于让运行时的看门狗有节奏地复核账号仍在。
SESSION_SECONDS = 3600
HOUR = 3600
DEFAULT_GROUP = '1131987001'


class LocalLicenseClient:
    """替代 LicenseClient 的纯本地实现。"""

    def __init__(self, root, data):
        self.root = Path(root)
        self.data = Path(data)
        self.accounts = Accounts(self.data)
        self.config = {
            'product': PRODUCT,
            'server_url': LOCAL_URL,
            'server_urls': [],
            'lease_public_key': LOCAL_ISSUER,
            'tls_ca_pem': '',
            'mode': 'local',
        }
        self.url = LOCAL_URL
        self.connected = True
        self.is_trial = False
        self.mode = 'local'
        self.account = None
        self.claims = None
        self.valid_until = time.monotonic()
        self.device_id = self._device_id()

    # ------------------------------------------------------------------ 设备标识
    def _device_id(self):
        """每个数据目录一个稳定编号；仅用于让运行时确认会话属于同一份数据。"""
        path = self.data / DEVICE_FILE
        try:
            value = json.loads(path.read_text(encoding='utf8'))
            found = value.get('id')
            if isinstance(found, str) and len(found) == 64 and all(c in '0123456789abcdef' for c in found):
                return found
        except (OSError, ValueError, AttributeError):
            pass
        found = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic(path, json.dumps({'id': found, 'created': int(time.time())}, separators=(',', ':')).encode('utf8'))
        return found

    # ------------------------------------------------------------------ 会话记录
    def _session_path(self):
        return self.data / SESSION_FILE

    def _read_session(self):
        try:
            value = json.loads(self._session_path().read_text(encoding='utf8'))
        except (OSError, ValueError):
            return None
        if not isinstance(value, dict):
            return None
        account_id, username = value.get('account_id'), value.get('username')
        if not isinstance(account_id, str) or not isinstance(username, str):
            return None
        if value.get('device_id') != self.device_id:
            return None
        return value

    def _write_session(self, account):
        path = self._session_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic(path, json.dumps({'account_id': account.account_id, 'username': account.username,
                                 'device_id': self.device_id, 'at': int(time.time())},
                                ensure_ascii=False, separators=(',', ':')).encode('utf8'))

    def _clear_session(self):
        try:
            self._session_path().unlink()
        except OSError:
            pass

    def _accept(self, account, *, persist=True):
        if not isinstance(account, Account):
            raise LicenseError('本地账号无效。')
        now = int(time.time())
        self.account = account
        self.claims = dict(product=PRODUCT, sub=account.account_id, username=account.username,
                           device_id=self.device_id, issued=now, expires=now + 10 * 365 * 86400,
                           check_mode='local_only', session_id=secrets.token_hex(8))
        self.valid_until = time.monotonic() + SESSION_SECONDS
        self._ensure_link(account)
        if persist:
            self._write_session(account)
        return dict(self.claims)

    # ------------------------------------------------------------------ 账号
    def _ensure_link(self, account):
        """把本地账号写进 `online_account_links`，供运行时的"存档归属"校验读取。

        旧版这行是服务端登录后由 `Accounts.authorized()` 写的；本地版没有远端身份，
        身份就用本地账号 ID 自己派生，保证运行时那句
        `SELECT local_account_id FROM online_account_links WHERE remote_identity=?`
        一定能查到并且指向同一个账号，而不是报"授权账号与本地存档不匹配"。
        """
        identity = hashlib.sha256((LOCAL_ISSUER + ':' + account.account_id).encode('utf8')).hexdigest()
        with self.accounts.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            # local_account_id 是唯一列，先清掉同一账号下别的历史身份再插入。
            db.execute('DELETE FROM online_account_links WHERE local_account_id=? AND remote_identity<>?',
                       (account.account_id, identity))
            if db.execute('SELECT 1 FROM online_account_links WHERE remote_identity=?', (identity,)).fetchone() is None:
                db.execute('INSERT INTO online_account_links VALUES(?,?)', (identity, account.account_id))

    def login(self, username, password):
        try:
            account = self.accounts.login(username, password)
        except LoginError as exc:
            raise LicenseError(str(exc)) from exc
        return self._accept(account)

    def register(self, username, password, code=None):
        """兼容旧调用：没有注册码，首次登录即建号。"""
        return self.login(username, password)

    def restore(self):
        value = self._read_session()
        if not value:
            return None
        account = Account(value['account_id'], value['username'])
        try:
            self.accounts.save_path(account)
        except LoginError:
            self._clear_session()
            return None
        return self._accept(account, persist=False)

    def forget(self):
        self._clear_session()
        self.account = None
        self.claims = None
        self.valid_until = time.monotonic()

    def close(self):  # 本地实现没有网络资源要释放
        pass

    # ------------------------------------------------------------------ 校验
    def validate_local(self, *, renew=True):
        if self.account is None or self.claims is None:
            raise LicenseError('请先登录本地账号。')
        if self.claims.get('device_id') != self.device_id:
            raise LicenseError('本地登录记录与本机不匹配，请重新登录。')
        self.valid_until = time.monotonic() + SESSION_SECONDS
        return dict(self.claims)

    def renew(self):
        return self.validate_local()

    def trial_remaining(self):
        return 0

    def connection_check(self, force=False):
        return {'ok': True, 'url': LOCAL_URL, 'latency': 0}

    # ------------------------------------------------------------------ 运行时
    def runtime_session(self):
        claims = self.validate_local()
        return {'session': dict(claims), 'session_token': claims['session_id'],
                'account_id': claims['sub'], 'username': claims['username'],
                'device_id': self.device_id, 'expires': int(time.time()) + SESSION_SECONDS}

    def import_session(self, values):
        if not isinstance(values, dict):
            raise LicenseError('启动会话无效，请重新登录。')
        if values.get('device_id') != self.device_id:
            raise LicenseError('启动会话与本机不匹配，请重新登录。')
        stored = self._read_session()
        if not stored or stored.get('account_id') != values.get('account_id'):
            raise LicenseError('本地登录记录已失效，请重新登录。')
        return self._accept(Account(stored['account_id'], stored['username']), persist=False)

    # ------------------------------------------------------------------ 其余兼容面
    def cached_branding(self):
        return None

    def fetch_branding(self):
        return {'group': DEFAULT_GROUP, 'revision': 1}

    def request(self, action, values=None):
        raise LicenseError('开源本地模式不连接任何服务器。')
