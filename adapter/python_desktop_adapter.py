"""Small offline-only WinForms adapter around the existing LauncherService.

No command-line entry point: the owned desktop process imports main using its
fixed stdin bootstrap. CPython consumes bootstrap EOF before executing it;
serve therefore uses the desktop's existing stop-requested file, not stdin IPC.
"""
import asyncio
from dataclasses import dataclass
import errno
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import stat
import struct
import sys
import tempfile
from urllib.parse import parse_qsl, unquote, urlsplit
import xml.etree.ElementTree as ET

HERE = Path(__file__).absolute().parent
CASE = HERE.parent
SOURCE = CASE / "backend"
PYTHON = CASE / "runtime/python.exe"
CLIENT_SHA = "afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919"
CATALOG_SHA = "a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316"
CONTENT_SHA = "ac04a030a30be179879ddfca94ae9bb4fef9c6fcd7ef97017f0c7a91e6823946"
NATIVE_MANIFEST = SOURCE / "assets/native-entry-manifest-782063.json"
SOURCE_ID = "5c29de68549d40dd84ec942d3478e48a1dd9a13e7ffc4c5d24a6cd5797967d1c"
FIELDS = {"SourceRoot", "PythonExecutable", "DataRoot", "GameExecutable",
          "ExpectedGameSha256", "AdapterPath"}
sys.dont_write_bytecode = True


class AdapterError(Exception):
    pass


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Config:
    source: Path
    python: Path
    data: Path
    game: Path
    adapter: Path


def checked_path(value, *, within_case=True, must_file=False):
    path = Path(value)
    if not path.is_absolute():
        raise AdapterError("absolute_path_required")
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise AdapterError("path_reparse_forbidden")
    path = path.resolve(strict=must_file)
    if within_case and not path.is_relative_to(CASE.resolve()):
        raise AdapterError("path_outside_case")
    if must_file and not path.is_file():
        raise AdapterError("required_file_missing")
    return path


def checked_run(value):
    path = checked_path(value)
    allowed = (CASE / "logs/runs", HERE / "runs")
    if not any(path.is_relative_to(root) and path != root for root in allowed):
        raise AdapterError("run_directory_forbidden")
    if path.exists() and not path.is_dir():
        raise AdapterError("run_directory_not_directory")
    if (path / "backend-result.json").exists():
        raise AdapterError("run_directory_reused")
    return path


def load_config(config_path):
    path = checked_path(config_path, must_file=True)
    raw = path.read_bytes()
    if len(raw) > 32768 or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise AdapterError("configuration_invalid")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise AdapterError("configuration_invalid") from exc
    if root.tag != "PythonBackend" or root.attrib or len(root) != len(FIELDS):
        raise AdapterError("configuration_invalid")
    if {child.tag for child in root} != FIELDS or any(child.attrib or len(child) for child in root):
        raise AdapterError("configuration_invalid")
    values = {child.tag: (child.text or "").strip() for child in root}
    for key in ("SourceRoot", "PythonExecutable", "DataRoot", "AdapterPath"):
        if Path(values[key]).is_absolute():
            raise AdapterError("package_configuration_must_be_relative")
        values[key] = str(CASE / values[key])
    if values["ExpectedGameSha256"].lower() != CLIENT_SHA:
        raise AdapterError("client_fingerprint_not_supported")
    source = checked_path(values["SourceRoot"])
    python = checked_path(values["PythonExecutable"], must_file=True)
    data = checked_path(values["DataRoot"])
    adapter = checked_path(values["AdapterPath"], must_file=True)
    if source != SOURCE.resolve() or not source.is_dir():
        raise AdapterError("source_root_not_candidate")
    if python != PYTHON.resolve() or python != Path(sys.executable).resolve():
        raise AdapterError("python_not_candidate")
    if adapter != Path(__file__).resolve():
        raise AdapterError("adapter_identity_mismatch")
    allowed_data = (CASE / "data/python-backend", CASE / "data/python-backend")
    if data not in allowed_data or (data.exists() and not data.is_dir()):
        raise AdapterError("data_root_forbidden")
    for directory in (source, data):
        for offsets in (directory / "offsets.json",):
            if offsets.exists() or offsets.is_symlink():
                raise AdapterError("client_offset_overrides_forbidden")
    if values["GameExecutable"]:
        raise AdapterError("game_path_is_selected_in_launcher")
    return Config(source, python, data, None, adapter)



def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_inputs(config):
    for name, expected in (("frida", "16.7.19"), ("Pillow", "12.3.0"), ("cryptography", "50.0.2")):
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError as exc:
            raise AdapterError("required_dependency_missing") from exc
        if actual != expected:
            raise AdapterError("dependency_version_mismatch")
    content = config.source / "evidence/client-update-20261117/content-catalog.sqlite3"
    if not content.is_file():
        raise AdapterError("content_database_missing")
    if digest(checked_path(content, must_file=True)) != CONTENT_SHA:
        raise AdapterError("content_database_identity_mismatch")
    manifest = json.loads(checked_path(CASE / "backend/source-manifest.json", must_file=True).read_text(encoding="utf-8"))
    if manifest.get("final_source_identity_sha256") != SOURCE_ID:
        raise AdapterError("source_manifest_identity_mismatch")
    source_files = manifest.get("files", [])
    if (not isinstance(source_files, list) or len(source_files) != 303
            or len({row.get("relative") for row in source_files}) != 303):
        raise AdapterError("source_manifest_member_contract_mismatch")
    pairs = []
    for entry in source_files:
        target = checked_path(config.source / entry["relative"], must_file=True)
        if not target.is_relative_to(config.source) or digest(target) != entry["sha256"]:
            raise AdapterError("source_file_identity_mismatch")
        pairs.append((entry["relative"], entry["sha256"]))
    identity = hashlib.sha256(json.dumps(sorted(pairs), ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    if identity != SOURCE_ID:
        raise AdapterError("source_manifest_identity_mismatch")
    with sqlite3.connect(checked_path(content, must_file=True).as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        build = json.loads(db.execute("SELECT value_json FROM metadata WHERE key='build'").fetchone()[0])
        if version != 2 or build.get("source_sha256") != CATALOG_SHA:
            raise AdapterError("content_database_version_mismatch")
    sys.path.insert(0, str(config.source))
    from launcher_runtime import NATIVE_LOAD_ORDER, NATIVE_DISABLED_MODULES
    native = json.loads(checked_path(NATIVE_MANIFEST, must_file=True).read_text(encoding="utf-8-sig"))
    expected_scope = "782063-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras"
    modules = native.get("enabled_modules", [])
    enabled = {row["relative"]: row["sha256"] for row in modules}
    # Profile management verifies source-locked bytes without claiming native
    # admission. The real run still executes entry_bridge_reader in full.
    if (native.get("target_client_sha256") != CLIENT_SHA
            or type(native.get("target_client_revision")) is not int or native["target_client_revision"] != 782063
            or native.get("scope") != expected_scope
            or len(modules) != 30 or len(enabled) != 30
            or native.get("load_order") != list(NATIVE_LOAD_ORDER)
            or native.get("disabled_modules") != list(NATIVE_DISABLED_MODULES)
            or set(enabled) != set(NATIVE_LOAD_ORDER)):
        raise AdapterError("native_entry_scope_mismatch")
    for relative, expected in enabled.items():
        target = checked_path(config.source / relative, must_file=True)
        if not target.is_relative_to(config.source) or digest(target) != expected:
            raise AdapterError("native_entry_source_changed")
    if config.game is not None and digest(config.game) != CLIENT_SHA:
        raise AdapterError("game_fingerprint_mismatch")
    return content


def emit(state, run, **extra):
    values = dict(state=state, mode="offline", gameStarted="false", pid=str(os.getpid()),
                  loginPort="0", gamePort="0", run=str(run) if run else "", message="")
    values.update({key: str(value).lower() if isinstance(value, bool) else str(value) for key, value in extra.items()})
    print(ET.tostring(ET.Element("backend", values), encoding="unicode"), flush=True)


def install_guard(run, fixture, content):
    """The existing offline check's process/network gate plus fixture write scope."""
    def writable(value):
        if isinstance(value, int):
            return
        path = Path(os.fsdecode(value))
        if not path.is_absolute():
            path = Path.cwd() / path
        path = checked_path(path)
        if not path.is_relative_to(run):
            raise AdapterError("write_outside_current_run")

    def audit(event, args):
        if event in ("subprocess.Popen", "os.system", "os.startfile", "os.kill") or (
                event == "import" and args and str(args[0]).split(".")[0] == "frida"):
            raise AdapterError("native_process_or_frida_forbidden")
        if event in ("socket.connect", "socket.bind") and len(args) > 1:
            address = args[1]
            if not isinstance(address, tuple) or address[0] not in ("127.0.0.1", "::1"):
                raise AdapterError("external_socket_forbidden")
        if event == "open" and len(args) > 2:
            mode, flags = args[1], args[2]
            if (isinstance(mode, str) and any(ch in mode for ch in "wax+")) or (
                    isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)):
                writable(args[0])
        if event in ("os.mkdir", "os.remove", "os.rmdir", "os.chmod", "os.utime") and args:
            writable(args[0])
        if event in ("os.rename", "os.replace"):
            writable(args[0]); writable(args[1])
        if event == "sqlite3.connect" and args:
            value = str(args[0])
            if value == ":memory:":
                return
            if value.startswith("file:"):
                uri = urlsplit(value)
                raw = unquote(uri.path)
                if len(raw) > 2 and raw[0] == "/" and raw[2] == ":":
                    raw = raw[1:]
                path = checked_path(raw)
                if path == content and sorted(parse_qsl(uri.query, keep_blank_values=True)) == [("immutable", "1"), ("mode", "ro")]:
                    return
            else:
                path = checked_path(value)
            if not path.is_relative_to(fixture):
                raise AdapterError("database_outside_fixture")
    sys.addaudithook(audit)


def cancelled(run):
    if (run / "stop-requested").exists():
        checked_path(run / "stop-requested", must_file=True)
        raise Cancelled()


def process_identity():
    """Read the actual host identity, including a possible venv redirector parent."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    handle = kernel.GetCurrentProcess()
    created, exited, system, user = (wintypes.FILETIME() for _ in range(4))
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(system), ctypes.byref(user)):
        raise AdapterError("host_identity_unavailable")
    image = ctypes.create_unicode_buffer(32768)
    length = wintypes.DWORD(len(image))
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    if not kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(length)):
        raise AdapterError("host_identity_unavailable")
    return {"pid": os.getpid(), "parentPid": os.getppid(), "imagePath": image.value,
            "creationFileTime": str((created.dwHighDateTime << 32) | created.dwLowDateTime),
            "interpreterPath": sys.executable}


async def exercise(config, run, action, content):
    fixture = Path(tempfile.mkdtemp(prefix="offline-fixture-", dir=run))
    service = client = None
    ports = []
    failure = None
    ready = False
    closed = False
    removed = False
    for key, folder in (("LOCALAPPDATA", "profile/local"), ("APPDATA", "profile/roaming"),
                        ("TEMP", "temp"), ("TMP", "temp")):
        path = fixture / folder
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    tempfile.tempdir = str(fixture / "temp")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    install_guard(run, fixture, content)
    sys.path.insert(0, str(config.source))
    try:
        # Same host and protocol code as actual_service_check.py. No run/main,
        # test helper reserve_world replacement, process creation or native hook.
        from local_licensing import LocalLicenseClient
        from world_compat_782063 import prepare_fresh_account, FreshWorldProfile782063
        from launcher_runtime import LauncherService
        from protocol import Framer, frame, rpc, read_rpc, read_login_response
        from wire_schemas import HANDSHAKE, LOGIN_REQUEST, CLIENT_LOGIN, encode, defaults
        import runtime_content
        fixture_data = fixture / "launcher"
        fixture_data.mkdir()
        fixture_manifest = fixture_data / "world-profile-782063.json"
        prepare_fresh_account(config.source, fixture_data, fixture_manifest,
                              verified_game_sha256=CLIENT_SHA, purpose="tester-local")
        client = LocalLicenseClient(config.source, fixture_data)
        if not client.restore():
            raise AdapterError("offline_fixture_identity_unavailable")
        client.validate_local()
        runtime_content.bind_authorized(client).info()
        store = client.accounts.open_save(client.account, repair=False)
        session = client.runtime_session()
        world_profile = FreshWorldProfile782063(store, fixture_manifest, verified_game_sha256=CLIENT_SHA)
        service = await LauncherService(store, session["session_token"], log=lambda event: None,
                                       world_profile=world_profile).start(0, 0)
        ports = [service.login_port, service.game_port]
        if len(set(ports)) != 2 or not all(port > 0 for port in ports):
            raise AdapterError("listeners_not_ready")

        async def response(reader):
            header = await asyncio.wait_for(reader.readexactly(10), 3)
            length = struct.unpack_from("<i", header)[0]
            if not 0 < length < 8 * 1024 * 1024:
                raise AdapterError("offline_response_invalid")
            data = await asyncio.wait_for(reader.readexactly(length), 3)
            return read_rpc(Framer().feed(header + data)[0])

        async def connect(port):
            reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 3)
            writer.write(frame(rpc(100, 30001, encode(HANDSHAKE, {"Signature": "offline-fixture", "Value": 0}))))
            await writer.drain()
            return reader, writer

        cancelled(run)
        reader, writer = await connect(service.login_port)
        try:
            request = defaults(LOGIN_REQUEST)
            request["name"] = session["session_token"]
            request["Revision"] = 782063
            writer.write(frame(rpc(101, 1, encode(LOGIN_REQUEST, request)))); await writer.drain()
            request_id, procedure, body = await response(reader)
            login = read_login_response(body)
            if (request_id, procedure, login["LoginResultType"]) != (101, 1, 1):
                raise AdapterError("offline_login_authentication_failed")
        finally:
            writer.close(); await writer.wait_closed()
        cancelled(run)
        reader, writer = await connect(service.game_port)
        try:
            writer.write(frame(rpc(102, 1003, encode(CLIENT_LOGIN, {"Token": login["SessionToken"], "AccountLinkInfo": ""})))); await writer.drain()
            request_id, procedure, body = await response(reader)
            accepted = body.signed(); body.finish()
            if (request_id, procedure, accepted) != (102, 1003, 1):
                raise AdapterError("offline_client_authentication_failed")
        finally:
            writer.close(); await writer.wait_closed()
        cancelled(run)
        ready = True
        emit("ready", run, loginPort=ports[0], gamePort=ports[1], message="offline fixture authentication checked; game not started")
        if action == "serve":
            while not (run / "stop-requested").exists():
                await asyncio.sleep(0.1)
            checked_path(run / "stop-requested", must_file=True)
    except BaseException as exc:
        failure = exc
    finally:
        try:
            if service is not None:
                await asyncio.wait_for(service.close(), 5)
                closed = not service.listeners and not service.connections
            else:
                closed = True
            if client is not None:
                client.close()
            if "runtime_content" in sys.modules:
                sys.modules["runtime_content"].unbind()
            shutil.rmtree(fixture)
            removed = not fixture.exists()
        except BaseException:
            # A failed cleanup is a failure even if the original request was
            # cancellation. Never emit a successful/cancelled stopped event.
            failure = AdapterError("offline_shutdown_incomplete")
        listeners = []
        for role, port in zip(("login", "client"), ports):
            with socket.socket() as sock:
                # This Windows host reports refused loopback connects after
                # about two seconds; a shorter budget remains unknown.
                sock.settimeout(3.0)
                result = sock.connect_ex(("127.0.0.1", port))
                refused = result in (errno.ECONNREFUSED, 10061)
            listeners.append({"role": role, "address": "127.0.0.1", "port": port,
                              "connectionRefusedAfterClose": refused, "connectionResult": result,
                              "afterCloseState": "refused" if refused else "connected" if result == 0 else "unknown"})
        if not closed or not removed or any(not item["connectionRefusedAfterClose"] for item in listeners):
            failure = AdapterError("offline_shutdown_incomplete")
        receipt = {"pid": os.getpid(), "process": process_identity(), "run": str(run), "mode": "offline", "gameStarted": False,
                   "host": "LauncherService", "helperProcesses": [], "listeners": listeners,
                   "readyObserved": ready, "listenersClosed": closed, "fixturesRemoved": removed,
                   "userAccountConfigured": False, "fixtureOnly": True,
                   "stopRequested": (run / "stop-requested").exists(),
                   "cancelled": isinstance(failure, Cancelled),
                   "sourceIdentity": SOURCE_ID,
                   "targetProtocolRevision": 782063,
                   "nativeManifestSha256": digest(NATIVE_MANIFEST),
                   "worldProfileFixtureOnly": True,
                   "failureCode": str(failure) if isinstance(failure, AdapterError) else type(failure).__name__ if failure else None}
        (run / "backend-result.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    if failure:
        raise failure
    return receipt


def main(config_path, action, run_directory):
    run = None
    try:
        run = checked_run(run_directory)
        emit("checking", run, message="checking isolated offline backend")
        if action not in ("preflight", "serve"):
            raise AdapterError("action_not_supported")
        cancelled(run)
        config = load_config(config_path)
        content = validate_inputs(config)
        sys.path.insert(0,str(CASE))
        from offline_entry import preferences,inspect_profile
        selected=preferences();inspect_profile(selected["save"])
        if (selected["save"] / "offsets.json").exists() or (selected["save"] / "offsets.json").is_symlink():
            raise AdapterError("client_offset_overrides_forbidden")
        if digest(selected["game"]) != CLIENT_SHA: raise AdapterError("game_fingerprint_mismatch")
        cancelled(run)
        run.mkdir(parents=True, exist_ok=True)
        asyncio.run(exercise(config, run, action, content))
        emit("stopped", run, listenersClosed=True, fixturesRemoved=True, message="offline listeners closed and fixture removed")
        return 0
    except Cancelled:
        emit("stopped", run, listenersClosed=True, fixturesRemoved=True, cancelled=True, message="offline check cancelled")
        return 3
    except Exception as exc:
        code = str(exc) if isinstance(exc, AdapterError) else "offline_backend_failed"
        emit("error", run, message=code)
        return 2
