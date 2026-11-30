"""Bounded TLS transport for the launcher multiplayer hub.

The existing licensing service is not a multiplayer endpoint. Callers provide
separate room credentials and pin this hub's TLS certificate before sending any
credential. Native game packets are carried by the game's UDP driver.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import hmac
import json
import math
import ssl
import struct

from multiplayer_state import Hub, Rejected
from multiplayer_profiles import RoomProfiles
from multiplayer_relay import RoomRelay

MAX_FRAME = 65536
VERSION = 2


class WireError(ValueError):
    pass


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WireError('Duplicate JSON key')
        result[key] = value
    return result


def _validate_json(value):
    # Reject invalid Unicode and 1e999 before they can reach names, events or
    # snapshot requests. JSON's parser accepts escaped surrogates/infinity.
    todo = [(value, 0)]
    visited = 0
    while todo:
        item, depth = todo.pop()
        visited += 1
        if visited > 8192 or depth > 32:
            raise WireError('JSON structure exceeds its bound')
        if isinstance(item, str):
            try:
                item.encode('utf-8')
            except UnicodeError as exc:
                raise WireError('Invalid Unicode text') from exc
        elif isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise WireError('JSON keys must be text')
            todo.extend((child, depth + 1) for pair in item.items() for child in pair)
        elif isinstance(item, (list, tuple)):
            todo.extend((child, depth + 1) for child in item)
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise WireError('Non-finite JSON number')
        elif item is not None and type(item) not in (int, bool):
            raise WireError('Unsupported JSON value')


def encode_message(value):
    if not isinstance(value, dict):
        raise WireError('Message must be an object')
    _validate_json(value)
    try:
        data = json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise WireError('Invalid JSON frame') from exc
    if not 1 <= len(data) <= MAX_FRAME:
        raise WireError('Message exceeds frame bound')
    return struct.pack('!I', len(data)) + data


async def read_message(reader):
    length = struct.unpack('!I', await reader.readexactly(4))[0]
    if not 1 <= length <= MAX_FRAME:
        raise WireError('Invalid frame length')
    raw = await reader.readexactly(length)
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object,
                           parse_constant=lambda _: (_ for _ in ()).throw(WireError('Non-finite JSON number')))
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise WireError('Invalid JSON frame') from exc
    if not isinstance(value, dict):
        raise WireError('Message must be an object')
    _validate_json(value)
    return value


@dataclass(frozen=True)
class Credential:
    identity: str
    display_name: str


class Credentials:
    """Hashes of separately issued hub credentials; never licensing passwords."""
    def __init__(self):
        self._values = {}

    def add(self, secret, identity, display_name):
        if not isinstance(secret, str) or len(secret) < 32 or len(secret) > 256:
            raise ValueError('Hub credential must contain 32 to 256 characters')
        digest = hashlib.sha256(secret.encode()).digest()
        if digest in self._values:
            raise ValueError('Credential already registered')
        self._values[digest] = Credential(identity, display_name)

    def revoke(self, secret):
        self._values.pop(hashlib.sha256(secret.encode()).digest(), None)

    def add_hash(self, digest, identity, display_name):
        from multiplayer_state import name_key
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError('Invalid credential hash')
        key = bytes.fromhex(digest)
        if len(key) != 32 or key in self._values or not isinstance(identity, str) or not 1 <= len(identity) <= 256:
            raise ValueError('Invalid credential registration')
        display_name, _ = name_key(display_name)
        self._values[key] = Credential(identity, display_name)

    def current(self, digest, credential):
        return self._values.get(digest) == credential

    def resolve(self, secret):
        if not isinstance(secret, str) or not 32 <= len(secret) <= 256:
            raise Rejected('authentication_failed', 'Invalid hub credential')
        value = self._values.get(hashlib.sha256(secret.encode()).digest())
        if value is None:
            raise Rejected('authentication_failed', 'Invalid hub credential')
        return value


class HubServer:
    def __init__(self, credentials, *, hub=None):
        self.credentials = credentials
        self.hub = hub or Hub()
        self.signals = {}
        self.hub.wake = self._wake
        self.profiles = RoomProfiles(self.hub)
        self.relay = RoomRelay(self.hub)
        self.listener = None
        self.writers = set()
        self.tasks = set()
        self.timer = None

    def _wake(self, uid):
        value = self.signals.get(uid)
        if value is not None:
            value[1].set()

    async def start(self, host, port, tls):
        if tls is None or not isinstance(tls, ssl.SSLContext) or tls.protocol != ssl.PROTOCOL_TLS_SERVER:
            raise ValueError('Hub requires a server TLS context')
        if self.listener is not None:
            raise RuntimeError('Hub is already running')
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        self.listener = await asyncio.start_server(self._accept, host, port, ssl=tls,
            limit=MAX_FRAME + 4, ssl_handshake_timeout=10, ssl_shutdown_timeout=3)
        self.timer = asyncio.create_task(self._expire())
        return self.listener.sockets[0].getsockname()

    async def _expire(self):
        while True:
            await asyncio.sleep(1)
            self.hub.expire()
            self.profiles.prune()
            self.relay.prune()

    async def close(self):
        listener, self.listener = self.listener, None
        if listener is not None:
            listener.close()
        if self.timer is not None:
            self.timer.cancel()
            await asyncio.gather(self.timer, return_exceptions=True)
            self.timer = None
        for writer in list(self.writers):
            writer.close()
        tasks = list(self.tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        # Python 3.14 waits for accepted connections in Server.wait_closed().
        # Close those sessions first or shutdown deadlocks with live clients.
        if listener is not None:
            await listener.wait_closed()

    def dispatch(self, uid, op, params):
        if not isinstance(params, dict):
            raise Rejected('invalid_request', 'Parameters must be an object')
        methods = {
            'party.invite': self.hub.invite, 'party.accept': self.hub.accept,
            'player.presence': self.hub.presence, 'social.snapshot': self.hub.social_snapshot,
            'party.leave': self.hub.leave, 'party.kick': self.hub.kick,
            'party.transfer': self.hub.transfer, 'chat.send': self.hub.chat,
            'player.block': self.hub.block, 'match.start': self.hub.start_match,
            'match.cancel': self.hub.cancel_match, 'host.ready': self.hub.host_ready,
            'host.admit': self.hub.consume_admission, 'host.running': self.hub.host_running,
            'host.close': self.hub.close_room, 'room.leave': self.hub.leave_room,
            'room.current': self.hub.current_room,
            'host.arm': self.hub.arm_admission,
            'profile.begin': self.profiles.begin, 'profile.chunk': self.profiles.chunk,
            'profile.finish': self.profiles.finish, 'profile.read': self.profiles.read,
            'game.begin': self.relay.begin, 'game.chunk': self.relay.chunk,
            'game.submit': self.relay.submit, 'game.respond': self.relay.respond,
            'game.publish': self.relay.publish, 'game.read': self.relay.read,
            'game.reply_begin': self.relay.reply_begin, 'game.reply_chunk': self.relay.reply_chunk,
            'game.reply_finish': self.relay.reply_finish, 'game.fail': self.relay.fail,
            'game.ack': self.relay.ack, 'game.state_changed': self.relay.state_changed,
        }
        if op == 'heartbeat':
            if params:
                raise Rejected('invalid_request', 'Heartbeat takes no parameters')
            return {}
        method = methods.get(op)
        if method is None:
            raise Rejected('unknown_operation', 'Unknown hub operation')
        # UID is supplied exclusively by the authenticated connection, never by
        # a client parameter. Python rejects duplicate or unexpected arguments.
        try:
            if op in ('host.arm', 'host.ready'):
                self.profiles.require_ready(uid, params.get('room_id'))
            result = method(uid, **params)
            self.profiles.prune()
            self.relay.prune()
            return result
        except TypeError as exc:
            raise Rejected('invalid_request', 'Invalid parameters') from exc

    async def _accept(self, reader, writer):
        task = asyncio.current_task()
        self.tasks.add(task)
        self.writers.add(writer)
        p = None
        pump = None
        send_lock = asyncio.Lock()
        available = asyncio.Event()

        async def send(value):
            packet = encode_message(value)
            async with send_lock:
                writer.write(packet)
                await asyncio.wait_for(writer.drain(), 5)

        async def events():
            try:
                while (self.hub.players.get(p.uid) is p and not writer.is_closing()
                       and self.credentials.current(credential_hash, credential)):
                    # Clear before draining on the same event loop. An event
                    # arriving during send() sets it again, so no wake is lost.
                    available.clear()
                    for event in self.hub.poll(p.uid):
                        await send({'event': event})
                    try:
                        await asyncio.wait_for(available.wait(), 1)
                    except TimeoutError:
                        pass  # Periodically observe revoked credentials too.
            finally:
                # A failed event stream invalidates the session too; otherwise
                # heartbeats could keep a silently broken party connection alive.
                writer.close()

        try:
            if len(self.writers) > self.hub.MAX_PLAYERS + 16:
                raise Rejected('hub_full', 'Hub is full')
            hello = await asyncio.wait_for(read_message(reader), 10)
            if set(hello) != {'protocol', 'credential', 'build'} or type(hello['protocol']) is not int or hello['protocol'] != VERSION:
                raise Rejected('protocol_mismatch', 'Unsupported hub protocol')
            credential = self.credentials.resolve(hello['credential'])
            credential_hash = hashlib.sha256(hello['credential'].encode()).digest()
            p = self.hub.connect(credential.identity, credential.display_name, hello['build'])
            self.signals[p.uid] = (p, available)
            hello.clear()
            await send({'welcome': {'protocol': VERSION, 'uid': p.uid, 'name': p.name}})
            pump = asyncio.create_task(events())
            responses = OrderedDict()
            last_id = 0
            while True:
                message = await asyncio.wait_for(read_message(reader), self.hub.HEARTBEAT_TIMEOUT)
                if not self.credentials.current(credential_hash, credential):
                    raise Rejected('authentication_failed', 'Hub credential has been revoked')
                self.hub.authenticate(p.uid, p.connection)
                if set(message) != {'id', 'op', 'params'} or type(message['id']) is not int or not 1 <= message['id'] < (1 << 53) or not isinstance(message['op'], str):
                    raise WireError('Invalid request envelope')
                request_id = message['id']
                digest = hashlib.sha256(json.dumps(message, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).digest()
                if request_id <= last_id:
                    cached = responses.get(request_id)
                    if cached is None or not hmac.compare_digest(cached[0], digest):
                        raise WireError('Reused or stale request id')
                    await send(cached[1])
                    continue
                last_id = request_id
                try:
                    result = self.dispatch(p.uid, message['op'], message['params'])
                    response = {'id': request_id, 'result': result}
                except Rejected as exc:
                    response = {'id': request_id, 'error': {'code': exc.code, 'message': str(exc)}}
                responses[request_id] = (digest, response)
                if len(responses) > 128:
                    responses.popitem(last=False)
                await send(response)
        except Rejected as exc:
            try:
                await send({'error': {'code': exc.code, 'message': str(exc)}})
            except (ConnectionError, asyncio.TimeoutError):
                pass
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError, WireError, ssl.SSLError):
            pass
        finally:
            if p is not None:
                self.hub.disconnect(p.uid, connection=p.connection)
                if self.signals.get(p.uid, (None,))[0] is p:
                    self.signals.pop(p.uid, None)
                self.profiles.prune()
                self.relay.prune()
            if pump is not None:
                pump.cancel()
                await asyncio.gather(pump, return_exceptions=True)
            self.writers.discard(writer)
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 3)
            except (ConnectionError, asyncio.TimeoutError, ssl.SSLError):
                pass
            self.tasks.discard(task)


class HubClient:
    """One authenticated session. Use next_event() to observe disconnection."""
    MAX_PENDING = 64

    def __init__(self):
        self.reader = self.writer = None
        self.receiver = self.heartbeat = None
        self.welcome = None
        self.events = asyncio.Queue(maxsize=256)
        self.pending = {}
        self.next_id = 0
        self.send_lock = asyncio.Lock()
        self.disconnected = asyncio.Event()
        self.disconnected.set()
        self.failure = ConnectionError('Hub is disconnected')
        self.last_sequence = 0
        self.generation = 0

    def _discard_events(self):
        while not self.events.empty():
            self.events.get_nowait()

    def _lost(self, failure):
        self.failure = failure
        self.welcome = None
        if self.writer is not None:
            self.writer.close()
        # A queued connect ticket is invalid once its authenticated session is
        # gone. Never replay it after reconnecting the same client instance.
        self._discard_events()
        self.disconnected.set()
        for future in self.pending.values():
            if not future.done():
                future.set_exception(failure)

    async def connect(self, host, port, fingerprint, credential, build):
        if self.writer is not None:
            raise RuntimeError('Close the previous client session before reconnecting')
        if not isinstance(fingerprint, str) or len(fingerprint) != 64:
            raise ValueError('Expected SHA256 certificate fingerprint')
        try:
            expected = bytes.fromhex(fingerprint)
        except ValueError as exc:
            raise ValueError('Invalid certificate fingerprint') from exc
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.check_hostname = False
        tls.verify_mode = ssl.CERT_NONE
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port,
            ssl=tls, server_hostname=host, limit=MAX_FRAME + 4,
            ssl_handshake_timeout=10, ssl_shutdown_timeout=3), 12)
        try:
            certificate = writer.get_extra_info('ssl_object').getpeercert(binary_form=True)
            if not hmac.compare_digest(hashlib.sha256(certificate).digest(), expected):
                raise Rejected('certificate_mismatch', 'Hub certificate does not match the paired host')
            writer.write(encode_message({'protocol': VERSION, 'credential': credential, 'build': build}))
            await asyncio.wait_for(writer.drain(), 5)
            response = await asyncio.wait_for(read_message(reader), 10)
            if set(response) == {'error'}:
                self._raise_remote_error(response['error'])
            welcome = response.get('welcome')
            if (set(response) != {'welcome'} or not isinstance(welcome, dict)
                    or set(welcome) != {'protocol', 'uid', 'name'}
                    or type(welcome['protocol']) is not int or welcome['protocol'] != VERSION
                    or type(welcome['uid']) is not int or not 0 < welcome['uid'] < (1 << 63)
                    or not isinstance(welcome['name'], str) or not welcome['name']):
                raise WireError('Invalid welcome message')
        except BaseException:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 3)
            except (ConnectionError, asyncio.TimeoutError, ssl.SSLError):
                pass
            raise
        self._discard_events()
        self.next_id = self.last_sequence = 0
        self.generation += 1
        # Old waiters retain the previous, permanently set, disconnect event.
        self.disconnected = asyncio.Event()
        self.reader, self.writer = reader, writer
        self.welcome = welcome
        self.receiver = asyncio.create_task(self._receive())
        self.heartbeat = asyncio.create_task(self._heartbeat())
        return self.welcome

    @staticmethod
    def _raise_remote_error(error):
        if (not isinstance(error, dict) or set(error) != {'code', 'message'}
                or not isinstance(error['code'], str) or not isinstance(error['message'], str)):
            raise WireError('Invalid error response')
        raise Rejected(error['code'], error['message'])

    async def request(self, op, **params):
        if not isinstance(op, str) or not op or len(op) > 64:
            raise WireError('Invalid operation')
        async with self.send_lock:
            if self.writer is None or self.writer.is_closing() or self.disconnected.is_set():
                raise ConnectionError('Hub is disconnected')
            if len(self.pending) >= self.MAX_PENDING:
                raise Rejected('too_many_requests', 'Too many pending hub requests')
            request_id = self.next_id + 1
            if request_id >= (1 << 53):
                self._lost(ConnectionError('Hub request identifiers exhausted'))
                raise self.failure
            packet = encode_message({'id': request_id, 'op': op, 'params': params})
            self.next_id = request_id
            future = asyncio.get_running_loop().create_future()
            self.pending[request_id] = future
            try:
                self.writer.write(packet)
                await asyncio.wait_for(self.writer.drain(), 5)
            except BaseException:
                self.pending.pop(request_id, None)
                future.cancel()
                self._lost(ConnectionError('Hub send interrupted; request outcome is unknown'))
                raise
        try:
            return await asyncio.wait_for(future, 15)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            # Cancellation after sending is also an unknown commit outcome.
            # Closing revokes membership; do not keep an orphaned room alive.
            self._lost(ConnectionError('Hub request interrupted; request outcome is unknown'))
            raise
        finally:
            self.pending.pop(request_id, None)

    async def next_event(self):
        """Wait for an event or raise promptly when this session is lost."""
        disconnected, generation = self.disconnected, self.generation
        if disconnected.is_set():
            raise self.failure
        incoming = asyncio.create_task(self.events.get())
        lost = asyncio.create_task(disconnected.wait())
        try:
            await asyncio.wait((incoming, lost), return_when=asyncio.FIRST_COMPLETED)
            if disconnected.is_set() or generation != self.generation:
                raise self.failure
            return incoming.result()
        finally:
            for task in (incoming, lost):
                if not task.done():
                    task.cancel()
            await asyncio.gather(incoming, lost, return_exceptions=True)

    async def _receive(self):
        failure = ConnectionError('Hub connection closed')
        try:
            while True:
                packet = await read_message(self.reader)
                if set(packet) == {'event'}:
                    event = packet['event']
                    if (not isinstance(event, dict) or type(event.get('sequence')) is not int
                            or event['sequence'] <= self.last_sequence
                            or not isinstance(event.get('type'), str) or not event['type']):
                        raise WireError('Invalid or stale event')
                    self.last_sequence = event['sequence']
                    self.events.put_nowait(event)
                elif set(packet) in ({'id', 'result'}, {'id', 'error'}):
                    if type(packet['id']) is not int:
                        raise WireError('Invalid response identifier')
                    future = self.pending.get(packet['id'])
                    if future is None or future.done():
                        raise WireError('Unexpected response id')
                    if 'error' in packet:
                        try:
                            self._raise_remote_error(packet['error'])
                        except Rejected as exc:
                            future.set_exception(exc)
                    elif isinstance(packet['result'], dict):
                        future.set_result(packet['result'])
                    else:
                        raise WireError('Invalid response result')
                else:
                    raise WireError('Invalid server frame')
        except (asyncio.IncompleteReadError, ConnectionError, WireError, asyncio.QueueFull) as exc:
            failure = ConnectionError('Hub connection lost: ' + type(exc).__name__)
        finally:
            self._lost(failure)

    async def _heartbeat(self):
        try:
            while True:
                await asyncio.sleep(10)
                await self.request('heartbeat')
        except (ConnectionError, Rejected, asyncio.TimeoutError):
            return

    async def close(self):
        self._lost(ConnectionError('Hub connection closed'))
        tasks = [t for t in (self.heartbeat, self.receiver) if t is not None]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.writer is not None:
            try:
                await asyncio.wait_for(self.writer.wait_closed(), 3)
            except (ConnectionError, asyncio.TimeoutError, ssl.SSLError):
                pass
        self.reader = self.writer = None
        self.heartbeat = self.receiver = None
        self.pending.clear()
