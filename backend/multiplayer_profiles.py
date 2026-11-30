"""Room-bound character snapshots, separate from saves and login credentials.

Only a room member can publish its own snapshot. Only that room's host can
download it. The loopback route uses an opaque allocation, never an arbitrary
AccountUid lookup or a fallback to the host's inventory.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
import hashlib
import hmac
import re
import secrets
import time

from multiplayer_state import Rejected
from protocol import ProtocolError
from wire_schemas import PRIVATE_WORLD_RESPONSE, encode, parse

MAX_PROFILE = 2 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
CHUNK_SIZE = 24 * 1024
_PRIVATE_TEXT = ('LoginPlatformId', 'CountryName', 'DeviceName', 'OsType',
                 'OsName', 'TeamAssignmentID')
_PRIVATE_NUMBERS = ('LoginPlatformUid', 'LoginPlatformType', 'Npsn')


def decode_profile(body, uid, name, map_id):
    if not isinstance(body, bytes) or not 1 <= len(body) <= MAX_PROFILE:
        raise ProtocolError('Multiplayer profile size is invalid')
    value = parse(PRIVATE_WORLD_RESPONSE, body)
    account = value['Account']
    if (not value['Result'] or account['AccountUid'] != uid or
            account['Name'] != name or account['LastMapTemplateId'] != map_id):
        raise ProtocolError('Multiplayer profile identity or destination mismatch')
    if any(account[k] for k in _PRIVATE_TEXT + _PRIVATE_NUMBERS):
        raise ProtocolError('Platform and device metadata is not a shared profile')
    characters = account['Inventory']['Characters']
    ids = [row['Uid'] for row in characters]
    if (not ids or len(ids) != len(set(ids)) or any(i <= 0 for i in ids) or
            account['SelectedCharacterUid'] not in ids):
        raise ProtocolError('Multiplayer profile has no owned selected character')
    if any(row['Tid'] <= 0 or row['Level'] < 1 or row['MaxLevel'] < row['Level']
           or row['Exp'] < 0 or row['ResetCount'] < 0 for row in characters):
        raise ProtocolError('Multiplayer character progress is invalid')
    from inventory_schemas import validate_inventory
    inv = account['Inventory']
    try:
        validate_inventory(uid, 'equipment_inventory', dict(
            Equipments=inv['Equipments'], WeaponProficiencies=inv['WeaponProficiencies'],
            WearingList=account['WearingList']))
    except ValueError as exc:
        raise ProtocolError('Multiplayer equipment ownership is invalid') from exc
    # This also rejects embedded NULs and ensures the pinned wire schema is
    # round-trippable before any native object receives the profile.
    if encode(PRIVATE_WORLD_RESPONSE, value) != body:
        raise ProtocolError('Multiplayer profile encoding is not canonical')
    return value


def export_profile(store, local_uid, network_uid, display_name, map_id):
    if type(network_uid) is not int or not 0 < network_uid < (1 << 63):
        raise ProtocolError('Multiplayer account identifier is invalid')
    with store.connection() as db:
        row = db.execute('SELECT uid,name FROM accounts WHERE uid=?', (local_uid,)).fetchone()
    if row is None:
        raise ProtocolError('Local profile account is missing')
    from world_snapshot import build_world_snapshot
    value = build_world_snapshot(store, {'AccountUid': row['uid'], 'Name': row['name']}, map_id)
    account = value['Account']
    account['AccountUid'], account['Name'] = network_uid, display_name
    for key in _PRIVATE_TEXT:
        account[key] = ''
    for key in _PRIVATE_NUMBERS:
        account[key] = 0
    # The shared world chooses the destination; a previous local zone must not
    # override it when restoring the character.
    account['LastMapTemplateId'], account['LastBattleZoneId'] = map_id, 0
    body = encode(PRIVATE_WORLD_RESPONSE, value)
    decode_profile(body, network_uid, display_name, map_id)
    return body


@dataclass
class Upload:
    size: int
    digest: str
    data: bytearray = field(default_factory=bytearray)


class RoomProfiles:
    def __init__(self, hub):
        self.hub = hub
        self.uploads = {}
        self.complete = {}

    def prune(self):
        for table in (self.uploads, self.complete):
            for key in list(table):
                room = self.hub.rooms.get(key[0])
                if room is None or key[1] not in room.members:
                    table.pop(key)

    def _room(self, uid, room_id, *, host=False, preparing=False):
        self.prune()
        room = self.hub.rooms.get(room_id)
        player = self.hub.players.get(uid)
        if room is None or player is None or player.room != room_id or uid not in room.members:
            raise Rejected('not_member', 'Profile transfer requires active room membership')
        if host and room.host != uid:
            raise Rejected('not_host', 'Only the assigned room host may read member profiles')
        if preparing and (room.phase != 'preparing' or room.expires <= self.hub.clock()):
            raise Rejected('wrong_phase', 'Profiles are immutable after room preparation')
        return room

    def begin(self, uid, room_id, size, digest):
        self._room(uid, room_id, preparing=True)
        if type(size) is not int or not 1 <= size <= MAX_PROFILE:
            raise Rejected('invalid_profile', 'Profile size is invalid')
        if not isinstance(digest, str) or re.fullmatch(r'[0-9a-f]{64}', digest) is None:
            raise Rejected('invalid_profile', 'Profile digest is invalid')
        key = (room_id, uid)
        if key in self.complete or key in self.uploads:
            raise Rejected('profile_exists', 'This room member already submitted a profile')
        total = sum(v.size for v in self.uploads.values()) + sum(len(v) for v in self.complete.values())
        if total + size > MAX_TOTAL:
            raise Rejected('profile_capacity', 'Profile transfer capacity is exhausted')
        self.uploads[key] = Upload(size, digest)
        return {'offset': 0, 'chunk_size': CHUNK_SIZE}

    def chunk(self, uid, room_id, offset, data):
        self._room(uid, room_id, preparing=True)
        upload = self.uploads.get((room_id, uid))
        if upload is None:
            raise Rejected('no_upload', 'Begin a profile upload first')
        if type(offset) is not int or offset != len(upload.data):
            raise Rejected('invalid_offset', 'Profile chunks must arrive in order')
        if not isinstance(data, str) or len(data) > (CHUNK_SIZE * 4 // 3):
            raise Rejected('invalid_chunk', 'Profile chunk exceeds its bound')
        try:
            raw = base64.b64decode(data, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise Rejected('invalid_chunk', 'Profile chunk is not base64') from exc
        if not raw or len(raw) > CHUNK_SIZE or len(upload.data) + len(raw) > upload.size:
            raise Rejected('invalid_chunk', 'Profile chunk exceeds its allocation')
        upload.data.extend(raw)
        return {'offset': len(upload.data)}

    def finish(self, uid, room_id):
        room = self._room(uid, room_id, preparing=True)
        key = (room_id, uid)
        upload = self.uploads.pop(key, None)
        if upload is None:
            raise Rejected('no_upload', 'No profile upload is pending')
        body = bytes(upload.data)
        if len(body) != upload.size or not hmac.compare_digest(hashlib.sha256(body).hexdigest(), upload.digest):
            raise Rejected('invalid_profile', 'Profile transfer is incomplete or corrupted')
        try:
            decode_profile(body, uid, self.hub.players[uid].name, room.key[0])
        except (ProtocolError, ValueError) as exc:
            raise Rejected('invalid_profile', str(exc)) from exc
        self.complete[key] = body
        self.hub._event([room.host], 'profile.ready', room=room.id, member=uid)
        self.prune()
        if room.id not in self.hub.rooms:
            raise Rejected('room_closed', 'Room closed during profile delivery')
        return {'size': len(body), 'digest': upload.digest}

    def read(self, uid, room_id, member, offset=0):
        room = self._room(uid, room_id, host=True)
        if type(member) is not int or member not in room.members:
            raise Rejected('invalid_member', 'Profile does not belong to this room')
        body = self.complete.get((room_id, member))
        if body is None:
            raise Rejected('profile_not_ready', 'Member profile is not complete')
        if type(offset) is not int or not 0 <= offset < len(body):
            raise Rejected('invalid_offset', 'Profile offset is outside the snapshot')
        part = body[offset:offset + CHUNK_SIZE]
        return {'member': member, 'offset': offset, 'size': len(body),
                'digest': hashlib.sha256(body).hexdigest(), 'data': base64.b64encode(part).decode('ascii')}

    def require_ready(self, uid, room_id):
        room = self._room(uid, room_id, host=True, preparing=True)
        if any((room_id, member) not in self.complete for member in room.members):
            raise Rejected('profiles_not_ready', 'Every room member must submit its own profile')


class LocalPeerProfiles:
    """Read-only opaque routes on the authenticated host's loopback socket."""
    PREFIX = 'mp-profile:'

    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self.owner = None
        self.room = None
        self.expires = 0
        self.routes = {}

    def activate(self, room_id, local_uid, map_id, members, *, lifetime=120):
        if self.room is not None:
            raise ProtocolError('Close the previous profile room before replacing it')
        if (not isinstance(room_id, str) or not room_id or type(local_uid) is not int
                or local_uid <= 0 or not 1 <= len(members) <= 4 or not 1 <= lifetime <= 300):
            raise ProtocolError('Invalid local profile room')
        routes = {}
        allocations = {}
        for uid, (name, body) in members.items():
            if type(uid) is not int or not 0 < uid < (1 << 63):
                raise ProtocolError('Invalid room member identifier')
            decode_profile(body, uid, name, map_id)
            secret = self.PREFIX + secrets.token_urlsafe(32)
            routes[secret] = (uid, body)
            allocations[str(uid)] = {'Value': uid, 'ExtraInfo': secret}
        self.owner, self.room = local_uid, room_id
        self.expires, self.routes = self.clock() + lifetime, routes
        return allocations

    def mark_running(self, room_id):
        if self.room != room_id or not self.routes or self.clock() >= self.expires:
            raise ProtocolError('Cannot activate expired or unallocated room profiles')
        # Admission remains time limited. Already admitted players still need
        # their own profile on respawn/reinitialization throughout this room.
        # The owning coordinator revokes routes on leave, failure or disconnect.
        self.expires = float('inf')

    def resolve(self, local_uid, oid):
        if not oid['ExtraInfo'].startswith(self.PREFIX):
            return None
        if self.clock() >= self.expires:
            self.close()
        route = self.routes.get(oid['ExtraInfo'])
        if self.owner != local_uid or route is None or route[0] != oid['Value']:
            raise ProtocolError('Multiplayer profile allocation is invalid or expired')
        return route[1]

    def close(self):
        self.routes.clear()
        self.owner = self.room = None
        self.expires = 0


async def upload_profile(client, room_id, body):
    if not isinstance(body, bytes) or not 1 <= len(body) <= MAX_PROFILE:
        raise ProtocolError('Multiplayer profile size is invalid')
    digest = hashlib.sha256(body).hexdigest()
    await client.request('profile.begin', room_id=room_id, size=len(body), digest=digest)
    for offset in range(0, len(body), CHUNK_SIZE):
        part = body[offset:offset + CHUNK_SIZE]
        result = await client.request('profile.chunk', room_id=room_id, offset=offset,
                                      data=base64.b64encode(part).decode('ascii'))
        if result.get('offset') != offset + len(part):
            raise ProtocolError('Multiplayer upload acknowledgement mismatch')
    result = await client.request('profile.finish', room_id=room_id)
    if result != {'size': len(body), 'digest': digest}:
        raise ProtocolError('Multiplayer upload checksum acknowledgement mismatch')


async def download_profile(client, room_id, member, display_name, map_id):
    body = bytearray()
    size = digest = None
    while size is None or len(body) < size:
        result = await client.request('profile.read', room_id=room_id, member=member, offset=len(body))
        if size is None:
            size, digest = result.get('size'), result.get('digest')
            if (type(size) is not int or not 1 <= size <= MAX_PROFILE or
                    not isinstance(digest, str) or re.fullmatch(r'[0-9a-f]{64}', digest) is None):
                raise ProtocolError('Multiplayer download header is invalid')
        if (result.get('size') != size or result.get('digest') != digest or
                result.get('member') != member or result.get('offset') != len(body)):
            raise ProtocolError('Multiplayer download changed during transfer')
        try:
            part = base64.b64decode(result['data'], validate=True)
        except (KeyError, ValueError, TypeError, binascii.Error) as exc:
            raise ProtocolError('Multiplayer download chunk is invalid') from exc
        if not part or len(part) > CHUNK_SIZE or len(body) + len(part) > size:
            raise ProtocolError('Multiplayer download exceeds its allocation')
        body.extend(part)
    body = bytes(body)
    if not hmac.compare_digest(hashlib.sha256(body).hexdigest(), digest):
        raise ProtocolError('Multiplayer download checksum mismatch')
    decode_profile(body, member, display_name, map_id)
    return body
