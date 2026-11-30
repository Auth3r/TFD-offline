"""Persistent LAN/public hub administration, independent of the game process."""
from __future__ import annotations
import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import ssl
import tempfile
from functools import wraps

from multiplayer_config import endpoint_host, encode_pairing, port, sealed_read, sealed_write
from multiplayer_state import name_key
from multiplayer_transport import Credentials, HubServer


def _management(function):
    @wraps(function)
    def locked(self, *args, **kwargs):
        from launcher_accounts import InstanceLock
        lock = InstanceLock(self.folder / 'management')
        try:
            return function(self, *args, **kwargs)
        finally:
            lock.close()
    return locked


class HubInstallation:
    def __init__(self, folder):
        self.folder = Path(folder).absolute()
        self.path = self.folder / 'hub.dpapi'

    def read(self):
        value = sealed_read(self.path)
        if not isinstance(value, dict) or value.get('version') != 1:
            raise ValueError('联机服务配置版本无效。')
        return value

    @_management
    def initialize(self, address, listen_port=17443):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        if self.path.exists():
            raise ValueError('此目录已有联机服务配置。')
        address, listen_port = endpoint_host(address), port(listen_port)
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'TFD paired multiplayer hub')])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=3650))
            .sign(key, hashes.SHA256()))
        value = dict(version=1, address=address, port=listen_port, players=[],
            fingerprint=hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest(),
            certificate=cert.public_bytes(serialization.Encoding.PEM).decode('ascii'),
            key=key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()).decode('ascii'))
        sealed_write(self.path, value)

    @_management
    def issue(self, name, *, rotate=False):
        display, normalized = name_key(name)
        value = self.read()
        existing = next((p for p in value['players'] if name_key(p['name'])[1] == normalized), None)
        if existing is not None and not rotate:
            raise ValueError('此联机昵称已存在，请使用重新签发。')
        if existing is None:
            if len(value['players']) >= 256:
                raise ValueError('联机服务最多登记 256 个玩家。')
            existing = dict(identity=secrets.token_hex(24), name=display)
            value['players'].append(existing)
        secret = secrets.token_urlsafe(48)
        existing.update(digest=hashlib.sha256(secret.encode()).hexdigest(), enabled=True)
        sealed_write(self.path, value)
        return encode_pairing(dict(host=value['address'], port=value['port'],
            fingerprint=value['fingerprint'], credential=secret))

    @_management
    def revoke(self, name):
        _, normalized = name_key(name)
        value = self.read()
        entry = next((p for p in value['players'] if name_key(p['name'])[1] == normalized), None)
        if entry is None:
            raise ValueError('联机昵称不存在。')
        entry['enabled'] = False
        sealed_write(self.path, value)

    def credentials(self, value=None):
        value = self.read() if value is None else value
        result = Credentials()
        for player in value['players']:
            if player['enabled']:
                result.add_hash(player['digest'], player['identity'], player['name'])
        return result

    def tls(self, value=None):
        value = self.read() if value is None else value
        result = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        result.minimum_version = ssl.TLSVersion.TLSv1_2
        # Python SSL needs a filename while loading. The bounded transient file
        # remains in the configured hub directory and is removed before listen.
        with tempfile.TemporaryDirectory(prefix='tls-load-', dir=self.folder) as scratch:
            cert = Path(scratch) / 'chain.pem'
            cert.write_text(value['certificate'] + value['key'], encoding='ascii')
            result.load_cert_chain(cert)
        return result

    async def serve(self, bind, stop, *, ready=None):
        from launcher_accounts import InstanceLock
        lock = InstanceLock(self.folder / 'running')
        server = None
        try:
            stamp = self.path.stat().st_mtime_ns
            value = self.read()
            server = HubServer(self.credentials(value))
            await server.start(bind, port(value['port']), self.tls(value))
            if ready is not None:
                ready()
            while not stop.is_set():
                await asyncio.sleep(0.5)
                updated = self.path.stat().st_mtime_ns
                if updated != stamp:
                    current = self.read()
                    if any(current[k] != value[k] for k in ('certificate', 'key', 'address', 'port')):
                        raise ValueError('联机地址或证书已变更，请重启联机服务。')
                    server.credentials = self.credentials(current)
                    stamp = updated
        finally:
            if server is not None:
                await server.close()
            lock.close()


class HubProcess:
    """Hidden, launcher-owned service child with EOF shutdown."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.child = None
        self.state = 'stopped'
        self.stopping = False

    @property
    def running(self):
        return self.child is not None and self.child.poll() is None

    def start(self):
        import subprocess
        import threading
        from app_process import child_command, child_environment
        if self.running:
            raise RuntimeError('Hub is already running')
        self.stopping = False
        self.state = 'starting'
        self.child = subprocess.Popen(child_command('multiplayer-hub', '--data', self.folder,
            'serve', '--controlled'), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding='utf8', env=child_environment(),
            creationflags=subprocess.CREATE_NO_WINDOW)
        child = self.child
        def read():
            try:
                for line in child.stdout:
                    if len(line) < 4096:
                        event = json.loads(line)
                        if event.get('event') == 'hub_ready':
                            self.state = 'ready'
            except (ValueError, OSError):
                pass
            finally:
                child.wait()
                self.state = 'stopped' if self.stopping else 'error'
        threading.Thread(target=read, daemon=True).start()

    def stop(self):
        self.stopping = True
        if self.running and self.child.stdin:
            try:
                self.child.stdin.write('stop\n'); self.child.stdin.flush(); self.child.stdin.close()
            except (OSError, ValueError):
                pass


def main():
    import argparse
    import sys
    import threading
    parser = argparse.ArgumentParser(description='TFD 联机服务管理（不会启动游戏）')
    parser.add_argument('--data', type=Path, required=True)
    sub = parser.add_subparsers(dest='action', required=True)
    init = sub.add_parser('init'); init.add_argument('--address', required=True); init.add_argument('--port', type=int, default=17443)
    issue = sub.add_parser('issue'); issue.add_argument('--name', required=True); issue.add_argument('--rotate', action='store_true')
    revoke = sub.add_parser('revoke'); revoke.add_argument('--name', required=True)
    run = sub.add_parser('serve'); run.add_argument('--bind', default='0.0.0.0'); run.add_argument('--controlled', action='store_true')
    args = parser.parse_args()
    installation = HubInstallation(args.data)
    if args.action == 'init':
        installation.initialize(args.address, args.port)
        print(json.dumps(dict(ok=True, game_started=False)))
    elif args.action == 'issue':
        # Explicit local administration prints the one-time delivery value only.
        print(installation.issue(args.name, rotate=args.rotate))
    elif args.action == 'revoke':
        installation.revoke(args.name)
        print(json.dumps(dict(ok=True, game_started=False)))
    else:
        stop = threading.Event()
        if args.controlled:
            def commands():
                for line in sys.stdin:
                    if line.strip() == 'stop':
                        break
                stop.set()
            threading.Thread(target=commands, daemon=True).start()
        try:
            asyncio.run(installation.serve(args.bind, stop,
                ready=lambda: print(json.dumps(dict(event='hub_ready', game_started=False)), flush=True)))
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
