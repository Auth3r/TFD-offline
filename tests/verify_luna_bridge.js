// Executes the actual bridge's lifecycle callbacks; native engine effects are substituted.
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const {memory}=require('./frida_memory.js');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../../source/backend/tools/launcher_luna_bridge.js'),'utf8');
function fixture(o={}){
 const m=memory(o),{base,ptr,object,alloc,array,entry,cells,hooks,events,calls}=m,names=new Map();let nameId=1;
 const world=object(),otherWorld=object(),owner=object(),pc=object(),service=object(),account=object(),ability=object(),klass=object(),asset=object(),particle=object();
 const iface=ability.add(0x50),ifaceVtable=alloc(0x300),timers=alloc(),gameInstance=object();
 const setName=(at,name)=>{const id=nameId++;cells.set(at.n,id);names.set(id,name);return id;};
 ability.add(0x10).writePointer(klass);setName(klass.add(0x18),o.skill||'Skill_Luna_Rune01_Active02_C');
 setName(asset.add(0x18),o.asset||'NS_Luna_Rune01_AOE');
 const keyAt=alloc(8),keyId=setName(keyAt,o.key||'Damage');
 iface.writePointer(ifaceVtable);ifaceVtable.add(0x258).writePointer(base.add(o.wrongRemove?0x46a6600:0x46a65f0));
 pc.add(0x108).writeU8(o.role??3);pc.add(0x298).writePointer(o.foreignPawn?otherWorld:owner);pc.add(0x830).writePointer(service);
 cells.set(account.n+0x28,o.foreignUid?9007199254740992n:9007199254740993n);
 world.add(0x1c0).writePointer(o.worldTimers?ptr(0):gameInstance);world.add(0x410).writePointer(o.noTimers?ptr(0):timers);gameInstance.add(0xf0).writePointer(o.noTimers?ptr(0):timers);
 ability.add(0x1b2).writeU8(o.inactiveAbility?0:1);if(o.deadAbility)ability.add(8).writeU32(0x20000000);
 particle.writePointer(base.add(o.wrongVtable?0x90deac0:0x90deab8));particle.add(0x5a0).writeU8(o.pool??0);particle.add(0x92).writeU8(o.inactiveParticle?0:4);
 particle.add(0x568).writePointer(o.noController?ptr(0):alloc());particle.add(0x5d4).writeU32(o.badState?0x80:0);particle.add(0x598).writeU32(0x20);
 const cfg=alloc(0x100);cfg.add(0x10).writePointer(asset);cfg.add(0x18).writeFloat(o.delay??0);cfg.add(0x80).writeU8(o.notWithAbility?0:1);cfg.add(0x81).writeU8(o.immediate?1:0);cfg.add(0x83).writeU8(o.cfgPooled?1:0);
 const outerOut=alloc(16),innerOut=alloc(16);array(outerOut,[particle]);array(innerOut,[particle]);
 const cleanup=alloc(16),rows=alloc(12);cleanup.writePointer(rows);cleanup.add(8).writeS32(1);cleanup.add(12).writeS32(1);
 rows.writeU8(o.wrongKind?2:1);rows.add(1).writeU8(o.force?1:0);rows.add(4).writeS32(particle.add(12).readS32());rows.add(8).writeU32(entry(particle).add(16).readU32());
 const env=m.context((r,ret,args)=>{
  switch(r){
   case 0x50f0b50:return(at,out)=>{const name=names.get(Number(cells.get(at.n)))||'';out.writePointer(m.text(name));out.add(8).writeS32(name.length+1);out.add(12).writeS32(name.length+1);return out;};
   case 0x1125360:return out=>{calls.push({kind:'string_destructor',struct:out.n});};
   case 0x52d3380:return(nil,index)=>{assert(nil.isNull());const serial=999+index;m.entry(ability).add(16).writeU32(serial);return serial;};
   case 0x3ab09a0:return p=>{assert(p.equals(iface));return owner;};
   case 0x1372150:return p=>p.equals(particle)&&o.foreignWorld?otherWorld:world;
   case 0x6ea33b0:return()=>world;
   case 0x7a1a800:return()=>o.noPlayer?ptr(0):pc;
   case 0x44c0f20:return()=>account;
   case 0x6ebefd0:return()=>o.mode??0;
   case 0x46a65f0:return(p,fx)=>{assert(p.equals(iface)&&fx.equals(particle));if(o.removeError)throw Error('native cleanup observation failed');calls.push({kind:'remove_aoe'});};
   case 0x79735b0:return(t,fx)=>{assert(t.equals(timers)&&fx.equals(particle));calls.push({kind:'clear_timers'});};
   default:throw Error('Unexpected native function '+r.toString(16));
  }
 });
 if(o.gate===null)delete env.LauncherEntrySignatures;else if(o.gate!==undefined)env.LauncherEntrySignatures.characterExtrasVerified=o.gate;
 vm.runInNewContext(source,env,{timeout:1000});
 function run(){
  assert.deepEqual([...hooks.keys()],[0x3ad41e0,0x3ad75e0,0x3ab1480,0x3ad8b60]);
  if(o.zeroAbilitySerial)entry(ability).add(16).writeU32(0);
  const outer=m.enter(0x3ad41e0,[iface,outerOut,ptr(0),ptr(keyId)]);
  const inner=m.enter(0x3ad75e0,[iface,innerOut,ptr(0),ptr(0),cfg],o.spawnOtherThread?8:7);m.leave(inner);m.leave(outer);
  if(o.recycleParticle)entry(particle).add(16).writeU32(123456);
  const end=m.enter(0x3ab1480,[ability,ptr(o.cancelled?1:0)]);
  let nested=null;if(o.invalidNestedEnd)nested=m.enter(0x3ab1480,[ability,ptr(1)]);
  const clear=m.enter(0x3ad8b60,[iface,cleanup,ptr(1)],o.cleanupOtherThread?8:7);m.leave(clear);
  if(nested)m.leave(nested);m.leave(end);
  return {changed:rows.readU8()===0,autoDestroy:particle.add(0x598).readU32(),calls:calls.filter(c=>c.kind!=='string_destructor'),events};
 }
 return {run,hooks,events};
}
let cases=0;
const good=[{}, {zeroAbilitySerial:true},{worldTimers:true},
 ...['02','03','04'].map(n=>({skill:'Skill_Luna_Rune01_Active'+n+'_C',asset:'NS_Luna_Rune01_Skill'+n+'_AOE_Ring'})),
 ...['01','02','03','04'].map(n=>({skill:'Skill_Ultimate_Luna_Rune06_Active'+n+'_C',key:'DebuffArea',asset:n==='04'?'NS_UltimateLuna_Rune06_CharmAOE':'NS_UltimateLuna_Rune06_SE_Debuff'}))];
for(const o of good){const r=fixture(o).run();assert(r.changed,JSON.stringify(o));assert.equal(r.autoDestroy,0x21);assert.deepEqual(r.calls,[{kind:'remove_aoe'},{kind:'clear_timers'}]);assert.equal(r.events.filter(e=>e.phase==='finite_wave_handoff').length,1);cases++;}
for(const o of [{skill:'Skill_Luna_Rune01_Active01_C'},{key:'StrengthendDamage'},{asset:'NS_Luna_Rune01_AOE_Full'},
 {skill:'Skill_Ultimate_Luna_Rune06_Active04_C',key:'DebuffArea',asset:'NS_UltimateLuna_Rune06_CharmAOE_Start'},
 {cancelled:true},{inactiveAbility:true},{deadAbility:true},{foreignUid:true},{foreignPawn:true},{role:2},{mode:1},{mode:2},{mode:3},{noPlayer:true},
 {delay:0.1},{immediate:true},{cfgPooled:true},{notWithAbility:true},{pool:1},{force:true},{wrongKind:true},{wrongVtable:true},
 {inactiveParticle:true},{noController:true},{badState:true},{foreignWorld:true},{noTimers:true},{wrongRemove:true},{recycleParticle:true},
 {spawnOtherThread:true},{cleanupOtherThread:true},{invalidNestedEnd:true},{removeError:true}]){
 const r=fixture(o).run();assert(!r.changed,JSON.stringify(o));assert.equal(r.autoDestroy,0x20);assert(!r.events.some(e=>e.phase==='finite_wave_handoff'));cases++;
}
for(const gate of [false,null,1]){assert.throws(()=>fixture({gate}),/not verified/);cases++;}
{const f=fixture({badSignature:true});assert.equal(f.hooks.size,0);assert(f.events.some(e=>e.phase==='lifetime_bridge_error'));cases++;}
console.log(JSON.stringify({passed:true,cases,scope:'Actual Luna lifecycle JS, exact fixed target fields and names; native calls substituted',game_started:false,skills_or_maps_verified:false}));
