"""Owner-signed public configuration attached to the single Windows executable."""
import json
from pathlib import Path
import struct

from licensing_core import LicenseError, PRODUCT, verify

MAGIC = b'TFD-CONFIG-V1\x00END'
FOOTER_SIZE = 8 + len(MAGIC)
MAX_CONFIG = 32768


def read_attachment(executable):
    with Path(executable).open('rb') as stream:
        stream.seek(0, 2); size = stream.tell()
        if size < FOOTER_SIZE: return None, size
        stream.seek(-FOOTER_SIZE, 2); footer = stream.read()
        if not footer.endswith(MAGIC): return None, size
        length = struct.unpack('<Q', footer[:8])[0]
        if not 0 < length <= MAX_CONFIG or length + FOOTER_SIZE > size:
            raise LicenseError('启动器内置配置损坏。')
        offset = size - FOOTER_SIZE - length
        stream.seek(offset)
        return json.loads(stream.read(length)), offset


def load_configuration(root, executable=None):
    from app_paths import IS_COMPILED, APP_EXE
    if IS_COMPILED:
        from native_guard import configuration
        return configuration(executable)
    try:
        return json.loads((Path(root)/'licensing.json').read_text(encoding='utf8'))
    except (OSError, ValueError) as exc:
        raise LicenseError('尚未配置授权服务器，请由管理员放入 licensing.json。') from exc
