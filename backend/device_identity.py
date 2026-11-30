"""Reuse Windows-user protected device keys across launcher folders.

Existing per-install keys and sessions remain valid. Keys found on this same
Windows account can prove that duplicate credentials belong to one device;
names, IP addresses and untrusted hardware identifiers are never merge proofs.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing_core import LicenseError, atomic, b64, canonical, unb64, sign


def vault_directory(issuer):
    # Keep customer identity outside extraction/temp/application directories.
    base=os.environ.get('LOCALAPPDATA')
    if not base:raise LicenseError('无法定位 Windows 本地用户目录，已停止创建设备凭据。')
    return Path(base)/'TFDLauncher'/'devices'/hashlib.sha256(issuer.encode()).hexdigest()


@contextmanager
def locked(directory):
    import msvcrt
    directory.mkdir(parents=True,exist_ok=True)
    with (directory/'identity.lock').open('a+b') as stream:
        stream.seek(0,2)
        if not stream.tell():stream.write(b'0');stream.flush()
        until=time.monotonic()+10
        while True:
            try:
                stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1);break
            except OSError:
                if time.monotonic()>=until:raise LicenseError('本机设备凭据正在使用，请稍后重试。')
                time.sleep(.05)
        try:yield
        finally:stream.seek(0);msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)


def key_id(raw):
    return hashlib.sha256(Ed25519PrivateKey.from_private_bytes(raw).public_key().public_bytes_raw()).hexdigest()


def load_keys(data,issuer):
    from launcher_licensing import protect
    local=Path(data)/'licensing/device.dpapi';directory=vault_directory(issuer)
    with locked(directory):
        vault=directory/'keys.dpapi'
        if vault.exists():
            record=json.loads(protect(vault.read_bytes(),True))
            if record.get('format')!=1 or record.get('issuer')!=issuer:raise LicenseError('本机设备凭据记录不匹配。')
            keys=[unb64(v) for v in record['keys']]
            if not 1<=len(keys)<=32 or len({key_id(k) for k in keys})!=len(keys):raise LicenseError('本机设备凭据记录无效。')
        else:keys=[]
        if local.exists():
            # Never silently regenerate a corrupt/moved DPAPI credential.
            active=protect(local.read_bytes(),True);key_id(active)
            if active not in keys:
                if len(keys)>=32:raise LicenseError('本机历史设备凭据过多，请联系管理员处理。')
                keys.append(active)
        else:
            active=keys[0] if keys else Ed25519PrivateKey.generate().private_bytes_raw()
            if not keys:keys.append(active)
        atomic(vault,protect(canonical(dict(format=1,issuer=issuer,keys=[b64(k) for k in keys]))))
        if not local.exists():atomic(local,protect(active))
    return active,directory


def alias_proofs(directory,current_id,nonce,action):
    from launcher_licensing import protect
    with locked(directory):
        record=json.loads(protect((Path(directory)/'keys.dpapi').read_bytes(),True))
    expected=dict(device_id=current_id,nonce=nonce,action=action)
    result=[]
    for encoded in record['keys']:
        raw=unb64(encoded)
        if key_id(raw)==current_id:continue
        key=Ed25519PrivateKey.from_private_bytes(raw)
        result.append(dict(public_key=b64(key.public_key().public_bytes_raw()),proof=sign(key,'tfd-device-link-v1',expected)))
    return result
