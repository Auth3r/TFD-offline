"""Signed device permits; trials require short online leases against a fixed server deadline."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import ssl
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPSHandler, HTTPRedirectHandler, Request

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing_core import PRODUCT, LicenseError, atomic, b64, canonical, sign, verify


class NetworkUnavailable(LicenseError):
    pass


def protect(raw, decrypt=False):
    if os.name!='nt': raise LicenseError('设备凭据仅支持 Windows。')
    class Blob(ctypes.Structure):
        _fields_=[('length',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    source=ctypes.create_string_buffer(raw)
    incoming=Blob(len(raw),ctypes.cast(source,ctypes.POINTER(ctypes.c_ubyte))); outgoing=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True); kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    fn=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p]; kernel.LocalFree.restype=ctypes.c_void_p
    if not fn(ctypes.byref(incoming),None,None,None,None,1,ctypes.byref(outgoing)):
        raise LicenseError('无法读取本机设备凭据；迁移电脑后请联系管理员解绑。')
    try: return ctypes.string_at(outgoing.data,outgoing.length)
    finally: kernel.LocalFree(outgoing.data)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise LicenseError('授权接口发生重定向，已取消请求。')


class LicenseClient:
    def __init__(self, root, data):
        self.root=Path(root); self.data=Path(data)
        from client_configuration import load_configuration
        self.config=load_configuration(self.root)
        urls=self.config.get('server_urls',[self.config['server_url']])
        if not isinstance(urls,list) or len(urls)>12:raise LicenseError('授权服务器地址列表无效。')
        self.urls=list(dict.fromkeys([self.config['server_url'],*urls]))
        for url in self.urls:
            parsed=urlsplit(url)
            if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('','/') or parsed.query or parsed.fragment or parsed.port==0:
                raise LicenseError('授权服务器地址必须为 HTTPS 的 IP 或域名。')
        self.urls=[url.rstrip('/') for url in self.urls]
        self.url=self.urls[0];self.connected=False;self.connection_lock=threading.Lock()
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.load_verify_locations(cadata=self.config['tls_ca_pem'])
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        self.opener=build_opener(ProxyHandler({}),HTTPSHandler(context=context),NoRedirect())
        from device_identity import load_keys
        raw,self.identity_directory=load_keys(self.data,self.config['lease_public_key'])
        self.key=Ed25519PrivateKey.from_private_bytes(raw)
        self.public=b64(self.key.public_key().public_bytes_raw())
        self.device_id=hashlib.sha256(self.key.public_key().public_bytes_raw()).hexdigest()
        from app_paths import IS_COMPILED
        self._native = None
        if IS_COMPILED:
            from native_guard import NativeSession
            self._native = NativeSession(self.public, self.data)
        self.token=None; self.lease=None; self.claims=None; self.valid_until=0
        self.state_lock=threading.RLock();self.renew_lock=threading.Lock()
        self.trial_until=0;self.trial_error='';self._request_times={}
        self._trial_stop=threading.Event();self._trial_thread=None;self._closed=False

    def connection_check(self, *, force=False):
        # Probe only owner-signed endpoints; verify the owner before sending credentials.
        with self.connection_lock:
            if self.connected and not force:return {'ok':True,'url':self.url}
            self.connected=False
            ordered=sorted(self.urls,key=lambda url:0 if urlsplit(url).hostname in ('127.0.0.1','::1','localhost') else 1)
            failures={}
            from connection_diagnostics import describe
            for url in ordered:
                timeout=2.5 if urlsplit(url).hostname in ('127.0.0.1','::1','localhost') else (4 if url==self.urls[0] else 1.5)
                try:
                    with self.opener.open(Request(url+'/health'),timeout=timeout) as response:
                        raw=response.read(8193)
                    if len(raw)>8192:raise LicenseError('服务健康检查响应过大。')
                    value=json.loads(raw)
                    if value.get('status')!='ok' or value.get('product')!=PRODUCT or value.get('lease_public_key')!=self.config['lease_public_key']:
                        raise LicenseError('地址返回的不是此启动器对应的授权服务，请更新验证端并重新导出启动器。')
                    self.url=url;self.connected=True
                    return {'ok':True,'url':url}
                except HTTPError as exc:
                    failures[url]='服务健康检查返回 HTTP '+str(exc.code)+'。';exc.close()
                except (URLError,TimeoutError,OSError) as exc:failures[url]=describe(exc,url)
                except (ValueError,LicenseError) as exc:failures[url]=str(exc)
            raise NetworkUnavailable(failures.get(self.urls[0],next(iter(failures.values()))))

    def request(self, action, values=None, *, stream=False):
        with self.state_lock:
            if self._closed:raise LicenseError('授权会话已关闭，请重新登录。')
        self.connection_check()
        nonce=(self._native.challenge(action) if self._native is not None and action in ('login','register','trial','renew','trial_renew') else secrets.token_hex(16))
        payload=dict(action=action,nonce=nonce,time=int(time.time()),device_id=self.device_id,public_key=self.public)
        if self.token: payload['session_token']=self.token
        if values: payload.update(values)
        from device_identity import alias_proofs
        aliases=alias_proofs(self.identity_directory,self.device_id,nonce,action)
        if aliases:payload['device_aliases']=aliases
        if action in ('trial','trial_renew'):
            with self.state_lock:self._request_times[nonce]=time.monotonic()
        request=Request(self.url+'/v1/'+action,data=canonical(sign(self.key,'tfd-request-v1',payload)),
                        headers={'Content-Type':'application/json'},method='POST')
        try:
            response=self.opener.open(request,timeout=15)
            if stream: return response,nonce
            from content_protocol import MAX_RESPONSE_BYTES
            limit=MAX_RESPONSE_BYTES if action=='content' else 2*1024*1024
            with response:
                raw=response.read(limit+1)
            if len(raw)>limit: raise LicenseError('服务响应超出大小限制。')
            return json.loads(raw),nonce
        except HTTPError as exc:
            with self.state_lock:self._request_times.pop(nonce,None)
            try:
                if exc.code==404 and action in ('trial','trial_renew','register'):
                    raise LicenseError('授权服务端尚未更新，请联系管理员安装 v52 或更新版本。') from exc
                if exc.code>=500 or exc.code==429: raise NetworkUnavailable('授权服务返回 HTTP '+str(exc.code)+'，请稍后重试。') from exc
                try: message=json.loads(exc.read(4096)).get('error','授权请求被拒绝。')
                except (ValueError,OSError): message='授权请求被拒绝。'
            finally: exc.close()
            raise LicenseError(str(message)[:240]) from exc
        except (URLError, TimeoutError, OSError) as exc:
            with self.state_lock:self._request_times.pop(nonce,None)
            from connection_diagnostics import describe
            self.connected=False
            raise NetworkUnavailable(describe(exc,self.url)) from exc

    def _branding_claims(self,envelope,nonce=None):
        import re
        claims=verify(self.config['lease_public_key'],'tfd-branding-v1',envelope)
        if (claims.get('product')!=PRODUCT or claims.get('device_id')!=self.device_id
                or (nonce is not None and claims.get('nonce')!=nonce)
                or not isinstance(claims.get('group'),str) or not re.fullmatch(r'[0-9]{5,12}',claims['group'])
                or type(claims.get('revision')) is not int or claims['revision']<1):
            raise LicenseError('群号配置签名或格式无效。')
        return claims

    def cached_branding(self):
        path=self.data/'licensing/branding.json'
        try:
            if not path.is_file() or path.stat().st_size>4096:return None
            return self._branding_claims(json.loads(path.read_bytes()))
        except (OSError,ValueError,KeyError,TypeError):return None

    def fetch_branding(self):
        envelope,nonce=self.request('branding')
        claims=self._branding_claims(envelope,nonce)
        previous=self.cached_branding()
        if not previous or (previous['group'],previous['revision'])!=(claims['group'],claims['revision']):
            atomic(self.data/'licensing/branding.json',canonical(envelope))
        return claims

    @property
    def is_trial(self):
        return bool(self.claims and self.claims.get('check_mode')=='trial_online')

    def accept(self,envelope,nonce,*,expected_token=None):
        claims=verify(self.config['lease_public_key'],'tfd-lease-v1',envelope)
        with self.state_lock:
            if self._closed:raise LicenseError('授权会话已关闭，请重新登录。')
            anchor=self._request_times.pop(nonce,None)
            if expected_token is not None and self.token!=expected_token:
                raise LicenseError('登录会话已变化，请重新登录。')
            if claims.get('product')!=PRODUCT or claims.get('device_id')!=self.device_id or claims.get('nonce')!=nonce:
                raise LicenseError('授权凭证与本次请求不匹配。')
            if self.claims and self.claims['sub']!=claims['sub']:raise LicenseError('授权账号发生变化。')
            if claims.get('check_mode')=='trial_online':
                fields=('issued','expires','trial_started','trial_expires')
                if (anchor is None or claims.get('trial') is not True or any(type(claims.get(k)) is not int for k in fields)
                        or claims['trial_expires']-claims['trial_started'] not in (7200,21600)
                        or not claims['trial_started']<=claims['issued']<claims['expires']<=claims['trial_expires']
                        or claims['expires']-claims['issued']>60):
                    raise LicenseError('试玩凭证无效。')
                if self.is_trial and (claims['trial_started'],claims['trial_expires'])!=(self.claims['trial_started'],self.claims['trial_expires']):
                    raise LicenseError('试玩截止时间发生变化，已拒绝凭证。')
                # Start at request dispatch, subtract one second for server timestamp rounding.
                # Never trust the client wall clock or a restored cached lease for trials.
                valid_until=anchor+claims['expires']-claims['issued']-1
                if valid_until<=time.monotonic():raise LicenseError('试玩续验超时或试玩已结束。')
                trial_until=anchor+claims['trial_expires']-claims['issued']-1
                self.trial_until=min(self.trial_until,trial_until) if self.trial_until else trial_until
                self.trial_error=''
            else:
                now=int(time.time())
                if (claims.get('check_mode')!='login_only' or claims.get('trial') or self.is_trial
                        or abs(claims['issued']-now)>120 or claims['expires']<=now):
                    raise LicenseError('授权凭证已过期或电脑时间不准确。')
                valid_until=time.monotonic()+claims['expires']-now
            if self._native is not None:
                # A modified Python verifier cannot create a native content grant.
                native_claims = self._native.accept(envelope, nonce)
                if native_claims != claims: raise LicenseError('授权验证结果不一致。')
            self.lease=envelope;self.claims=claims;self.valid_until=valid_until
            return claims

    def _signed_login(self,action,values):
        reply,nonce=self.request(action,{**values,'device_name':os.environ.get('COMPUTERNAME','Windows')})
        claims=self.accept(reply['lease'],nonce)
        with self.state_lock:
            if self._closed:raise LicenseError('授权会话已关闭，请重新登录。')
            self.token=reply['session_token'];self.remember();self.start_trial_watch()
        return claims

    def login(self,username,password):
        return self._signed_login('login',dict(username=username,password=password))

    def register(self,username,password,code):
        return self._signed_login('register',dict(username=username,password=password,code=code))

    def redeem_trial(self,code):
        return self._signed_login('trial',dict(code=code))

    def renew(self):
        with self.renew_lock:
            token=self.token
            if not token:raise LicenseError('请先登录授权账号。')
            reply,nonce=self.request('trial_renew' if self.is_trial else 'renew')
            claims=self.accept(reply['lease'],nonce,expected_token=token)
            with self.state_lock:
                if self.token!=token:raise LicenseError('登录会话已变化。')
                if not self.is_trial:self.remember()
        self.start_trial_watch()
        return claims

    def start_trial_watch(self):
        with self.state_lock:
            if self._closed or not self.is_trial or not self.token:return
            if self._trial_thread is not None and self._trial_thread.is_alive() and not self._trial_stop.is_set():return
            stop=threading.Event();self._trial_stop=stop
            token=self.token
            def watch():
                while not stop.wait(max(0.05,min(20,self.valid_until-time.monotonic()-1))):
                    if self.token!=token:return
                    try:
                        if time.monotonic()>=self.trial_until:raise LicenseError('试玩已结束。')
                        self.renew()
                    except Exception as exc:
                        with self.state_lock:
                            if self.token==token and not stop.is_set():
                                self.valid_until=0;self.trial_error='试玩到期或联网续验失败：'+str(exc)
                                if self._native is not None: self._native.revoke()
                            stop.set()
                        return
            self._trial_thread=threading.Thread(target=watch,daemon=True,name='trial-authorization')
            self._trial_thread.start()

    def close(self):
        with self.state_lock:
            if self._closed:return
            self._closed=True;self._trial_stop.set();self._request_times.clear();self.valid_until=0
            if self._native is not None:self._native.close()

    def trial_remaining(self):
        return max(0,int(self.trial_until-time.monotonic())) if self.is_trial else 0

    def remember(self):
        with self.state_lock:
            if self._closed:raise LicenseError('授权会话已关闭，请重新登录。')
            record={'issuer':self.config['lease_public_key'],'device_id':self.device_id,'last_seen':int(time.time()),
                    'session_token':self.token,'lease':self.lease}
            atomic(self.data/'licensing/session.dpapi',protect(canonical(record)))

    def restore(self):
        path=self.data/'licensing/session.dpapi'
        if not path.exists(): return None
        record=json.loads(protect(path.read_bytes(),True))
        if record['issuer']!=self.config['lease_public_key'] or record['device_id']!=self.device_id:
            raise LicenseError('本地授权记录与服务器或设备不一致，请重新登录。')
        previous=verify(self.config['lease_public_key'],'tfd-lease-v1',record['lease'])
        now=int(time.time())
        if previous['device_id']!=self.device_id or previous.get('product')!=PRODUCT or previous.get('check_mode') not in ('login_only','trial_online'):
            raise LicenseError('本地授权设备或用途不一致，请重新登录。')
        if previous.get('check_mode')=='trial_online':
            self.token=record['session_token'];self.claims=previous;self.lease=record['lease']
            self.valid_until=0
            return self.renew()  # A snapshot/cache can never grant offline trial time.
        if now+120<record.get('last_seen',0) or previous['issued']>now+120:
            raise LicenseError('电脑时间早于本地授权记录，请校准时间。')
        if previous['expires']<=now:
            self.forget(); raise LicenseError('本地授权已到期，请重新登录。')
        if self._native is not None:
            native_claims = self._native.restore(record['lease'], record.get('last_seen', 0))
            if native_claims != previous: raise LicenseError('本地授权验证结果不一致。')
        self.token=record['session_token']
        self.claims=previous; self.lease=record['lease']; self.valid_until=time.monotonic()+(previous['expires']-now)
        self.remember(); return previous

    def validate_local(self):
        if self._closed:raise LicenseError('授权会话已关闭，请重新登录。')
        if self._native is not None:
            claims = self._native.check()
            if claims != self.claims: raise LicenseError('本地授权状态被修改，请重新登录。')
            return claims
        with self.state_lock:
            if not self.claims or not self.lease:raise LicenseError('本地授权不存在或已到期，请重新登录。')
            claims=verify(self.config['lease_public_key'],'tfd-lease-v1',self.lease)
            if (claims!=self.claims or claims.get('device_id')!=self.device_id or claims.get('product')!=PRODUCT
                    or claims.get('check_mode') not in ('login_only','trial_online')):
                raise LicenseError('本地授权身份不一致，请重新登录。')
            if self.is_trial:
                if self.trial_error:raise LicenseError(self.trial_error)
                if time.monotonic()>=min(self.valid_until,self.trial_until):
                    raise LicenseError('试玩已到期或需要重新联网验证。')
            elif time.monotonic()>=self.valid_until or int(time.time())>=claims['expires']:
                raise LicenseError('本地授权不存在或已到期，请重新登录。')
        if not (self.data/'licensing/session.dpapi').is_file():raise LicenseError('已退出登录，请重新联网登录。')
        from release_integrity import require_release
        require_release()
        return claims

    def forget(self):
        self.close()
        with self.state_lock:
            (self.data/'licensing/session.dpapi').unlink(missing_ok=True)
            self.token=None;self.lease=None;self.claims=None;self.valid_until=0
            self.trial_until=0;self.trial_error=''

    def runtime_session(self):
        self.validate_local()
        return {'session_token':self.token,'account_id':self.claims['sub'],'device_id':self.device_id}

    def import_session(self, values):
        if values['device_id']!=self.device_id: raise LicenseError('授权设备不一致。')
        claims=self.restore()
        if not claims or self.token!=values['session_token']: raise LicenseError('本地授权记录不一致。')
        if claims['sub']!=values['account_id']: raise LicenseError('授权账号不一致。')
        return claims

