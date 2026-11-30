"""Public native matching backed by the hub, with unchanged solo requests.

This adapter does not claim travel success. It returns a queue ticket; the room
coordinator and game-thread adapter must prove the subsequent world transition.
"""
from __future__ import annotations
import asyncio
from copy import deepcopy
import secrets

from instance_catalog import EntryRejected, entries, lookup, validate
from instance_matching import attributes, result
from matching_schemas import request_schema
from multiplayer_state import Rejected
from protocol import ProtocolError, Reader
from wire_schemas import defaults, parse


ERRORS = {'leader_required': 12, 'busy': 10, 'already_allocated': 10,
          'build_mismatch': 7, 'rate_limited': 25, 'match_cancelled': 10}


class PublicMatching:
    def __init__(self, service, client, post, travel, *, require_native_ack=False, native_busy=None):
        self.service, self.client, self.post, self.travel = service, client, post, travel
        self.session = secrets.token_hex(16)
        self.lock = asyncio.Lock()
        self.pending = None
        self.room = None
        self.closed = False
        self.ready = False
        self.require_native_ack = require_native_ack
        self.native_busy = native_busy or (lambda: False)
        self.ack = None

    def native_event(self, event):
        if (event.get('session') == self.session and self.ack is not None
                and event.get('ticket') == self.ack[0] and not self.ack[1].done()):
            self.ack[1].set_result(None)

    @property
    def uid(self):
        uid = self.service.account_uid
        if self.client.welcome is None or self.client.welcome['uid'] != uid:
            raise ProtocolError('Matching account is not bound to this hub identity')
        return uid

    def _post(self, action, **values):
        self.post(dict(type='multiplayer-matching', payload=dict(
            session=self.session, action=action, **values)))

    def _resolve(self, proc, request, count):
        """Validate only this user's data; never apply another member's choices."""
        uid = self.uid
        if request['IsRandomMatching']:
            raise EntryRejected(14, 'Random rotation matching is not ready')
        if uid in self.service.instance_assignments or self.room is not None or self.native_busy():
            raise EntryRejected(10, 'A world transfer is already active')
        if not self.service.instance_entry_enabled or not self.ready:
            raise EntryRejected(7, 'Native matching consumer is not ready')
        if proc == 3300:
            candidates = sorted((e for e in entries().values()
                if e['row'].get('GroupTemplateId') == request['GroupId']
                and e['type'] in (7, 8) and e['row'].get('GroupType') == request['Type']),
                key=lambda e: e['id'])
            if not candidates:
                raise EntryRejected(4, 'Unknown matching group')
        else:
            candidates = [lookup(request['MapSubData'], request['MapId']['Id'])]
        errors = []
        with self.service.store.connection() as db:
            for entry in candidates:
                try:
                    validate(db, uid, entry, False, count)
                    attrs = attributes(request, entry, uid, db)
                    return entry, attrs
                except EntryRejected as exc:
                    errors.append(exc)
        raise errors[0]

    async def request(self, account, proc, body):
        # Dispatchers pass a shared Reader. A declined private/idle request
        # must leave it untouched for the original single-player handler.
        if isinstance(body, Reader):
            owned = Reader(body.data, body.dictionary)
            owned.pos = body.pos
            reply = await self._request(account, proc, owned)
            if reply is not None:
                body.pos = owned.pos
            return reply
        return await self._request(account, proc, body)

    async def _request(self, account, proc, body):
        if proc not in (1310, 1311, 3300):
            return None
        req = parse(request_schema(proc), body)
        if account['AccountUid'] != self.uid:
            raise ProtocolError('Matching request uses another account')
        # The user's solo entrance always retains its original handler, even
        # while connected to the social hub. It never queues remote players.
        async with self.lock:
            if proc != 1311 and req['IsPrivateMatching']:
                return result(proc, 10, req) if self.pending or self.room or self.native_busy() else None
            if self.closed:
                return result(proc, 7, req)
            if proc == 1311:
                if req['AccountUid'] != self.uid:
                    raise ProtocolError('Matching cancellation account mismatch')
                if self.pending is None and self.room is None:
                    return None
                try:
                    await self.client.request('match.cancel')
                except Rejected as exc:
                    return result(proc, ERRORS.get(exc.code, 7), req)
                ticket = self.pending['ticket'] if self.pending else ''
                self.pending = None
                self._post('cancel', ticket=ticket)
                return result(proc, 1, req, ticket)
            if self.pending is not None:
                return result(proc, 10, req)
            try:
                snapshot = await self.client.request('social.snapshot')
                party = snapshot['party']
                members = [m['uid'] for m in party['members']] if party else [self.uid]
                if party and party['leader'] != self.uid:
                    raise EntryRejected(12, 'Only the party leader can start matching')
                requested = [row['Value'] for row in req['AccountUids']['Auids']]
                if len(requested) != len(set(requested)) or set(requested) != set(members):
                    raise EntryRejected(4, 'Native party membership is stale')
                own_attrs = req.get('Req_4', req.get('Attrs'))
                for field, owner in (('playerAttributes', 'accountUid'), ('InstanceDungeonAttributes', 'AccountUid')):
                    if any(row[owner] not in members for row in own_attrs[field]):
                        raise EntryRejected(4, 'Matching attributes contain a foreign account')
                    own_attrs[field] = [row for row in own_attrs[field] if row[owner] == self.uid]
                entry, attrs = await asyncio.to_thread(self._resolve, proc, req, len(members))
                key = [entry['map_id'], entry['type'], entry['id'], entry['difficulty'],
                       attrs['InstancedDungeonPresetTid']['Id']]
                ticket = 'mp-match:' + secrets.token_hex(16)
                self.pending = dict(ticket=ticket, key=key, attributes=attrs, queue=None)
                accepted = await self.client.request('match.start', key=key, private=False)
                if accepted.get('mode') != 'multiplayer' or not isinstance(accepted.get('queue'), str):
                    raise ProtocolError('Hub did not allocate a public queue')
                self.pending['queue'] = accepted['queue']
                # Posted before the response reaches the native closure. The
                # bridge waits for both pieces instead of inventing UI success.
                if self.require_native_ack:
                    future = asyncio.get_running_loop().create_future()
                    self.ack = (ticket, future)
                    try:
                        self._post('queued', ticket=ticket, key=key, initiated=True)
                        async with asyncio.timeout(5):
                            await future
                    finally:
                        self.ack = None
                else:
                    self._post('queued', ticket=ticket, key=key, initiated=True)
                return result(proc, 1, req, ticket)
            except (EntryRejected, Rejected) as exc:
                self.pending = None
                reason = exc.reason if isinstance(exc, EntryRejected) else ERRORS.get(exc.code, 7)
                return result(proc, reason, req)
            except BaseException:
                # A lost acknowledgement must not leave an orphan queue that
                # later launches a room after the UI has reported failure.
                self.pending = None
                try:
                    self._post('cancel', ticket=locals().get('ticket', ''))
                except Exception:
                    pass
                try:
                    await asyncio.shield(self.client.request('match.cancel'))
                except (ConnectionError, Rejected, TimeoutError):
                    pass
                raise

    async def preparing(self, event):
        async with self.lock:
            if self.closed or self.room is not None or self.uid not in event['members']:
                raise ProtocolError('Unexpected native room allocation')
            key = event['key']
            current = await self.client.request('room.current')
            if (current.get('room') != event['room'] or current.get('phase') != 'preparing'
                    or current.get('host') != event['host'] or current.get('key') != key
                    or current.get('members') != event['members']):
                raise ProtocolError('Room was cancelled or replaced before native preparation')
            attrs = None
            if self.pending is not None:
                if self.pending['key'] != key:
                    raise ProtocolError('Room destination differs from the submitted match')
                attrs = self.pending['attributes']
            else:
                # Followers did not submit the leader's RPC. Their own reward
                # defaults and entry gates are validated independently below.
                req = defaults(request_schema(1310))
                req['MapId']['Id'] = key[0]
                req['MapSubData'].update(Id=key[2], Type=key[1], FieldDifficulty=key[3])
                req['Req_4']['InstancedDungeonPresetTid']['Id'] = key[4]
                _, attrs = await asyncio.to_thread(self._resolve, 1310, req, len(event['members']))
            # Validate the final roster size too; individually queued players
            # may have been combined into a larger group by the coordinator.
            entry = lookup(dict(Id=key[2], Type=key[1], FieldDifficulty=key[3], BattleZoneId=0), key[0])
            with self.service.store.connection() as db:
                validate(db, self.uid, entry, False, len(event['members']))
            self.travel.configure(event['room'], key, len(event['members']), deepcopy(attrs))
            self.room = event['room']
            self._post('preparing', room=self.room, key=key)

    async def notice(self, event):
        async with self.lock:
            kind = event['type']
            if kind == 'match.queued' and self.pending is None:
                # A party member has no local request callback. The bridge
                # locates its own manager before sending the ordinary notice.
                self._post('queued', ticket='mp-match:' + event['queue'],
                           key=event['key'], initiated=False)
            elif kind == 'match.cancelled':
                if self.pending and self.pending['queue'] != event.get('queue'):
                    return
                ticket = self.pending['ticket'] if self.pending else ''
                self.pending = None
                self._post('cancel', ticket=ticket)
            elif kind == 'room.closed' and event['room'] == self.room:
                self.travel.clear(self.room)
                self.room = self.pending = None
                self._post('cancel', ticket='')
            elif kind == 'room.running' and event['room'] == self.room:
                self.pending = None

    async def close(self):
        async with self.lock:
            self.closed = True
            self.pending = None
            if self.room is not None:
                self.travel.clear(self.room)
            self.room = None
            self._post('cancel', ticket='')
