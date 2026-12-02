// Marker identity and lifecycle only. No mission success, reward or persistence is simulated.
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const {memory}=require('./frida_memory.js');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../../source/backend/tools/launcher_outpost_marker_bridge.js'),'utf8');
function fixture(o={}){
 const m=memory(o),{base,ptr,object,alloc,array,cells,hooks,events}=m;
 function type(parent){const c=object(),chain=alloc(24),depth=parent?1:0;c.add(0x30).writePointer(chain);c.add(0x38).writeS32(depth);if(parent)chain.writePointer(parent.add(0x30));chain.add(depth*8).writePointer(c.add(0x30));return c;}
 const types={task:type(),destruction:type(),steal:type(),target:type()};types.interaction=type(types.target);types.foreign=type();
 const task=object(),destruction=object(),steal=object(),target=object(),otherTarget=object(),world=object(),otherWorld=object();
 const isa=(p,c)=>p.add(0x10).writePointer(c);
 isa(task,o.wrongTask?types.foreign:types.task);isa(destruction,types.destruction);isa(steal,o.wrongSteal?types.foreign:types.steal);isa(target,o.unknownClass?types.foreign:o.base?types.target:types.interaction);
 const taskData=array(task.add(0x9f8),o.missingSteal?[destruction]:[destruction,steal]);
 array(task.add(0xa20),[alloc(),alloc(),alloc()]);task.add(0xa30).writePointer(alloc());task.add(0xa38).writeS32(o.emptyPair?0:2);task.add(0xa64).writeS32(0);task.add(0xa78).writeS32(o.badHash?3:4);
 destruction.add(0x738).writeS32(o.index??2);steal.add(0x738).writeS32(o.mismatchedIndex?1:o.index??2);
 array(destruction.add(0x758),[target]);
 const ifaceVtable=alloc(32);target.add(0x380).writePointer(ifaceVtable);ifaceVtable.add(0x10).writePointer(base.add(o.unknownOverride?0x4370500:o.base?0x435ca00:0x43704f0));
 target.add(0x838).writeS32(o.alreadySet?5:-1);target.add(0x7e0).writeS32(o.alreadySet?5:91);target.add(0x7e4).writeU8(o.alreadySet?1:0);
 task.add(0x460).writeU8(2);const beforeState=task.add(0x460).readU8();
 if(o.destroyedTarget)target.add(8).writeU32(0x20000000);
 if(o.conflictingTarget){const other=object(),mate=object();isa(other,types.destruction);isa(mate,types.steal);other.add(0x738).writeS32(1);mate.add(0x738).writeS32(1);array(other.add(0x758),[target]);array(task.add(0x9f8),[destruction,steal,other,mate]);o.extra=[other,mate];}
 const env=m.context((r,ret,args)=>{
  const classes={0x35ef110:types.task,0x35b6490:types.destruction,0x35b86f0:types.steal,0x35b8b70:types.target,0x35cb870:types.interaction};
  if(classes[r])return()=>classes[r];
  switch(r){
   case 0x6ea33b0:return p=>o.foreignWorld&&p.equals(target)||o.foreignStealWorld&&p.equals(steal)?otherWorld:world;
   case 0x6ebefd0:return()=>o.mode??0;
   case 0x43c4f20:return(t,p)=>{assert(t.equals(task));if(o.extra){if(p.equals(o.extra[0]))return o.extra[1];if(p.equals(o.extra[1]))return o.extra[0];}return p.equals(destruction)?steal:p.equals(steal)&&!o.asymmetric?destruction:ptr(0);};
   case 0x435ca00:return p=>{assert(p.equals(target.add(0x380)));return target.add(0x7e4).readU8()?target.add(0x7e0).readS32():-1;};
   case 0x43704f0:return p=>{assert(p.equals(target.add(0x380)));return target.add(0x838).readS32();};
   default:throw Error('Unexpected native function '+r.toString(16));
  }
 });
 if(o.gate===null)delete env.LauncherEntrySignatures;else if(o.gate!==undefined)env.LauncherEntrySignatures.characterExtrasVerified=o.gate;
 vm.runInNewContext(source,env,{timeout:1000});
 function run(){
  assert.deepEqual([...hooks.keys()],[0x43c47b0,0x43c2ee0]);
  const c=m.enter(o.notify?0x43c2ee0:0x43c47b0,o.notify?[task,o.wrongNotifyTarget?otherTarget:target]:[task]);m.leave(c);
  assert.equal(task.add(0x460).readU8(),beforeState,'A marker repair must not complete the task');
  return {value:o.base?target.add(0x7e4).readU8()?target.add(0x7e0).readS32():-1:target.add(0x838).readS32(),events};
 }
 return {run,hooks,events};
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
console.log(JSON.stringify({passed:true,cases,scope:'Actual marker bridge callbacks with paired task/target/world and native getter models',game_started:false,native_calls_substituted:true,mission_or_SQL_completion_simulated:false}));
