"""Publisher-signed executable seal; independent of the replaceable signed config.

This detects disk tampering in an unmodified verifier. It is not a DRM boundary
against an attacker who can patch the verifier or control the running process.
"""
import hashlib
import json
from pathlib import Path
import struct
from licensing_core import LicenseError, PRODUCT, verify

MAGIC=b'TFD-RELEASE-V1\0END'
FOOTER_SIZE=8+len(MAGIC)
MAX_SEAL=16384
_checked=None

def verify_executable(path, public_key, revision):
    from client_configuration import read_attachment
    _,end=read_attachment(path)
    try:
        with Path(path).open('rb') as stream:
            if end<FOOTER_SIZE:raise ValueError('missing seal')
            stream.seek(end-FOOTER_SIZE);footer=stream.read(FOOTER_SIZE)
            if not footer.endswith(MAGIC):raise ValueError('missing seal')
            length,=struct.unpack('<Q',footer[:8])
            if not 0<length<=MAX_SEAL or length+FOOTER_SIZE>=end:raise ValueError('seal size')
            size=end-FOOTER_SIZE-length
            stream.seek(size);envelope=json.loads(stream.read(length))
            claims=verify(public_key,'tfd-executable-v1',envelope)
            if (set(claims)!={'product','revision','format','size','sha256'} or
                    claims['product']!=PRODUCT or claims['revision']!=revision or
                    claims['format']!=1 or type(claims['size']) is not int or claims['size']!=size or
                    not isinstance(claims['sha256'],str) or len(claims['sha256'])!=64):
                raise ValueError('seal binding')
            digest=hashlib.sha256();stream.seek(0);remaining=size
            while remaining:
                block=stream.read(min(1024*1024,remaining))
                if not block:raise ValueError('truncated executable')
                digest.update(block);remaining-=len(block)
            if digest.hexdigest()!=claims['sha256']:raise ValueError('executable hash')
        return claims
    except (OSError,ValueError,TypeError,KeyError,struct.error,LicenseError) as exc:
        raise LicenseError('启动器发布签名或完整性校验失败，请使用管理员发布的完整 EXE。') from exc

def require_release():
    from app_paths import IS_COMPILED, APP_EXE
    from edition import OPEN_SOURCE
    global _checked
    if not IS_COMPILED or OPEN_SOURCE:return None
    if _checked is None:
        from client_trust import RELEASE_PUBLIC_KEY
        from build_info import OFFLINE_REVISION
        _checked=verify_executable(APP_EXE,RELEASE_PUBLIC_KEY,OFFLINE_REVISION)
    return dict(_checked)
