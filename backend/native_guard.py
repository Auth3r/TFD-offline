"""FFI transport only. Trust decisions and decryption remain in the native DLL."""
import ctypes
import json
from pathlib import Path
import threading

from licensing_core import LicenseError, canonical

_library = None
_lock = threading.RLock()
_active = None


def _call(op, *, raw=False, **values):
    global _library
    with _lock:
        if _library is None:
            from app_paths import RESOURCE_DIR
            # Absolute path and restricted DLL search; never load from CWD/PATH.
            dll = ctypes.CDLL(str(RESOURCE_DIR/'tfd_native_guard.dll'), winmode=0x1100)
            dll.tfd_call.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_size_t)]
            dll.tfd_call.restype = ctypes.c_int
            dll.tfd_free.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
            dll.tfd_free.restype = None
            _library = dll
        dll = _library
    incoming = canonical(dict(op=op, **values))
    output = ctypes.c_void_p(); length = ctypes.c_size_t()
    status = dll.tfd_call(incoming, len(incoming), ctypes.byref(output), ctypes.byref(length))
    try:
        result = ctypes.string_at(output, length.value) if output.value else b''
    finally:
        if output.value: dll.tfd_free(output, length.value)
    if status:
        raise LicenseError(result.decode('utf8', errors='replace') or '原生授权模块拒绝请求。')
    return result if raw else json.loads(result)


def configuration(executable=None):
    from app_paths import APP_EXE, RESOURCE_DIR
    return _call('initialize', executable=str(executable or APP_EXE), resources=str(RESOURCE_DIR))


class NativeSession:
    def __init__(self, public_key, data):
        configuration()
        self._session = _call('open', public_key=public_key, data=str(Path(data).resolve()))

    def challenge(self, action):
        return _call('challenge', session=self._session, action=action)

    def accept(self, envelope, nonce):
        return _call('accept', session=self._session, envelope=envelope, nonce=nonce)

    def restore(self, envelope, last_seen):
        return _call('restore', session=self._session, envelope=envelope, last_seen=last_seen)

    def check(self):
        return _call('check', session=self._session)

    def revoke(self):
        return _call('revoke', session=self._session)

    def read(self, name):
        return _call('read', session=self._session, name=name, raw=True)

    def info(self):
        return _call('info', session=self._session)

    def close(self):
        if self._session is not None:
            _call('close', session=self._session)
            self._session = None


def bind(session):
    global _active
    session.check()
    _active = session


def unbind():
    global _active
    _active = None


def get_text(name):
    if _active is None: raise LicenseError('请先登录并验证授权。')
    return _active.read('text/' + name).decode('utf8')


class NativeCatalog:
    def __init__(self, client):
        self.session = client._native
        if self.session is None: raise LicenseError('原生授权会话不存在。')
        self.info = self.session.info()

    def read(self, name):
        return self.session.read(name)

    def rows(self, table, require_lookup):
        if not isinstance(table, str) or type(require_lookup) is not bool:
            raise LicenseError('内容查询参数无效。')
        values = json.loads(self.read('table/' + table))
        if not isinstance(values, list) or len(values) > 200000 or len({r['RowName'] for r in values}) != len(values):
            raise LicenseError('内容表格式无效。')
        if require_lookup and any(not r['lookup_verified'] for r in values):
            raise LicenseError('内容行校验不完整：' + table)
        return tuple(values)

