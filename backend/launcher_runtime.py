"""Owned game process + authenticated loopback service + persistent account save.

The frontend sends a temporary launch ticket over stdin, never a password.
No prepared character is inserted. New accounts keep the native creation flow.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time

from build_info import OFFLINE_REVISION, runtime_revision_event
# The historical profile remains a distinct identity when metadata advances.
CLIENT_SHA256 = '59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'
from launcher_accounts import Accounts, Account, InstanceLock
from protocol import ProtocolError
from tools.probe_standalone import DiagnosticService

ROOT = Path(__file__).resolve().parent

BUILD27471502_CLIENT_SHA256 = 'efd81d886e972ab4f2275d4d56b38f13790f18e9dd93d753463c831c948923a9'
BUILD27471502_REVISION = 786341
BUILD27437619_CLIENT_SHA256 = 'f1a9fa4b17c133f404cbaffa8f9499e343104472e08186ede3aa023e27509b43'
BUILD27437619_REVISION = 785335
BUILD27255315_CLIENT_SHA256 = 'afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919'
BUILD27255315_REVISION = 782063
# These preserve the existing complete source contract, not a new module framework.
NATIVE_DISABLED_MODULES = ('tools/launcher_content_calendar_bridge.js',
 'tools/launcher_creation_trace.js',
 'tools/launcher_initialization_observer.js',
 'tools/launcher_luna_observer.js',
 'tools/launcher_multiplayer_matching_bridge.js',
 'tools/launcher_multiplayer_profile_bridge.js',
 'tools/launcher_multiplayer_room_bridge.js',
 'tools/launcher_multiplayer_social_bridge.js',
 'tools/launcher_zz_diag.js',
 'tools/launcher_zz_ints.js')
NATIVE_LOAD_ORDER = ('tools/launcher_exception_observer.js',
 'tools/launcher_event_router.js',
 'tools/launcher_bridge.js',
 'tools/launcher_name_display_bridge.js',
 'tools/launcher_title_creation_bridge.js',
 'tools/launcher_progress_bridge.js',
 'tools/launcher_selection_bridge.js',
 'tools/launcher_inventory_bridge.js',
 'tools/launcher_wheel_bridge.js',
 'tools/launcher_boundary_bridge.js',
 'tools/launcher_mission_bridge.js',
 'tools/launcher_outpost_marker_bridge.js',
 'tools/launcher_fortress_bridge.js',
 'tools/launcher_fortress_core_bridge.js',
 'tools/launcher_field_boss_bridge.js',
 'tools/launcher_wallcrasher_mode_bridge.js',
 'tools/launcher_field_loot_bridge.js',
 'tools/launcher_gameplay_observer.js',
 'tools/launcher_instance_bridge.js',
 'tools/launcher_instance_query_bridge.js',
 'tools/launcher_session_bridge.js',
 'tools/launcher_period_rewards_bridge.js',
 'tools/launcher_difficulty_bridge.js',
 'tools/launcher_monet_bridge.js',
 'tools/launcher_luna_bridge.js',
 'tools/launcher_weapon_paint_bridge.js',
 'tools/launcher_void_vessel_bridge.js',
 'tools/launcher_shop_bridge.js',
 'tools/launcher_rotation_shop_bridge.js',
 'tools/launcher_world_observer.js')
from app_paths import APP_DIR, IS_COMPILED, resource_text as original_resource_text


def preview_entry_approved(manifest):
    """Admit only this signed preview's exercised entry scope, not all gameplay.

    The release source lock binds this record and every module. No user config
    flag, fixture, alternate target, or unreviewed module can grant admission.
    """
    record = manifest.get('test_release_entry_approval')
    common = {'schema': 'tfd.preview-entry-approval.v1',
        'scope': 'login-native-create-skip-world-selected-save-equipment-controls',
        'zero_character_create_skip_world': True,
        'same_test_character_restore': True,
        'selected_old_save_entry': True,
        'selected_old_save_equipment_controls': True,
        'all_gameplay_verified': False}
    for version, channel, revision, sha in (
            ('0.7.0', 'stable', BUILD27255315_REVISION, BUILD27255315_CLIENT_SHA256),
            ('0.7.1-preview.1', 'test', BUILD27437619_REVISION, BUILD27437619_CLIENT_SHA256),
            ('0.7.2-preview.1', 'test', BUILD27471502_REVISION, BUILD27471502_CLIENT_SHA256)):
        expected = dict(common, version=version, channel=channel,
            client_revision=revision, client_sha256=sha)
        if (type(record) is dict and set(record) == set(expected)
                and all(type(record[k]) is type(value) and record[k] == value
                        for k, value in expected.items())
                and manifest.get('target_client_sha256') == sha
                and type(manifest.get('target_client_revision')) is int
                and manifest['target_client_revision'] == revision
                and manifest.get('offset_overrides_allowed') is False):
            return True
    return False


def entry_bridge_reader(config, *, client_sha256=CLIENT_SHA256, controlled_validation=None):
    """Load only the reviewed entry, field and instance completion modules."""
    if client_sha256 == CLIENT_SHA256:
        manifest_name, revision = 'native-entry-manifest.json', 773919
    elif client_sha256 == BUILD27255315_CLIENT_SHA256:
        manifest_name, revision = 'native-entry-manifest-782063.json', BUILD27255315_REVISION
    elif client_sha256 == BUILD27437619_CLIENT_SHA256:
        manifest_name, revision = 'native-entry-manifest-785335.json', BUILD27437619_REVISION
    elif client_sha256 == BUILD27471502_CLIENT_SHA256:
        manifest_name, revision = 'native-entry-manifest-786341.json', BUILD27471502_REVISION
    else:
        raise ValueError('Unsupported native entry client identity')
    expected = ROOT / 'assets' / manifest_name
    selected = config.get('native_entry_manifest')
    if not selected or Path(selected).resolve(strict=True) != expected.resolve(strict=True):
        raise ValueError('Matching candidate requires its reviewed native entry manifest')
    manifest = json.loads(expected.read_text(encoding='utf-8-sig'))
    expected_scope = str(revision) + '-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras'
    if manifest.get('target_client_sha256') != client_sha256 or manifest.get('scope') != expected_scope:
        raise ValueError('Native entry scope does not match the target client')
    validation_only = False
    if revision in (BUILD27255315_REVISION, BUILD27437619_REVISION, BUILD27471502_REVISION):
        if (type(manifest.get('target_client_revision')) is not int or manifest['target_client_revision'] != revision
                or manifest.get('offset_overrides_allowed') is not False):
            raise ValueError('Native entry revision does not match the target client')
        if not preview_entry_approved(manifest):
            if controlled_validation is None:
                raise ValueError('Revision%d native ABI and wire approval are incomplete' % revision)
            # This case-only capability never comes from a JSON config flag.
            try:
                from service_owned_process import ServiceOwnedProcess
            except ImportError as error:
                raise ValueError('Reviewed controlled-run support is unavailable') from error
            if type(controlled_validation) is not ServiceOwnedProcess:
                raise ValueError('Reviewed controlled-run capability required')
            controlled_validation.authorize_native_validation(ROOT, manifest)
            validation_only = True
        if (manifest.get('disabled_modules') != list(NATIVE_DISABLED_MODULES)
                or manifest.get('load_order') != list(NATIVE_LOAD_ORDER)):
            raise ValueError('Revision%d must preserve the existing disabled modules and load order' % revision)
    enabled = {row['relative']: row['sha256'] for row in manifest.get('enabled_modules', [])}
    if len(enabled) != len(manifest.get('enabled_modules', [])):
        raise ValueError('Duplicate native entry module')
    required = {'tools/launcher_exception_observer.js', 'tools/launcher_bridge.js',
        'tools/launcher_title_creation_bridge.js', 'tools/launcher_event_router.js',
        'tools/launcher_progress_bridge.js', 'tools/launcher_selection_bridge.js',
        'tools/launcher_world_observer.js', 'tools/launcher_boundary_bridge.js',
        'tools/launcher_instance_bridge.js', 'tools/launcher_instance_query_bridge.js',
        'tools/launcher_session_bridge.js', 'tools/launcher_field_loot_bridge.js',
        'tools/launcher_field_boss_bridge.js', 'tools/launcher_shop_bridge.js',
        'tools/launcher_wallcrasher_mode_bridge.js',
        'tools/launcher_void_vessel_bridge.js', 'tools/launcher_difficulty_bridge.js',
        'tools/launcher_inventory_bridge.js', 'tools/launcher_mission_bridge.js',
        'tools/launcher_fortress_bridge.js', 'tools/launcher_fortress_core_bridge.js',
        'tools/launcher_name_display_bridge.js',
        'tools/launcher_wheel_bridge.js',
        'tools/launcher_weapon_paint_bridge.js',
        'tools/launcher_luna_bridge.js',
        'tools/launcher_monet_bridge.js',
        'tools/launcher_outpost_marker_bridge.js',
        'tools/launcher_period_rewards_bridge.js',
        'tools/launcher_rotation_shop_bridge.js',
        'tools/launcher_gameplay_observer.js'}
    if set(enabled) != required:
        raise ValueError('Native entry modules must exactly match the reviewed matching scope')
    disabled = set(manifest.get('disabled_modules', []))
    if set(enabled) & disabled:
        raise ValueError('Conflicting native entry module scope')
    for relative, expected_hash in enabled.items():
        if not relative.startswith('tools/launcher_') or not relative.endswith('.js') or '..' in Path(relative).parts:
            raise ValueError('Invalid native entry module path')
        actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
        if actual != expected_hash:
            raise ValueError('Reviewed native entry module changed')
    def read(relative):
        if relative.startswith('tools/launcher_') and relative.endswith('.js'):
            if relative in enabled:
                # External content may use RESOURCE_DIR; native text must be the
                # source whose hash this entry reader just verified.
                if not IS_COMPILED:
                    return (ROOT / relative).read_text(encoding='utf8')
                return original_resource_text(relative)
            if relative in disabled:
                return '// Native feature unavailable in reviewed matching773919 scope: ' + relative + '\n'
            raise ValueError('Unreviewed native module requested: ' + relative)
        return original_resource_text(relative)
    return read, {'scope': manifest['scope'], 'enabled_modules': sorted(enabled),
                  'unavailable_modules': sorted(disabled), 'native_gameplay_verified': False,
                  'controlled_validation_only': validation_only,
                  'preview_entry_approved': preview_entry_approved(manifest)}


def game_arguments(exe, login_port, local_appdata=None):
    """Respect native graphics preferences after the first launch."""
    config_root = Path(local_appdata or os.environ.get('LOCALAPPDATA', Path.home()/'AppData/Local'))/'M1/Saved/Config'
    saved = any(p.is_file() and p.stat().st_size for p in config_root.glob('*/GameUserSettings.ini'))
    args = [str(exe), '-LoginIP=127.0.0.1', f'-LoginPort={login_port}', '-nosplash', '-nosteam']
    if not saved:
        args.extend(('-windowed', '-ResX=1280', '-ResY=720'))
    return args


def request_game_close(pid):
    """Post WM_CLOSE to this launcher's game so Unreal can flush settings."""
    import ctypes
    from ctypes import wintypes
    user32=ctypes.WinDLL('user32',use_last_error=True);matched=[]
    callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user32.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    user32.EnumWindows.argtypes=[callback,wintypes.LPARAM]
    @callback
    def visit(hwnd,_):
        owner=wintypes.DWORD();user32.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid:
            matched.append(bool(user32.PostMessageW(hwnd,0x10,0,0)))
        return True
    user32.EnumWindows(visit,0)
    return any(matched)


class LauncherService(DiagnosticService):
    def __init__(self, store, ticket, **kwargs):
        super().__init__(store, **kwargs)
        self.challenges_enabled = True
        self.ticket = ticket
        with store.connection() as db:
            rows = db.execute('SELECT uid,name FROM accounts').fetchall()
        if len(rows) != 1:
            raise ValueError('启动器要求一份存档只包含一个游戏账号。')
        self.account_uid = rows[0]['uid']

    def authenticate_login(self, request):
        if not hmac.compare_digest(request['name'].encode('utf8'), self.ticket.encode('utf8')):
            raise ProtocolError('launcher authentication required')
        self.event('LoginService', 'client_version_metadata', revision=request['Revision'],
                   participate_version=request['ParticipateInfo']['ServerVersion'])
        with self.store.connection() as db:
            row = db.execute('SELECT uid,name FROM accounts WHERE uid=?', (self.account_uid,)).fetchone()
        return {'AccountUid': row['uid'], 'Name': row['name']}

    def reserve_world(self, account, request):
        if not self.store.list_characters(account['AccountUid']):
            # No silent test character and no spectator-city shortcut for a new account.
            from login_server import LocalService
            return LocalService.reserve_world(self, account, request)
        return super().reserve_world(account, request)


def load_offset_overrides(data_root):
    """可选：数据目录里的 offsets.json 覆盖桥里硬编码的客户端偏移。

    格式 {"0x453a1f0": "0x1a2b3c0"}，键是桥里现在的值，值是目标客户端里的新地址。
    这样换客户端不用重编 EXE —— 用 tools/port_bridge_offsets.py 算出映射丢进来即可。
    """
    path = Path(data_root) / 'offsets.json'
    try:
        table = json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}
    clean = {}
    for key, value in table.items():
        try:
            clean[int(str(key), 16)] = int(str(value), 16)
        except (TypeError, ValueError):
            continue
    return clean


def apply_offset_overrides(source, data_root):
    table = load_offset_overrides(data_root)
    if not table:
        return source, 0
    applied = 0

    def replace(match):
        nonlocal applied
        value = int(match.group(1), 16)
        target = table.get(value)
        if target is None:
            return match.group(0)
        applied += 1
        return '0x%08x' % target

    source = re.sub(r'0x([0-9a-fA-F]{6,8})', replace, source)
    return source, applied


def emit(event, **values):
    print(json.dumps({'event': event, **values}, ensure_ascii=False), flush=True)


async def connect_multiplayer(service, data_root, account_id, status, *, client_identity=None):
    """Bind the optional room service before any game process can connect."""
    from multiplayer_config import load
    settings = load(data_root, account_id)
    if not settings or not settings['enabled']:
        return None, None
    from multiplayer_runtime import MultiplayerSession, saved_presence
    session = MultiplayerSession(settings, service.account_uid, service=service,
        presence=lambda: saved_presence(service.store, service.account_uid), status=status)
    status('正在连接已配对的联机服务…')
    config = await session.start(client_identity or CLIENT_SHA256 + ':' + OFFLINE_REVISION)
    return session, config


def world_profile_type(client_sha256):
    """Select explicit reviewed profile identities; no default or subclass registry."""
    if client_sha256 == CLIENT_SHA256:
        from world_compat_773919 import FreshWorldProfile773919
        return FreshWorldProfile773919
    if client_sha256 == BUILD27255315_CLIENT_SHA256:
        from world_compat_782063 import FreshWorldProfile782063
        return FreshWorldProfile782063
    if client_sha256 == BUILD27437619_CLIENT_SHA256:
        from world_compat_785335 import FreshWorldProfile785335
        return FreshWorldProfile785335
    if client_sha256 == BUILD27471502_CLIENT_SHA256:
        from world_compat_786341 import FreshWorldProfile786341
        return FreshWorldProfile786341
    raise ProtocolError('Unsupported explicit world profile client identity')


async def run(config, stop, *, visible=True, deadline=None, observer=None, owned_process=None):
    # Identify the executable before any selected account or local license is opened.
    exe = Path(config['exe']).resolve(strict=True)
    if exe.name.lower() != 'm1-win64-shipping.exe':
        raise ValueError('请选择 M1-Win64-Shipping.exe。')
    emit('status', text='正在检查客户端版本…')
    with exe.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    if owned_process is not None:
        owned_process.validate(exe, config['data'], deadline)
    resource_text, entry_scope = entry_bridge_reader(config, client_sha256=digest, controlled_validation=owned_process)
    if (digest in (BUILD27255315_CLIENT_SHA256, BUILD27437619_CLIENT_SHA256, BUILD27471502_CLIENT_SHA256)
            and owned_process is None and not entry_scope['preview_entry_approved']):
        revision = (BUILD27471502_REVISION if digest == BUILD27471502_CLIENT_SHA256
                    else BUILD27437619_REVISION if digest == BUILD27437619_CLIENT_SHA256
                    else BUILD27255315_REVISION)
        raise ProtocolError('Revision%d requires the reviewed independent owned-process context' % revision)
    profile_type = world_profile_type(digest)
    if digest == BUILD27471502_CLIENT_SHA256:
        runtime_label = 'build27471502-786341-entry-candidate'
    elif digest == BUILD27437619_CLIENT_SHA256:
        runtime_label = 'build27437619-785335-entry-candidate'
    elif digest == BUILD27255315_CLIENT_SHA256:
        runtime_label = 'build27255315-782063-entry-candidate'
    else:
        runtime_label = OFFLINE_REVISION
    offsets_path = Path(config['data']) / 'offsets.json'
    if offsets_path.exists() or offsets_path.is_symlink():
        raise ValueError('First-world native modules already target this client; offsets.json is forbidden')
    from local_licensing import LocalLicenseClient as LicenseClient
    from licensing_core import LicenseError
    authorization=LicenseClient(APP_DIR, config['data'])
    claims=await asyncio.to_thread(authorization.import_session,config.get('authorization',{}))
    from runtime_content import bind_authorized, check_connection
    bind_authorized(authorization)
    await asyncio.to_thread(check_connection)
    identity=hashlib.sha256((authorization.config['lease_public_key']+':'+claims['sub']).encode('utf8')).hexdigest()
    with Accounts(config['data']).connection() as license_db:
        link=license_db.execute('SELECT local_account_id FROM online_account_links WHERE remote_identity=?',(identity,)).fetchone()
    if not link or link[0]!=config['account_id']: raise LicenseError('授权账号与本地存档不匹配。')
    import frida
    accounts = Accounts(config['data'])
    account = Account(config['account_id'], config['username'])
    store = accounts.open_save(account)
    lock = InstanceLock(store.path.parent)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + secrets.token_hex(3)
    out = accounts.root / 'runs' / account.account_id / run_id
    out.mkdir(parents=True, exist_ok=False)
    from local_settings import SAVE_BACKUPS
    backup = None
    if SAVE_BACKUPS:
        backup = store.path.parent / 'backups' / (run_id + '.sqlite3')
        backup.parent.mkdir(exist_ok=True)
        store.backup(backup)
    ticket = config['ticket']
    if not isinstance(ticket, str) or not 32 <= len(ticket) <= 96:
        raise ValueError('启动会话无效。')
    started = time.monotonic()
    started_wall = time.time()
    proc = session = service = script = None
    license_task = None
    multiplayer = None
    runtime_loop = asyncio.get_running_loop()
    content_capture = None
    trace_lock = threading.Lock()
    report = {'source_sha256': digest, 'offline_revision': runtime_label,
              'backend_offline_revision': OFFLINE_REVISION, 'client_revision': profile_type.protocol_revision, 'account_id': account.account_id,
              'persistent_save': str(store.path), 'backup': str(backup) if backup else None,
              'visible': visible, 'character_creation_bypassed': False,
              'offline_play_verified': False, 'window_content_observed': False,
              'steam_launch_used': False, 'fully_steam_independent_verified': False}
    import platform
    report['diagnostic_context']={'event':'diagnostic_context','client_sha256':digest,
        'revision':runtime_label,'client_revision':profile_type.protocol_revision,'os_version':platform.platform(),'elapsed':0}
    from runtime_event_log import RuntimeEventLog
    event_file = RuntimeEventLog(out / 'events.jsonl')
    waypoint_file = None
    from background_settlements import BackgroundSettlements
    loot_delivery = None
    vessel_delivery = None
    recruitment_lock = asyncio.Lock()
    last_recruitment_token = 0

    async def save_recruitment(event):
        nonlocal last_recruitment_token
        from account_feedback_actions import save_recruitment_option
        if multiplayer is not None or event.get('run_id') != run_id:
            return
        token = event.get('token')
        if (type(token) is not int or not 0 < token < 2**53
                or event.get('account_uid') != str(service.account_uid)):
            return

        async with recruitment_lock:
            uid = service.account_uid
            matches = [(writer, context) for writer, context in service.world_contexts.items()
                       if (context.get('account_uid') == uid and not writer.is_closing()
                           and service.game_channels.get(writer, (None,))[0] == uid)]
            if len(matches) != 1 or not settlements.accepting or token <= last_recruitment_token:
                return
            writer, world = matches[0]
            committed = False
            try:
                authorization.validate_local()
                last_recruitment_token = token
                await asyncio.to_thread(save_recruitment_option, store, uid, event.get('option'))
                committed = True
            except Exception:
                record(dict(event='recruitment_option_rejected'))
            if committed:
                record(dict(event='recruitment_option_committed'))
            if (settlements.accepting and script is not None and not writer.is_closing()
                    and service.world_contexts.get(writer) is world
                    and service.game_channels.get(writer, (None,))[0] == uid):
                try:
                    script.post({'type': 'solo-recruitment-save',
                                 'payload': dict(run_id=run_id, account_uid=str(uid), token=token, ok=committed)})
                except Exception:
                    record(dict(event='recruitment_option_reply_unavailable'))

    async def settle_mission(event):
        from mission_settlement import settle,UnsupportedMission
        receipt=event['receipt'];request=event['request']
        try:
            if not receipt.startswith(run_id+':'):raise ValueError('Mission receipt is from another launch')
            if request.get('room') is not None:
                if multiplayer is None or multiplayer.game is None:raise ValueError('Shared mission has no active room')
                await multiplayer.game.settle_native_mission(event)
                return
            if not any(uid==service.account_uid for uid,_ in service.game_channels.values()):
                raise UnsupportedMission('Private-world connection is not ready')
            mission_contexts=[(c,c.get('world_id'),c.get('run_id')) for c in service.world_contexts.values()]
            map_ids = {c['map_template_id'] for c, _, _ in mission_contexts
                       if c.get('account_uid') == service.account_uid and c.get('map_template_id')}
            map_id = next(iter(map_ids)) if len(map_ids) == 1 else None
            result=await asyncio.to_thread(settle,store,service.account_uid,receipt,request,map_id=map_id,redeliver=True,
                progress_ready=service.progress_bridge_ready and service.on_character_progress is not None)
            if not settlements.accepting:
                record(dict(event='mission_settlement_committed_during_shutdown',
                    mission_id=result['MissionId'],complete_count=result['CompleteCnt'],replayed=result['Replayed']))
                return
            from instance_catalog import entries
            from global_event_rewards import matches_completion
            for context,world_id,instance_run in mission_contexts:
                entry=entries().get((context['map_sub_data']['Type'],context['map_sub_data']['Id']))
                if (context.get('world_id'),context.get('run_id'))==(world_id,instance_run) and any(c is context for c in service.world_contexts.values()) and context.get('account_uid')==service.account_uid and ((entry and entry['row'].get('MissionId',{}).get('TemplateId')==result['MissionId']) or matches_completion(context,result['MissionId'])):
                    context.setdefault('mission_receipts',{})[result['MissionId']]=receipt
            # Resume the original mission callback only after durable settlement.
            # It emits the native quest requests; advancing SQL here would race
            # those requests and return AlreadyCompleted before the UI applied it.
            if result['CharacterChanges']:send_character_progress(service.account_uid,result['CharacterChanges'])
            try:
                sent=await service.push_game_notices(service.account_uid,result['Notices'])
            except OSError as exc:
                # The receipt is already durable. Retry its saved notices after
                # reconnecting; do not turn a socket reset into a final failure.
                raise UnsupportedMission('Private-world connection is not ready') from exc
            if not sent:
                raise UnsupportedMission('Private-world connection is not ready')
            script.post({'type':'mission-settlement','payload':dict(account_uid=str(service.account_uid),receipt=receipt,ok=True)})
            if result.get('DeferredRewards'):
                record(dict(event='mission_optional_rewards_pending',mission_id=result['MissionId'],
                    kinds=[r['Kind'] for r in result['DeferredRewards']]))
            record(dict(event='mission_settlement_committed',mission_id=result['MissionId'],complete_count=result['CompleteCnt'],replayed=result['Replayed']))
        except Exception as exc:
            retry=isinstance(exc,UnsupportedMission) and 'not ready' in str(exc)
            record(dict(event='mission_settlement_failed',mission_id=request.get('mission_id'),reason=str(exc),retry=retry))
            if script is not None and settlements.accepting:
                try:script.post({'type':'mission-settlement','payload':dict(account_uid=str(service.account_uid),room=request.get('room'),receipt=receipt,ok=False,retry=retry,reason=str(exc))})
                except Exception as post_error:
                    record(dict(event='mission_settlement_reply_unavailable',reason=str(post_error)))

    async def settle_gameplay(event):
        if event['event']=='native_solo_recruitment_save_requested':await save_recruitment(event)
        elif event['event']=='native_mission_settlement_requested':await settle_mission(event)
        elif event['event']=='native_field_vault_drop_requested':
            if multiplayer is None and service.field_vault_bridge_ready and loot_delivery is not None:
                await loot_delivery.handle(event)
        elif event['event']=='native_vessel_completion_requested':
            if event.get('room') is not None:
                if multiplayer is None or multiplayer.game is None:raise ValueError('Vessel callback has no active room')
                await multiplayer.game.settle_vessel(event)
            elif vessel_delivery is not None:await vessel_delivery.handle(event)
        elif event.get('request',{}).get('room') is not None:
            if multiplayer is None or multiplayer.game is None:raise ValueError('Shared loot has no active room')
            await multiplayer.game.field_event(event)
        elif loot_delivery is not None:await loot_delivery.handle(event)

    settlements=BackgroundSettlements(settle_gameplay)

    def notify_axium_drop_zone_c_claim(uid, world, request_id):
        if (script is None or multiplayer is not None or not settlements.accepting
                or uid != service.account_uid or world.get('account_uid') != uid):
            return
        entry = world.get('native_loot_entry')
        if not entry:
            return
        try:
            script.post({'type': 'axium-drop-zone-c-claimed', 'payload': dict(
                run_id=run_id, account_uid=str(uid), entry=entry, request_id=request_id)})
        except Exception as exc:
            record(dict(event='native_axium_drop_zone_c_cleanup_unavailable', reason=str(exc)))

    async def watch_authorization():
        while not stop.is_set():
            await asyncio.sleep(min(0.5 if authorization.is_trial else 60,max(0.05,authorization.valid_until-time.monotonic())))
            if stop.is_set(): return
            try:
                authorization.validate_local()
            except Exception:
                emit('status',text='试玩到期或联网续验失败，正在保存并关闭游戏。' if authorization.is_trial else '本地授权已到期或已退出登录，正在保存并关闭游戏。')
                report['authorization_stop']='authorization_rejected'; stop.set(); return

    from launcher_bug_reports import ALLOWED_EVENTS, event_summary, feature_group
    native_modules=[]
    feature_context={}

    def record(event):
        event = {'elapsed': round(time.monotonic() - started, 3), **event}
        with trace_lock:
            if event.get('event') in ALLOWED_EVENTS:
                group=feature_group(event)
                if group:
                    safe=event_summary(event)
                    if safe is not None:
                        feature_context[group]=(feature_context.get(group,[])+[safe])[-3:]
                        report['feature_context']=[row for rows in feature_context.values() for row in rows]
            if event.get('event')=='native_exception_observer_ready':
                native_modules[:]=event.get('modules',[])[:1024]
            if event.get('event') in ('private_world_account','native_world_join_notice') and type(event.get('map_template_id')) is int:
                report['diagnostic_context']['map_template_id']=event['map_template_id']
            if event.get('event') in ('native_character_progress_ready','native_character_progress_applied') and type(event.get('tid')) is int:
                report['diagnostic_context']['character_tid']=event['tid']
            line = json.dumps(event, ensure_ascii=False) + '\n'
            event_file.write(line)
            if waypoint_file is not None:
                name = event.get('event')
                if name in ('native_waypoint_gate_observation', 'native_waypoint_context_corrected',
                            'native_waypoint_context_unavailable'):
                    waypoint_file.write(line)
                elif name in ('world_reservation', 'private_world_account'):
                    waypoint_file.write(json.dumps({
                        'event': name, 'elapsed': event['elapsed'], 'map': event.get('map_template_id'),
                        'subtype': event.get('map_sub_data', {}).get('Type'),
                        'difficulty': event.get('map_sub_data', {}).get('FieldDifficulty'),
                        'zone': event.get('map_sub_data', {}).get('BattleZoneId'),
                        'account_entry_zone': event.get('account_entry_zone'),
                    }) + '\n')
        if event.get('event') in ('native_mission_settlement_requested','native_vessel_completion_requested','native_field_drop_requested','native_field_vault_drop_requested','native_monster_drop_requested','native_field_pickup_requested'):
            settlements.submit(event)
        elif event.get('event')=='native_instance_bridge_ready':
            service.instance_entry_enabled=True
            service.instance_risk_enabled=event.get('risk_initialization') is True
        elif event.get('event')=='native_instance_risk_applied':
            if event.get('account_uid')==str(service.account_uid) and not runtime_loop.is_closed():
                from instance_matching import acknowledge_native_risk
                runtime_loop.call_soon_threadsafe(acknowledge_native_risk, service, event)
        elif event.get('event')=='native_instance_bridge_error':
            service.instance_entry_enabled=False
            service.instance_risk_enabled=False
        elif event.get('event') in ('native_field_vault_bridge_ready','native_field_vault_bridge_unavailable'):
            service.field_vault_bridge_ready = event['event']=='native_field_vault_bridge_ready' and multiplayer is None
        if event.get('event') == 'native_equipment_selection_ready':
            send_equipment_selection(service.account_uid,event.get('sync_token'))
        if event.get('event') == 'native_character_progress_ready':
            service.progress_bridge_ready=False
            selected=store.selected_character(service.account_uid)
            if not selected:
                record(dict(event='native_tutorial_progress_deferred',tid=event['tid']))
            elif str(selected)!=event['uid']:
                emit('status',text='当前角色与存档选择不一致，已暂停经验结算。')
            else:
                state=store.read(selected)
                if state['Tid']['Id']==event['tid']:send_character_progress(service.account_uid,[state])
        elif event.get('event') == 'native_character_progress_applied':
            selected=store.selected_character(service.account_uid)
            service.progress_bridge_ready=str(selected)==event['uid']
        elif event.get('event') in ('native_character_progress_unavailable','native_character_progress_error'):
            service.progress_bridge_ready=False
        elif event.get('event') in ('native_title_login_opened', 'native_title_already_ready'):
            emit('status', text='正在加载启动器账号；角色展示就绪后，请点击客户端“开始游戏”。')
        elif event.get('event') == 'native_account_loaded':
            count = event['character_count']
            emit('status', text='账号已加载，等待游戏内创建角色。' if count == 0 else '角色与外观已加载，请在客户端点击“开始游戏”。')
        elif event.get('event') == 'creation_info_initialized':
            emit('status', text='选择初始继承者后，请按住游戏内“选择继承者”按钮 1 秒以上完成确认。')
        elif event.get('event') == 'native_server_version_failure':
            emit('status', text='游戏触发了服务器版本错误，诊断事件已记录。')
        elif event.get('event') == 'initial_descendant_saved':
            emit('status', text='所选继承者和初始装备已保存，等待游戏继续。')
        elif event.get('event') in ('unsupported_procedure', 'connection_rejected'):
            emit('status', text=f"游戏请求尚未支持（{event.get('procedure', event['event'])}），详情已记录。")

    def owned_state_changed():
        if multiplayer is not None and multiplayer.game is not None and not runtime_loop.is_closed():
            runtime_loop.call_soon_threadsafe(multiplayer.game.changed)

    def send_character_progress(account_uid, characters):
        if script is None or account_uid!=service.account_uid:raise ValueError('Progress channel is not bound')
        payload=[]
        for row in characters:
            if row['AccountUid']!=account_uid:raise ValueError('Progress snapshot ownership mismatch')
            tid=row['Tid']['Id'] if isinstance(row['Tid'],dict) else row['Tid']
            payload.append({'uid':str(row['Uid']),'tid':tid,'exp':str(row['Exp']),
                'level':row['Level'],'max':max(row['Level'],row['MaxLevel']),
                'reset':row['ResetCount'],'revision':row['Revision']})
        script.post({'type':'character-progress','payload':{'account_uid':str(account_uid),'characters':payload}})
        owned_state_changed()

    def send_equipment_selection(account_uid,sync_token=None):
        if script is None or account_uid!=service.account_uid:raise ValueError('Selection channel is not bound')
        from equipment_selection import snapshot
        started=time.perf_counter()
        payload=snapshot(store,account_uid)
        if sync_token is not None:
            if type(sync_token) is not int or not 0<sync_token<2**53:raise ValueError('Invalid equipment sync token')
            payload['sync_token']=sync_token
        prepared=time.perf_counter()
        script.post({'type':'equipment-selection','payload':payload})
        if sync_token is None:owned_state_changed()
        record(dict(event='equipment_selection_sent',revision=payload['revision'],
            selection_prepare_ms=round((prepared-started)*1000,3),
            bridge_post_ms=round((time.perf_counter()-prepared)*1000,3)))

    bridge_initialized = threading.Event()
    bridge_load_errors = []

    def on_message(message, data=None):
        if message.get('type') == 'send':
            payload = message['payload']
            if isinstance(payload, dict) and payload.get('event') == 'native_bridge_bundle_ready':
                bridge_initialized.set()
            if isinstance(payload, dict) and payload.get('event') == 'native_solo_recruitment_save_requested':
                # Recruitment choices are personal options. Only the save outcome is logged.
                settlements.submit(payload)
                return
            if isinstance(payload, dict) and str(payload.get('event', '')).startswith('native_multiplayer_'):
                # Chat text and party targets stay out of diagnostic logs.
                if multiplayer is not None and not runtime_loop.is_closed():
                    runtime_loop.call_soon_threadsafe(multiplayer.native_event, payload)
                if str(payload.get('event', '')).endswith('_error'):
                    record(dict(event=payload['event'], phase=payload.get('phase')))
                return
            record(payload)
        else:
            bridge_load_errors.append(str(message.get('description', 'unknown')))
            record({'event': 'bridge_error', 'description': message.get('description', 'unknown'),
                    'stack':str(message.get('stack',''))[:16384]})
            emit('status', text='客户端接入脚本出现错误，详情已记录。')

    def on_detached(reason,crash=None):
        from launcher_diagnostics import detached_details
        details=detached_details(reason,crash)
        # Detach may race with shutdown; evidence must never break cleanup.
        try:
            report['client_detach']=details
            record(details)
        except (ValueError,OSError):pass

    try:
        profile_manifest = config.get('world_profile_manifest')
        if not profile_manifest:
            raise ValueError('新版入世要求独立新账号的明确来源。')
        world_profile = profile_type(store, profile_manifest, verified_game_sha256=digest)
        service = LauncherService(store, ticket, log=record, world_profile=world_profile)
        from launcher_diagnostics import CharacterContextCache
        context_reader=CharacterContextCache(store)
        report['diagnostic_context'].update(context_reader.read(service.account_uid))
        record(dict(report['diagnostic_context']))
        from field_loot import box_catalog, field_vault_templates
        from infiltration_operations import presets as infiltration_presets
        from field_loot_delivery import FieldLootDelivery
        service.on_character_progress=send_character_progress
        service.on_equipment_selection=send_equipment_selection
        service.on_axium_drop_zone_c_claimed = notify_axium_drop_zone_c_claim
        await service.start(0, 0)
        multiplayer, multiplayer_config = await connect_multiplayer(service, accounts.root,
            account.account_id, lambda text: emit('status', text=text), client_identity=digest + ':' + runtime_label)
        # Account binding can change the game UID while preserving this save.
        report['diagnostic_context'].update(context_reader.read(service.account_uid))
        loot_delivery=FieldLootDelivery(store,service,run_id,lambda m:script.post(m),record)
        has_character = bool(store.list_characters(service.account_uid))
        report['initial_character_count'] = len(store.list_characters(service.account_uid))
        si = subprocess.STARTUPINFO(); si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 5 if visible else 0
        argv = game_arguments(exe, service.login_port, owned_process.local_appdata if owned_process else None)
        if owned_process is not None:
            argv = owned_process.arguments(argv)
        # Finish remote content reads before the client starts its native setup.
        # Doing this after Popen missed platform initialization on real networks.
        emit('status', text='正在读取内置游戏数据，请稍候…')
        record({'event':'target_native_scope', **entry_scope})
        record({'event':'startup_content_begin'})
        field_boxes = await asyncio.to_thread(lambda: sorted(box_catalog()))
        field_vaults = await asyncio.to_thread(field_vault_templates) if multiplayer is None else []
        record({'event':'startup_content_ready','field_boxes':len(field_boxes)})
        # Do not hook the table-manager getter during asynchronous asset loading.
        # The experimental calendar bridge caused startup stalls; it is excluded
        # entirely, including when an older local preference is still enabled.
        from rune_recommendation import bridge_rules
        recommendation_rules=await asyncio.to_thread(bridge_rules)
        from rotation_shop import bridge_catalog
        rotation_catalog=await asyncio.to_thread(bridge_catalog)
        from session_inventory import shop_visibility_config
        shop_visibility=await asyncio.to_thread(shop_visibility_config)
        from period_rewards import binding as period_reward_binding
        weekly_binding=await asyncio.to_thread(period_reward_binding)
        from interaction_cosmetics import default_weapon_skins
        weapon_paint_defaults=await asyncio.to_thread(default_weapon_skins)
        from runtime_content import rows as content_rows
        field_map_ids=await asyncio.to_thread(lambda: sorted({r['TemplateId']
            for r in content_rows('M1MapData') if r.get('Type')==1}))
        solo_recruitment = None
        if multiplayer is None:
            from account_feedback_actions import load_recruitment_option
            try:
                solo_recruitment = {'option': await asyncio.to_thread(load_recruitment_option, store, service.account_uid)}
            except (ValueError, OSError, sqlite3.DatabaseError):
                record(dict(event='recruitment_option_read_unavailable'))
        diagnostic_output = config.get('waypoint_diagnostic_output')
        if diagnostic_output and multiplayer is None and accounts.root == ROOT.parent/'data/test-launcher':
            try:
                output = Path(diagnostic_output)
                run_root = (ROOT.parent/'logs/runs').resolve(strict=True)
                if (output.name == 'waypoint-diagnostic.jsonl' and output.parent.parent == run_root
                        and output.parent.resolve(strict=True) == output.parent
                        and not output.exists() and not output.is_symlink()):
                    source_identity = json.loads(resource_text('source-manifest.json')).get('final_source_identity_sha256')
                    waypoint_file = RuntimeEventLog(output, capacity=64, byte_limit=128*1024)
                    waypoint_file.write(json.dumps({
                        'event': 'waypoint_diagnostic_source', 'source_identity': source_identity,
                    }) + '\n')
            except (OSError, ValueError):
                record({'event':'native_waypoint_gate_observation', 'stage':'destination_unavailable'})
        source = 'const LAUNCH = ' + json.dumps({'ticket': ticket, 'existing_character': has_character, 'account_uid': str(service.account_uid),'run_id':run_id,'client_revision':profile_type.protocol_revision,
            'waypoint_diagnostic':waypoint_file is not None,
            'field_map_ids':field_map_ids,'default_weapon_skins':weapon_paint_defaults,'multiplayer':multiplayer_config,'solo_recruitment':solo_recruitment,'rotation_shop':rotation_catalog,'shop_visibility':shop_visibility,'period_reward_binding':weekly_binding,'recommendation_rules':recommendation_rules,'infiltration_presets':infiltration_presets(),'field_boxes':field_boxes,'field_vaults':field_vaults,'crash_log':str(out/'native-crash.bin')}) + ';\n'
        source += resource_text('tools/launcher_exception_observer.js')
        source += '\n' + resource_text('tools/launcher_event_router.js')
        # The central code/slot gate must exist before name-display native use.
        source += '\n' + resource_text('tools/launcher_bridge.js')
        source += '\n' + resource_text('tools/launcher_name_display_bridge.js')
        source += '\n' + resource_text('tools/launcher_title_creation_bridge.js')
        source += '\n' + resource_text('tools/launcher_progress_bridge.js')
        source += '\n' + resource_text('tools/launcher_selection_bridge.js')
        source += '\n' + resource_text('tools/launcher_inventory_bridge.js')
        source += '\n' + resource_text('tools/launcher_wheel_bridge.js')
        source += '\n' + resource_text('tools/launcher_boundary_bridge.js')
        source += '\n' + resource_text('tools/launcher_mission_bridge.js')
        source += '\n' + resource_text('tools/launcher_outpost_marker_bridge.js')
        source += '\n' + resource_text('tools/launcher_fortress_bridge.js')
        source += '\n' + resource_text('tools/launcher_fortress_core_bridge.js')
        source += '\n' + resource_text('tools/launcher_field_boss_bridge.js')
        source += '\n' + resource_text('tools/launcher_wallcrasher_mode_bridge.js')
        source += '\n' + resource_text('tools/launcher_field_loot_bridge.js')
        source += '\n' + resource_text('tools/launcher_gameplay_observer.js')
        source += '\n' + resource_text('tools/launcher_instance_bridge.js')
        source += '\n' + resource_text('tools/launcher_instance_query_bridge.js')
        source += '\n' + resource_text('tools/launcher_session_bridge.js')
        source += '\n' + resource_text('tools/launcher_period_rewards_bridge.js')
        source += '\n' + resource_text('tools/launcher_difficulty_bridge.js')
        source += '\n' + resource_text('tools/launcher_monet_bridge.js')
        source += '\n' + resource_text('tools/launcher_luna_bridge.js')
        source += '\n' + resource_text('tools/launcher_weapon_paint_bridge.js')
        source += '\n' + resource_text('tools/launcher_void_vessel_bridge.js')
        source += '\n' + resource_text('tools/launcher_shop_bridge.js')
        source += '\n' + resource_text('tools/launcher_rotation_shop_bridge.js')
        source += '\n' + resource_text('tools/launcher_initialization_observer.js')
        source += '\n' + resource_text('tools/launcher_world_observer.js')
        if multiplayer is not None:
            from multiplayer_runtime import bridge_sources
            for bridge in bridge_sources(multiplayer_config):
                source += '\n' + resource_text(bridge)
        if not has_character:
            source += '\n' + resource_text('tools/launcher_creation_trace.js')
        if observer is not None:
            raise ValueError('First-world target does not accept an unreviewed observer script')
        source += '\nLauncherEventRouter.start();\nsend({event:"native_bridge_bundle_ready"});\n'
        record({'event': 'target_native_addresses_ready', 'client_sha256': digest,
                'offset_overrides_applied': 0})
        del recommendation_rules
        del rotation_catalog
        del shop_visibility
        del weapon_paint_defaults
        record({'event':'startup_bridge_source_ready'})
        if stop.is_set():
            report['termination_reason']='launcher_stop'; return
        if owned_process is not None and deadline is not None and time.monotonic() - started >= deadline:
            report['termination_reason'] = 'authorized_deadline_before_spawn'
            return
        authorization.validate_local()
        license_task=asyncio.create_task(watch_authorization())
        emit('status', text='数据已就绪，正在启动游戏…')
        with (out / 'client.log').open('wb') as log:
            if owned_process is None:
                proc = subprocess.Popen(argv, cwd=exe.parent, stdout=log, stderr=subprocess.STDOUT,
                                        startupinfo=si, creationflags=0 if visible else subprocess.CREATE_NO_WINDOW)
            else:
                # Reuse this run's audited paused process/Job and guarded child chain.
                proc, session = owned_process.spawn(argv, record, on_detached)
            report['pid'] = proc.pid
            game_started = time.monotonic()
            record({'event':'game_process_started','pid':proc.pid})
            if owned_process is None:
                session = frida.attach(proc.pid)
                session.on('detached',on_detached)
            script = session.create_script(source); script.on('message', on_message)
            from void_vessel_delivery import VesselDelivery
            vessel_delivery=VesselDelivery(service,script,run_id,record)
            script.load()
            ready_until = time.monotonic() + 5
            while not bridge_initialized.is_set() and not bridge_load_errors and time.monotonic() < ready_until:
                await asyncio.sleep(0.02)
            if bridge_load_errors or not bridge_initialized.is_set():
                report['termination_reason'] = 'bridge_initialization_failed'
                detail = bridge_load_errors[0] if bridge_load_errors else '接入脚本未完成初始化'
                raise RuntimeError('客户端接入初始化失败：' + detail)
            if multiplayer is not None:
                multiplayer.attach(script)
            if owned_process is not None:
                if deadline is not None and time.monotonic() - started >= deadline:
                    report['termination_reason'] = 'authorized_deadline_before_resume'
                    raise RuntimeError('Authorized deadline reached before resume')
                owned_process.resume()
            report['bridge_load_seconds'] = round(time.monotonic()-game_started,3)
            record({'event':'startup_bridge_loaded','seconds_after_process_start':report['bridge_load_seconds']})
            revision_record = runtime_revision_event()
            revision_record.update(revision=runtime_label, backend_offline_revision=OFFLINE_REVISION, client_revision=profile_type.protocol_revision)
            record(revision_record)
            try:
                from launcher_diagnostics import start_requested_capture
                content_capture=start_requested_capture(session,accounts.root,out,proc.pid)
                if content_capture:record({'event':'content_capture_started','read_only':True})
            except Exception as exc:
                record({'event':'content_capture_error','description':str(exc)})
            emit('started', pid=proc.pid, save=str(store.path), log=str(out), new_character=not has_character)
            context_next=time.monotonic()+5
            while proc.poll() is None and not stop.is_set():
                if owned_process is not None and owned_process.violation.is_set():
                    report['termination_reason'] = 'protected_file_access_blocked'
                    break
                if deadline is not None and time.monotonic() - started >= deadline:
                    report['termination_reason'] = 'authorized_deadline'
                    break
                if content_capture:
                    try:
                        if content_capture.poll():
                            record({'event':'content_capture_finished','complete':content_capture.complete,
                                    'tables':content_capture.tables,'rows':content_capture.rows,'error':content_capture.error})
                    except Exception as exc:
                        record({'event':'content_capture_error','description':str(exc)})
                        try:content_capture.close('diagnostic error')
                        except Exception:pass
                        content_capture=None
                if time.monotonic()>=context_next:
                    # Small SQL snapshots stay on the service thread pool, never
                    # on the native game thread or exception callback.
                    try:
                        current=await asyncio.to_thread(context_reader.read,service.account_uid)
                        if any(report['diagnostic_context'].get(k)!=v for k,v in current.items()):
                            report['diagnostic_context'].update(current)
                            report['diagnostic_context']['elapsed']=round(time.monotonic()-started,3)
                            record(dict(report['diagnostic_context']))
                    except Exception:pass
                    context_next=time.monotonic()+5
                await asyncio.sleep(0.2)
            report.setdefault('termination_reason', 'client_exited' if proc.poll() is not None else 'launcher_stop')
    except Exception as exc:
        report['error'] = str(exc)
        raise
    finally:
        authorization.close()
        if license_task:
            license_task.cancel()
            try: await license_task
            except asyncio.CancelledError: pass
        if multiplayer is not None:
            await multiplayer.close()
        if content_capture:
            try:content_capture.close()
            except Exception as exc:record({'event':'content_capture_error','description':str(exc)})
        # The loopback service stays alive while the owned client shuts down.
        if owned_process is not None:
            try:
                cleanup = await asyncio.to_thread(owned_process.close, report.get('termination_reason','launcher_error'))
                if cleanup is not None:
                    report['owned_process_cleanup'] = cleanup
                    record({'event':'owned_process_cleanup','ended_by_host':cleanup['ended_by_host'],
                            'owned_exit_verified':cleanup['owned_exit_verified'],
                            'job_active':cleanup['owned_job_final_active_processes'],
                            'normal_save_or_crash_inferred':False})
            except Exception as cleanup_error:
                report['owned_process_cleanup_error'] = str(cleanup_error)
                record({'event':'owned_process_cleanup_unconfirmed','description':str(cleanup_error),
                        'normal_save_or_crash_inferred':False})
        elif proc and proc.poll() is None:
            requested=await asyncio.to_thread(request_game_close,proc.pid)
            record({'event':'native_game_close_requested','posted':requested})
            try:
                await asyncio.to_thread(proc.wait, 15 if requested else 1)
            except subprocess.TimeoutExpired:
                record({'event':'native_game_close_timeout'})
                proc.kill(); await asyncio.to_thread(proc.wait, 10)
        await settlements.drain()
        if session:
            try: session.detach()
            except Exception: pass
        if service: await service.close()
        with store.connection() as db:
            db.execute('DELETE FROM local_sessions')
        report.update(elapsed=round(time.monotonic() - started, 3), exit_code=proc.returncode if proc else None)
        if proc and proc.returncode not in (0,1,None):
            saved_fault=out/'native-crash.bin'
            try:
                from crash_diagnostics import native_crash_record
                fault=native_crash_record(saved_fault,native_modules)
                if fault:record(fault)
            except (OSError,ValueError):pass
            from crash_diagnostics import windows_crash_event
            fault=await asyncio.to_thread(windows_crash_event,proc.pid,started_wall)
            if fault:record(fault)
        record({'event':'client_exit_observed','exit_code':report['exit_code'],
                'termination_reason':report.get('termination_reason','launcher_error'),
                'crash_reported':report.get('client_detach',{}).get('crash_reported',False)})
        if waypoint_file is not None:
            await asyncio.to_thread(waypoint_file.close)
        report['diagnostic_log'] = await asyncio.to_thread(event_file.close)
        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
        lock.close()
        emit('stopped', save=str(store.path), log=str(out))


def main():
    # Private child process channel. Do not put tickets/passwords in argv or files.
    config = json.loads(sys.stdin.readline(16384))
    stop = threading.Event()
    def commands():
        for line in sys.stdin:
            if line.strip() == 'stop': stop.set(); return
        stop.set()  # Closing the launcher also stops its child, including crashes.
    threading.Thread(target=commands, daemon=True).start()
    try:
        asyncio.run(run(config, stop))
    except Exception as exc:
        emit('error', text=str(exc))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
