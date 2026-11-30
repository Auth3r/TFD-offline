"""Small, domain-separated signature format shared by the owner and launcher."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import unicodedata

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

PRODUCT = 'tfd-local-service'


class LicenseError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')


def b64(raw):
    return base64.b64encode(raw).decode('ascii')


def unb64(value):
    return base64.b64decode(value, validate=True)


def sign(key, kind, payload):
    return {'payload': payload, 'signature': b64(key.sign(kind.encode('ascii') + b'\0' + canonical(payload)))}


def verify(key, kind, envelope):
    try:
        if set(envelope) != {'payload', 'signature'} or not isinstance(envelope['payload'], dict):
            raise ValueError('shape')
        public = Ed25519PublicKey.from_public_bytes(unb64(key)) if isinstance(key, str) else key
        public.verify(unb64(envelope['signature']), kind.encode('ascii') + b'\0' + canonical(envelope['payload']))
        return envelope['payload']
    except Exception as exc:
        raise LicenseError('签名验证失败，已拒绝不可信数据。') from exc


def atomic(path, raw):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + secrets.token_hex(6) + '.tmp')
    try:
        with temp.open('xb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    atomic(path, canonical(value) + b'\n')


def file_hash(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def username(value):
    if not isinstance(value, str):
        raise LicenseError('账号格式无效。')
    value = unicodedata.normalize('NFKC', value.strip())
    if not 3 <= len(value) <= 32 or not all(c.isalnum() or c in '_-.' for c in value):
        raise LicenseError('账号需为 3–32 个字母、数字、汉字或 _ - .。')
    return value, value.casefold()


def password_hash(password, salt):
    if not isinstance(password, str) or not 8 <= len(password) <= 128 or '\0' in password or password.isspace():
        raise LicenseError('密码需为 8–128 个字符，不能只含空格。')
    return hashlib.scrypt(password.encode('utf8'), salt=salt, n=32768, r=8, p=1,
                          maxmem=64 * 1024 * 1024, dklen=32)


