// Marker identity and lifecycle only. No mission success, reward or persistence is simulated.
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const {memory}=require('./frida_memory.js');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../backend/tools/launcher_outpost_marker_bridge.js'),'utf8');
function fixture(o={}){
 const m=memory(o),{base,ptr,object,alloc,array,cells,hooks,events}=m;
 function type(parent){const c=object(),chain=alloc(24),depth=parent?1:0;c.add(0x30).writePointer(chain);c.add(0x38).writeS32(depth);if(parent)chain.writePointer(parent.add(0x30));chain.add(depth*8).writePointer(c.add(0x30));return c;}
 const types={task:type(),destruction:type(),steal:type(),target:type(),explosion:type(),component:type(),explosionTask:type(),destructionVulgusPost:type()};types.interaction=type(types.target);types.foreign=type();
 const task=object(),destruction=object(),steal=object(),target=object(),otherTarget=object(),world=object(),otherWorld=object();
 const isa=(p,c)=>p.add(0x10).writePointer(c);
 isa(task,o.wrongTask?types.foreign:types.task);isa(destruction,types.destruction);isa(steal,o.wrongSteal?types.foreign:types.steal);isa(target,o.unknownClass?types.foreign:o.base?types.target:types.interaction);
 const taskData=array(task.add(0xa00),o.missingSteal?[destruction]:[destruction,steal]);
 array(task.add(0xa28),[alloc(),alloc(),alloc()]);task.add(0xa38).writePointer(alloc());task.add(0xa40).writeS32(o.emptyPair?0:2);task.add(0xa6c).writeS32(0);task.add(0xa80).writeS32(o.badHash?3:4);
 destruction.add(0x738).writeS32(o.index??2);steal.add(0x738).writeS32(o.mismatchedIndex?1:o.index??2);
 array(destruction.add(0x758),[target]);
 const ifaceVtable=alloc(32);target.add(0x398).writePointer(ifaceVtable);ifaceVtable.add(0x10).writePointer(base.add(o.unknownOverride?0x4414140:o.base?0x43fdef0:0x441f8a0));
 target.add(0x850).writeS32(o.alreadySet?5:-1);target.add(0x7f8).writeS32(o.alreadySet?5:91);target.add(0x7fc).writeU8(o.alreadySet?1:0);
 task.add(0x460).writeU8(2);const beforeState=task.add(0x460).readU8();
 if(o.destroyedTarget)target.add(8).writeU32(0x20000000);
 if(o.conflictingTarget){const other=object(),mate=object();isa(other,types.destruction);isa(mate,types.steal);other.add(0x738).writeS32(1);mate.add(0x738).writeS32(1);array(other.add(0x758),[target]);array(task.add(0xa00),[destruction,steal,other,mate]);o.extra=[other,mate];}
 const env=m.context((r,ret,args)=>{
  const classes={0x363c930:types.task,0x3602f60:types.destruction,0x3605220:types.steal,0x360a430:types.target,0x3617ea0:types.interaction,0x36157d0:types.explosion,0x3649670:types.component,0x3630b80:types.explosionTask,0x362dd30:types.destructionVulgusPost};
  if(classes[r])return()=>classes[r];
  switch(r){
   case 0x6fa9d40:return p=>o.worldFor?o.worldFor(p,{world,otherWorld,target,steal}):o.foreignWorld&&p.equals(target)||o.foreignStealWorld&&p.equals(steal)?otherWorld:world;
   case 0x6fc5960:return()=>o.mode??0;
   case 0x4472620:return(t,p)=>{assert(t.equals(task));if(o.extra){if(p.equals(o.extra[0]))return o.extra[1];if(p.equals(o.extra[1]))return o.extra[0];}return p.equals(destruction)?steal:p.equals(steal)&&!o.asymmetric?destruction:ptr(0);};
   case 0x43fdef0:return p=>{assert(p.equals(target.add(0x398)));return target.add(0x7fc).readU8()?target.add(0x7f8).readS32():-1;};
   case 0x441f8a0:return p=>{assert(p.equals(target.add(0x398)));return target.add(0x850).readS32();};
   default:if(o.extraNative)return o.extraNative(r,ret,args);throw Error('Unexpected native function '+r.toString(16));
  }
 });
 env.LauncherEntrySignatures.outpostExplosionMarkerVerified=o.explosionGate===undefined?true:o.explosionGate;
 env.LauncherEntrySignatures.outpostCachedMarkerVerified=!!o.cachedMarker;
 if(o.setup)o.setup({m,type,types,task,target,world,otherWorld,destruction,steal},env);
 if(o.gate===null)delete env.LauncherEntrySignatures;else if(o.gate!==undefined)env.LauncherEntrySignatures.characterExtrasVerified=o.gate;
 vm.runInNewContext(source,env,{timeout:1000});
 function run(){
  assert(!hooks.has(0x448d76a),'The withdrawn Explosion registration point must not install any listener');
  assert(hooks.has(0x4471eb0)&&hooks.has(0x44705e0)&&hooks.has(0x4454440),'Expected Steal and VulgusPost hooks');
  assert.equal(hooks.has(0x448d630),o.explosionGate!==false&&o.explosionGate!==null&&o.explosionGate!==1);
  const c=m.enter(o.notify?0x44705e0:0x4471eb0,o.notify?[task,o.wrongNotifyTarget?otherTarget:target]:[task]);m.leave(c);
  assert.equal(task.add(0x460).readU8(),beforeState,'A marker repair must not complete the task');
  return {value:o.base?target.add(0x7fc).readU8()?target.add(0x7f8).readS32():-1:target.add(0x850).readS32(),events};
 }
 return {run,hooks,events,m,target,task};
}
if(process.argv.includes('--cache-counterexample')){
 const f=cachedMarkerFixture(),r=f.run();console.log(JSON.stringify(r));
 assert.equal(r.key,'Key_UI_MissionTask_TargetMarker_3','A restored native index must update the already cached marker key');process.exit(0);
}
if(process.argv.includes('--late-owner-counterexample')){
 const options={noOwner:true},f=cachedMarkerFixture(options);f.bind();f.repair();options.noOwner=false;f.bind();
 const key=f.state.label.add(0x300).readPointer().readUtf16String();
 console.log(JSON.stringify({key,index:f.state.target.add(0x850).readS32(),native_setters:f.state.setCalls,original_bridge_callbacks_executed:true,native_calls_substituted:true,game_started:false}));
 assert.equal(key,'Key_UI_MissionTask_TargetMarker_3','A later authenticated same-actor binding must synchronize the current native marker key');process.exit(0);
}
if(process.argv.includes('--retired-hook-counterexample')){
 const r=explosionFixture().run();
 console.log(JSON.stringify({scope:'Actual module installation and entry-hook repair',actual_index:r.value,
  entry_listener_installed:r.hooks.has(0x448d630),retired_listener_installed:r.hooks.has(0x448d76a),native_calls_substituted:true,game_started:false}));
 assert(!r.hooks.has(0x448d76a),'The withdrawn Explosion registration point must not install any listener');
 assert(r.hooks.has(0x448d630),'Safe function-entry Explosion listener must be installed');
 assert.equal(r.value,1,'Entry-hook repair must restore existing target list index');
 process.exit(0);
}
let cases=0;
for(const o of [{},{base:true},{notify:true},{base:true,notify:true}]){const r=fixture(o).run();assert.equal(r.value,2);assert.equal(r.events.filter(e=>e.event==='native_outpost_marker_index_restored').length,1);cases++;}
for(const o of [{wrongTask:true},{wrongSteal:true},{unknownClass:true},{unknownOverride:true},{destroyedTarget:true},{foreignWorld:true},{foreignStealWorld:true},
 {mode:1},{mode:2},{mode:3},{missingSteal:true},{emptyPair:true},{badHash:true},{mismatchedIndex:true},{asymmetric:true},{index:-1},{index:3},
 {conflictingTarget:true},{notify:true,wrongNotifyTarget:true}]){
 const r=fixture(o).run();assert.equal(r.value,-1,JSON.stringify(o));assert(!r.events.some(e=>e.event==='native_outpost_marker_index_restored'));cases++;
}
for(const o of [{alreadySet:true},{base:true,alreadySet:true}]){const r=fixture(o).run();assert.equal(r.value,5);assert(!r.events.some(e=>e.event==='native_outpost_marker_index_restored'));cases++;}
for(const gate of [false,null,1]){assert.throws(()=>fixture({gate}),/not verified/);cases++;}
{const f=fixture({badSignature:true});assert.equal(f.hooks.size,0);assert(f.events.some(e=>e.event==='native_outpost_marker_error'));cases++;}
for(const explosionGate of [false,null,1]){const r=fixture({explosionGate}).run();assert.equal(r.value,2,'Unverified new repair must preserve the existing Steal repair');cases++;}

function explosionFixture(o={}){
 const m=memory(),{base,ptr,object,alloc,array,cells,hooks,events}=m;
 function type(){const c=object(),chain=alloc(8);c.add(0x30).writePointer(chain);c.add(0x38).writeS32(0);chain.writePointer(c.add(0x30));return c;}
 const classes={};for(const r of [0x363c930,0x3602f60,0x3605220,0x360a430,0x3617ea0,0x36157d0,0x3649670,0x3630b80,0x362dd30])classes[r]=type();
 const foreign=type(),task=object(),component=object(),target=object(),other=object(),world=object(),otherWorld=object();
 task.add(0x10).writePointer(o.wrongTask?foreign:classes[0x3630b80]);
 component.add(0x10).writePointer(o.wrongComponent?foreign:classes[0x3649670]);
 target.add(0x10).writePointer(o.wrongTarget?classes[0x3617ea0]:classes[0x36157d0]);
 task.add(0xa00).writePointer(o.unbound?ptr(0):component);component.add(0x98).writePointer(task);
 task.add(0x108).writeU8(o.role??3);task.add(0x460).writeU8(2);
 target.add(0x4b8).writeS32(o.initial??-1);target.add(0x850).writeS32(67);target.add(0x7f8).writeS32(83);
 let list=o.missing?[]:o.duplicate?[target,other,target]:o.position===0?[target,other]:[other,target];
 array(component.add(0x188),list);
 if(o.badCount)component.add(0x190).writeS32(4097);
 if(o.badCapacity)component.add(0x194).writeS32(0);
 if(o.nullData)component.add(0x188).writePointer(ptr(0));
 if(o.destroyed)target.add(8).writeU32(0x20000000);
 if(o.staleEntry)m.entry(target).writePointer(other);
 if(o.entryFlags)m.entry(target).add(8).writeU32(0x20000000);
 if(o.zeroSerial)m.entry(target).add(16).writeU32(0);
 const nativeCalls=[];let changed=false;
 const env=m.context(r=>{
  if(classes[r])return()=>{nativeCalls.push(r);return classes[r];};
  if(r===0x6fa9d40)return p=>{
   if(!changed&&o.changedSerial){m.entry(target).add(16).writeU32(99999);changed=true;}
   return o.foreignWorld&&p.equals(target)?otherWorld:world;
  };
  if(r===0x6fc5960)return()=>o.mode??0;
  if([0x4472620,0x43fdef0,0x441f8a0].includes(r))return()=>{throw Error('Explosion repair must not call Steal schedule/getters');};
  throw Error('Unexpected native '+r.toString(16));
 });
 env.LauncherEntrySignatures.outpostExplosionMarkerVerified=o.gate===undefined?true:o.gate;
 const readCode=m.P.prototype.readByteArray;
 m.P.prototype.readByteArray=function(n){const bytes=readCode.call(this,n);if(o.badSignature&&this.n===base.n+0x448d630){new Uint8Array(bytes)[0]^=1;}return bytes;};
 const attach=env.Interceptor.attach;
 env.Interceptor.attach=(p,h)=>{if(o.attachFailure&&p.equals(base.add(0x448d630)))throw Error('Injected optional hook installation failure');return attach(p,h);};
 vm.runInNewContext(source,env,{timeout:1000});
 function run(){
  // Reproduce only the PE-confirmed registration branch before our hook:
  // new members receive Num and are appended; existing members skip the write.
  if(o.fresh){assert(!list.includes(target));target.add(0x4b8).writeS32(list.length);list=[...list,target];array(component.add(0x188),list);}
  assert(!hooks.has(0x448d76a),'The withdrawn Explosion registration point must not install any listener');
  const before=new Map(cells),h=hooks.get(0x448d630);
  if(h){const frame={};h.onEnter.call(frame,[component,target]);h.onLeave.call(frame);}
  const differences=[...cells].filter(([k,v])=>before.get(k)!==v).map(([k])=>k);
  assert(differences.every(k=>k===target.n+0x4b8||(o.changedSerial&&k===m.entry(target).n+16)), 'Only the native display ordinal may change');
  assert.equal(task.add(0x460).readU8(),2);assert.equal(target.add(0x850).readS32(),67);assert.equal(target.add(0x7f8).readS32(),83);
  return {value:target.add(0x4b8).readS32(),key:'key_ui_missiontask_targetmarker_'+(target.add(0x4b8).readS32()+1),events,hooks,nativeCalls};
 }
 return {run};
}
for(const o of [{},{position:0},{zeroSerial:true}]){
 const r=explosionFixture(o).run();assert(!r.hooks.has(0x448d76a));assert(r.hooks.has(0x448d630));
 assert.equal(r.value,o.position===0?0:1);
 assert.equal(r.events.filter(e=>e.event==='native_outpost_explosion_marker_index_restored').length,1);cases++;
}
for(const o of [{wrongTask:true},{wrongComponent:true},{wrongTarget:true},{unbound:true},{role:2},{foreignWorld:true},{mode:1},{mode:2},{mode:3},
 {missing:true},{duplicate:true},{badCount:true},{badCapacity:true},{nullData:true},{destroyed:true},{staleEntry:true},{entryFlags:true},{changedSerial:true},
 {initial:-2},{initial:0},{initial:4},{missing:true,fresh:true}]){
 const r=explosionFixture(o).run();assert.equal(r.value,o.fresh?0:o.initial??-1,JSON.stringify(o));assert(!r.events.some(e=>e.event==='native_outpost_explosion_marker_index_restored'));cases++;
}
for(const gate of [false,null,1]){const r=explosionFixture({gate}).run();assert.equal(r.value,-1);assert(!r.hooks.has(0x448d76a));assert(!r.hooks.has(0x448d630));assert(!r.nativeCalls.some(r=>[0x36157d0,0x3649670,0x3630b80].includes(r)));cases++;}
{const r=explosionFixture({badSignature:true}).run();assert.equal(r.value,-1);assert.deepEqual([...r.hooks.keys()],[0x4471eb0,0x44705e0,0x4454440]);assert(r.events.some(e=>e.event==='native_outpost_explosion_marker_unavailable'));cases++;}
{const r=explosionFixture({attachFailure:true}).run();assert.equal(r.value,-1);assert.deepEqual([...r.hooks.keys()],[0x4471eb0,0x44705e0,0x4454440]);assert(r.events.some(e=>e.event==='native_outpost_explosion_marker_unavailable'));cases++;}

function vulgusPostFixture(o={}){
 const m=memory(o),{base,ptr,object,alloc,array,hooks,events}=m;
 function type(parent){const c=object(),chain=alloc(24),depth=parent?1:0;c.add(0x30).writePointer(chain);c.add(0x38).writeS32(depth);if(parent)chain.writePointer(parent.add(0x30));chain.add(depth*8).writePointer(c.add(0x30));return c;}
 const types={task:type(),destruction:type(),steal:type(),target:type(),explosion:type(),component:type(),explosionTask:type(),destructionVulgusPost:type()};
 types.interaction=type(types.target);types.foreign=type();
 const task=object(),world=object(),otherWorld=object();
 const targets=[object(),object(),object()];
 task.add(0x10).writePointer(o.wrongTask?types.foreign:types.destructionVulgusPost);
 task.add(0x108).writeU8(o.role??3);
 array(task.add(0xa18),targets);
 for(const t of targets){
  t.add(0x10).writePointer(types.interaction);
  const vtable=alloc(32);t.add(0x398).writePointer(vtable);
  vtable.add(0x10).writePointer(base.add(o.unknownOverride?0x4414140:0x441f8a0));
  t.add(0x850).writeS32(o.alreadySet?4:-1);
 }
 const env=m.context(r=>{
  const classes={0x363c930:types.task,0x3602f60:types.destruction,0x3605220:types.steal,0x360a430:types.target,0x3617ea0:types.interaction,0x36157d0:types.explosion,0x3649670:types.component,0x3630b80:types.explosionTask,0x362dd30:types.destructionVulgusPost};
  if(classes[r])return()=>classes[r];
  if(r===0x6fa9d40)return p=>o.foreignWorld&&p.equals(targets[0])?otherWorld:world;
  if(r===0x6fc5960)return()=>o.mode??0;
  if(r===0x441f8a0)return p=>{for(const t of targets)if(p.equals(t.add(0x398)))return t.add(0x850).readS32();throw Error('Unknown getter target');};
  if(r===0x43fdef0)return p=>-1;
  if(r===0x4472620)return()=>ptr(0);
  throw Error('Unexpected native '+r.toString(16));
 });
 env.LauncherEntrySignatures.outpostCachedMarkerVerified=false;
 vm.runInNewContext(source,env,{timeout:1000});
 const h=hooks.get(0x4454440);assert(h,'VulgusPost BeginPlay hook must be attached');
 const f={};h.onEnter.call(f,[task]);h.onLeave.call(f);
 return {values:targets.map(t=>t.add(0x850).readS32()),events};
}
{
 const r=vulgusPostFixture();
 assert.deepEqual(r.values,[0,1,2]);
 assert.equal(r.events.filter(e=>e.event==='native_outpost_marker_index_restored').length,3);cases++;
}
for(const o of [{wrongTask:true},{role:2},{mode:2},{alreadySet:true},{unknownOverride:true}]){
 const r=vulgusPostFixture(o);
 assert.deepEqual(r.values,o.alreadySet?[4,4,4]:[-1,-1,-1],JSON.stringify(o));
 assert(!r.events.some(e=>e.event==='native_outpost_marker_index_restored'));cases++;
}
{
 const r=vulgusPostFixture({foreignWorld:true});
 assert.deepEqual(r.values,[-1,1,2]);
 assert.equal(r.events.filter(e=>e.event==='native_outpost_marker_index_restored').length,2);cases++;
}

function cachedMarkerFixture(options={}){
 const o={cachedMarker:true,explosionGate:false,notify:true,...options};let state;
 function putString(at,text,owned=false){const data=state.m.text(text);at.writePointer(data);at.add(8).writeS32(text.length+1);at.add(12).writeS32(text.length+1);if(owned)state.buffers.add(data.n);}
 function readString(at){return at.readPointer().readUtf16String(at.add(8).readS32()-1);}
 o.setup=(c,env)=>{
  const {m,type,types}=c,widget=m.object(),label=m.object(),pc=m.object(),component=m.object(),account=m.object(),settings=m.object();
  const goal=type(),text=type();widget.add(0x10).writePointer(options.wrongWidget?types.foreign:goal);label.add(0x10).writePointer(options.wrongLabel?types.foreign:text);
  pc.add(0x10).writePointer(types.foreign);component.add(0x10).writePointer(types.foreign);account.add(0x10).writePointer(types.foreign);settings.add(0x10).writePointer(types.foreign);
  widget.add(0x738).writePointer(label);pc.add(0x108).writeU8(3);pc.add(0x830).writePointer(component);m.cells.set(account.n+0x28,options.wrongAccount?'2':'9007199254740993');
  m.strings.set(m.base.n+0x9368e68,'%s_%d');
  state={...c,widget,label,pc,component,account,settings,goal,text,currentWorld:c.world,buffers:new Set(),setCalls:0,frees:0,invalidFrees:0,originalSets:0};
  if(options.zeroSerial)for(const v of [widget,label,pc,component,account,c.world,c.target])m.entry(v).add(16).writeU32(0);
  if(options.cachedGate===false)env.LauncherEntrySignatures.outpostCachedMarkerVerified=false;
  if(options.sendThrows)env.send=()=>{throw Error('Observation unavailable');};
  if(options.allocFailure){const alloc=env.Memory.alloc;let n=0;env.Memory.alloc=size=>{if(++n===2)throw Error('Owned allocation failed');return alloc(size);};}
  if(options.cachedAttachFailure){const attach=env.Interceptor.attach;env.Interceptor.attach=(p,h)=>{if(p.equals(m.base.add(0x4c13e60)))throw Error('New hook unavailable');return attach(p,h);};}
 };
 o.worldFor=(p,c)=>state&&p.equals(state.pc)?state.currentWorld:o.foreignWorld&&p.equals(c.target)?c.otherWorld:c.world;
 o.extraNative=r=>{
  const st=()=>state;
  if(r===0x39d29a0)return()=>st().goal;
  if(r===0x36df9e0)return()=>st().text;
  if(r===0x4bbb950)return()=>options.noOwner?state.m.ptr(0):state.pc;
  if(r===0x45771a0)return()=>state.account;
  if(r===0x3cd1ca0)return()=>state.settings;
  if(r===0x53d9f40)return(zero,index)=>{assert(zero.isNull());const m=state.m,chunks=m.base.add(0xba26300).readPointer(),entry=chunks.add((index>>>16)*8).readPointer().add((index&65535)*24);const serial=options.serialFailure?0:70000+index;entry.add(16).writeU32(serial);return serial;};
  if(r===0x51f7610)return(name,out)=>{assert(name.equals(state.settings.add(0x12a8)));putString(out,'Key_UI_MissionTask_TargetMarker',true);return out;};
  if(r===0x5085cb0)return(out,format,prefix,index)=>{assert(format.equals(state.m.base.add(0x9368e68)));putString(out,prefix.readUtf16String()+'_'+index,true);if(options.inFormat)options.inFormat(state);return out;};
  if(r===0x4e7beb0)return(label,key,fallback)=>{assert(label.equals(state.label));assert.equal(fallback,0);state.setCalls++;putString(label.add(0x300),readString(key));if(options.setterReentry)state.bind();};
  if(r===0x1148ba0)return value=>{const data=value.readPointer();if(!data.isNull()){if(!state.buffers.delete(data.n)){state.invalidFrees++;throw Error('Unowned or repeated native free');}state.m.strings.delete(data.n);state.frees++;}};
  throw Error('Unexpected cached native helper '+r.toString(16));
 };
 const f=fixture(o);state.f=f;
 function bind(nextTarget=f.target){
  const h=f.hooks.get(0x4c13e60),frame={threadId:7};if(h)h.onEnter.call(frame,[state.widget,nextTarget]);
  // 4b295a5 skips rebuilding the label for an already-bound same actor.
  const index=f.target.add(12).readS32(),serial=f.m.entry(f.target).add(16).readU32();
  if(nextTarget.equals(f.target)&&(state.widget.add(0x720).readS32()!==index||state.widget.add(0x724).readU32()!==serial)){
   state.widget.add(0x720).writeS32(index);state.widget.add(0x724).writeU32(serial);
   putString(state.label.add(0x300),'Key_UI_MissionTask_TargetMarker_'+(o.base?(f.target.add(0x7fc).readU8()?f.target.add(0x7f8).readS32():-1)+1:f.target.add(0x850).readS32()+1));state.originalSets++;
  }
  if(h)h.onLeave.call(frame);
 }
 state.bind=bind;
 function repair(){const c=f.m.enter(0x44705e0,[f.task,f.target]);f.m.leave(c);}
 function run(){
  if(options.repairFirst){repair();bind();}
  else{bind();if(options.beforeRepair)options.beforeRepair(state);repair();}
  if(options.repeatBind)bind();
  return {key:readString(state.label.add(0x300)),index:o.base?f.target.add(0x7f8).readS32():f.target.add(0x850).readS32(),originalSets:state.originalSets,
   extraNativeSetters:state.setCalls,ownedNativeBuffersRemaining:state.buffers.size,nativeBufferFrees:state.frees,
   original_bridge_callbacks_executed:true,conditional_native_order:'HUD bind before or after paired-task repair; native task-to-focus scheduling is not asserted',
   native_calls_substituted:true,native_UMG_or_FText_executed:false,game_started:false};
 }
 return {run,state,repair,bind};
}
for(const options of [{},{base:true},{repairFirst:true},{zeroSerial:true},{setterReentry:true},{repeatBind:true}]){
 const f=cachedMarkerFixture(options),r=f.run();assert.equal(r.key,'Key_UI_MissionTask_TargetMarker_3',JSON.stringify(options));
 assert.equal(r.extraNativeSetters,options.repairFirst?0:1);assert.equal(r.originalSets,1);assert.equal(r.ownedNativeBuffersRemaining,0);assert.equal(f.state.invalidFrees,0);cases++;
}
for(const options of [{wrongWidget:true},{wrongLabel:true},{wrongAccount:true},{noOwner:true},{unknownClass:true},{unknownOverride:true},{zeroSerial:true,serialFailure:true},{cachedGate:false},{cachedAttachFailure:true},
 {beforeRepair:s=>s.m.entry(s.widget).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.label).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.target).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.pc).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.component).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.account).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.entry(s.world).add(16).writeU32(77777)},
 {beforeRepair:s=>s.m.cells.set(s.account.n+0x28,'2')},
 {beforeRepair:s=>s.currentWorld=s.otherWorld},
 {beforeRepair:s=>s.widget.add(0x738).writePointer(s.m.object())},
 {beforeRepair:s=>s.widget.add(0x720).writeS32(9999)},
 {inFormat:s=>s.currentWorld=s.otherWorld},
 {inFormat:s=>s.m.entry(s.label).add(16).writeU32(99991)},
 {beforeRepair:s=>{const read=s.m.P.prototype.readU32;s.m.P.prototype.readU32=function(){if(this.n===s.widget.n+8)throw Error('Widget observation unavailable');return read.call(this);};}},
 {allocFailure:true}]){
 const f=cachedMarkerFixture(options),r=f.run();assert.equal(r.extraNativeSetters,0,JSON.stringify(options));assert.equal(r.ownedNativeBuffersRemaining,0);assert.equal(f.state.invalidFrees,0);cases++;
}
{
 const f=cachedMarkerFixture({alreadySet:true}),r=f.run();assert.equal(r.key,'Key_UI_MissionTask_TargetMarker_6');assert.equal(r.extraNativeSetters,0);cases++;
}
{
 const f=cachedMarkerFixture({sendThrows:true}),r=f.run();assert.equal(r.key,'Key_UI_MissionTask_TargetMarker_3');assert.equal(r.extraNativeSetters,1);cases++;
}
{
 const f=cachedMarkerFixture();f.bind();const s=f.state,key='Key_UI_MissionTask_TargetMarker_3',p=s.m.text(key);s.label.add(0x300).writePointer(p);s.label.add(0x308).writeS32(key.length+1);s.label.add(0x30c).writeS32(key.length+1);
 f.repair();assert.equal(s.setCalls,0,'An already correct localized key needs no extra native setter');assert.equal(s.buffers.size,0);cases++;
}
for(const invalid of ['null','foreign']){
 const f=cachedMarkerFixture();f.bind();f.bind(invalid==='null'?f.state.m.ptr(0):f.state.m.object());f.repair();
 assert.equal(f.state.setCalls,1,'Native no-op target calls must preserve the still-valid binding');assert.equal(f.state.buffers.size,0);cases++;
}
{
 const options={noOwner:true},f=cachedMarkerFixture(options);f.bind();f.repair();options.noOwner=false;f.bind();
 assert.equal(f.state.setCalls,1);assert.equal(f.state.label.add(0x300).readPointer().readUtf16String(),'Key_UI_MissionTask_TargetMarker_3');assert.equal(f.state.buffers.size,0);cases++;
}
for(const fault of ['world','account','label']){
 const options={noOwner:true},f=cachedMarkerFixture(options);f.bind();f.repair();options.noOwner=false;
 if(fault==='world')f.state.currentWorld=f.state.otherWorld;
 if(fault==='account')f.state.m.cells.set(f.state.account.n+0x28,'2');
 if(fault==='label')f.state.label.add(0x10).writePointer(f.state.types.foreign);
 f.bind();assert.equal(f.state.setCalls,0,'A late but unauthenticated binding cannot change text: '+fault);cases++;
}

console.log(JSON.stringify({passed:true,cases,scope:'Actual bridge callbacks; PE-confirmed registration/register ABI and paired task models',game_started:false,native_calls_substituted:true,native_UMG_or_localization_executed:false,mission_or_SQL_completion_simulated:false}));
