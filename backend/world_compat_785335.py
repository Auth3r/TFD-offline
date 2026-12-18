"""Isolated 1.4.12 profile with the existing ownership and projection checks."""
from world_compat_773919 import FreshWorldProfile773919, _prepare_fresh_account

PROTOCOL_REVISION = 785335
CLIENT_SHA256 = 'f1a9fa4b17c133f404cbaffa8f9499e343104472e08186ede3aa023e27509b43'
MANIFEST_NAME = 'world-profile-785335.json'
ACTUAL_CLIENT_CONSUMPTION_VERIFIED = False


class FreshWorldProfile785335(FreshWorldProfile773919):
    protocol_revision = PROTOCOL_REVISION
    client_sha256 = CLIENT_SHA256
    manifest_name = MANIFEST_NAME
    fresh_record_schema = 'tfd.fresh-world-profile785335.v1'
    imported_record_schema = 'tfd.imported-world-profile785335.v1'


def prepare_fresh_account(source_root, data_root, manifest_path, *, verified_game_sha256, purpose):
    return _prepare_fresh_account(source_root, data_root, manifest_path,
        verified_game_sha256=verified_game_sha256, purpose=purpose, profile_type=FreshWorldProfile785335)
