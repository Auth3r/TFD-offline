'use strict';
// Actual shipped bridge with isolated native order/identity substitutes. No game.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {memory}=require('./frida_memory');
const file=process.argv[2]||path.join(__dirname,'../backend/tools/launcher_inventory_bridge.js');
const source=fs.readFileSync(file,'utf8');
let start=source.indexOf('// Retire a consumed guarantee before the native result data is first bound.');
if(start<0)start=source.indexOf('// A guaranteed reshape reuses the result page.');
const end=source.indexOf('\n})();',start);assert(start>=0&&end>start,'Guaranteed result bridge missing');
const block=source.slice(start,end+7);
function fixture(o={}){
 const m=memory(),page=m.object(),data=m.object(),pc=m.object(),component=m.object(),account=m.object(),service=m.object();
 const item=m.object(),definition=m.alloc(),panel=m.object(),tidRef=m.alloc(),bonusRef=m.alloc(),keys=m.alloc();
 let back=m.object(),world=m.object(),openCount=o.openCount??100;const threshold=100,material=231070001,reward=233010001;
 const sent=[],bindings=[],deferred=[],allocated=[],notifyAttempts=[];let cancelled=false;
 page.writePointer(m.base.add(o.otherPage?0xa144858:0xa144850));
 data.writePointer(m.base.add(o.otherDataClass?0x9e16028:0x9e16020));
 data.add(0x38).writePointer(item);item.add(0x38).writePointer(definition);definition.add(0x48).writeS32(material);
 page.add(0x738).writePointer(panel);m.array(panel.add(0x728),[back]);back.add(0x8cc).writeS32(3);
 if(o.mode==='updated')page.add(0x3c0).writePointer(data);
 pc.add(0x108).writeU8(o.role??3);pc.add(0x830).writePointer(component);
 m.cells.set(account.n+0x28,o.otherAccount?'2':'9007199254740993');
 tidRef.writeS32(material);bonusRef.writeS32(reward);
 if(o.keyCount)keys.add(8).writeS32(o.keyCount);
 if(o.keyCapacity!==undefined)keys.add(12).writeS32(o.keyCapacity);
 if(o.keyStorage)keys.writePointer(m.alloc());
 const owners=[service,pc,component,account,world];
 if(o.zeroOwners)for(const object of owners)m.entry(object).add(0x10).writeU32(0);
 if(o.zeroTransient)for(const object of [page,data])m.entry(object).add(0x10).writeU32(0);
 function high(v){return m.ptr((o.dirtyBool?0x7a330000:0)+v);}
 const context=m.context(rva=>{
  if(rva===0x4ad1a20)return()=>pc;
  if(rva===0x455cea0)return()=>o.noOwner?m.ptr(0):pc;
  if(rva===0x400e3e0)return()=>o.otherService?m.object():service;
  if(rva===0x6ea33b0)return()=>world;
  if(rva===0x52d3380)return(zero,index)=>{
   assert(zero.isNull());const object=owners.find(p=>p.add(0xc).readS32()===index);assert(object);
   allocated.push(index);const entry=m.entry(object),serial=o.serialFailure?0:50000+index;
   entry.add(0x10).writeU32(o.serialMismatch?serial+1:serial);
   if(o.serialIndexChanges)object.add(0xc).writeS32(index+1);
   if(o.serialPointerChanges)entry.writePointer(m.object());
   if(o.serialFlagsChanges)entry.add(8).writeU32(0x20000000);
   if(o.serialOtherFlagsChanges)entry.add(8).writeU32(1);
   if(o.serialObjectFlagsChanges)object.add(8).writeU32(0x40000000);
   if(o.serialChangesEarlierOwner&&object.equals(pc))m.entry(service).add(0x10).writeU32(90000);
   return serial;
  };
  if(rva===0x44c0f20)return()=>account;
  if(rva===0x6ebefd0)return()=>o.netMode??0;
  if(rva===0x40fcd80)return()=>openCount>=threshold?1:0;
  if(rva===0x4828d20)return()=>{throw Error('No synthetic footer cleanup is allowed');};
  if(rva===0x4ad3af0)return()=>{throw Error('No second SetData is allowed');};
  throw Error('Unexpected native helper '+rva.toString(16));
 });
 context.LauncherEntrySignatures.vaultExitVerified=!o.badExitGate;
 context.LauncherEntrySignatures.vaultAdditionalVerified=true;
 context.LauncherEntrySignatures.vaultInitialResultVerified=!o.badInitialGate;
 const originalNotify=context.send;
 context.send=value=>{notifyAttempts.push(value);if(o.notifyThrows)throw Error('Isolated notification failure');originalNotify(value);};
 vm.runInNewContext(block,context,{timeout:1000});
 function invoke(rva,args,body,retval=m.ptr(0)){
  const hook=m.hooks.get(rva),frame={threadId:7};if(hook&&hook.onEnter)hook.onEnter.call(frame,args);
  if(body)body();if(hook&&hook.onLeave)hook.onLeave.call(frame,retval);
 }
 function sender({tid=material,bonus=reward,continuous=o.continuous??0,ceilingContinuous=o.ceilingContinuous??0}={}){
  const request={tid,bonus,continuous,ceilingContinuous};
  invoke(0x36fb660,[service,m.ptr(tid),o.nullKeys?m.ptr(0):keys,high(continuous),high(ceilingContinuous),m.ptr(bonus)],()=>sent.push(request));
  return request;
 }
 function resultFor(request,opts={}){
  const result=m.alloc(),award=m.alloc();result.writeS32(opts.failure?8:1);
  result.add(0x18).writeS32(opts.nonzeroCount?1:0);result.add(0x24).writeS32(opts.wrongMaterial?request.tid+1:request.tid);
  result.add(8).writePointer(award);result.add(0x10).writeS32(opts.extraAwards?2:1);
  award.add(4).writeU8(3);award.add(8).writeS32(opts.wrongAward?reward+1:request.bonus||233010111);
  award.add(12).writeS32(opts.zeroAward?0:1);award.add(16).writeS32(0);return {result,award};
 }
 function setData(){
  // Real callers perform exactly one SetData after creator/updater returns.
  bindings.push({bonus:data.add(0x6c).readS32(),ceilingContinuous:data.add(0x69).readU8(),continuous:data.add(0x68).readU8()});
  page.add(0x3c0).writePointer(data);back=m.object();back.add(0x8cc).writeS32(3);back.add(0x751).writeU8(0);m.array(panel.add(0x728),[back]);
 }
 function apply(request,packet,opts={}){
  if(opts.beforeApply)opts.beforeApply(api);
  tidRef.writeS32(request.tid);bonusRef.writeS32(opts.wrongBonus?request.bonus+1:request.bonus);
  const actualBonus=opts.wrongBonus?request.bonus+1:request.bonus;
  const args=o.mode==='updated'?[data,page,packet.result,high(request.continuous),high(request.ceilingContinuous),m.ptr(actualBonus)]:
   [page,tidRef,packet.result,keys,high(request.continuous),high(request.ceilingContinuous),bonusRef];
  invoke(o.mode==='updated'?0x49359d0:0x4934f80,args,()=>{
   data.add(0x68).writeU8(request.continuous);data.add(0x69).writeU8(request.ceilingContinuous);data.add(0x6c).writeS32(actualBonus);
   if(opts.inBody)opts.inBody(api);
  },opts.nullReturn?m.ptr(0):data);
  if(!opts.noBind&&!opts.nullReturn)setData();
 }
 function ack(request,opts={}){
  const packet=resultFor(request,opts);if(opts.packet)Object.assign(packet,opts.packet);
  invoke(0x44e5c80,[service,packet.result,high(request.continuous),high(request.ceilingContinuous),m.ptr(opts.wrongAckBonus?request.bonus+1:request.bonus)],()=>{
   // 44e5c80 updates the native account count before f8. Failures do not f8.
   if(!opts.failure){if(!opts.stillAtCeiling)openCount=openCount>=threshold?openCount%threshold:openCount+1;
    if(opts.afterCount)opts.afterCount(api);
    const run=()=>apply(request,packet,opts);
    if(o.mode==='updated')run();else deferred.push(run);
   }
  });return packet;
 }
 function flush(){while(deferred.length){const run=deferred.shift();if(!cancelled)run();}}
 function additional(){const r=sender({bonus:data.add(0x6c).readS32(),continuous:data.add(0x68).readU8(),ceilingContinuous:data.add(0x69).readU8()});
  back.add(0x751).writeU8(1);ack(r,{failure:r.bonus>0&&openCount<threshold});flush();return r;}
 const api={m,page,data,pc,component,account,service,item,definition,bindings,sent,deferred,allocated,notifyAttempts,sender,ack,flush,apply,resultFor,additional,
  get back(){return back;},get world(){return world;},get count(){return openCount;},setCount(n){openCount=n;},changeWorld(){world=m.object();},cancel(){cancelled=true;},resume(){cancelled=false;},
  recycle(p){m.entry(p).add(0x10).writeU32(77777);}};
 return api;
}
let scenarios=0;
function checkRetired(f){assert.equal(f.data.add(0x6c).readS32(),0,'First native factory must retire a consumed guarantee before its only SetData');
 assert.equal(f.data.add(0x69).readU8(),0);assert.equal(f.bindings.length,1);assert.equal(f.bindings[0].bonus,0);
 assert.equal(f.m.events.filter(x=>x.event==='native_vault_consumed_bonus_retired').length,1);
 assert(!f.m.events.some(x=>x.event==='native_vault_exit_error'));}
for(const mode of ['initial','updated'])for(const continuous of [0,1])for(const ceilingContinuous of [0,1]){
 const f=fixture({mode,continuous,ceilingContinuous,dirtyBool:true});const req=f.sender();f.ack(req);f.flush();checkRetired(f);
 assert.equal(f.data.add(0x68).readU8(),continuous);assert.equal(f.back.add(0x751).readU8(),0,'Native single SetData restores Back');
 const next=f.additional();assert.equal(next.bonus,0);assert.equal(next.ceilingContinuous,0);assert.equal(next.continuous,continuous);
 assert.equal(f.bindings.length,2);assert.equal(f.back.add(0x751).readU8(),0);scenarios++;
}
for(const o of [{badExitGate:true},{badInitialGate:true},{otherPage:true},{otherDataClass:true},{otherAccount:true},{role:2},{netMode:1},{noOwner:true},{otherService:true}]){
 const f=fixture(o),r=f.sender();f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,JSON.stringify(o));
 assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'));scenarios++;
}
for(const mode of ['initial','updated'])for(const opts of [{wrongAward:true},{extraAwards:true},{nonzeroCount:true},{zeroAward:true},{stillAtCeiling:true},{wrongMaterial:true},{wrongAckBonus:true},{wrongBonus:true}]){
 const f=fixture({mode}),r=f.sender();f.ack(r,opts);f.flush();assert.equal(f.data.add(0x6c).readS32(),opts.wrongBonus?233010002:233010001,JSON.stringify({mode,opts}));scenarios++;
}
for(const mode of ['initial','updated'])for(const mutation of [f=>f.recycle(f.page),f=>f.recycle(f.pc),f=>f.recycle(f.component),f=>f.recycle(f.account),f=>f.recycle(f.service),
 f=>f.m.cells.set(f.account.n+0x28,'2'),f=>f.page.writePointer(f.m.base.add(0xa144858)),f=>f.setCount(100)]){
 const f=fixture({mode}),r=f.sender();f.ack(r,{inBody:mutation});f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001);scenarios++;
}
{
 const f=fixture({mode:'updated'}),r=f.sender();f.ack(r,{inBody:x=>x.recycle(x.data)});assert.equal(f.data.add(0x6c).readS32(),233010001);scenarios++;
}
{
 const f=fixture({mode:'updated'}),r=f.sender();f.ack(r,{inBody:x=>x.page.add(0x3c0).writePointer(x.m.object())});assert.equal(f.data.add(0x6c).readS32(),233010001);scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r,{nullReturn:true});f.flush();assert.equal(f.bindings.length,0);assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'));scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r,{failure:true});f.flush();assert.equal(f.bindings.length,0);assert.equal(f.count,100);assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'));
 const retry=f.sender();f.ack(retry);f.flush();checkRetired(f);scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r);f.sender({bonus:0});f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'A later ordinary request invalidates the delayed first token');scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r);f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'Repeated unmatched ACK must not reuse the pending token');scenarios++;
}
{
 const f=fixture(),a=f.sender(),b=f.sender();f.ack(a);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001);
 f.ack(b,{failure:true});assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'));f.setCount(100);const c=f.sender();f.ack(c);f.flush();assert.equal(f.data.add(0x6c).readS32(),0);scenarios++;
}
{
 const f=fixture(),r=f.sender();const p=f.resultFor(r);f.setCount(0);f.apply(r,p);assert.equal(f.data.add(0x6c).readS32(),233010001,'No real response consumer means no retirement');scenarios++;
}
{
 const f=fixture(),r={tid:231070001,bonus:233010001,continuous:0,ceilingContinuous:0};f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'No observed native sender means no retirement');scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r);f.cancel();f.flush();assert.equal(f.bindings.length,0);assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'),'Cancellation does not synthesize a UI action');
 f.resume();f.sender({bonus:0});f.apply(r,f.resultFor(r));assert.equal(f.data.add(0x6c).readS32(),233010001);scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r,{beforeApply:x=>x.recycle(x.account)});f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001);scenarios++;
}
{
 const f=fixture({openCount:0}),r=f.sender({bonus:0});f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),0);assert(!f.m.events.length,'Ordinary shaping remains native');scenarios++;
}
for(const mode of ['initial','updated'])for(const mutation of [f=>f.sender({bonus:0}),f=>f.data.add(0x69).writeU8(2),f=>f.definition.add(0x48).writeS32(231070002)]){
 const f=fixture({mode}),r=f.sender();f.ack(r,{inBody:mutation});f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'Reentry or mismatching native data cannot retire');scenarios++;
}
for(const field of ['pc','component','account','service']){
 const f=fixture(),r=f.sender();f.recycle(f[field]);f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'A replacement owner generation cannot inherit a request');scenarios++;
}
{
 const f=fixture(),r=f.sender();f.ack(r);f.sender({bonus:0});f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'A late old ACK cannot revive the invalidated token');scenarios++;
}
for(const mode of ['initial','updated']){
 const f=fixture({mode}),r=f.sender();f.ack(r,{inBody:x=>x.ack(r,{failure:true})});f.flush();
 assert.equal(f.data.add(0x6c).readS32(),233010001,'A reentrant ACK invalidates an already claimed token before a native creator returns');scenarios++;
}
for(const o of [{keyCount:1,keyCapacity:1,keyStorage:true},{keyCount:-1},{keyCapacity:-1},{keyCapacity:1},{keyStorage:true},{nullKeys:true}]){
 const f=fixture(o),r=f.sender();f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'Only a valid empty keys array can be eligible');scenarios++;
}
{
 const f=fixture({keyCapacity:4,keyStorage:true}),r=f.sender();f.ack(r);f.flush();checkRetired(f);scenarios++;
}
for(const mode of ['initial','updated'])for(const mutation of [f=>f.changeWorld(),f=>f.recycle(f.world)]){
 const f=fixture({mode}),r=f.sender();f.ack(r,{inBody:mutation});f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'Same PC with a new world cannot reuse a token');scenarios++;
}
{
 const f=fixture(),r=f.sender();f.changeWorld();f.ack(r);f.flush();assert.equal(f.data.add(0x6c).readS32(),233010001,'A world switch before ACK invalidates ownership');scenarios++;
}
{
 const f=fixture(),a=f.sender(),b=f.sender({bonus:233010002});f.ack(b);f.ack(a,{failure:true});f.flush();
 assert.equal(f.data.add(0x6c).readS32(),233010002,'A different-key late ACK cannot preserve an older delayed candidate');
 assert(!f.m.events.some(x=>x.event==='native_vault_consumed_bonus_retired'));scenarios++;
}
{
 const f=fixture({zeroOwners:true,zeroTransient:true}),r=f.sender();f.ack(r);f.flush();checkRetired(f);
 assert.equal(f.allocated.length,5,'Only the five cross-ACK owners allocate stable weak serials');
 assert.equal(f.m.entry(f.page).add(0x10).readU32(),0);assert.equal(f.m.entry(f.data).add(0x10).readU32(),0);scenarios++;
}
for(const option of ['serialFailure','serialMismatch','serialIndexChanges','serialPointerChanges','serialFlagsChanges','serialOtherFlagsChanges','serialObjectFlagsChanges','serialChangesEarlierOwner']){
 const f=fixture({zeroOwners:true,[option]:true}),r=f.sender();f.ack(r);f.flush();
 assert.equal(f.data.add(0x6c).readS32(),233010001,'A failed or reentrant weak serial assignment cannot authorize retirement: '+option);scenarios++;
}
{
 const f=fixture();for(let i=0;i<12;i++)f.ack(f.sender(),{failure:true});
 const counts=new Map();for(const e of f.m.events)if(e.event==='native_vault_stage'){
  const key=e.phase+':'+e.reason;counts.set(key,(counts.get(key)||0)+1);
  assert(!Object.keys(e).some(k=>/uid|ticket|body|pointer|error/.test(k)));
 }
 assert.equal(f.notifyAttempts.length,6);assert([...counts.values()].every(n=>n<=3));
 f.ack(f.sender());f.flush();checkRetired(f);scenarios++;
}
{
 const f=fixture({notifyThrows:true}),r=f.sender();f.ack(r);f.flush();
 assert.equal(f.data.add(0x6c).readS32(),0);assert.equal(f.data.add(0x69).readU8(),0);assert.equal(f.bindings.length,1);
 assert.equal(f.additional().bonus,0);assert.equal(f.bindings.length,2);assert.equal(f.back.add(0x751).readU8(),0);
 assert(f.notifyAttempts.length>0);assert.equal(f.m.events.length,0);scenarios++;
}
{
 const f=fixture({openCount:0});for(let i=0;i<12;i++){f.ack(f.sender({bonus:0}));f.flush();}
 assert.equal(f.notifyAttempts.length,0,'Ordinary shaping does not emit guarantee-stage records');scenarios++;
}
console.log(JSON.stringify({status:'pass',scenarios,bridge:file,original_target_executed:false,
 static_native_contract:'native sender -> response count update -> factory/updater -> one original SetData -> ordinary Additional',
 limitation:'Substituted native order and weak identities; live Additional, Cancel and Back remain unaccepted.'}));
