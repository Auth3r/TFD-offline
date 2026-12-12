"""Pinned782063 profile using the complete existing ownership and projection path.

Static1400/archive correspondence is recorded in the review evidence. Actual
client consumption remains unobserved; the native entry's three gates stayFalse.
"""
from world_compat_773919 import FreshWorldProfile773919, _prepare_fresh_account

PROTOCOL_REVISION = 782063
CLIENT_SHA256 = 'afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919'
MANIFEST_NAME = 'world-profile-782063.json'
ACTUAL_CLIENT_CONSUMPTION_VERIFIED = False


class FreshWorldProfile782063(FreshWorldProfile773919):
    protocol_revision = PROTOCOL_REVISION
    client_sha256 = CLIENT_SHA256
    manifest_name = MANIFEST_NAME
    fresh_record_schema = 'tfd.fresh-world-profile782063.v1'
    imported_record_schema = 'tfd.imported-world-profile782063.v1'


def prepare_fresh_account(source_root, data_root, manifest_path, *, verified_game_sha256, purpose):
    return _prepare_fresh_account(source_root, data_root, manifest_path,
        verified_game_sha256=verified_game_sha256, purpose=purpose, profile_type=FreshWorldProfile782063)
