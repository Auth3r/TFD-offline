"""Authenticated content queries with an in-memory cache; no content files saved."""
import hashlib
import time
from content_protocol import PROTOCOL, CLIENT_SHA256, MAX_PAGE_ROWS, CONTENT_ASSETS, ASSET_CHUNK_BYTES
from licensing_core import LicenseError, canonical, unb64, verify


class RemoteContent:
    def __init__(self, client):self.client=client

    def query(self, values):
        self.client.validate_local()
        reply,nonce=self.client.request('content',{'query':values,'content_protocol':PROTOCOL,'client_build':CLIENT_SHA256})
        payload=verify(self.client.config['lease_public_key'],'tfd-content-v1',reply)
        expected=hashlib.sha256(canonical(values)).hexdigest()
        if (payload.get('nonce')!=nonce or payload.get('device_id')!=self.client.device_id
            or payload.get('account_id')!=self.client.claims['sub'] or payload.get('source_sha256')!=CLIENT_SHA256
            or payload.get('query_sha256')!=expected or abs(payload.get('issued',0)-int(time.time()))>120):
            raise LicenseError('内容响应与当前账号、设备或查询不匹配。')
        return payload['result']

    def info(self):
        info=self.query({'op':'info'})
        if info.get('protocol')!=PROTOCOL or info.get('source_sha256')!=CLIENT_SHA256 or info.get('tables')!=400:
            raise LicenseError('远端内容服务版本不匹配，请更新启动器和验证服务端。')
        return info

    def rows(self, table, require_lookup):
        result=[];offset=0
        while True:
            page=self.query({'op':'rows','table':table,'offset':offset,'require_lookup':require_lookup})
            values=page.get('rows',[])
            if page.get('table')!=table or page.get('offset')!=offset or not isinstance(values,list) or len(values)>MAX_PAGE_ROWS:
                raise LicenseError('内容分页响应无效。')
            result.extend(values)
            if len(result)>200000:raise LicenseError('内容表超过大小限制。')
            next_offset=page.get('next')
            if next_offset is None:break
            if not values or next_offset!=offset+len(values):raise LicenseError('内容分页位置无效。')
            offset=next_offset
        if len({r['RowName'] for r in result})!=len(result):raise LicenseError('内容表行名重复。')
        return tuple(result)

    def labels(self, keys):
        result={}
        for offset in range(0,len(keys),256):result.update(self.query({'op':'labels','keys':keys[offset:offset+256]})['labels'])
        return result

    def asset_bytes(self, name):
        if name not in CONTENT_ASSETS:raise LicenseError('未知内容目录。')
        pieces=[];offset=0;expected=None
        while True:
            page=self.query({'op':'asset','name':name,'offset':offset})
            meta=(page.get('size'),page.get('sha256'))
            if expected is None:expected=meta
            if (page.get('name')!=name or page.get('offset')!=offset or meta!=expected
                or type(meta[0]) is not int or not 0<meta[0]<=32*1024*1024):raise LicenseError('内容目录响应无效。')
            raw=unb64(page['data'])
            if not raw or len(raw)>ASSET_CHUNK_BYTES:raise LicenseError('内容目录分片无效。')
            pieces.append(raw);offset+=len(raw)
            if offset>meta[0]:raise LicenseError('内容目录超过声明大小。')
            if page.get('next') is None:break
            if page['next']!=offset:raise LicenseError('内容目录分片位置无效。')
        raw=b''.join(pieces)
        if len(raw)!=expected[0] or hashlib.sha256(raw).hexdigest()!=expected[1]:raise LicenseError('内容目录完整性校验失败。')
        return raw
