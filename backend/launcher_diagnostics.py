"""Bounded, one-shot content capture inside the normal authenticated launch."""
import hashlib,json,threading,time
from contextlib import nullcontext
from types import SimpleNamespace
from pathlib import Path
from build_info import CLIENT_SHA256

ROOT=Path(__file__).resolve().parent
from app_paths import resource_text
REQUEST_NAME='capture-content-next-start.json'


def detached_details(reason,crash=None):
    """Capture Frida's supplied crash evidence without changing exception flow."""
    value=dict(event='client_session_detached',reason=str(reason)[:256],crash_reported=crash is not None)
    if crash is not None:
        for field,limit in (('process_name',512),('summary',4096),('report',65536)):
            text=getattr(crash,field,None)
            if text:value[field]=str(text)[:limit]
        pid=getattr(crash,'pid',None)
        if type(pid) is int:value['pid']=pid
    return value

class CharacterContextCache:
    """Cache only the small diagnostic result, keyed by its persisted inputs.

    Sampling still runs every five seconds. Inventory JSON is read only when
    one of the three collections, selected character or level changes. Versions
    and the source reader share one short read transaction; no WAL snapshot or
    decoded inventory survives the call. Gameplay never consumes this cache.
    """
    def __init__(self, store):
        self._store = store
        self._key = None
        self._value = {}
        self._lock = threading.Lock()

    def read(self, account_uid):
        from storage import selected_player
        from crash_diagnostics import character_context
        with self._lock:
            with self._store.connection() as db:
                db.execute('BEGIN')
                row = selected_player(db, account_uid)
                if row is None:
                    key = (account_uid, None)
                    value = {}
                else:
                    versions = tuple(tuple(v) for v in db.execute(
                        'SELECT collection_key,revision,updated_at FROM account_collections '
                        'WHERE account_uid=? AND collection_key IN (?,?,?) ORDER BY collection_key',
                        (account_uid,'support_inventory','rune_loadouts','equipment_inventory')).fetchall())
                    key = (account_uid,row['uid'],row['template_id'],row['level'],versions)
                    if key == self._key:
                        return dict(self._value)
                    # Reuse the original projection against this exact snapshot.
                    # Its store interface only needs connection(); it cannot close
                    # or reopen the caller-owned transaction through this adapter.
                    snapshot = SimpleNamespace(connection=lambda: nullcontext(db))
                    value = character_context(snapshot, account_uid)
            # A failed read/transaction must leave the last successful key intact.
            self._key, self._value = key, value
            return dict(value)


class ContentCapture:
    def __init__(self,session,output,seconds,pid,*,wait_for_world=True,max_bytes=256*1024*1024):
        if type(max_bytes) is not int or not 1024*1024<=max_bytes<=2*1024*1024*1024:raise ValueError('Invalid capture byte limit')
        self.max_bytes=max_bytes
        from app_paths import RESOURCE_DIR
        path=RESOURCE_DIR/'evidence/table-schemas.json';raw=path.read_bytes();data=json.loads(raw)
        if data['source_sha256']!=CLIENT_SHA256:raise ValueError('Table schema build mismatch')
        self.path=output/'content-tables.jsonl';self.file=self.path.open('x',encoding='utf8')
        self.lock=threading.Lock();self.finished=False;self.complete=False;self.error=None
        self.bytes=0;self.tables=0;self.rows=0;self.started=time.monotonic();self.deadline=self.started+seconds
        self.script=None
        self._write({'event':'capture_source','source_sha256':CLIENT_SHA256,
            'schema_sha256':hashlib.sha256(raw).hexdigest(),'pid':pid,'launch_method':'authenticated launcher'})
        code='const BULK_REQUIRE_WORLD='+json.dumps(wait_for_world)+';\nconst BULK_SCHEMAS='+json.dumps(data['schemas'],separators=(',',':'))+';\n'
        code+=resource_text('tools/probe_all_tables.js')
        try:
            self.script=session.create_script(code);self.script.on('message',self.message);self.script.load()
        except Exception:
            self.close('script setup failed');raise

    def _write(self,value):
        line=json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n';self.bytes+=len(line.encode('utf8'))
        self.file.write(line);self.file.flush()

    def message(self,envelope,data=None):
        with self.lock:
            if self.finished:return
            if self.bytes>self.max_bytes:
                self.error=f'Capture exceeded {self.max_bytes//(1024*1024)} MiB';return
            self._write(envelope)
            payload=envelope.get('payload') or {};event=payload.get('event')
            if event=='bulk_table_chunk':self.rows+=len(payload['rows'])
            elif event=='bulk_table_complete':self.tables+=1
            elif event=='bulk_tables_complete':
                if payload['rows']!=self.rows:self.error='Capture row count mismatch'
                else:self.complete=True
            elif event=='bulk_tables_error':self.error=payload.get('error','table capture error')
            elif envelope.get('type')=='error':self.error=envelope.get('description','script error')

    def poll(self):
        if self.finished:return False
        if self.complete or self.error or time.monotonic()>=self.deadline:
            self.close('complete' if self.complete else 'error' if self.error else 'timeout')
            return True
        return False

    def close(self,reason='game closed'):
        with self.lock:
            if self.finished:return
            self.finished=True
        if self.script:
            try:self.script.unload()
            except Exception as exc:
                if not self.complete and not self.error:self.error=str(exc)
        self.file.close()
        result={'completed':self.complete,'error':self.error,'reason':reason,'table_count':self.tables,
            'row_count':self.rows,'bytes':self.bytes,'max_bytes':self.max_bytes,'seconds':round(time.monotonic()-self.started,3),
            'read_only':True,'full_gameplay_verified':False}
        self.path.with_suffix('.result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

def start_requested_capture(session,data_root,output,pid):
    request=Path(data_root)/REQUEST_NAME
    if not request.exists():return None
    config=json.loads(request.read_text(encoding='utf8'))
    if config.get('source_sha256')!=CLIENT_SHA256 or config.get('capture')!='reflected_client_tables':
        raise ValueError('Invalid next-start diagnostic request')
    seconds=config.get('max_seconds',900)
    if type(seconds) is not int or not 30<=seconds<=1200:raise ValueError('Invalid diagnostic time limit')
    max_bytes=config.get('max_bytes',256*1024*1024)
    if type(max_bytes) is not int or not 1024*1024<=max_bytes<=2*1024*1024*1024:
        raise ValueError('Invalid diagnostic byte limit')
    request.replace(output/REQUEST_NAME)
    return ContentCapture(session,output,seconds,pid,max_bytes=max_bytes)
