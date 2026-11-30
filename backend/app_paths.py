"""Separate bundled read-only resources from persistent installation files."""
from pathlib import Path
import sys

from edition import OPEN_SOURCE

IS_COMPILED = '__compiled__' in globals()
RESOURCE_DIR = Path(__file__).resolve().parent
APP_EXE = Path(sys.argv[0]).resolve() if IS_COMPILED else Path(sys.executable)
APP_DIR = APP_EXE.parent if IS_COMPILED else RESOURCE_DIR
AUTH_DATA = APP_DIR/'authorization-data' if IS_COMPILED else RESOURCE_DIR/'authorization_server/state'


def resource_text(relative):
    if IS_COMPILED and not OPEN_SOURCE:
        from release_integrity import require_release
        require_release()
        if relative.startswith('tools/launcher_') or relative=='tools/probe_all_tables.js':
            from runtime_content import provider
            provider()
        from embedded_text import get_text
        return get_text(relative)
    return (RESOURCE_DIR/relative).read_text(encoding='utf8')
