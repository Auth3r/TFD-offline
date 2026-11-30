
"""Coordinate room profiles and admission without launching a game.

NativeAdapter is an integration boundary, not a simulated game server. The
launcher must provide its actual game-thread adapter before using this class.
No room is published until that adapter confirms the listener and local profile.
"""
from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from typing import Protocol
from multiplayer_profiles import decode_profile, download_profile, upload_profile
from multiplayer_native import profile_expectation
from multiplayer_state import Rejected
from protocol import ProtocolError


class NativeAdapter(Protocol):
    async def arm(self, config: dict) -> None:
        """Install profile routes and the exact one-use native admission list."""
    async def listen(self, room: str, key: list, identity: dict) -> dict:
        """Return endpoint, profile_ready and equipment_ready from native state."""
    async def connect(self, config: dict) -> None:
        """Start native travel, preserving the separate local save identity."""
    async def close(self, room: str) -> None:
        """Cancel pending native operations and close this room's admission."""
    async def running(self, room: str) -> None:
        """Retain admitted profile routes for the lifetime of this world."""


@dataclass
class Allocation:
    id: str
    host: int
    members: dict
    key: list
    uploaded: set = field(default_factory=set)
    admitted: set = field(default_factory=set)
    loaded: set = field(default_factory=set)
    tickets: dict = field(default_factory=dict, repr=False)
    worker: asyncio.Task | None = None
    published: bool = False
    running: bool = False


class RoomCoordinator:
    def __init__(self, client, local_uid, make_profile, routes, native, *, notice=None, prepare=None, failure=None):
        self.client, self.local_uid = client, local_uid
        self.make_profile, self.routes, self.native = make_profile, routes, native
        self.notice = notice or (lambda event: None)
        self.prepare = prepare
        self.failure = failure
        self.room = None
        self.cleanup = None
        self.cleanup_room = None

    @property
    def uid(self):
        if self.client.welcome is None:
            raise ConnectionError('Multiplayer session is disconnected')
        return self.client.welcome['uid']

    async def run(self):
        try:
            while True:
                await self.handle(await self.client.next_event())
        finally:
            await self.close()

    async def handle(self, event):
        kind = event['type']
        if kind == 'room.preparing':
            await self._begin(event)
        elif kind == 'profile.ready':
            room = self.room
            if room and event['room'] == room.id and room.host == self.uid:
                if event['member'] not in room.members:
                    raise ProtocolError('Profile notification names a non-member')
                room.uploaded.add(event['member'])
                if room.uploaded == set(room.members) and room.worker is None:
                    room.worker = asyncio.create_task(self._host(room))
        elif kind == 'room.connect':
            room = self.room
            if room is None or event['room'] != room.id or event['host'] != room.host:
                raise ProtocolError('Connection allocation does not match the pending room')
            if room.host == self.uid:
                raise ProtocolError('Room host cannot receive a guest travel allocation')
            if room.worker is not None:
                raise ProtocolError('Guest already has a pending travel operation')
            # Keep draining room.closed/party/chat events while the engine loads.
            # Awaiting native travel here would defer cancellation for 80 seconds.
            room.worker = asyncio.create_task(self._guest(room, event))
        elif kind == 'room.closed':
            if self.room and event['room'] == self.room.id:
                self._start_clear(self.room)
            self.notice(event)
        elif kind == 'room.running':
            room = self.room
            if room is None or event['room'] != room.id:
                raise ProtocolError('Running notification belongs to another room')
            if room.host == self.uid:
                self.routes.mark_running(room.id)
            await self.native.running(room.id)
            room.running = True
            self.notice(event)
        elif kind not in ('host.prepare',):
            self.notice(event)

    async def _begin(self, event):
        if self.cleanup is not None:
            await asyncio.shield(self.cleanup)
        if self.room is not None:
            raise ProtocolError('Previous room is still active')
        uid = self.uid
        members = {row['uid']: row['name'] for row in event['roster']}
        if (set(members) != set(event['members']) or len(members) != len(event['roster'])
                or uid not in members or event['host'] not in members or not 2 <= len(members) <= 4):
            raise ProtocolError('Room membership is inconsistent')
        room = Allocation(event['room'], event['host'], members, event['key'])
        self.room = room
        try:
            if self.prepare is not None:
                await self.prepare(event)
            body = await asyncio.to_thread(self.make_profile, uid, members[uid], room.key[0])
            await upload_profile(self.client, room.id, body)
        except asyncio.CancelledError:
            await self._fail(room)
            raise
        except Exception:
            self.notice({'type': 'room.error', 'room': room.id, 'reason': 'member_preparation_failed'})
            await self._fail(room)

    async def _host(self, room):
        try:
            peers = {}
            for member, name in room.members.items():
                if member != room.host:
                    if member == self.local_uid:
                        raise ProtocolError('Guest identity collides with the host local account')
                    peers[member] = (name, await download_profile(
                        self.client, room.id, member, name, room.key[0]))
            armed = await self.client.request('host.arm', room_id=room.id)
            tickets = {row['uid']: row['ticket'] for row in armed['members']}
            if set(tickets) != set(peers):
                raise ProtocolError('Admission list does not match the downloaded profiles')
            # Native admission stays valid through the hub's joining window.
            # Profiles have a slightly longer bounded lifetime for callbacks.
            routes = self.routes.activate(room.id, self.local_uid, room.key[0], peers, lifetime=180)
            room.tickets = tickets
            expected = {member: profile_expectation(decode_profile(body, member, name, room.key[0]))
                        for member, (name, body) in peers.items()}
            await self.native.arm(dict(room=room.id, lifetime=120,
                members=[dict(uid=str(member), ticket=tickets[member],
                    expected=expected[member],
                    oid=dict(Value=str(member), ExtraInfo=routes[str(member)]['ExtraInfo']))
                    for member in peers]))
            proof = await self.native.listen(room.id, room.key,
                dict(local_uid=str(self.local_uid), network_uid=str(room.host)))
            if (proof.get('profile_ready') is not True or proof.get('equipment_ready') is not True
                    or proof.get('listening') is not True or proof.get('room') != room.id):
                raise ProtocolError('Native host is not fully initialized')
            if self.room is not room:
                raise ProtocolError('Native readiness belongs to a closed room')
            # Refresh the existing allow-list after slow map/profile loading;
            # never issue new tickets that differ from host.arm.
            await self.native.arm(dict(room=room.id, lifetime=120, refresh=True,
                members=[dict(uid=str(member), ticket=tickets[member],
                    expected=expected[member],
                    oid=dict(Value=str(member), ExtraInfo=routes[str(member)]['ExtraInfo']))
                    for member in peers]))
            await self.client.request('host.ready', room_id=room.id, endpoint=proof['endpoint'])
            room.published = True
            room.admitted.add(room.host)
            room.loaded.add(room.host)
            await self._running(room)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.notice({'type': 'room.error', 'room': room.id, 'reason': 'host_preparation_failed'})
            await self._fail(room)

    async def _guest(self, room, event):
        try:
            await self.native.connect(dict(room=room.id, endpoint=event['endpoint'],
                ticket=event['ticket'], local_uid=str(self.local_uid),
                network_uid=str(self.uid), key=room.key, lifetime=event['expires_in']))
        except asyncio.CancelledError:
            raise
        except Exception:
            self.notice({'type': 'room.error', 'room': room.id, 'reason': 'guest_connection_failed'})
            await self._fail(room)

    async def native_event(self, event):
        """Only trusted launcher-native events may call this, never hub users."""
        room = self.room
        if room is None or event.get('room') != room.id:
            return
        if event['event'] == 'native_multiplayer_profile_error':
            await self._fail(room)
            return
        if room.host != self.uid:
            return
        try:
            member = int(event['member'])
        except (KeyError, TypeError, ValueError) as exc:
            raise ProtocolError('Invalid native admission identity') from exc
        if member == room.host or member not in room.members:
            raise ProtocolError('Native admission is not an assigned guest')
        if event['event'] == 'native_multiplayer_admission_accepted':
            if member in room.admitted:
                return
            ticket = room.tickets.get(member)
            if ticket is None:
                raise ProtocolError('Native admission has no armed ticket')
            await self.client.request('host.admit', room_id=room.id, member=member, ticket=ticket)
            room.tickets.pop(member, None)
            room.admitted.add(member)
        elif event['event'] == 'native_multiplayer_member_ready':
            if event.get('profile_ready') is not True or event.get('equipment_ready') is not True:
                raise ProtocolError('Native member is not fully initialized')
            room.loaded.add(member)
        await self._running(room)

    async def _running(self, room):
        expected = set(room.members)
        if (not room.running and room.published and room.admitted == expected and room.loaded == expected):
            room.running = True
            try:
                await self.client.request('host.running', room_id=room.id, members=list(room.members))
            except BaseException:
                room.running = False
                raise

    async def _fail(self, room):
        try:
            if self.client.welcome is not None:
                await self.client.request('room.leave', room_id=room.id)
        except (ConnectionError, Rejected, asyncio.TimeoutError):
            pass
        finally:
            await self._clear(room)

    def _start_clear(self, room):
        if self.room is not room:
            return self.cleanup if self.cleanup_room == room.id else None
        self.room = None
        self.routes.close()
        room.tickets.clear()
        initiator = asyncio.current_task()
        self.cleanup_room = room.id
        self.cleanup = asyncio.create_task(self._finish_clear(room, initiator))
        self.cleanup.add_done_callback(self._cleanup_done)
        return self.cleanup

    def _cleanup_done(self, task):
        if not task.cancelled() and task.exception() is not None:
            self.notice(dict(type='room.error', room=self.cleanup_room,
                             reason='native_teardown_unconfirmed'))
            if self.failure is not None:
                self.failure()

    async def _finish_clear(self, room, initiator):
        if room.worker and room.worker is not initiator and not room.worker.done():
            room.worker.cancel()
            await asyncio.gather(room.worker, return_exceptions=True)
        await self.native.close(room.id)

    async def _clear(self, room):
        task = self._start_clear(room)
        # The cleanup task joins the cancelled room worker. That worker must
        # not wait back on the cleanup task from its cancellation/failure path.
        if task is not None and asyncio.current_task() is not room.worker:
            await asyncio.shield(task)

    async def close(self):
        if self.room:
            await self._fail(self.room)
        elif self.cleanup is not None:
            await asyncio.shield(self.cleanup)
