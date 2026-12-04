'use strict';
// Execute the shipped bridge. Native substitutes model the two client-RPC
// implementation omissions separately; they do not claim a live UE UI test.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {memory}=require('../../tests/frida_memory');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../tools/launcher_progress_bridge.js'),'utf8');
const BEFORE=637900202,AFTER=637905601,DAILY=700001;
function environment(options={}){
 const m=memory(),counts={fetch:0,apply:0,ready:0,dialog:0,shortcut:0,request:0},replacements=new Map();
 const component=m.object(),battlePass=m.object(),pc=m.object(),account=m.object(),service=m.object();
 const quests=m.object(),widget=m.object(),item=m.object(),button=m.object(),row=m.alloc(0x20);
 const handles=new Map(),stateCache=new Map();let registered=false,thread=7;
 m.P.prototype.writeS64=function(v){m.cells.set(this.n,BigInt(v));return this;};
 battlePass.writePointer(m.base.add(0x9b4d4c0));service.writePointer(m.base.add(options.wrongService?0x9b841e8:0x9b841e0));
 widget.writePointer(m.base.add(options.wrongWidget?0x9cf9ab8:0x9cf9ab0));
 item.writePointer(m.base.add(options.wrongItem?0x9db34e8:0x9db34e0));
 pc.add(0x108).writeU8(options.noAuthority?2:3);pc.add(0x830).writePointer(component);
 account.add(0x28).writeS64(options.otherAccount?2:'9007199254740993');account.add(0x400).writePointer(quests);
 widget.add(0x3c0).writePointer(item);item.add(0xa0).writeS32(options.otherDaily?DAILY+1:DAILY);
 quests.add(0x1d8).writeS32(DAILY);quests.add(0x1e0).writeS32(0);row.add(8).writeS32(BEFORE);
 row.add(0xb0).writeS32(2);handles.set(item.add(0x40).n,row);button.add(0x8cc).writeS32(0xdb0);button.add(0x751).writeU8(0);
 stateCache.set(BEFORE,{state:options.completed?2:options.unclaimed?1:0,params:[
  {count:0,complete:options.allParamsComplete||options.oneParamComplete?1:0},
  {count:0,complete:options.allParamsComplete?1:0}]});
 function setCache(ids,count=0,daily=DAILY){
  quests.add(0x1d8).writeS32(daily);quests.add(0x1e0).writeS32(count);
  const rows=m.alloc(Math.max(0x68*ids.length,0x68));quests.add(0x1e8).writePointer(rows);quests.add(0x1f0).writeS32(ids.length);
  ids.forEach((tid,i)=>{const r=m.alloc(16);r.add(8).writeS32(tid);handles.set(rows.add(i*0x68+8).n,r);});
 }
 setCache([BEFORE]);
 const natives=new Map([
  [0x44c0f20,()=>account],[0x6ebefd0,()=>options.online?2:0],[0x44bc940,()=>{}],
  [0x455cda0,()=>component],[0x455cea0,()=>pc],[0x3d000b0,()=>service],
  [0x3da35d0,(_self,handle)=>handles.get(handle.n)||m.ptr(0)],
  [0x4ad1a20,()=>pc],[0x48ba2c0,()=>options.completed?1:0],
  [0x41289b0,(_self,tid)=>stateCache.get(tid)?.state===2?1:0],
  [0x4128a60,(_self,tid)=>stateCache.get(tid)?.state===1?1:0],
  [0x4128bd0,(_self,tid)=>stateCache.get(tid)?.state===0?1:0],
  [0x4128c40,(_self,tid,index)=>stateCache.get(tid)?.params[index]?.count||0],
  [0x4128df0,(_self,tid,index)=>stateCache.get(tid)?.params[index]?.complete||0],
  [0x4ac3930,()=>button],[0x4828d20,()=>{counts.shortcut++;}],
  [0x4527920,(self,types,forced)=>{
   assert(self.equals(service));assert.equal(types.readPointer().readU8(),5);assert.equal(types.add(8).readS32(),1);
   assert.equal(forced,0);assert(registered,'Refetch must follow native ACK delegate registration');counts.fetch++;
  }],
  [0x4493850,()=>{counts.request++;}],
  [0x4493c40,()=>{registered=true;}],
  [0x4528bc0,(self,payload)=>{if(options.nativeCache)invoke(0x4529430,[self,payload]);}],
  [0x4529430,(_self,payload)=>{
   counts.apply++;if(options.badReadback)return;
   const n=payload.add(0x48).readS32(),rows=payload.add(0x40).readPointer(),ids=[];
   for(let i=0;i<n;i++)ids.push(rows.add(i*0x20+4).readS32());
   setCache(ids,payload.add(0x38).readU8(),payload.add(0x30).readS32());
   if(options.metadataOnly)return;
   stateCache.clear();
   const infos=payload.add(0x20).readPointer(),qn=payload.add(0x28).readS32();
   for(let i=0;i<qn;i++){
    const q=infos.add(i*0x28),params=q.add(8).readPointer(),pn=q.add(0x10).readS32(),values=[];
    for(let j=0;j<pn;j++)values.push({count:params.add(j*8).readS32(),complete:params.add(j*8+4).readU8()});
    stateCache.set(q.readS32(),{state:q.add(0x18).readS32(),params:values});
   }
  }],
  [0x4529f90,self=>{if(options.nativeReady)invoke(0x452a090,[self]);}],
  [0x452a090,()=>{counts.ready++;row.add(8).writeS32(AFTER);}],
  [0x472a770,()=>{button.add(0x751).writeU8(options.limitReached?1:0);}],
  [0x472ad50,()=>{counts.dialog++;}]
 ]);
 function invoke(rva,args=[],selectedThread=thread){
  const oldThread=thread;thread=selectedThread;
  try{
   if(replacements.has(rva))return replacements.get(rva)(...args);
   const hook=m.hooks.get(rva),frame={threadId:thread};if(hook&&hook.onEnter)hook.onEnter.call(frame,args);
   const native=natives.get(rva);if(!native)throw Error('Unexpected native '+rva.toString(16));
   const result=native(...args);if(hook&&hook.onLeave)hook.onLeave.call(frame,result);return result;
  }finally{thread=oldThread;}
 }
 const context=m.context(rva=>{
  if(rva>=0x80000000)return(...args)=>natives.get(rva-0x80000000)(...args);
  return(...args)=>invoke(rva,args);
 });
 context.NativeCallback=function(fn){return fn;};
 context.Interceptor.replaceFast=(p,callback)=>{const rva=p.n-m.base.n;replacements.set(rva,callback);return m.base.add(rva+0x80000000);};
 context.LauncherEntrySignatures.dailyChallengeRefreshVerified=true;
 context.LauncherEntrySignatures.dailyChallengeUiVerified=options.gate!==false;
 if(options.multiplayer)context.LAUNCH.multiplayer={};context.recv=()=>{};
 vm.runInNewContext(source,context);
 function request(tid=BEFORE){const p=m.alloc(4);p.writeS32(tid);invoke(0x4493850,[battlePass,p]);}
 function ack(before=BEFORE,after=AFTER){const p=m.alloc(48);p.writeS32(before);p.add(8).writeS32(after);invoke(0x4493c40,[battlePass,p]);}
 function payload(ids=[AFTER],count=1,states={}){
  const p=m.alloc(0x58),types=m.alloc(1),rows=m.alloc(Math.max(ids.length*0x20,0x20));types.writeU8(5);
  p.writePointer(types);p.add(8).writeS32(1);p.add(12).writeS32(1);
  p.add(0x30).writeS32(DAILY);p.add(0x38).writeU8(count);p.add(0x40).writePointer(rows);
  p.add(0x48).writeS32(ids.length);p.add(0x4c).writeS32(ids.length);
  const infos=m.alloc(Math.max(ids.length*0x28,0x28));p.add(0x20).writePointer(infos);p.add(0x28).writeS32(ids.length);
  ids.forEach((id,i)=>{
   rows.add(i*0x20+4).writeS32(id);const q=infos.add(i*0x28),params=m.alloc(16),state=states[id]||{state:0,params:[{count:0,complete:0}]};
   q.writeS32(id);q.add(8).writePointer(params);q.add(0x10).writeS32(state.params.length);q.add(0x18).writeS32(state.state);
   state.params.forEach((value,j)=>{params.add(j*8).writeS32(value.count);params.add(j*8+4).writeU8(value.complete);});
  });return p;
 }
 function receive(p=payload(),selectedThread=7){invoke(0x4528bc0,[service,p],selectedThread);invoke(0x4529f90,[service],selectedThread);}
 return {m,counts,request,ack,payload,receive,invoke,service,battlePass,pc,account,quests,widget,item,button,row,setCache,replacements,stateCache};
}
const results=[];
function check(name,run){try{run();results.push({name,status:'pass'});}catch(e){results.push({name,status:'fail',error:String(e)});}}
check('matched ACK retains the formal native fetch',()=>{const e=environment();e.request();e.ack();assert.equal(e.counts.fetch,1);});
check('omitted cache and ready implementations replace the old UI item exactly once',()=>{
 const e=environment();e.request();e.ack();e.receive();e.receive();
 assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,1);assert.equal(e.quests.add(0x1e0).readS32(),1);
 assert.equal(e.row.add(8).readS32(),AFTER);assert.equal(e.counts.request,1,'No synthetic 1009 request');
});
for(const options of [{nativeCache:true,nativeReady:true},{nativeCache:true},{nativeReady:true}])check('preserve native execution '+JSON.stringify(options),()=>{
 const e=environment(options);e.request();e.ack();e.receive();assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,1);
});
check('native consumer execution with failed cache readback is never repeated or broadcast',()=>{
 const e=environment({nativeCache:true,badReadback:true});e.request();e.ack();e.receive();assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,0);
});
check('fallback cache readback failure cannot complete the UI delegate',()=>{
 const e=environment({badReadback:true});e.request();e.ack();e.receive();assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,0);
});
check('challenge metadata alone cannot stand in for complete quest-cache consumption',()=>{
 const e=environment({metadataOnly:true});e.request();e.ack();e.receive();assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,0);
});
check('different native quest parameters prevent a ready broadcast',()=>{
 const e=environment();e.request();e.ack();e.invoke(0x4528bc0,[e.service,e.payload()]);
 e.stateCache.get(AFTER).params[0].count=5;e.invoke(0x4529f90,[e.service]);assert.equal(e.counts.ready,0);
});
for(const state of [1,2])check('native compressed completion state '+state+' is verified before ready',()=>{
 const e=environment();e.request();e.ack();e.receive(e.payload([AFTER],1,{[AFTER]:{state,params:[{count:10,complete:1}]}}));
 assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,1);
});
check('two in-flight templates await a full selection and share one ready broadcast',()=>{
 const e=environment(),before2=BEFORE+1,after2=AFTER+1;
 e.stateCache.set(before2,{state:0,params:[{count:0,complete:0}]});
 e.request();e.request(before2);e.ack();e.ack(before2,after2);assert.equal(e.counts.fetch,2);
 e.receive(e.payload([AFTER,before2]));assert.equal(e.counts.apply,0);assert.equal(e.counts.ready,0);
 e.receive(e.payload([AFTER,after2],2));assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,1);
});
check('out-of-order successful ACKs retain both issued requests',()=>{
 const e=environment(),before2=BEFORE+1,after2=AFTER+1;
 e.request();e.request(before2);e.ack(before2,after2);e.ack();e.receive(e.payload([AFTER,after2],2));
 assert.equal(e.counts.fetch,2);assert.equal(e.counts.apply,1);assert.equal(e.counts.ready,1);
});
for(const ids of [[BEFORE],[BEFORE,AFTER],[AFTER,AFTER],[]])check('stale or ambiguous native selection '+JSON.stringify(ids),()=>{
 const e=environment();e.request();e.ack();e.receive(e.payload(ids));assert.equal(e.counts.apply,0);assert.equal(e.counts.ready,0);
});
check('unmatched ACK cannot arm a cache fallback',()=>{const e=environment();e.ack();e.receive();assert.equal(e.counts.apply,0);});
check('a different callback thread cannot consume a pending refetch',()=>{const e=environment();e.request();e.ack();e.receive(e.payload(),8);assert.equal(e.counts.apply,0);});
for(const options of [{otherAccount:true},{noAuthority:true},{online:true},{wrongService:true},{multiplayer:true},{gate:false}])check('ownership and build gate '+JSON.stringify(options),()=>{
 const e=environment(options);e.request();e.ack();e.receive();assert.equal(e.counts.apply,0);assert.equal(e.counts.ready,0);
});
check('a retired quest-service generation cannot consume an old refetch',()=>{
 const e=environment();e.request();e.ack();e.m.entry(e.service).add(16).writeU32(987);e.receive();assert.equal(e.counts.apply,0);
});
check('a retired battle-pass generation cannot consume an old refetch',()=>{
 const e=environment();e.request();e.ack();e.m.entry(e.battlePass).add(16).writeU32(987);e.receive();assert.equal(e.counts.apply,0);
});
check('cache changing again before ready stops only the observed broadcast',()=>{
 const e=environment();e.request();e.ack();e.invoke(0x4528bc0,[e.service,e.payload()]);e.setCache([BEFORE]);
 e.invoke(0x4529f90,[e.service]);assert.equal(e.counts.ready,0);
});
check('a completed daily disables its existing refresh shortcut',()=>{
 const e=environment({completed:true});e.invoke(0x472a770,[e.widget]);assert.equal(e.button.add(0x751).readU8(),1);assert.equal(e.counts.shortcut,1);
});
check('a completed daily cannot open the confirmation popup',()=>{
 const e=environment({completed:true});e.invoke(0x472ad50,[e.widget,e.button]);assert.equal(e.counts.dialog,0);assert.equal(e.counts.request,0);
});
for(const options of [{unclaimed:true},{allParamsComplete:true}])check('all completed states block the shortcut and popup '+JSON.stringify(options),()=>{
 const e=environment(options);e.invoke(0x472a770,[e.widget]);e.invoke(0x472ad50,[e.widget,e.button]);
 assert.equal(e.button.add(0x751).readU8(),1);assert.equal(e.counts.dialog,0);
});
check('one finished parameter does not prevent an unfinished daily from opening its popup',()=>{
 const e=environment({oneParamComplete:true});e.invoke(0x472ad50,[e.widget,e.button]);assert.equal(e.counts.dialog,1);
});
for(const options of [{},{limitReached:true}])check('an unfinished daily retains its original button and dialog '+JSON.stringify(options),()=>{
 const e=environment(options);e.invoke(0x472a770,[e.widget]);assert.equal(e.button.add(0x751).readU8(),options.limitReached?1:0);
 e.invoke(0x472ad50,[e.widget,e.button]);assert.equal(e.counts.dialog,1);
});
for(const options of [{otherAccount:true},{wrongWidget:true},{wrongItem:true},{otherDaily:true},{multiplayer:true},{gate:false}])check('unknown or out-of-scope UI stays native '+JSON.stringify(options),()=>{
 const e=environment({...options,completed:true});e.invoke(0x472ad50,[e.widget,e.button]);assert.equal(e.counts.dialog,1);assert.equal(e.counts.shortcut,0);
});
check('read budget never changes game data or blocks original native code',()=>{
 const e=environment();e.request();e.ack();const p=e.payload();p.add(0x48).writeS32(4097);e.receive(p);
 assert.equal(p.add(0x48).readS32(),4097);assert.equal(e.counts.apply,0);assert.equal(e.counts.ready,0);
});
const failed=results.filter(x=>x.status==='fail');
console.log(JSON.stringify({checks:results.length,passed:results.length-failed.length,failed,
 scope:'Actual progress-bridge JavaScript; native API substitutes plus separately recorded PE control-flow evidence. Native UI still requires game verification.'},null,2));
if(failed.length)process.exitCode=1;
