"""Isolated 1.4.12 profile with the existing ownership and projection checks."""
from world_compat_773919 import FreshWorldProfile773919, _prepare_fresh_account

PROTOCOL_REVISION = 786341
CLIENT_SHA256 = 'efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'
MANIFEST_NAME = 'world-profile-786341.json'
ACTUAL_CLIENT_CONSUMPTION_VERIFIED = False


class FreshWorldProfile786341(FreshWorldProfile773919):
    protocol_revision = PROTOCOL_REVISION
    client_sha256 = CLIENT_SHA256
    manifest_name = MANIFEST_NAME
    fresh_record_schema = 'tfd.fresh-world-profile786341.v1'
    imported_record_schema = 'tfd.imported-world-profile786341.v1'


def prepare_fresh_account(source_root, data_root, manifest_path, *, verified_game_sha256, purpose):
    return _prepare_fresh_account(source_root, data_root, manifest_path,
        verified_game_sha256=verified_game_sha256, purpose=purpose, profile_type=FreshWorldProfile786341)
