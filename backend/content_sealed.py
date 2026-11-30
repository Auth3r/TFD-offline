"""Signed, independently encrypted content entries; plaintext exists only in memory.

The compiled client necessarily contains its decryption material. This raises the
cost of casual extraction; it is not a claim of protection against memory access
or modification of a customer-controlled process.
"""
import hashlib
import json
from pathlib import Path
import struct
import zlib

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from build_info import CLIENT_SHA256
from licensing_core import LicenseError, PRODUCT, canonical, verify

MAGIC = b'TFD-SEALED-V1\0'
MAX_INDEX = 2 * 1024 * 1024
MAX_ENTRY = 256 * 1024 * 1024


class SealedCatalog:
    def __init__(self, path, key, public_key, expected_hash):
        self.path = Path(path)
        self.cipher = AESGCM(key)
        # Pin the exact signed pack as well as verifying its publisher. A pack
        # from a different game/build cannot be substituted even if it is signed.
        with self.path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != expected_hash:
                raise LicenseError('内置游戏数据完整性校验失败，请检查更新。')
            stream.seek(0)
            if stream.read(len(MAGIC)) != MAGIC:
                raise LicenseError('内置游戏数据格式无效。')
            header = stream.read(4)
            if len(header) != 4:
                raise LicenseError('内置游戏数据不完整。')
            length, = struct.unpack('<I', header)
            if not 0 < length <= MAX_INDEX:
                raise LicenseError('内置游戏数据索引大小无效。')
            envelope = json.loads(stream.read(length))
            self.start = stream.tell()
            stream.seek(0, 2)
            payload_size = stream.tell() - self.start
        manifest = verify(public_key, 'tfd-sealed-content-v1', envelope)
        if (manifest.get('product') != PRODUCT or manifest.get('format') != 1
                or manifest.get('source_sha256') != CLIENT_SHA256):
            raise LicenseError('内置游戏数据版本不匹配。')
        self.entries = manifest['entries']
        if not isinstance(self.entries, dict) or not 1 <= len(self.entries) <= 1024:
            raise LicenseError('内置游戏数据索引无效。')
        offset = 0
        for name, item in self.entries.items():
            if (not isinstance(name, str) or len(name) > 512
                    or type(item['offset']) is not int or item['offset'] != offset
                    or type(item['size']) is not int or not 28 <= item['size'] <= MAX_ENTRY
                    or type(item['plain_size']) is not int or not 0 < item['plain_size'] <= MAX_ENTRY
                    or len(item['sha256']) != 64):
                raise LicenseError('内置游戏数据条目无效。')
            offset += item['size']
        if offset != payload_size:
            raise LicenseError('内置游戏数据长度无效。')
        self.info = manifest['info']
        self.tables = frozenset(name[6:] for name in self.entries if name.startswith('table/'))
        if self.info.get('tables') != len(self.tables) or self.info.get('source_sha256') != CLIENT_SHA256:
            raise LicenseError('内置游戏数据表清单无效。')

    def read(self, name):
        if name not in self.entries:
            raise LicenseError('未知内置游戏数据条目。')
        item = self.entries[name]
        with self.path.open('rb') as stream:
            stream.seek(self.start + item['offset'])
            ciphertext = stream.read(item['size'])
        try:
            compressed = self.cipher.decrypt(ciphertext[:12], ciphertext[12:], canonical([CLIENT_SHA256, name]))
            inflater = zlib.decompressobj()
            raw = inflater.decompress(compressed, item['plain_size'] + 1)
            if (len(raw) != item['plain_size'] or not inflater.eof or inflater.unused_data
                    or inflater.unconsumed_tail or hashlib.sha256(raw).hexdigest() != item['sha256']):
                raise ValueError('entry integrity')
            return raw
        except Exception as exc:
            raise LicenseError('内置游戏数据解密或完整性校验失败，请检查更新。') from exc

    def rows(self, table, require_lookup):
        if table not in self.tables or type(require_lookup) is not bool:
            raise LicenseError('内容表或查询参数无效。')
        values = json.loads(self.read('table/' + table))
        if (not isinstance(values, list) or len(values) > 200000
                or len({r['RowName'] for r in values}) != len(values)):
            raise LicenseError('内置内容表行标识无效。')
        if require_lookup and any(not r['lookup_verified'] for r in values):
            raise LicenseError('内容行校验不完整：' + table)
        return tuple(values)

