"""License-gated local content with the same query semantics as the HTTPS API."""
import json
from functools import lru_cache
from app_paths import IS_COMPILED, RESOURCE_DIR, OPEN_SOURCE
from content_protocol import CONTENT_ASSETS
from licensing_core import LicenseError


class LocalContent:
    def __init__(self, client):
        self.client = client
        client.validate_local()
        if IS_COMPILED and not OPEN_SOURCE:
            from native_guard import NativeCatalog
            self.storage = NativeCatalog(client)
        else:
            from content_database import ContentDatabase
            self.storage = ContentDatabase()

    def info(self):
        self.client.validate_local()
        return dict(self.storage.info, mode='sealed-local' if IS_COMPILED and not OPEN_SOURCE else 'open-local')

    def rows(self, table, require_lookup):
        self.client.validate_local()
        if IS_COMPILED and not OPEN_SOURCE:
            return self.storage.rows(table, require_lookup)
        values = tuple(self.storage.iter_rows(table, require_lookup))
        if len({r['RowName'] for r in values}) != len(values):
            raise LicenseError('内容表行名重复。')
        return tuple(values)

    @lru_cache(maxsize=1)
    def _labels(self):
        return json.loads(self.storage.read('labels'))

    def labels(self, keys):
        self.client.validate_local()
        if any(not isinstance(k, str) or len(k) > 512 for k in keys):
            raise LicenseError('文字查询参数无效。')
        if IS_COMPILED and not OPEN_SOURCE:
            values = self._labels()
            return {k: values[k] for k in keys if k in values}
        result = {}
        for offset in range(0, len(keys), 256):
            result.update(self.storage.labels(keys[offset:offset+256]))
        return result

    def asset_bytes(self, name):
        self.client.validate_local()
        if name not in CONTENT_ASSETS:
            raise LicenseError('未知内容目录。')
        if IS_COMPILED and not OPEN_SOURCE: return self.storage.read('asset/' + name)
        path, _, _ = self.storage.asset_meta(name)
        return path.read_bytes()

    def clear(self):
        self._labels.cache_clear()

