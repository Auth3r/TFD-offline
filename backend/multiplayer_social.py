"""Game social requests and native notifications for an authenticated hub session."""
from __future__ import annotations
import asyncio
import hashlib
import secrets
import time
from protocol import utc_ticks
from multiplayer_state import Rejected, name_key
from protocol import ProtocolError

CHANNELS = {0: 'world', 1: 'direct', 3: 'normal', 4: 'party', 6: 'trade'}
PARTY_ERRORS = {'unavailable': 2, 'not_online': 2, 'invalid_name': 2,
    'party_full': 4, 'already_in_party': 5, 'invalid_invitation': 11,
    'leader_required': 12, 'invalid_member': 43, 'build_mismatch': 36,
    'rate_limited': 25, 'busy': 24, 'invalid_request': 0}


class SocialAdapter:
    def __init__(self, client, local_uid, post, *, clock=time.monotonic):
        self.client, self.local_uid, self.post, self.clock = client, local_uid, post, clock
        self.session = secrets.token_hex(16)
        self.party = None
        self.invitations = {}
        self.queue = asyncio.Queue(maxsize=64)
        self.worker = None
        self.last_request = 0
        self.social_sequence = 0
        self.ready = False
        self.closed = False

    def start(self):
        if self.worker is not None:
            raise RuntimeError('Social adapter is already started')
        self.worker = asyncio.create_task(self._requests())

    def _send(self, op, **payload):
        if not self.closed:
            self.post({'type': 'multiplayer-social', 'payload':
                {'session': self.session, 'op': op, **payload}})

    def _uid(self, uid):
        if type(uid) is not int or not 0 < uid < (1 << 63):
            raise ProtocolError('Invalid social member identifier')
        own = self.client.welcome['uid']
        if uid != own and uid == self.local_uid:
            raise ProtocolError('Social identity collides with the local save account')
        return str(self.local_uid if uid == own else uid)

    def _player(self, row):
        return dict(uid=self._uid(row['uid']), name=row['name'],
            character_tid=row.get('character_tid', 0),
            character_level=row.get('character_level', 0),
            mastery_level=row.get('mastery_level', 1))

    def _state(self):
        if not self.ready or self.client.welcome is None:
            return
        party = None
        if self.party:
            party_id = int.from_bytes(hashlib.sha256(self.party['party'].encode()).digest()[:8], 'big') & ((1 << 63) - 1)
            party = dict(id=str(party_id or 1), leader=self._uid(self.party['leader']),
                revision=self.party['revision'], members=[self._player(p) for p in self.party['members']])
        invitations = []
        for key, (event, deadline) in list(self.invitations.items()):
            if deadline <= self.clock():
                self.invitations.pop(key)
                continue
            invitations.append(dict(id=key, **self._player(event['player']),
                elapsed=max(0, int(60 - (deadline - self.clock())))))
        self._send('state', account_uid=str(self.local_uid), party=party, invitations=invitations)

    def notice(self, event):
        kind = event['type']
        if kind.startswith('party.'):
            sequence = event.get('sequence')
            if type(sequence) is not int or sequence <= 0:
                raise ProtocolError('Invalid social sequence')
            if sequence <= self.social_sequence:
                return
            self.social_sequence = sequence
        if kind == 'party.changed':
            self.party = event
        elif kind == 'party.left':
            self.party = None
        elif kind == 'party.invited':
            self.invitations[event['invitation']] = (event, self.clock() + event['expires_in'])
        elif kind == 'party.invitation_expired':
            self.invitations.pop(event['invitation'], None)
        elif kind == 'chat.message':
            if event['channel'] not in CHANNELS.values():
                raise ProtocolError('Unknown chat notification channel')
            self._send('chat', channel=next(k for k, v in CHANNELS.items() if v == event['channel']),
                sender=event['sender_name'], receiver=event.get('receiver') or '',
                message=event['message'], ticks=str(utc_ticks()))
            return
        else:
            return
        self._state()

    async def synchronize(self):
        snapshot = await self.client.request('social.snapshot')
        sequence = snapshot['sequence']
        if type(sequence) is not int or sequence < 0:
            raise ProtocolError('Invalid social snapshot sequence')
        if sequence < self.social_sequence:
            return
        self.social_sequence = sequence
        self.party = snapshot['party']
        self.invitations = {event['invitation']: (event, self.clock() + event['expires_in'])
                            for event in snapshot['invitations']}
        self._state()

    def native_event(self, event):
        if self.closed:
            return
        if event.get('event') not in ('native_multiplayer_social_ready', 'native_multiplayer_social_request'):
            return
        if self.queue.full():
            # Do not drop a mutation and leave its original game UI waiting.
            self._send('result', request=event.get('request', 0), ok=False, reason=25)
            return
        self.queue.put_nowait(event)

    async def _requests(self):
        while True:
            event = await self.queue.get()
            try:
                if event['event'] == 'native_multiplayer_social_ready':
                    self.ready = True
                    await self.synchronize()
                    continue
                request = event.get('request')
                if type(request) is not int or not self.last_request < request < (1 << 53):
                    raise ProtocolError('Stale native social request')
                self.last_request = request
                try:
                    await self._perform(event['action'], event.get('params', {}))
                except Rejected as exc:
                    self._send('result', request=request, ok=False, reason=PARTY_ERRORS.get(exc.code, 0))
                else:
                    self._send('result', request=request, ok=True, reason=3)
                if event['action'].startswith('party.'):
                    await self.synchronize()
            except (ConnectionError, asyncio.TimeoutError, ProtocolError, KeyError, TypeError, ValueError):
                self._send('disconnected')
                await self.client.close()
                return
            finally:
                self.queue.task_done()

    async def _perform(self, action, params):
        if not isinstance(params, dict):
            raise Rejected('invalid_request', 'Invalid native social parameters')
        if action == 'party.invite' and set(params) == {'name'}:
            await self.client.request(action, target_name=params['name'])
        elif action == 'party.accept' and set(params) == {'name', 'decision'}:
            # UHT M1Request_PartyAccept.Accept is EM1PartyErrorCode, not bool.
            # RequestAccept=8, RequestReject=9, RequestAutoReject=10.
            if type(params['decision']) is not int or params['decision'] not in (8, 9, 10):
                raise Rejected('invalid_request', 'Invalid native invitation decision')
            _, target = name_key(params['name'])
            matches = [key for key, (ev, deadline) in self.invitations.items()
                       if deadline > self.clock() and name_key(ev['sender_name'])[1] == target]
            if len(matches) != 1:
                raise Rejected('invalid_invitation', 'Invitation is no longer active')
            await self.client.request(action, invitation=matches[0], accept=params['decision'] == 8)
        elif action == 'party.leave' and not params:
            await self.client.request(action)
        elif action in ('party.kick', 'party.transfer') and set(params) == {'member'}:
            member = params['member']
            if not isinstance(member, str) or not member.isascii() or not member.isdecimal():
                raise Rejected('invalid_request', 'Member identity must be a decimal string')
            member = int(member)
            if member == self.local_uid:
                member = self.client.welcome['uid']
            await self.client.request(action, member=member)
        elif action == 'chat.send' and set(params) == {'channel', 'message', 'receiver'}:
            channel = params['channel']
            if type(channel) is not int or channel not in CHANNELS:
                raise Rejected('invalid_request', 'Unsupported native chat channel')
            await self.client.request(action, channel=CHANNELS[channel], message=params['message'],
                receiver=params['receiver'] if channel == 1 else None)
        else:
            raise Rejected('invalid_request', 'Unsupported native social action')

    async def close(self):
        if self.closed:
            return
        try:
            self._send('disconnected')
        finally:
            self.closed = True
            if self.worker is not None:
                self.worker.cancel()
                await asyncio.gather(self.worker, return_exceptions=True)
            self.invitations.clear()
            self.party = None
