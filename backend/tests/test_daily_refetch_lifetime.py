"""Real Frida allocation-lifetime regression in an owned, harmless child.

Execute this file with the launcher Python (Frida required). An optional bridge
path runs the same check against a retained candidate, without modifying it.
No game, account database, configuration or network endpoint is opened.
"""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path

try:
    import frida
except ImportError:
    print(json.dumps({'status':'skipped','reason':'Frida is unavailable; real allocation lifetime was not tested'}))
    raise SystemExit(0)

backend=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(backend))
from progression_schemas import QUEST_REQUEST,requested_types
from wire_schemas import encode,parse

bridge=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else backend/'tools/launcher_progress_bridge.js'
source=bridge.read_text(encoding='utf-8')
anchor=' const fetchQuests=new NativeFunction('
start=source.index('\n',source.index(anchor))+1
end=source.index(' const requests=',start)
initialization=source[start:end]
if 'Memory.alloc' not in initialization or 'types' not in initialization:
    raise AssertionError('The actual daily array initialization was not found')

# This child does nothing except wait for its owned stdin to close. Popen keeps
# its process handle; cleanup cannot select another process reusing its name.
child=subprocess.Popen([sys.executable,'-I','-c','import sys;sys.stdin.readline()'],
                       stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
session=None;messages=[];result=None
try:
    session=frida.attach(child.pid)
    # The shipped launcher uses create_script without a runtime override.
    # Keep that same default and report the engine that actually ran.
    code=r'''
const released=[];
const allocate=Memory.alloc;
const trackedMemory={alloc(size){
 const allocation=allocate(size);
 Script.bindWeak(allocation,()=>released.push(size));
 return allocation;
}};
(Memory => {
''' + initialization + r'''
 rpc.exports.snapshot=()=>({runtime:Script.runtime,released:[...released],
  count:types.add(8).readS32(),capacity:types.add(12).readS32(),
  values:Array.from(new Uint8Array(types.readPointer().readByteArray(types.add(8).readS32())))});
})(trackedMemory);
rpc.exports.collect=()=>{gc();return true;};
'''
    script=session.create_script(code)
    script.on('message',lambda message,data:messages.append(message))
    script.load();api=script.exports_sync
    errors=[message for message in messages if message.get('type')=='error']
    if errors:raise RuntimeError(json.dumps(errors))
    before=api.snapshot()
    for _ in range(8):
        api.collect();time.sleep(.01)
    after=api.snapshot()
    errors=[message for message in messages if message.get('type')=='error']
    checks=[dict(name='native allocation remains owned after closure and GC',passed=not after['released']),
            dict(name='native TArray retains exactly the daily type',
                 passed=after['count']==1 and after['capacity']==1 and after['values']==[5]),
            dict(name='real Frida script reports no errors',passed=not errors)]
    # Exercise the unchanged server-side wire schema and strict type validator
    # with the bytes actually read from Frida, not a constant replacement.
    request={'AccountUid':1,'GetTypes':{'Types':[{'Type':value} for value in after['values']]}}
    decoded=parse(QUEST_REQUEST,encode(QUEST_REQUEST,request))
    try:
        accepted=sorted(requested_types(1004,decoded));rejection=None
    except ValueError as error:
        accepted=None;rejection=str(error)
    checks.append(dict(name='real backend accepts the actual daily array',passed=accepted==[5]))
    try:
        requested_types(1004,{'AccountUid':1,'GetTypes':{'Types':[{'Type':64}]}})
        unknown_rejected=False
    except ValueError as error:
        unknown_rejected=str(error)=='Unknown quest/content type'
    checks.append(dict(name='unknown content types remain rejected',passed=unknown_rejected))
    result=dict(bridge_sha256=hashlib.sha256(bridge.read_bytes()).hexdigest(),
                initialization_sha256=hashlib.sha256(initialization.encode()).hexdigest(),
                frida_version=frida.__version__,before=before,after=after,
                backend_accepted=accepted,backend_rejection=rejection,checks=checks,
                passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),
                scope='Actual bridge allocation code in default Frida engine; real backend wire/type validation; no game or UI verification')
finally:
    if session is not None:session.detach()
    if child.poll() is None:
        child.stdin.write(b'\n');child.stdin.flush()
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
    if result is not None:result['owned_child_exit']=child.returncode
if result is not None:
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result['failed']))
