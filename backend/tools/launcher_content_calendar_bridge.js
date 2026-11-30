// WITHDRAWN: caused a real-client startup stall. Retained for offline comparison only.
// launcher_runtime.py must not inject this bridge.
// Captured table layouts for build_info.CLIENT_SHA256. Session memory only.
// Patch verified date fields before the table manager returns to its caller.
(()=>{'use strict';
 const policy=LAUNCH.content_calendar;if(!policy||policy.ended!==true)return;
 const base=Process.mainModule.base,done=new Set();let failed=false,busy=false,owner=null;
 const fname=new NativeFunction(base.add(0x50ee120),'pointer',['pointer','pointer']);
 const release=new NativeFunction(base.add(0x1125120),'void',['pointer']);
 const names=new Map(),wanted=new Map(policy.tables.map(t=>[t.name,t]));
 function name(p){const key=p.readU64().toString();if(names.has(key))return names.get(key);
  const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));fname(p,out);
  try{const n=out.add(8).readS32();if(n<1||n>256)throw Error('Calendar class name length');
   const text=out.readPointer().readUtf16String(n-1);names.set(key,text);return text;
  }finally{release(out);}
 }
 function closeTable(object,spec){
  const n=object.add(0x38).readS32(),data=object.add(0x30).readPointer();
  if(n===0||data.isNull())return false;if(n<0||n>100000)throw Error('Calendar table size');
  const expected=new Map(spec.rows.map(r=>[r.tid,r])),found=new Map(),out=Memory.alloc(16);
  const lookup=new NativeFunction(object.readPointer().add(0x300).readPointer(),'pointer',['pointer','pointer','int']);
  for(let i=0;i<n;i++){
   const row=data.add(i*24+8).readPointer();if(row.isNull())continue;
   const tid=row.add(8).readS32(),e=expected.get(tid);if(!e)continue;
   lookup(object,out,tid);if(!out.add(8).readPointer().equals(row))continue;
   if(found.has(tid))throw Error('Duplicate calendar template');
   if(row.add(spec.start_offset).readS64().toString()!==e.start||row.add(spec.end_offset).readS64().toString()!==e.end)throw Error('Captured calendar date mismatch');
   if(spec.name!=='M1PeriodAdminData'&&row.add(64).readS32()!==e.repeats)throw Error('Calendar repeat count mismatch');
   found.set(tid,row);
  }
  if(found.size!==expected.size)return false; // Incomplete table load: retry.
  for(const row of found.values()){
   row.add(spec.start_offset).writeS64(int64(policy.start));row.add(spec.end_offset).writeS64(int64(policy.end));
   // Repeat schedules must not reactivate an ended event. Capacity/pointer stay owned by Unreal.
   if(spec.name!=='M1PeriodAdminData')row.add(64).writeS32(0);
  }
  send({event:'native_content_calendar_ended',table:spec.name,rows:found.size});return true;
 }
 Interceptor.attach(base.add(0x12d6f20),{onLeave(manager){
  if(failed||busy||manager.isNull())return;
  const identity=manager.toString();if(owner!==identity){owner=identity;done.clear();}
  if(done.size===wanted.size)return;busy=true;
  try{
   const map=manager.add(0x98),n=map.add(8).readS32(),free=map.add(0x34).readS32();
   if(n===0)return;if(n<0||n>2048||free<0||free>n)throw Error('Calendar table map size');
   const data=map.readPointer(),heap=map.add(0x20).readPointer(),bits=heap.isNull()?map.add(0x10):heap;
   if(data.isNull())return;
   for(let i=0;i<n;i++)if(bits.add((i>>>5)*4).readU32()&(1<<(i&31))){
    const entry=data.add(i*24),klass=entry.readPointer(),object=entry.add(8).readPointer();
    if(klass.isNull()||object.isNull())continue;
    const key=name(klass.add(0x18)),spec=wanted.get(key);
    if(spec&&!done.has(key)&&closeTable(object,spec))done.add(key);
   }
   if(done.size===wanted.size)send({event:'native_content_calendar_complete',tables:done.size});
  }catch(e){failed=true;send({event:'native_content_calendar_error',error:String(e)});}
  finally{busy=false;}
 }});
})();
