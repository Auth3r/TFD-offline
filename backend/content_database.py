"""Owner-side, read-only content queries. This module is excluded from clients."""
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3

from build_info import CLIENT_SHA256
from content_protocol import PROTOCOL, MAX_PAGE_ROWS, MAX_PAGE_BYTES, CONTENT_ASSETS, ASSET_CHUNK_BYTES
from licensing_core import LicenseError, b64

DATABASE = Path(__file__).parent/'evidence/client-update-20261117/content-catalog.sqlite3'


class ContentDatabase:
    def __init__(self, database=None, assets=None):
        # Reuse the selected read-only resource root after source relocation.
        # Explicit database/assets parameters retain their existing meaning.
        from app_paths import RESOURCE_DIR
        if database is None:
            database=RESOURCE_DIR/'evidence/client-update-20261117/content-catalog.sqlite3'
        self.database=Path(database).resolve(strict=True)
        self.assets=Path(assets) if assets is not None else RESOURCE_DIR
        with self.connect() as db:
            build=json.loads(db.execute("SELECT value_json FROM metadata WHERE key='build'").fetchone()[0])
            if build['source_sha256']!=CLIENT_SHA256:raise LicenseError('服务器内容数据库与客户端版本不匹配。')
            if db.execute('PRAGMA user_version').fetchone()[0]!=2:raise LicenseError('服务器内容数据库结构版本不正确。')
            self.tables=frozenset(r[0] for r in db.execute('SELECT name FROM table_registry'))
        self.info={'protocol':PROTOCOL,'source_sha256':CLIENT_SHA256,'tables':len(self.tables)}

    def connect(self):
        return closing(sqlite3.connect(self.database.as_uri()+'?mode=ro&immutable=1',uri=True,timeout=10))

    def query(self, query):
        if not isinstance(query,dict):raise LicenseError('内容查询格式无效。')
        op=query.get('op')
        allowed={'info':{'op'}, 'rows':{'op','table','offset','require_lookup'},
                 'labels':{'op','keys'}, 'asset':{'op','name','offset'}}
        if not isinstance(op,str) or op not in allowed or set(query)!=allowed[op]:raise LicenseError('不支持的内容查询。')
        if op=='info':return self.info
        if op=='labels':return {'labels':self.labels(query['keys'])}
        if op=='asset':return self.asset(query['name'],query['offset'])
        if not isinstance(query['table'],str):raise LicenseError('内容表名无效。')
        self.offset(query['offset'])
        if type(query['require_lookup']) is not bool:raise LicenseError('内容查询校验参数无效。')
        return self.page(query['table'],query['offset'],query['require_lookup'])

    @staticmethod
    def offset(value):
        if type(value) is not int or not 0<=value<=100000000:raise LicenseError('内容分页位置无效。')
        return value

    @lru_cache(maxsize=256)
    def page(self, table, offset, require_lookup):
        return self._page(table, offset, require_lookup)

    def iter_rows(self, table, require_lookup):
        """Local whole-table readers own their cache; don't retain API pages too."""
        offset = 0
        while True:
            page = self._page(table, offset, require_lookup)
            yield from page['rows']
            if page['next'] is None: break
            offset = page['next']

    def _page(self, table, offset, require_lookup):
        if not isinstance(table,str) or table not in self.tables:raise LicenseError('未知内容表。')
        self.offset(offset)
        if type(require_lookup) is not bool:raise LicenseError('内容查询校验参数无效。')
        # The caller cannot supply SQL, column names, filesystem paths or limits.
        row_ids=self.row_ids(table)[offset:offset+MAX_PAGE_ROWS+1]
        if not row_ids:return {'table':table,'offset':offset,'rows':[],'next':None}
        sql='''SELECT r.template_id,r.row_name,r.values_json,r.lookup_verified,
            r.unresolved_json,r.lookup_kind,r.template_lookup_verified
            FROM content_rows r WHERE r.rowid IN ('''+','.join('?' for _ in row_ids)+''')
            ORDER BY r.template_id,r.source_name,r.row_name'''
        with self.connect() as db:
            records=db.execute(sql,row_ids).fetchall()
        result=[];size=0
        for tid,name,raw,verified,unresolved,kind,template_verified in records:
            if len(result)>=MAX_PAGE_ROWS:break
            raw_size=len(raw.encode('utf8'))+512
            if result and size+raw_size>MAX_PAGE_BYTES:break
            if raw_size>MAX_PAGE_BYTES:raise LicenseError('服务器内容行超出接口大小限制。')
            if (require_lookup and not verified) or json.loads(unresolved):raise LicenseError('服务器内容行校验不完整：'+table)
            if kind not in ('template_id','row_name'):raise LicenseError('未知内容行标识：'+table)
            result.append(dict(json.loads(raw),TemplateId=tid,RowName=name,lookup_verified=bool(verified),
                               lookup_kind=kind,template_lookup_verified=bool(template_verified)))
            size+=raw_size
        more=len(result)<len(records)
        return {'table':table,'offset':offset,'rows':result,'next':offset+len(result) if more else None}

    @lru_cache(maxsize=400)
    def row_ids(self,table):
        # Cache only the stable identities; never sort large JSON values for every page.
        with self.connect() as db:
            return tuple(r[0] for r in db.execute('''SELECT r.rowid
                FROM content_rows r JOIN sources s ON s.name=r.source_name
                WHERE r.table_name=? AND r.field_scope='reflected_fields'
                ORDER BY r.template_id,r.source_name,r.row_name''',(table,)))

    def labels(self, keys):
        if not isinstance(keys,list) or len(keys)>256 or any(not isinstance(k,str) or len(k)>512 for k in keys):
            raise LicenseError('文字查询参数无效。')
        if not keys:return {}
        placeholders=','.join('?' for _ in keys)
        with self.connect() as db:
            records=db.execute("SELECT row_name,values_json FROM content_rows WHERE table_name='M1StringTableDataRow' AND row_name IN ("+placeholders+')',keys).fetchall()
        result={}
        for key,raw in records:
            value=json.loads(raw)
            for lang in ('ZH_CN','ZH','CN','EN'):
                if value.get(lang,{}).get('Text'):
                    result[key]=value[lang]['Text'];break
        return result

    @lru_cache(maxsize=12)
    def asset_meta(self, name):
        if name not in CONTENT_ASSETS:raise LicenseError('未知内容目录。')
        path=self.assets/name
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        return path,path.stat().st_size,digest

    def asset(self, name, offset):
        if not isinstance(name,str) or name not in CONTENT_ASSETS:raise LicenseError('未知内容目录。')
        self.offset(offset)
        path,size,digest=self.asset_meta(name)
        if offset>=size:raise LicenseError('内容目录分页位置无效。')
        with path.open('rb') as stream:
            stream.seek(offset);raw=stream.read(ASSET_CHUNK_BYTES)
        return {'name':name,'offset':offset,'size':size,'sha256':digest,'data':b64(raw),
                'next':offset+len(raw) if offset+len(raw)<size else None}
