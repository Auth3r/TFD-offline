"""Shared party, chat and room state for authenticated launcher connections.

This module does not grant native admission or simulate a successful game join.
The adapter must prepare a real native host, then consume per-player tickets.
All methods run on one hub event loop; no method yields during a transition.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import hashlib
import hmac
import secrets
import time
import unicodedata


class Rejected(ValueError):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code


def name_key(name):
    if not isinstance(name, str):
        raise Rejected('invalid_name', 'Player name must be text')
    name = unicodedata.normalize('NFKC', name).strip()
    if not 1 <= len(name) <= 40 or any(unicodedata.category(c).startswith('C') for c in name):
        raise Rejected('invalid_name', 'Player name is empty, too long or contains controls')
    if len(name.encode('utf-16-le')) > 80:
        raise Rejected('invalid_name', 'Player name exceeds the native UTF-16 limit')
    return name, name.casefold()


@dataclass
class Player:
    uid: int
    identity: str
    name: str
    connection: str
    build: str
    last_seen: float
    party: str | None = None
    queue: str | None = None
    room: str | None = None
    outbox: deque = field(default_factory=deque)
    blocked: set = field(default_factory=set)
    rates: dict = field(default_factory=dict)
    presence: dict = field(default_factory=lambda: dict(character_tid=0, character_level=0, mastery_level=1))


@dataclass
class Party:
    id: str
    leader: int
    members: list
    revision: int = 1


@dataclass
class Invitation:
    id: str
    party: str
    sender: int
    receiver: int
    expires: float


@dataclass
class Waiting:
    id: str
    leader: int
    members: tuple
    key: tuple
    build: str
    created: float


@dataclass
class Room:
    id: str
    host: int
    members: tuple
    key: tuple
    build: str
    expires: float
    phase: str = 'preparing'
    endpoint: dict | None = None
    tickets: dict = field(default_factory=dict)
    pending_tickets: dict = field(default_factory=dict)
    admitted: set = field(default_factory=set)


class Hub:
    MAX_PLAYERS = 256
    PARTY_SIZE = 4
    OUTBOX_LIMIT = 256
    HEARTBEAT_TIMEOUT = 45
    PREPARE_TIMEOUT = 90
    JOIN_TIMEOUT = 90

    def __init__(self, *, clock=time.monotonic, token=None):
        self.clock = clock
        self.token = token or (lambda: secrets.token_urlsafe(24))
        self.players = {}
        self.identities = {}
        self.names = {}
        self.parties = {}
        self.invites = {}
        self.waiting = {}
        self.rooms = {}
        self.sequence = 0
        self.wake = lambda uid: None

    def _event(self, recipients, kind, **data):
        self.sequence += 1
        event = {'sequence': self.sequence, 'type': kind, **data}
        overflow = []
        for uid in set(recipients):
            p = self.players.get(uid)
            if p is None:
                continue
            if len(p.outbox) >= self.OUTBOX_LIMIT:
                overflow.append(uid)
            else:
                p.outbox.append(event)
                self.wake(uid)
        # A slow socket must not consume unbounded memory. Its whole membership
        # is removed; callers never keep a ghost player in a prepared room.
        for uid in overflow:
            if uid in self.players:
                self.disconnect(uid, reason='slow_consumer')

    def authenticate(self, uid, connection):
        p = self.players.get(uid)
        if p is None or not hmac.compare_digest(p.connection, connection):
            raise Rejected('not_authenticated', 'Connection is not the current player session')
        p.last_seen = self.clock()
        return p

    def connect(self, identity, name, build):
        if not isinstance(identity, str) or not 1 <= len(identity) <= 256:
            raise Rejected('invalid_identity', 'Authenticated identity is invalid')
        if not isinstance(build, str) or not 1 <= len(build) <= 128:
            raise Rejected('invalid_build', 'Client build identity is required')
        display, key = name_key(name)
        if identity in self.identities:
            raise Rejected('already_online', 'This identity is already connected')
        if key in self.names:
            raise Rejected('name_in_use', 'Player name is already online')
        if len(self.players) >= self.MAX_PLAYERS:
            raise Rejected('hub_full', 'Hub is full')
        # Never reuse each save's auto-increment AccountUid as a global identity.
        uid = int.from_bytes(hashlib.sha256(('tfd-mp-v1:' + identity).encode()).digest()[:8], 'big') & ((1 << 63) - 1)
        uid = uid or 1
        if uid in self.players:
            raise Rejected('identity_collision', 'Identity collision')
        p = Player(uid, identity, display, self.token(), build, self.clock())
        self.players[uid] = p
        self.identities[identity] = uid
        self.names[key] = uid
        return p

    def _player(self, uid):
        if uid not in self.players:
            raise Rejected('offline', 'Player is offline')
        return self.players[uid]

    def _idle(self, p):
        if p.queue or p.room:
            raise Rejected('busy', 'Player is matching or in a room')

    def _leader(self, uid):
        p = self._player(uid)
        party = self.parties.get(p.party)
        if party is not None and party.leader != uid:
            raise Rejected('leader_required', 'Only the party leader can do this')
        return p, party

    def public_player(self, uid):
        p = self._player(uid)
        return {'uid': p.uid, 'name': p.name, **p.presence}

    def presence(self, uid, character_tid, character_level, mastery_level):
        p = self._player(uid)
        if (type(character_tid) is not int or not 1 <= character_tid <= 2147483647 or
                type(character_level) is not int or not 1 <= character_level <= 40 or
                type(mastery_level) is not int or not 1 <= mastery_level <= 40):
            raise Rejected('invalid_presence', 'Character or mastery presentation is invalid')
        value = dict(character_tid=character_tid, character_level=character_level, mastery_level=mastery_level)
        if p.presence != value:
            self._rate(p, 'presence', 30, 60)
            p.presence = value
            party = self.parties.get(p.party)
            if party is not None:
                party.revision += 1
                self._party_event(party)
        return {}

    def social_snapshot(self, uid):
        p = self._player(uid)
        party = self.parties.get(p.party)
        return {'sequence': self.sequence, 'party': self.party_info(party) if party else None,
                'invitations': [self.invite_info(inv) for inv in self.invites.values()
                    if inv.receiver == uid and inv.expires > self.clock()]}

    def current_room(self, uid):
        p = self._player(uid)
        room = self.rooms.get(p.room)
        if room is None:
            return {'room': None}
        return dict(room=room.id, host=room.host, phase=room.phase, key=list(room.key),
                    members=list(room.members))

    def party_info(self, party):
        return dict(party=party.id, leader=party.leader, revision=party.revision,
                    members=[self.public_player(u) for u in party.members])

    def invite_info(self, invitation):
        return dict(invitation=invitation.id, sender=invitation.sender,
            sender_name=self.players[invitation.sender].name,
            expires_in=max(0, invitation.expires - self.clock()),
            player=self.public_player(invitation.sender))

    def _expire_invitation(self, key):
        inv = self.invites.pop(key, None)
        if inv is not None:
            self._event([inv.receiver], 'party.invitation_expired', invitation=key)

    def _party_event(self, party):
        self._event(party.members, 'party.changed', **self.party_info(party))

    def _rate(self, p, operation, limit, seconds):
        now = self.clock()
        history = p.rates.setdefault(operation, deque())
        while history and history[0] <= now - seconds:
            history.popleft()
        if len(history) >= limit:
            raise Rejected('rate_limited', 'Please wait before repeating this action')
        history.append(now)

    def invite(self, uid, target_name):
        p, party = self._leader(uid)
        self._idle(p)
        _, key = name_key(target_name)
        other = self._player(self.names.get(key))
        self._idle(other)
        if other.uid == uid or other.party:
            raise Rejected('already_in_party', 'Target is already in a party')
        if uid in other.blocked or other.uid in p.blocked:
            raise Rejected('unavailable', 'Target is unavailable')
        if p.build != other.build:
            raise Rejected('build_mismatch', 'Client versions differ')
        if party is not None and len(party.members) >= self.PARTY_SIZE:
            raise Rejected('party_full', 'Party is full')
        self._rate(p, 'invite', 10, 60)
        if party is None:
            party = Party(self.token(), uid, [uid])
            self.parties[party.id] = party
            p.party = party.id
            self._party_event(party)
            if self.players.get(uid) is not p or self.parties.get(party.id) is not party:
                raise Rejected('party_closed', 'Inviting player disconnected during party creation')
        # Replace an outstanding invitation for this pair, not all invitations.
        for key, inv in list(self.invites.items()):
            if inv.party == party.id and inv.receiver == other.uid:
                self._expire_invitation(key)
        inv = Invitation(self.token(), party.id, uid, other.uid, self.clock() + 60)
        self.invites[inv.id] = inv
        self._event([other.uid], 'party.invited', **self.invite_info(inv))
        if inv.id not in self.invites:
            raise Rejected('unavailable', 'Invited player disconnected')
        return {'invitation': inv.id}

    def accept(self, uid, invitation, accept=True):
        p = self._player(uid)
        inv = self.invites.get(invitation)
        if inv is None or inv.receiver != uid or inv.expires <= self.clock():
            raise Rejected('invalid_invitation', 'Invitation is expired or belongs to another player')
        if type(accept) is not bool:
            raise Rejected('invalid_request', 'Accept must be a boolean')
        if not accept:
            self.invites.pop(inv.id)
            self._event([inv.sender], 'party.declined', invitation=inv.id, receiver=uid)
            return {}
        self._idle(p)
        party = self.parties.get(inv.party)
        if party is None or party.leader != inv.sender:
            raise Rejected('invalid_invitation', 'Inviting party changed')
        self._idle(self._player(party.leader))
        if p.party:
            raise Rejected('already_in_party', 'Player is already in a party')
        if len(party.members) >= self.PARTY_SIZE:
            raise Rejected('party_full', 'Party is full')
        if inv.sender in p.blocked or uid in self.players[inv.sender].blocked:
            raise Rejected('unavailable', 'Player is unavailable')
        party.members.append(uid)
        party.revision += 1
        p.party = party.id
        self.invites.pop(inv.id)
        self._party_event(party)
        return {'party': party.id}

    def cancel_match(self, uid):
        p, party = self._leader(uid)
        if p.room:
            room = self.rooms.get(p.room)
            if room is None or room.phase == 'running':
                raise Rejected('already_allocated', 'Room has already entered gameplay')
            self._abort_room(room.id, 'matching_cancelled')
        if p.queue:
            self._cancel_waiting(p.queue, 'cancelled')
        return {}

    def _cancel_waiting(self, queue, reason):
        entry = self.waiting.pop(queue, None)
        if entry is None:
            return
        for uid in entry.members:
            if uid in self.players:
                self.players[uid].queue = None
        self._event(entry.members, 'match.cancelled', queue=entry.id, reason=reason)

    def _abort_room(self, room_id, reason):
        room = self.rooms.pop(room_id, None)
        if room is None:
            return
        for uid in room.members:
            if uid in self.players:
                self.players[uid].room = None
        room.tickets.clear()
        room.pending_tickets.clear()
        self._event(room.members, 'room.closed', room=room.id, reason=reason)

    def _remove_member(self, p, reason):
        if p.queue:
            self._cancel_waiting(p.queue, reason)
        if p.room:
            self._abort_room(p.room, reason)
        party = self.parties.get(p.party)
        p.party = None
        if party is None:
            return
        party.members.remove(p.uid)
        for key, inv in list(self.invites.items()):
            if inv.party == party.id and (inv.sender == p.uid or not party.members):
                self._expire_invitation(key)
        self._event([p.uid], 'party.left', reason=reason)
        if not party.members:
            self.parties.pop(party.id)
            return
        if party.leader == p.uid:
            party.leader = party.members[0]
        party.revision += 1
        self._party_event(party)

    def leave(self, uid):
        self._remove_member(self._player(uid), 'member_left')
        return {}

    def kick(self, uid, member):
        p, party = self._leader(uid)
        if party is None or member not in party.members or member == uid:
            raise Rejected('invalid_member', 'Target is not another party member')
        self._remove_member(self._player(member), 'kicked')
        return {}

    def transfer(self, uid, member):
        p, party = self._leader(uid)
        self._idle(p)
        if party is None or member not in party.members or member == uid:
            raise Rejected('invalid_member', 'Target is not another party member')
        party.leader = member
        party.revision += 1
        for key, inv in list(self.invites.items()):
            if inv.party == party.id:
                self._expire_invitation(key)
        self._party_event(party)
        return {}

    def chat(self, uid, channel, message, *, receiver=None):
        p = self._player(uid)
        if not isinstance(message, str) or not message.strip():
            raise Rejected('invalid_message', 'Chat message is empty or too long')
        try:
            size = len(message.encode('utf-8'))
        except UnicodeError as exc:
            raise Rejected('invalid_message', 'Chat message contains invalid Unicode') from exc
        if size > 2048:
            raise Rejected('invalid_message', 'Chat message is empty or too long')
        if any(unicodedata.category(c).startswith('C') and c not in '\n\t' for c in message):
            raise Rejected('invalid_message', 'Chat message contains control characters')
        if channel not in ('world', 'trade', 'party', 'normal', 'direct'):
            raise Rejected('invalid_channel', 'Client cannot send system or notice messages')
        if channel == 'party':
            party = self.parties.get(p.party)
            if party is None:
                raise Rejected('no_party', 'Party chat requires membership')
            recipients = party.members
        elif channel == 'normal':
            room = self.rooms.get(p.room)
            if room is None or uid not in room.admitted:
                raise Rejected('no_room', 'Local chat requires admission to a shared world')
            recipients = room.admitted
        elif channel == 'direct':
            _, key = name_key(receiver)
            target = self._player(self.names.get(key))
            if uid in target.blocked or target.uid in p.blocked:
                raise Rejected('unavailable', 'Recipient is unavailable')
            recipients = [uid, target.uid]
        else:
            recipients = list(self.players)
        self._rate(p, 'chat', 8, 5)
        recipients = [u for u in recipients if u in self.players and uid not in self.players[u].blocked]
        self._event(recipients, 'chat.message', sender=uid, sender_name=p.name,
                    channel=channel, receiver=receiver, message=message)
        return {}

    def block(self, uid, member, enabled=True):
        p = self._player(uid)
        if type(member) is not int or member <= 0 or member == uid or type(enabled) is not bool:
            raise Rejected('invalid_request', 'Invalid block request')
        if enabled:
            if member not in p.blocked and len(p.blocked) >= 256:
                raise Rejected('block_list_full', 'Block list is full')
            p.blocked.add(member)
        else:
            p.blocked.discard(member)
        return {}

    def start_match(self, uid, key, *, private=False):
        p, party = self._leader(uid)
        self._idle(p)
        if type(private) is not bool or not isinstance(key, (list, tuple)) or len(key) != 5:
            raise Rejected('invalid_request', 'Expected map, type, instance, difficulty and preset')
        if any(type(v) is not int or not 0 <= v <= 2147483647 for v in key):
            raise Rejected('invalid_request', 'Invalid matching key')
        members = tuple(party.members if party else [uid])
        for u in members:
            self._idle(self._player(u))
            if self.players[u].build != p.build:
                raise Rejected('build_mismatch', 'Party client versions differ')
        if private and len(members) == 1:
            # The game adapter must take its unchanged local-instance path.
            return {'mode': 'solo'}
        self._rate(p, 'match', 10, 60)
        entry = Waiting(self.token(), uid, members, tuple(key), p.build, self.clock())
        self.waiting[entry.id] = entry
        for u in members:
            self.players[u].queue = entry.id
        self._event(members, 'match.queued', queue=entry.id, key=list(key))
        if entry.id not in self.waiting:
            raise Rejected('match_cancelled', 'A matching member disconnected')
        if private:
            self._prepare([entry])
        else:
            self._match_compatible(entry)
        return {'mode': 'multiplayer', 'queue': entry.id}

    def _match_compatible(self, entry):
        group = []
        count = 0
        for item in self.waiting.values():
            if item.key == entry.key and item.build == entry.build and count + len(item.members) <= self.PARTY_SIZE:
                group.append(item)
                count += len(item.members)
        if count >= 2:
            self._prepare(group)

    def _prepare(self, group):
        members = tuple(u for item in group for u in item.members)
        host = group[0].leader
        room = Room(self.token(), host, members, group[0].key, group[0].build,
                    self.clock() + self.PREPARE_TIMEOUT)
        self.rooms[room.id] = room
        for item in group:
            self.waiting.pop(item.id)
        for uid in members:
            self.players[uid].queue = None
            self.players[uid].room = room.id
        self._event(members, 'room.preparing', room=room.id, host=host, members=list(members),
                    key=list(room.key),
                    roster=[{'uid': u, 'name': self.players[u].name} for u in members])
        if room.id in self.rooms:
            self._event([host], 'host.prepare', room=room.id, key=list(room.key), members=list(members))

    def host_ready(self, uid, room_id, endpoint):
        room = self.rooms.get(room_id)
        if room is None or room.host != uid:
            raise Rejected('not_host', 'Only this room host may publish readiness')
        if room.phase != 'preparing':
            raise Rejected('wrong_phase', 'Room is no longer preparing')
        if room.expires <= self.clock():
            self._abort_room(room.id, 'prepare_timeout')
            raise Rejected('expired', 'Room preparation expired')
        guests = set(room.members) - {uid}
        if set(room.pending_tickets) != guests:
            raise Rejected('admission_not_armed', 'Install admission tickets before publishing the room')
        # Endpoint is supplied by the native adapter only after its actual bind.
        import ipaddress
        if not isinstance(endpoint, dict) or set(endpoint) != {'address', 'port'}:
            raise Rejected('invalid_endpoint', 'Expected an IP address and UDP port')
        if not isinstance(endpoint['address'], str):
            raise Rejected('invalid_endpoint', 'Address must be an IP address string')
        try:
            address = ipaddress.ip_address(endpoint['address'])
        except ValueError as exc:
            raise Rejected('invalid_endpoint', 'Address is not an IP address') from exc
        if address.is_unspecified or address.is_multicast or type(endpoint['port']) is not int or not 1024 <= endpoint['port'] <= 65535:
            raise Rejected('invalid_endpoint', 'Address or UDP port is not usable')
        room.endpoint = {'address': str(address), 'port': endpoint['port']}
        room.phase = 'joining'
        room.expires = self.clock() + self.JOIN_TIMEOUT
        room.admitted.add(uid)
        for member in room.members:
            # Sending can evict a slow member and abort this room. Never issue
            # further connect tickets once cleanup has revoked the allocation.
            if room.id not in self.rooms:
                raise Rejected('room_closed', 'A room member disconnected during readiness')
            if member == uid:
                continue
            ticket = room.pending_tickets.pop(member)
            self._event([member], 'room.connect', room=room.id, host=uid,
                        endpoint=room.endpoint, ticket=ticket, expires_in=self.JOIN_TIMEOUT)
        if room.id not in self.rooms:
            raise Rejected('room_closed', 'A room member disconnected during readiness')
        return {}

    def arm_admission(self, uid, room_id):
        room = self.rooms.get(room_id)
        if room is None or room.host != uid:
            raise Rejected('not_host', 'Only the room host may prepare native admission')
        if room.phase != 'preparing' or room.expires <= self.clock():
            raise Rejected('wrong_phase', 'Room is no longer preparing')
        # The host must install this exact allow-list and acknowledge native
        # readiness before any guest receives a connect event. Generating tokens
        # inside host_ready races the guest handshake against bridge setup.
        if not room.pending_tickets:
            for member in room.members:
                if member == uid:
                    continue
                ticket = self.token()
                room.pending_tickets[member] = ticket
                room.tickets[member] = hashlib.sha256(ticket.encode()).digest()
        return {'room': room.id, 'expires_in': max(0, room.expires-self.clock()),
                'members': [{'uid': member, 'name': self.players[member].name,
                             'ticket': ticket}
                            for member, ticket in room.pending_tickets.items()]}

    def consume_admission(self, host, room_id, member, ticket):
        room = self.rooms.get(room_id)
        if room is None or room.host != host:
            raise Rejected('not_host', 'Only the native host may admit a player')
        if room.phase != 'joining' or room.expires <= self.clock():
            raise Rejected('expired', 'Room admission is closed')
        expected = room.tickets.get(member)
        if expected is None or not isinstance(ticket, str) or len(ticket) > 256 or not hmac.compare_digest(expected, hashlib.sha256(ticket.encode()).digest()):
            raise Rejected('invalid_ticket', 'Admission ticket is invalid, used or belongs to another member')
        room.tickets.pop(member)
        room.admitted.add(member)
        return {'member': member, 'room': room.id}

    def host_running(self, uid, room_id, members):
        room = self.rooms.get(room_id)
        if room is None or room.host != uid:
            raise Rejected('not_host', 'Only the native host can report completed admission')
        if room.phase != 'joining' or room.expires <= self.clock():
            raise Rejected('wrong_phase', 'Room is not joining')
        if not isinstance(members, list) or any(type(member) is not int for member in members) or len(members) != len(room.members) or set(members) != set(room.members) or room.admitted != set(room.members):
            raise Rejected('members_not_ready', 'Every assigned player must finish native admission')
        room.phase = 'running'
        self._event(room.members, 'room.running', room=room.id, members=list(room.members))
        return {}

    def leave_room(self, uid, room_id):
        """Exit a shared world without withdrawing from its social party."""
        player = self._player(uid)
        room = self.rooms.get(room_id)
        if room is None:
            return {}  # A simultaneous departure may already have closed it.
        if player.room != room_id or uid not in room.members:
            raise Rejected('not_member', 'Only an allocated member may leave this room')
        self._abort_room(room.id, 'member_left_room')
        return {}

    def close_room(self, uid, room_id):
        room = self.rooms.get(room_id)
        if room is None or room.host != uid:
            raise Rejected('not_host', 'Only the host can close this room')
        self._abort_room(room.id, 'host_closed')
        return {}

    def disconnect(self, uid, *, connection=None, reason='disconnected'):
        p = self.players.get(uid)
        if p is None or (connection is not None and not hmac.compare_digest(connection, p.connection)):
            return
        # Remove before emitting cleanup events to avoid overflow recursion.
        self.players.pop(uid)
        self.wake(uid)
        self.identities.pop(p.identity)
        self.names.pop(name_key(p.name)[1])
        self._remove_member(p, reason)
        for key, inv in list(self.invites.items()):
            if uid in (inv.sender, inv.receiver):
                self._expire_invitation(key)

    def poll(self, uid):
        p = self._player(uid)
        events = list(p.outbox)
        p.outbox.clear()
        return events

    def expire(self):
        now = self.clock()
        for uid, p in list(self.players.items()):
            if now - p.last_seen > self.HEARTBEAT_TIMEOUT:
                self.disconnect(uid, reason='heartbeat_timeout')
        for key, inv in list(self.invites.items()):
            if inv.expires <= now:
                self._expire_invitation(key)
        for key, room in list(self.rooms.items()):
            if room.phase != 'running' and room.expires <= now:
                self._abort_room(key, 'prepare_timeout' if room.phase == 'preparing' else 'join_timeout')
