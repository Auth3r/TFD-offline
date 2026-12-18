"""Copy the selected owner's profile once; SQLite sees only owned snapshots."""
from contextlib import ExitStack, closing, contextmanager
import hashlib
import json
from pathlib import Path
import re
import tempfile

from world_compat_782063 import FreshWorldProfile782063
from world_compat_785335 import FreshWorldProfile785335
from world_compat_786341 import FreshWorldProfile786341

MARKER = 'independent-test-profile.json'
MARKER_SCHEMA = 'tfd.independent-test-profile.v1'
CURRENT = FreshWorldProfile786341
LEGACY = (FreshWorldProfile785335, FreshWorldProfile782063)
PROFILE = CURRENT.manifest_name


def _json(path):
    raw = path.read_bytes()
    if len(raw) > 65536:
        raise ValueError('存档归属记录过大，未创建测试副本。')
    value = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('存档归属记录无效。')
    return value


def _profile_for(directory, local_path):
    for profile in (CURRENT, *LEGACY):
        if local_path(directory / profile.manifest_name).exists():
            return profile
    return CURRENT


def source_layout(directory, local_path):
    directory = local_path(directory)
    profile = _profile_for(directory, local_path)
    return _layout(directory, local_path, profile)


def _layout(directory, local_path, profile=CURRENT):
    directory = local_path(directory)
    if not directory.is_dir():
        raise ValueError('请先选择自己已有的兼容存档。')
    manifest = local_path(directory / profile.manifest_name)
    record = _json(manifest)
    aid = record.get('account_id', '')
    relative = 'saves/' + aid + '/characters.sqlite3' if isinstance(aid, str) else ''
    if (not isinstance(aid, str) or not re.fullmatch('[0-9a-f]{32}', aid)
            or record.get('path_format') != 'relative-to-manifest-parent-v1'
            or record.get('data_root') != '.' or record.get('store_path') != relative
            or record.get('client_sha256') != profile.client_sha256
            or record.get('protocol_revision') != profile.protocol_revision
            or record.get('schema') not in (profile.fresh_record_schema, profile.imported_record_schema)):
        raise ValueError('存档身份或相对路径不兼容，未创建测试副本。')
    files = [profile.manifest_name, 'licensing/local-session.json', 'licensing/local-device.json']
    if record['schema'] == profile.imported_record_schema:
        files.append('migration-receipt.json')
    if (directory / 'launcher-settings.json').exists():
        files.append('launcher-settings.json')
    for name in files + ['launcher-accounts.sqlite3', relative]:
        path = local_path(directory / name)
        if not path.is_relative_to(directory) or not path.is_file():
            raise ValueError('存档文件缺失或路径越界，未创建测试副本。')
    return directory, record, files, relative, profile


@contextmanager
def _hold_source(directory, files, relative, local_path):
    # Reuse f435's raw ShareRead-only handles. SQLite never opens these files.
    from legacy_import import _source_read, _source_stat
    paths = {name: local_path(directory / name) for name in files}
    for name in ('launcher-accounts.sqlite3', relative):
        for suffix in ('', '-wal', '-shm'):
            paths[name + suffix] = local_path(directory / (name + suffix))
    for name in ('launcher.lock', str(Path(relative).parent / 'launcher.lock')):
        paths[name] = local_path(directory / name)
    state = {name: _source_stat(path) for name, path in paths.items()}
    with ExitStack() as stack:
        handles = {name: stack.enter_context(_source_read(paths[name]))
                   for name, info in state.items() if info is not None}
        def fingerprints():
            result = {}
            for name, stream in handles.items():
                stream.seek(0)
                result[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
            return result
        before = fingerprints()
        if state != {name: _source_stat(path) for name, path in paths.items()}:
            raise ValueError('存档正在变化，请结束本局后再建测试副本。')
        try:
            yield
        finally:
            if (before != fingerprints()
                    or state != {name: _source_stat(path) for name, path in paths.items()}):
                raise ValueError('存档读取期间发生变化，没有切换测试副本。')


def _copy_snapshot(source, staging, files, relative):
    from legacy_import import backup
    for name in ('launcher-accounts.sqlite3', relative):
        backup(source / name, staging / name)
    for name in files:
        raw = (source / name).read_bytes()
        if len(raw) > 65536:
            raise ValueError('存档归属或设置文件过大，未创建测试副本。')
        destination = staging / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as stream:
            stream.write(raw)


def _bind_previous_copy(staging, relative, record, source_profile):
    from types import SimpleNamespace
    if source_profile not in LEGACY:
        raise ValueError('只有旧版来源需要绑定转换。')
    current = CURRENT
    source = source_profile(SimpleNamespace(path=staging / relative), staging / source_profile.manifest_name,
                            verified_game_sha256=source_profile.client_sha256)
    if source.record != record:
        raise ValueError('旧档归属记录已变化，请重新选择。')
    schema = (current.imported_record_schema if record['schema'] == source_profile.imported_record_schema
              else current.fresh_record_schema)
    target = dict(record, schema=schema, protocol_revision=current.protocol_revision, client_sha256=current.client_sha256)
    with (staging / PROFILE).open('x', encoding='utf8') as stream:
        json.dump(target, stream, ensure_ascii=False, indent=2)
    return source.manifest_sha256


def _marker(directory, local_path):
    directory, record, files, relative, _profile = _layout(directory, local_path)
    marker = _json(local_path(directory / MARKER))
    if (marker.get('schema') != MARKER_SCHEMA or marker.get('isolated') is not True
            or marker.get('account_id') != record['account_id']
            or marker.get('store_path') != relative
            or marker.get('profile_manifest_sha256') != hashlib.sha256((directory / PROFILE).read_bytes()).hexdigest()):
        raise ValueError('测试副本标记与存档不一致，没有切换。')
    return directory, record, files, relative


def _scope(root, selected, local_path, preferences):
    root = local_path(root)
    selected = local_path(selected)
    if selected != local_path(preferences()['save']):
        raise ValueError('所选存档已经变化，请刷新后重试。')
    target = local_path(root / 'data/test-launcher')
    if not target.is_relative_to(root / 'data'):
        raise ValueError('测试副本目录无效。')
    return root, selected, target


def prepare_test_profile(root, selected, *, local_path, preferences, inspect_profile):
    from legacy_import import move_directory
    root, selected, target = _scope(root, selected, local_path, preferences)
    if target.exists():
        raise ValueError('独立测试档已存在；请使用现有测试档，不会覆盖或重建。')
    if selected == target or selected.is_relative_to(target) or target.is_relative_to(selected):
        raise ValueError('测试副本不能与来源重叠。')
    source, record, files, relative, source_profile = source_layout(selected, local_path)
    previous = source_profile is not CURRENT
    if previous:
        from offline_entry import verified_game
        verified_game(preferences()['game'])
    parent = local_path(root / 'data')
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='test-profile-copy-', dir=parent) as temporary:
        staging = Path(temporary) / 'profile'
        staging.mkdir()
        with _hold_source(source, files, relative, local_path):
            _copy_snapshot(source, staging, files, relative)
            if previous:
                source_digest = _bind_previous_copy(staging, relative, record, source_profile)
            profile = inspect_profile(staging)
            if profile['account_id'] != record['account_id'] or profile['username'] != record.get('username'):
                raise ValueError('测试副本身份不一致，未切换。')
            marker = dict(schema=MARKER_SCHEMA, isolated=True, purpose='local-owner-test-copy',
                          account_id=record['account_id'], store_path=relative,
                          profile_manifest_sha256=hashlib.sha256((staging / PROFILE).read_bytes()).hexdigest())
            if previous:
                from local_licensing import LocalLicenseClient
                with closing(LocalLicenseClient(root / 'backend', staging)) as client:
                    if not client.restore() or client.account.account_id != record['account_id']:
                        raise ValueError('旧档本地登录身份不一致，未切换。')
                    client.validate_local()
                marker.update(source_profile=source_profile.manifest_name, source_profile_sha256=source_digest)
            (staging / MARKER).write_text(json.dumps(marker, indent=2) + '\n', encoding='utf-8')
        if target.exists():
            raise ValueError('独立测试档已存在；不会覆盖。')
        move_directory(staging, target)
    profile.update(directory=str(target), save=str(target / relative), independent_test=True)
    return profile


def use_test_profile(root, selected, *, local_path, preferences, inspect_profile):
    root, selected, target = _scope(root, selected, local_path, preferences)
    source, _, source_files, source_relative, _source_profile = source_layout(selected, local_path)
    target, record, files, relative = _marker(target, local_path)
    parent = local_path(root / 'data')
    with tempfile.TemporaryDirectory(prefix='test-profile-check-', dir=parent) as temporary:
        staging = Path(temporary) / 'profile'
        staging.mkdir()
        with _hold_source(source, source_files, source_relative, local_path):
            with _hold_source(target, files + [MARKER], relative, local_path):
                _copy_snapshot(target, staging, files, relative)
                profile = inspect_profile(staging)
                if profile['account_id'] != record['account_id']:
                    raise ValueError('测试副本身份不一致，未切换。')
    profile.update(directory=str(target), save=str(target / relative), independent_test=True)
    return profile
