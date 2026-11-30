"""Account-bound pairing storage. Hub credentials are separate from licenses."""
from __future__ import annotations
import base64
import binascii
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets

PREFIX = 'TFD-MP1.'


def endpoint_host(value):
    if not isinstance(value, str) or not value or len(value) > 253 or value != value.strip():
        raise ValueError('联机地址格式无效。')
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?', value):
            raise ValueError('联机地址只能填写 IP 或域名。') from None
        if all(c in '0123456789.' for c in value):
            raise ValueError('IP 地址无效。')
        if any(not part or len(part) > 63 or part.startswith('-') or part.endswith('-') for part in value.split('.')):
            raise ValueError('联机域名无效。')
        return value.lower()
    if address.is_unspecified or address.is_multicast:
        raise ValueError('请填写其他玩家能连接的地址。')
    return str(address)


def port(value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError('端口必须是 1 到 65535 之间的整数。')
    return value


def validate_game_port(value):
    if type(value) is not int or not 1024 <= value <= 65535:
        raise ValueError('游戏 UDP 端口必须是 1024 到 65535 之间的整数。')
    return value


def pairing(value):
    if not isinstance(value, dict) or set(value) != {'host', 'port', 'fingerprint', 'credential'}:
        raise ValueError('联机配对信息不完整。')
    fp, secret = value['fingerprint'], value['credential']
    if not isinstance(fp, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', fp):
        raise ValueError('联机证书指纹无效。')
    if not isinstance(secret, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', secret):
        raise ValueError('联机凭据格式无效。')
    return dict(host=endpoint_host(value['host']), port=port(value['port']),
                fingerprint=fp.lower(), credential=secret)


def encode_pairing(value):
    raw = json.dumps(pairing(value), separators=(',', ':'), ensure_ascii=True).encode('ascii')
    return PREFIX + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def decode_pairing(code):
    if not isinstance(code, str) or len(code) > 2048:
        raise ValueError('联机配对码格式无效。')
    code = code.strip()
    if not code.startswith(PREFIX) or not re.fullmatch(r'[A-Za-z0-9_-]+', code[len(PREFIX):]):
        raise ValueError('请输入完整的 TFD-MP1 联机配对码。')
    raw = code[len(PREFIX):]
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('配对信息包含重复字段。')
            result[key] = value
        return result
    try:
        data = base64.b64decode(raw + '=' * (-len(raw) % 4), altchars=b'-_', validate=True)
        value = json.loads(data.decode('utf-8'), object_pairs_hook=unique)
    except (ValueError, UnicodeError, binascii.Error, RecursionError):
        raise ValueError('联机配对码损坏。') from None
    return pairing(value)


def _path(data, account_id):
    if not isinstance(account_id, str) or not re.fullmatch(r'[a-f0-9]{32}', account_id):
        raise ValueError('本地账号标识无效。')
    return Path(data) / 'multiplayer' / (account_id + '.dpapi')


def sealed_read(path):
    from launcher_licensing import protect
    raw = Path(path).read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('联机配置超过大小限制。')
    return json.loads(protect(raw, decrypt=True).decode('utf-8'))


def sealed_write(path, value):
    from launcher_licensing import protect
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw = protect(json.dumps(value, ensure_ascii=True, separators=(',', ':')).encode('utf-8'))
    # Keep the previous encrypted version, never a plaintext credential backup.
    if target.exists():
        backup = target.with_suffix(target.suffix + '.previous')
        _atomic(backup, target.read_bytes())
    _atomic(target, raw)


def _atomic(path, raw):
    temporary = path.with_name(path.name + '.' + secrets.token_hex(8) + '.tmp')
    try:
        with temporary.open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load(data, account_id):
    path = _path(data, account_id)
    if not path.exists():
        return None
    try:
        value = sealed_read(path)
        if (set(value) != {'version', 'account_id', 'enabled', 'pairing', 'advertise_address', 'game_port'}
                or value['version'] != 1 or value['account_id'] != account_id or type(value['enabled']) is not bool):
            raise ValueError('Invalid stored pairing')
        result = dict(enabled=value['enabled'], pairing=pairing(value['pairing']),
            advertise_address=endpoint_host(value['advertise_address']) if value['advertise_address'] else '',
            game_port=validate_game_port(value['game_port']))
        return result
    except Exception:
        raise ValueError('此账号的联机配置无法读取，请重新配对。') from None


def save(data, account_id, code, *, enabled=True, advertise_address='', game_port=17777):
    if type(enabled) is not bool:
        raise ValueError('联机开关无效。')
    value = dict(version=1, account_id=account_id, enabled=enabled, pairing=decode_pairing(code),
        advertise_address=endpoint_host(advertise_address) if advertise_address else '', game_port=validate_game_port(game_port))
    sealed_write(_path(data, account_id), value)


def disable(data, account_id):
    value = load(data, account_id)
    if value is None:
        return
    save(data, account_id, encode_pairing(value['pairing']), enabled=False,
         advertise_address=value['advertise_address'], game_port=value['game_port'])
