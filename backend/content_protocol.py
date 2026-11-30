"""Bounded operations shared by the content service and launcher."""
from build_info import CLIENT_SHA256

PROTOCOL = 1
MAX_PAGE_ROWS = 128
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
ASSET_CHUNK_BYTES = 512 * 1024
CONTENT_ASSETS = (
    'assets/gm-images.zip',
    'assets/client-labels-zh.json',
    'assets/full-gear-catalog.json', 'assets/full-profile-catalog.json',
    'assets/support-catalog.json', 'assets/switching-catalog.json',
    'evidence/advanced-reward-catalog.json', 'evidence/character-level-catalog.json',
    'evidence/map-catalog.json', 'evidence/mastery-level-catalog.json',
    'evidence/quest-gameplay-catalog.json', 'evidence/ranged-weapon-catalog.json',
)
