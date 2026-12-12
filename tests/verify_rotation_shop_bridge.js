'use strict';
// Execute actual bridge control flow. Native allocation/copy/query calls are substitutes.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2],'utf8'),oracle=JSON.parse(fs.readFileSync(process.argv[3],'utf8')),cfg=oracle.catalog;
function fixture(options={}){
  const cells=new Map(),hooks=new Map(),replacements=new Map(),events=[],calls=[],destroyed=[],sendAttempts=[];let cursor=0x200000,now=options.now??oracle.actual_utc_ms,nextName=1,allocations=0,productCopies=0,queryCount=0,playerReady=!options.noPlayer,accountReady=!options.noAccount;
 class I64{constructor(v){this.v=BigInt(v.toString());}toString(){return String(this.v);}compare(v){const b=BigInt(v.toString());return this.v===b?0:this.v>b?1:-1;}}
 class P{
   constructor(n){this.n=n;}add(n){return new P(this.n+n);}equals(p){return this.n===p.n;}isNull(){return !this.n;}toInt32(){return this.n|0;}
  readPointer(){return cells.get(this.n)||new P(0);}writePointer(v){cells.set(this.n,v);}
  readS32(){return Number(cells.get(this.n)||0)|0;}readU32(){return this.readS32()>>>0;}readU8(){return this.readS32()&255;}
  writeS32(v){cells.set(this.n,v);}writeU8(v){cells.set(this.n,v);}writeS64(v){cells.set(this.n,BigInt(v.toString()));}readS64(){return new I64(cells.get(this.n)||0);}
  // Preserve opaque byte copies, including pointer/I64 cells, rather than reimplementing install.
  readByteArray(n){return {cells:Array.from({length:n},(_,i)=>[cells.has(this.n+i),cells.get(this.n+i)])};}
  writeByteArray(a){const bytes=a.cells;if(bytes){bytes.forEach(([has,v],i)=>{if(has)cells.set(this.n+i,v);else cells.delete(this.n+i);});}else for(let i=0;i<a.length;i++)cells.delete(this.n+i);}
 }
  const alloc=n=>{const p=new P(cursor);cursor+=n+256;return p;},base=new P(0x140000000),world=alloc(512),pc=alloc(4096),online=alloc(512),account=alloc(2048),mode=alloc(1024),state=alloc(2048),component=alloc(1024),publicService=alloc(1024),foreignComponent=alloc(1024),foreignWorld=alloc(512);
  // 455d4f0 returns GameMode.PublicOnlineServiceComponent, not PC+830.
  // The actual public-service constructor writes 9ba08a8; its +188 is 1372150.
  publicService.writePointer(base.add(0x9ba08a8));publicService.readPointer().add(0x188).writePointer(base.add(options.wrongWorldSlot?0x13a0040:0x13a0050));
 base.add(0x9cfeae0+0x188).writePointer(base.add(0x13a0050));
 pc.add(0x108).writeU8(options.role??3);pc.add(0x830).writePointer(online);account.add(0x28).writeS64(options.otherAccount?2:1);
 world.add(0x158).writePointer(mode);mode.add(0x2b8).writePointer(state);state.add(0x3c0).writePointer(component);
  state.add(0x3e0).writeS64(options.nativeUtcOverride??0n);
 component.writePointer(base.add(options.wrongVtable?0x9cfeae8:0x9cfeae0));component.add(0xfc).writeS32(-1);
  foreignComponent.writePointer(base.add(0x9cfeae0));foreignComponent.add(0xfc).writeS32(-1);
 const copy=(to,from,size)=>{for(let i=0;i<size;i++){if(cells.has(from.n+i))cells.set(to.n+i,cells.get(from.n+i));else cells.delete(to.n+i);}};
 const nativeArray=(to,from,n,stride)=>{const data=alloc(n*stride);copy(data,from,n*stride);to.writePointer(data);to.add(8).writeS32(n);to.add(12).writeS32(n);};
 if(options.preloaded){
  const data=component.add(0x1b8);nativeArray(data,alloc(48),1,48);nativeArray(data.add(16),alloc(320),1,320);nativeArray(data.add(32),alloc(40),1,40);
  data.add(32).readPointer().writeS32(-777);component.add(0x1e8).writeU8(1);
 }
 const initialCache=component.add(0x1b8).readByteArray(49);
  const context={LAUNCH:{account_uid:'1',rotation_shop:cfg},LauncherEntrySignatures:{scheduledExtrasVerified:options.verified!==false,etaScheduleBootstrapVerified:options.bootstrapVerified===undefined?true:options.bootstrapVerified},
  Process:{mainModule:{base}},Date:{now:()=>now},ptr:n=>new P(Number(n)),int64:v=>new I64(v),
  Memory:{alloc(n){if(++allocations===1&&options.failBuild)throw Error('injected source allocation failure');return alloc(n);},allocUtf16String(text){const p=alloc(text.length*2+2);cells.set(p.n,text);return p;}},send(e){sendAttempts.push(e);if(options.failSend)throw Error('injected log failure');events.push(e);},
  NativeCallback:function(fn){return fn;},Interceptor:{attach(p,h){hooks.set(p.n-base.n,h);},replace(p,h){replacements.set(p.n-base.n,h);}},
  NativeFunction:function(p){const r=p.n-base.n;
    if(r===0x13a0050)return p=>p.equals(foreignComponent)?foreignWorld:world;
    if(r===0x73c6050)return(w,index)=>{assert.equal(index,0);return w.equals(world)&&playerReady?pc:new P(0);};
   // A causal negative may restore the old misidentified GameMode getter at its correct target RVA.
   if(r===0x3b0fd10)return()=>mode;
   if(r===0x33bf750)return()=>new P(0x17000);
   if(r===0x11692b0)return()=>options.wrongClass?0:1;
    if(r===0x456bbb0)return p=>p.equals(online)&&accountReady?account:new P(0);
   if(r===0x6fb7b60)return()=>options.netMode??0;
   if(r===0x51e9610)return(p,text,mode)=>{assert.equal(mode,1);p.writeS64(nextName++);};
   if(r===0x12ad940)return(to,from,n,old)=>{assert.equal(old,0);if(options.failShops){to.add(8).writeS32(n);throw Error('injected shop copy failure');}nativeArray(to,from,n,48);calls.push('shops');};
   if(r===0x12ad810)return(to,from,n,old)=>{assert.equal(old,0);if(options.failSchedules){to.add(8).writeS32(n);throw Error('injected schedule copy failure');}nativeArray(to,from,n,40);calls.push('schedules');};
   if(r===0x12adee0)return(to,n,old)=>{assert.equal(old,0);if(!options.nullProductAllocation)to.writePointer(alloc(n*320));to.add(12).writeS32(n);};
   if(r===0x12ae0f0)return(to,from)=>{if(++productCopies===options.failCopyAt)throw Error('injected product copy failure');copy(to,from,320);return to;};
   if(r===0x12abe30)return data=>{assert(!options.failShops||data.add(8).readS32()===0,'Unreturned shop copy must not destruct an unconstructed suffix');assert(!options.failSchedules||data.add(40).readS32()===0,'Unreturned schedule copy must not destruct an unconstructed suffix');destroyed.push({address:data.n,products:data.add(24).readS32()});data.writeByteArray(new Uint8Array(48));calls.push('destroy');};
    if(r===0x46e3500)return(comp,id,index)=>{assert(comp.equals(component));if(options.failSetSchedule)throw Error('injected schedule selection failure');component.add(0xf8).writeS32(id);component.add(0xfc).writeS32(index);
     if(id){
      const row=component.add(0x1b8+32).readPointer(),start=row.add(8).readS64();component.add(0x100).writeS64(start);
      // Native 4635b10: date interval is days, remain time is seconds.
      const day=864000000000n,second=10000000n,current=BigInt(start.toString())+BigInt(index*row.add(16).readS32())*day;
      component.add(0x138).writeS64(current);component.add(0x140).writeS64(current+BigInt(row.add(20).readS32())*second);
     }else{component.add(0x138).writeS64(0);component.add(0x140).writeS64(0);}
     calls.push({set:id,index});
     // Real setSchedule tail-calls 4635b10, which queries IsOpen synchronously.
     nativeQuery(component);
    };
   if(r===0x46e4fa0)return()=>{calls.push('register');if(options.failRegister)throw Error('injected shop registration failure');};
   if([0x4611e20,0x4611990].includes(r))return()=>calls.push('original');
   throw Error('Unexpected native target 0x'+r.toString(16));
  }};
 vm.runInNewContext(source,context,{filename:'launcher_rotation_shop_bridge.js',timeout:2000});
  function nativeQuery(receiver=component){
   queryCount++;const h=hooks.get(0x46e3b40),frame={};if(h)h.onEnter.call(frame,[receiver]);
   // Execute the PE-confirmed original query model once after attach onEnter.
   let result=false;
   // Native 46356d7 can prefer a positive GameState+3e0 time value.
   const systemTicks=621355968000000000n+BigInt(now)*10000n,serverTicks=BigInt(state.add(0x3e0).readS64().toString()),nativeTicks=serverTicks>0n?serverTicks:systemTicks;
   if(receiver.add(0xf8).readS32()!==0&&receiver.add(0xfc).readS32()!==-1)result=nativeTicks<BigInt(receiver.add(0x140).readS64().toString());
   // The native bool is AL; upper return-register bits need not be zero.
   if(h&&h.onLeave)h.onLeave.call(frame,new P(0x123400+(result?1:0)));return result;
  }
  const request=(r=0x4611e20)=>{assert(replacements.has(r),'Missing native ETA request replacement');replacements.get(r)(publicService);};
 const refresh=()=>{const h=hooks.get(0x46e5a30);assert(h,'Missing native ETA refresh hook');const frame={};h.onEnter.call(frame,[component]);component.add(0xf8).writeS32(0);component.add(0xfc).writeS32(-1);h.onLeave.call(frame);};
  return {request,refresh,query:()=>nativeQuery(component),queryForeign:()=>nativeQuery(foreignComponent),queryWrongReceiver:()=>nativeQuery(publicService),queryCount:()=>queryCount,
   setPlayerReady:value=>playerReady=value,setAccountReady:value=>accountReady=value,hooks,calls,events,destroyed,sendAttempts,component,initialCache,setTime:ms=>now=ms,catalog:()=>component.add(0x1b8)};
}
if(process.argv.includes('--counterexample')){
 const f=fixture({now:Date.UTC(2026,11,4,12,22)}),opened=f.query();
 console.log(JSON.stringify({scope:'Native IsOpen consumer only; no public-service request or refresh invoked',opened,catalog_loaded:f.component.add(0x1e8).readU8(),original_query_executions:f.queryCount(),
  original_service_requests:f.calls.filter(x=>x==='original').length,game_started:false,native_functions_substituted:true}));
 assert.equal(opened,true,'Friday native consumer must initialize its authenticated local catalog without a live-service request');process.exit(0);
}
const cases=[];
function assertCache(f){
 assert.equal(f.component.add(0x1e8).readU8(),1,'Authenticated local catalog must be installed: '+JSON.stringify(f.events)+' calls='+JSON.stringify(f.calls));
 assert.equal(f.catalog().add(8).readS32(),cfg.shops.length);assert.equal(f.catalog().add(24).readS32(),cfg.products.length);
 for(let i=0;i<cfg.products.length;i++){const p=f.catalog().add(16).readPointer().add(i*320),v=cfg.products[i];
  assert.equal(p.readS32(),v.TemplateId);assert.equal(p.add(8).readU8(),v.PriceType.Type);assert.equal(p.add(12).readS32(),v.PriceType.Reference.TemplateId);
  assert.equal(p.add(264).readS32(),v.BuyableCount);assert.equal(p.add(268).readU8(),v.ResetType);assert.equal(p.add(272).readS32(),v.ResetHour);
 }
}
const friday=Date.UTC(2026,11,4),monday=friday+3*86400000;
{
 const f=fixture({now:friday});f.request();assertCache(f);assert.equal(f.component.add(0xf8).readS32(),cfg.schedule_id);
 assert(f.calls.includes('register'));const n=f.calls.filter(x=>x==='shops').length;f.request();assert.equal(f.calls.filter(x=>x==='shops').length,n);
 f.refresh();assert.equal(f.component.add(0xf8).readS32(),cfg.schedule_id);assert.equal(f.calls.filter(x=>x==='shops').length,1);cases.push('owned_catalog_true_controller_and_native_refresh_reuse');
}
for(const now of [cfg.anchor_ms-1,friday-1,monday,monday+86400000]){
 const f=fixture({now});f.request();assertCache(f);assert.equal(f.component.add(0xf8).readS32(),0);assert.equal(f.component.add(0xfc).readS32(),-1);
 assert(!f.calls.includes('register'),'Closed UTC window cannot register an active storefront');cases.push('closed_utc_'+now);
}
{
 const f=fixture({now:monday-1});f.request();assertCache(f);assert(f.calls.includes('register'));f.setTime(monday);f.request(0x4611990);
 assert.equal(f.component.add(0xf8).readS32(),0);assert.equal(f.component.add(0xfc).readS32(),-1);cases.push('closing_boundary_clears_original_native_schedule');
}
{
 const f=fixture();f.request();assertCache(f);const active=f.component.add(0xf8).readS32()===cfg.schedule_id;
 assert.equal(active,oracle.actual_opened,'Runtime UTC must agree with the transactional catalog');cases.push('actual_current_utc_matches_backend');
}
for(const options of [{otherAccount:true},{netMode:2},{role:2},{wrongVtable:true},{wrongClass:true},{wrongWorldSlot:true}]){
 const f=fixture(options);f.request();assert.equal(f.component.add(0x1e8).readU8(),0);assert.deepEqual(f.calls,['original']);cases.push('foreign_context_preserves_original_'+JSON.stringify(options));
}
for(const [failure,completed] of [[{failBuild:true},null],[{failShops:true},0],[{nullProductAllocation:true},0],[{failCopyAt:2},1],[{failSchedules:true},cfg.products.length]]){
 const f=fixture({now:friday,preloaded:true,...failure});f.request();
 assert.deepEqual(f.catalog().readByteArray(49),f.initialCache,'Failed staging must preserve all prior descriptors and loaded flag');
 assert.equal(f.calls.filter(x=>x==='original').length,1,'Install failure must preserve the original request exactly once');
 assert(!f.events.some(e=>e.event==='eta_catalog_ready'||e.event==='eta_schedule_ready'),'Failed projection cannot report success');
 assert(!f.destroyed.some(d=>d.address===f.catalog().n),'Failed staging must not destroy the old cache');
 if(completed!==null){assert.equal(f.destroyed.length,1);assert.equal(f.destroyed[0].products,completed,'Cleanup must visit only fully constructed products');}
 cases.push('staging_failure_preserves_old_cache_and_original_'+JSON.stringify(failure));
}
{
 const f=fixture({now:friday,preloaded:true});f.request();assertCache(f);
 assert.deepEqual(f.destroyed,[{address:f.catalog().n,products:1}]);assert(!f.calls.includes('original'));
 assert(f.events.some(e=>e.event==='eta_catalog_ready'));cases.push('successful_staging_moves_native_arrays_and_releases_old_cache_once');
}
for(const failure of [{failSetSchedule:true},{failRegister:true}]){
 const f=fixture({now:friday,preloaded:true,...failure});f.request();assertCache(f);
 assert.equal(f.calls.filter(x=>x==='original').length,1);assert.equal(f.calls.filter(x=>x==='shops').length,1);
 assert.equal(f.destroyed.length,1);assert.equal(f.destroyed[0].address,f.catalog().n);
 assert(!f.events.some(e=>e.event==='eta_catalog_ready'||e.event==='eta_schedule_ready'));
 cases.push('post_commit_failure_keeps_valid_cache_and_original_once_'+JSON.stringify(failure));
}
{
 const f=fixture({now:friday,failSend:true});f.request();assertCache(f);f.request();
 assert(!f.calls.includes('original'),'Log failures must not replay completed native requests');
 assert.equal(f.calls.filter(x=>x==='shops').length,1);assert.equal(f.calls.filter(x=>x==='register').length,1);
 assert.equal(f.sendAttempts.length,2);cases.push('logging_failure_does_not_retry_successful_projection');
}
{
 const f=fixture({now:friday,failCopyAt:2});f.refresh();assert.equal(f.component.add(0x1e8).readU8(),0);
 assert(!f.calls.includes('original'),'The refresh original already ran; an observer failure must not replay it');
 assert.equal(f.destroyed[0].products,1);cases.push('refresh_failure_does_not_replay_original');
}
assert.throws(()=>fixture({verified:false}),/Scheduled native signatures were not verified/);cases.push('signature_gate');
{
 const f=fixture({now:friday});assert.equal(f.query(),true);assertCache(f);
 assert.equal(f.queryCount(),2,'One outer original and one native nested IsOpen, no reentrant installation');
 assert.equal(f.calls.filter(x=>x==='shops').length,1);assert.equal(f.calls.filter(x=>x==='register').length,1);assert(!f.calls.includes('original'));
 for(let i=0;i<100;i++)assert.equal(f.query(),true);
 assert.equal(f.calls.filter(x=>x==='shops').length,1);assert.equal(f.calls.filter(x=>x==='register').length,1);
 assert(f.events.filter(x=>x.event==='eta_schedule_bootstrap').length<=4,'No per-query log stream');cases.push('native_consumer_only_bootstraps_once_with_nested_original_query');
 const samples=f.events.filter(x=>x.event==='eta_schedule_bootstrap_state');assert.equal(samples.length,2);assert(samples.every(x=>x.opened&&x.cache_ready&&x.time_source==='system_utc'&&x.server_time_ticks==='0'));
 assert(samples.every(x=>!('uid' in x)&&!('ticket' in x)&&!('body' in x)),'Bounded public clock/cache states only');
}
for(const field of ['Player','Account']){
 const f=fixture({now:friday,['no'+field]:true});assert.equal(f.query(),false);assert.equal(f.component.add(0x1e8).readU8(),0);
 f['set'+field+'Ready'](true);assert.equal(f.query(),true);assertCache(f);assert(!f.calls.includes('original'));cases.push('early_no_'+field.toLowerCase()+'_waits_for_later_native_consumer');
}
for(const options of [{otherAccount:true},{netMode:2},{role:2},{wrongVtable:true},{wrongClass:true}]){
 const f=fixture({now:friday,...options});assert.equal(f.query(),false);assert.equal(f.component.add(0x1e8).readU8(),0);assert.equal(f.queryCount(),1);assert(!f.calls.includes('original'));cases.push('consumer_guard_preserves_original_'+JSON.stringify(options));
}
{
 const f=fixture({now:friday});assert.equal(f.queryForeign(),false);assert.equal(f.queryWrongReceiver(),false);assert.equal(f.component.add(0x1e8).readU8(),0);assert.equal(f.queryCount(),2);cases.push('different_world_and_noncurrent_receiver_do_not_initialize');
 assert(!f.events.some(x=>x.event==='eta_schedule_bootstrap_state'));
}
for(const now of [friday-1,monday,monday+86400000]){
 const f=fixture({now});assert.equal(f.query(),false);assertCache(f);assert.equal(f.component.add(0xf8).readS32(),0);assert(!f.calls.includes('register'));cases.push('consumer_closed_UTC_'+now);
}
{
 const f=fixture({now:monday-1});assert.equal(f.query(),true);f.setTime(monday);assert.equal(f.query(),false);assert.equal(f.component.add(0xf8).readS32(),0);cases.push('consumer_monday_exclusive_close_after_open');
}
for(const failure of [{failBuild:true},{failShops:true},{nullProductAllocation:true},{failCopyAt:2},{failSchedules:true},{failSetSchedule:true},{failRegister:true}]){
 const f=fixture({now:friday,...failure});f.query();assert(!f.calls.includes('original'),'An attach failure must never manually replay a service request');
 assert.equal(f.queryCount(),failure.failRegister?2:1,'Exactly one outer original query, plus the real setSchedule nested query only if reached');
 assert(!f.events.some(x=>x.event==='eta_schedule_bootstrap'&&x.phase==='ready'));cases.push('consumer_failure_keeps_original_query_once_'+JSON.stringify(failure));
}
for(const bootstrapVerified of [false,null,1]){
 const f=fixture({now:friday,bootstrapVerified});assert(!f.hooks.has(0x46e3b40));assert.equal(f.query(),false);f.request();assertCache(f);cases.push('new_gate_preserves_existing_request_path_'+bootstrapVerified);
}
{
 const f=fixture({now:friday,nativeUtcOverride:621355968000000000n+BigInt(monday)*10000n});
 assert.equal(f.query(),false,'Bootstrap must preserve the original native result, including its own clock source');assertCache(f);
 const sample=f.events.find(x=>x.event==='eta_schedule_bootstrap_state');assert(sample);assert.equal(sample.opened,false,'Only AL determines native bool');assert.equal(sample.cache_ready,true);assert.equal(sample.time_source,'native_server_time');
 assert.equal(sample.server_time_ticks,String(621355968000000000n+BigInt(monday)*10000n));cases.push('native_query_result_preserved_when_native_clock_differs');
}
console.log(JSON.stringify({passed:true,cases,game_started:false,scope:'Actual JavaScript; native memory/allocation/copy calls substituted. Static ABI proof and live gameplay are separate.'}));
