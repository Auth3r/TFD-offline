"""Launcher-owned hub session; no process creation or game startup here."""
from __future__ import annotations
import asyncio
from multiplayer_social import SocialAdapter
from multiplayer_transport import HubClient
from protocol import ProtocolError


class MultiplayerSession:
    def __init__(self, settings, local_uid, *, presence, status=None, client=None, service=None):
        self.settings, self.local_uid, self.presence = settings, local_uid, presence
        self.status = status or (lambda text: None)
        self.client = client or HubClient()
        self.social = None
        self.coordinator = None
        self.script = None
        self.pending = []
        self.tasks = []
        self.closed = False
        self.failed = False
        self.failure_task = None
        self.service = service
        self.native = self.matching = None
        self.game = None
        self.closing = False
        self.native_events = asyncio.Queue(maxsize=64)

    async def start(self, build):
        p = self.settings['pairing']
        await self.client.connect(p['host'], p['port'], p['fingerprint'], p['credential'], build)
        try:
            if self.service is not None:
                await self._install_native()
            self.social = SocialAdapter(self.client, self.local_uid, self._post)
            value = await asyncio.to_thread(self.presence)
            if value is not None:
                await self.client.request('player.presence', **value)
            self.social.start()
            self.tasks = [asyncio.create_task(self._events()), asyncio.create_task(self._presence())]
            if self.native is not None:
                self.tasks.append(asyncio.create_task(self._native_events()))
        except BaseException:
            await self.close()
            raise
        config = dict(session=self.social.session, network_uid=str(self.client.welcome['uid']))
        if self.native is not None:
            config.update(native_session=self.native.session, matching_session=self.matching.session)
        return config

    async def _install_native(self):
        from multiplayer_identity import bind_uid
        from multiplayer_profiles import LocalPeerProfiles, export_profile
        from multiplayer_native import ScriptNativeAdapter
        from multiplayer_travel import LocalWorldTravel
        from multiplayer_matching import PublicMatching
        from multiplayer_coordinator import RoomCoordinator
        from multiplayer_gameplay import RoomGameplay
        service = self.service
        if service.game_channels or service.world_contexts or service.instance_assignments:
            raise RuntimeError('Native multiplayer must bind before the game connects')
        uid = self.client.welcome['uid']
        await asyncio.to_thread(bind_uid, service.store, uid)
        service.account_uid = self.local_uid = uid
        routes = LocalPeerProfiles()
        travel = LocalWorldTravel(service)
        self.native = ScriptNativeAdapter(self._post, travel,
            address=self.settings.get('advertise_address', ''), port=self.settings.get('game_port', 17777))
        self.matching = PublicMatching(service, self.client, self._post, travel, require_native_ack=True,
            native_busy=lambda: self.native.room is not None)
        self.game = RoomGameplay(service,self.client,failure=self._queue_failure,post=self._post,departure=self._queue_departure)
        self.coordinator = RoomCoordinator(self.client, uid,
            lambda network_uid, name, map_id: export_profile(service.store, uid, network_uid, name, map_id),
            routes, self.native, notice=self._notice, prepare=self._prepare_room, failure=self._queue_failure)
        service.peer_profiles, service.multiplayer_travel = routes, travel
        service.multiplayer_matching = self.matching
        service.multiplayer_game = self.game
        self.game.start()

    async def _prepare_room(self, event):
        await self.matching.preparing(event)
        self.game.configure(event)

    def _queue_departure(self, room):
        if self.closed or self.closing:return
        # Mark before awaiting the hub; room.closed may race this coroutine.
        self.native.departing.add(room)
        self.tasks.append(asyncio.create_task(self._depart_room(room)))

    async def _depart_room(self, room):
        try:
            current=self.coordinator.room
            if current is not None and current.id==room:await self.coordinator.close()
        except asyncio.CancelledError:raise
        except Exception:self._queue_failure()

    def _queue_failure(self):
        if not self.closed and not self.closing and self.failure_task is None:
            self.failure_task=asyncio.create_task(self._failed())

    def _notice(self, event):
        self.social.notice(event)
        if event['type'] == 'room.error':
            self.status('多人房间准备失败，正在撤销本次匹配。')

    def attach(self, script):
        if self.closed:
            return
        self.script = script
        for message in self.pending:
            script.post(message)
        self.pending.clear()

    def _post(self, message):
        if self.closed:
            return
        if self.script is not None:
            self.script.post(message)
        elif len(self.pending) < 128:
            self.pending.append(message)
        else:
            raise ConnectionError('Native social consumer is unavailable')

    def native_event(self, event):
        """Called on the asyncio loop, not the Frida message thread."""
        if self.closed or self.social is None:
            return
        kind = event.get('event')
        # Room teardown still needs its acknowledgement after a disconnect.
        if self.native is not None and kind == 'native_multiplayer_room_result':
            self.native.event(event)
            return
        if self.failed:
            return
        if self.native is not None:
            if kind == 'native_multiplayer_owned_error':
                if (event.get('session')==self.native.session and self.game.room is not None
                        and event.get('room')==self.game.room['room']):self._queue_failure()
                return
            if kind == 'native_multiplayer_owned_query':
                if event.get('session')==self.native.session:self.game.state_event(event)
                return
            if kind == 'native_multiplayer_matching_received':
                self.matching.native_event(event)
                return
            if kind in ('native_multiplayer_matching_ready', 'native_multiplayer_matching_error'):
                if event.get('session') != self.matching.session:
                    return
                if kind.endswith('_ready'):
                    self.matching.ready = True
                elif self.failure_task is None:
                    self.failure_task = asyncio.create_task(self._failed())
                return
            if kind in ('native_multiplayer_admission_accepted', 'native_multiplayer_member_ready',
                        'native_multiplayer_profile_error'):
                if kind == 'native_multiplayer_member_ready' and event.get('session') != self.native.session:
                    return
                try:
                    self.native_events.put_nowait(event)
                except asyncio.QueueFull:
                    if self.failure_task is None:
                        self.failure_task = asyncio.create_task(self._failed())
                return
        if event.get('event') == 'native_multiplayer_social_error':
            if self.failure_task is None:
                self.failure_task = asyncio.create_task(self._failed())
            return
        self.social.native_event(event)

    async def _native_events(self):
        try:
            while True:
                await self.coordinator.native_event(await self.native_events.get())
        except asyncio.CancelledError:
            raise
        except Exception:
            await self._failed()

    async def _presence(self):
        try:
            while True:
                await asyncio.sleep(5)
                value = await asyncio.to_thread(self.presence)
                if value is not None:
                    await self.client.request('player.presence', **value)
                worker = self.social.worker
                if worker.done():
                    worker.result()
                    raise ConnectionError('Native social worker stopped')
        except asyncio.CancelledError:
            raise
        except Exception:
            await self._failed()

    async def _events(self):
        try:
            while True:
                event = await self.client.next_event()
                if self.game is not None and self.game.handle(event):
                    continue
                if self.matching is not None:
                    await self.matching.notice(event)
                if self.coordinator is not None:
                    await self.coordinator.handle(event)
                else:
                    self.social.notice(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            await self._failed()

    async def _failed(self):
        if self.closed or self.failed:
            return
        self.failed = True
        self.status('联机连接已断开，正在清理队伍、聊天和房间。')
        try:
            if self.game is not None:
                await self.game.close()
            if self.coordinator is not None:
                await self.coordinator.close()
        except Exception:
            self.status('联机房间退出未确认，请返回标题界面后重新进入。')
        finally:
            try:
                if self.matching is not None:
                    await self.matching.close()
                if self.social is not None:
                    await self.social.close()
            finally:
                await self.client.close()

    async def close(self):
        if self.closed:
            return
        self.closing = True
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.failure_task is not None:
            await asyncio.gather(self.failure_task, return_exceptions=True)
        if self.game is not None:
            await self.game.close()
        if self.coordinator is not None:
            try:
                await self.coordinator.close()
            except Exception:
                self.status('原生房间关闭未确认，联机连接已撤销。')
        if self.matching is not None:
            try:
                await self.matching.close()
            except Exception:
                pass  # A detached native script has no remaining UI to clear.
        if self.social is not None:
            try:
                await self.social.close()
            except Exception:
                pass  # Native script may already have detached during game exit.
        await self.client.close()
        if self.native is not None:
            self.native.detach()
        self.closed = True
        self.pending.clear()
        self.script = None


def saved_presence(store, uid):
    selected = store.selected_character(uid)
    if not selected:
        return None
    character = store.read(selected)
    return dict(character_tid=character['Tid']['Id'], character_level=character['Level'],
                mastery_level=store.load_mastery(uid)['Level'])


def bridge_sources(config):
    """Order dependencies explicitly; source loading never starts a room."""
    if not config:
        return ()
    native = bool(config.get('native_session'))
    if native != bool(config.get('matching_session')):
        raise ProtocolError('Incomplete native multiplayer configuration')
    sources = ['tools/launcher_multiplayer_social_bridge.js']
    if native:
        sources.extend(('tools/launcher_multiplayer_profile_bridge.js',
            'tools/launcher_multiplayer_matching_bridge.js', 'tools/launcher_multiplayer_room_bridge.js'))
    return tuple(sources)
