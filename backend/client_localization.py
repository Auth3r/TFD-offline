"""Authentic simplified names extracted from the matching local client build."""
from functools import lru_cache
import json
from build_info import CLIENT_SHA256
from licensing_core import LicenseError

ASSET = 'assets/client-labels-zh.json'


@lru_cache(maxsize=1)
def _data():
    from runtime_content import asset_bytes
    value = json.loads(asset_bytes(ASSET))
    if (value.get('format') != 1 or value.get('source_sha256') != CLIENT_SHA256
            or value.get('locale') != 'ZH_Hans'):
        raise LicenseError('本地中文名称库与客户端版本不匹配。')
    for field in ('labels', 'english', 'aliases'):
        mapping = value.get(field)
        if not isinstance(mapping, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                                for k, v in mapping.items()):
            raise LicenseError('本地中文名称库格式无效。')
    return value


def labels(keys, *, english=False):
    # Cached text must obey the same logout/expiry gate as cached content rows.
    from runtime_content import provider
    provider()
    value = _data(); result = {}
    names = value['english' if english else 'labels']
    for key in keys:
        if not key or not isinstance(key, str): continue
        folded = key.casefold()
        text = names.get(value['aliases'].get(folded, folded))
        if text: result[key] = text
    return result
