"""Await game-thread commands; never run native calls on Frida's RPC thread.

This adapter does not create or attach a game process. Its caller supplies the
already owned script's post function and the existing local reservation service.
"""
from __future__ import annotations
import asyncio
from copy import deepcopy
import ipaddress
import secrets
import socket
from protocol import ProtocolError


class ScriptNativeAdapter:
    def __init__(self, post, travel, *, address, port, timeout=85):
        self.post, self.travel = post, travel
        self.address, self.port = address, port
        self.timeout = timeout
        self.session = secrets.token_hex(16)
        self.departing = set()
        self.sequence = 0
        self.pending = {}
        self.room = None
        self.closed = False
        self.closing = None
        self.closing_room = None

    def event(self, event):
        if event.get('session') != self.session:
            return
        request = event.get('request')
        if type(request) is not int or request not in self.pending:
            return
        future, room, action = self.pending[request]
        if future.done() or event.get('room') != room or event.get('action') != action:
            return
        if event.get('ok') is True and isinstance(event.get('result'), dict):
            future.set_result(event['result'])
        else:
            future.set_exception(ProtocolError('Native room operation failed: ' + action))

    async def command(self, action, room, data=None, *, timeout=None):
        if self.closed or len(self.pending) >= 16:
            raise ConnectionError('Native room channel is unavailable')
        self.sequence += 1
        request = self.sequence
        future = asyncio.get_running_loop().create_future()
        self.pending[request] = (future, room, action)
        try:
            self.post(dict(type='multiplayer-room', payload=dict(session=self.session,
                request=request, room=room, action=action, data=deepcopy(data or {}))))
            async with asyncio.timeout(self.timeout if timeout is None else timeout):
                return await future
        finally:
            self.pending.pop(request, None)
            if not future.done():
                future.cancel()

    async def arm(self, config):
        room = config['room']
        if self.room not in (None, room) or self.closing is not None:
            raise ProtocolError('Previous native room is still active')
        self.room = room
        await self.command('arm', room, config, timeout=10)

    async def listen(self, room, key, identity):
        if self.room != room or self.closing is not None or identity['local_uid'] != identity['network_uid']:
            raise ProtocolError('Native account must be bound before hosting')
        address = await resolve_address(self.address)
        if (address.is_unspecified or address.is_multicast or type(self.port) is not int
                or not 1024 <= self.port <= 65535):
            raise ProtocolError('Native advertised endpoint is invalid')
        expected = await asyncio.to_thread(self.travel.prepare, room, key, identity)
        proof = await self.command('listen', room, dict(key=key, identity=identity,
            expected=expected, port=self.port))
        bound = proof.get('port')
        if (type(bound) is not int or not 1024 <= bound <= 65535
                or any(proof.get(k) is not True for k in ('listening', 'profile_ready', 'equipment_ready'))
                or proof.get('room') != room):
            raise ProtocolError('Native host readiness is incomplete')
        # Port forwarding refers to the configured port; an engine fallback
        # bind must not be advertised as that same external endpoint.
        if bound != self.port:
            raise ProtocolError('Native listener bound a different UDP port')
        return dict(proof, endpoint=dict(address=str(address), port=bound))

    async def connect(self, config):
        room = config['room']
        if self.room not in (None, room) or self.closing is not None or config['local_uid'] != config['network_uid']:
            raise ProtocolError('Native guest identity or room mismatch')
        self.room = room
        expected = await asyncio.to_thread(self.travel.prepare, room, config['key'],
            dict(local_uid=config['local_uid'], network_uid=config['network_uid']),
            endpoint=config['endpoint'])
        proof = await self.command('connect', room, dict(config, expected=expected))
        if proof.get('connected') is not True or proof.get('room') != room:
            raise ProtocolError('Native guest readiness is incomplete')

    async def close(self, room):
        if self.closed:
            return
        if self.closing is None:
            if self.room != room and getattr(self.travel, 'room', None) != room:
                return
            # Preserve the room until native teardown is positively confirmed.
            # Concurrent cancellation/disconnect paths share exactly one command.
            self.room = room
            self.closing_room = room
            for future, allocated, action in list(self.pending.values()):
                if allocated == room and action != 'close' and not future.done():
                    future.set_exception(ConnectionError('Native room was closed'))
            self.travel.clear(room)
            departing = room in self.departing
            self.departing.discard(room)
            self.closing = asyncio.create_task(self._close_native(room, departing))
            self.closing.add_done_callback(lambda task: None if task.cancelled() else task.exception())
        if self.closing_room != room:
            raise ProtocolError('Another native room is still closing')
        await asyncio.shield(self.closing)

    async def _close_native(self, room, departing):
        try:
            proof = await self.command('close', room, dict(departing=departing), timeout=self.timeout)
            if proof.get('closed') is not True:
                raise ProtocolError('Native world teardown was not confirmed')
            if self.room == room:
                self.room = None
        finally:
            self.closing = None
            self.closing_room = None

    async def running(self, room):
        if self.room != room or self.closing is not None:
            raise ProtocolError('Native active room mismatch')
        await self.command('running', room, timeout=10)

    def detach(self):
        self.closed = True
        if self.room is not None:
            self.travel.clear(self.room)
            self.room = None
        for future, _, _ in list(self.pending.values()):
            if not future.done():
                future.set_exception(ConnectionError('Native script detached'))


def profile_expectation(value):
    """JSON-safe identities and concrete equipment templates for native proof."""
    account = value['Account']
    inventory = account['Inventory']
    selected = next(row for row in inventory['Characters']
                    if row['Uid'] == account['SelectedCharacterUid'])
    equipment = {row['Uid']: row for row in inventory['Equipments']}
    return dict(account_uid=str(account['AccountUid']),
        character_uid=str(selected['Uid']), character_tid=selected['Tid'],
        character_level=selected['Level'], map=account['LastMapTemplateId'],
        wearing=[dict(slot=row['SocketIndex'], uid=str(row['EquipmentUid']),
                      tid=equipment[row['EquipmentUid']]['Tid'])
                 for row in account['WearingList']])


async def resolve_address(value):
    """Resolve a configured hostname once per room, never block the game tick."""
    from multiplayer_config import endpoint_host
    value = endpoint_host(value)
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        async with asyncio.timeout(5):
            rows = await asyncio.get_running_loop().getaddrinfo(value, None,
                family=socket.AF_UNSPEC, type=socket.SOCK_DGRAM)
        addresses = []
        for _, _, _, _, address in rows:
            parsed = ipaddress.ip_address(address[0])
            if not parsed.is_unspecified and not parsed.is_multicast and '%' not in str(parsed):
                addresses.append(parsed)
        if not addresses:
            raise ProtocolError('Configured game host has no usable IP address')
        # Match the pinned client's ordinary IPv4 listen URL when both exist.
        return min(addresses, key=lambda address:(address.version, int(address)))
