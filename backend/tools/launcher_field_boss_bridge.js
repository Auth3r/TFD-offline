// Target773919 /59784: authoritative schedule writes do not invoke RepNotify.
// Deliver the original omen notification and restore missed spawn readiness in
// this account's Standalone world. Native scheduling, spawning and combat remain
// responsible for the boss; no clock, quest or global game code is patched.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fieldBossBridgeVerified!==true)
  throw Error('773919 field-boss signatures were not verified before hooks');
 const base=Process.mainModule.base,pending=new Map();
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const playerOf=new NativeFunction(base.add(0x72cd890),'pointer',['pointer','int']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const mapOf=new NativeFunction(base.add(0x424cd00),'pointer',['pointer','pointer']);
 const omenClass=new NativeFunction(base.add(0x355e4c0),'pointer',[]);
 const notify=new NativeFunction(base.add(0x355e570),'void',['pointer','pointer','pointer']);
 function localMap(actor){
  if(actor.isNull()||(actor.add(8).readU32()&0x60000030)||actor.add(0x108).readU8()!==3)return;
  if(netMode(actor)!==0)return;
  const pc=playerOf(actor,0);if(pc.isNull()||pc.add(0x108).readU8()!==3)return;
  const comp=pc.add(0x830).readPointer();if(comp.isNull())return;
  const account=accountOf(comp);
  if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
  const out=Memory.alloc(4);out.writeS32(0);mapOf(out,actor);
  const map=out.readS32();if(![610002013,610003010].includes(map))return;
  return map;
 }
 function eligible(actor){
  const map=localMap(actor);if(!map)return;
  const cls=omenClass(),type=actor.add(0x10).readPointer();
  if(cls.isNull()||type.isNull())return;
  const depth=cls.add(0x38).readS32();if(depth<0||depth>128||type.add(0x38).readS32()<depth)return;
  const parents=type.add(0x30).readPointer();
  if(parents.isNull()||!parents.add(depth*8).readPointer().equals(cls.add(0x30)))return;
  return map;
 }
 for(const [before,after,state] of [[0x423bf48,0x423bf4f,1],[0x423c7b8,0x423c7bf,0]]){
  checkedHook(before,'c6 80 60 02 00 00 '+(state?'01':'00'),function(){try{
   pending.delete(this.threadId);
   const actor=this.context.rax,map=eligible(actor);if(!map)return;
   const old=actor.add(0x260).readU8();if(old>1||old===state)return;
   pending.set(this.threadId,{actor,map,state,index:actor.add(12).readS32()});
  }catch(e){send({event:'native_field_boss_error',phase:'omen_capture',error:String(e)});}});
  Interceptor.attach(base.add(after),function(){
   const p=pending.get(this.threadId);pending.delete(this.threadId);if(!p)return;
   try{
    if(!this.context.rax.equals(p.actor)||p.actor.add(12).readS32()!==p.index||
       p.actor.add(0x260).readU8()!==state||eligible(p.actor)!==p.map)return;
    // Original no-argument UHT wrapper uses only frame.Code (+20). A zero
    // code pointer is valid; it selects Started/Ended from the native flag.
    const frame=Memory.alloc(64);frame.writeByteArray(new Uint8Array(64));
    notify(p.actor,frame,ptr(0));
    send({event:'native_field_boss_omen_delivered',map_template_id:p.map,phase:state?'omen_started':'omen_ended'});
   }catch(e){send({event:'native_field_boss_error',phase:'omen_delivery',error:String(e)});}
  });
 }
 // AM1FieldEpicBossSpawner::Tick checks scheduler +29 (spawned) and
 // +30 (ready), calls 404fe60, then resets readiness. The original schedule
 // callback 4050cc0 refuses an already-running battle; initialization only
 // subscribes to future omen broadcasts. Both cases lose late-entry spawns.
 const worldOf=new NativeFunction(base.add(0x6ea33b0),'pointer',['pointer']);
 const gameStateOf=new NativeFunction(base.add(0x3cab7c0),'pointer',['pointer']);
 const battleActive=new NativeFunction(base.add(0x423b0c0),'bool',['pointer','pointer']);
 const scheduleRules=new NativeFunction(base.add(0x3d48f50),'pointer',[]);
 const completed=new Map();
 function alive(p){return !p.isNull()&&!(p.add(8).readU32()&0x60000030);}
 function schedulerActor(s){
  if(!alive(s)||!s.readPointer().equals(base.add(0x987d688)))return;
  const actor=s.add(0x20).readPointer();
  if(!alive(actor)||!actor.add(0x2a0).readPointer().equals(s))return;
  return actor;
 }
 function currentSchedule(actor){
  const world=worldOf(actor);if(!alive(world))return;
  const gs=gameStateOf(world);if(!alive(gs))return;
  const component=gs.add(0x3d8).readPointer();if(!alive(component))return;
  const manager=component.add(0x140).readPointer();if(!alive(manager))return;
  const schedule=manager.add(0x38).readPointer();if(!alive(schedule))return;
  return {gs,schedule};
 }
 function identity(actor,schedule){
  return actor.toString()+':'+actor.add(12).readU32()+':'+schedule.add(0x30).readS64();
 }
 function catchUp(s,supplied,phase){
  const actor=schedulerActor(s);if(!actor||s.add(0x29).readU8()||s.add(0x30).readU8())return;
  const map=localMap(actor);if(!map)return;
  const c=currentSchedule(actor);if(!c||(supplied&&!supplied.equals(c.schedule)))return;
  const schedule=c.schedule;
  if(schedule.add(0x28).readS32()<0||schedule.add(0x2c).readS32()!==654000001)return;
  const start=BigInt(schedule.add(0x30).readS64().toString());if(start<=0n)return;
  const key=identity(actor,schedule);if(completed.has(key))return;
  const active=battleActive(schedule,schedule.add(0x28));
  let now=BigInt(c.gs.add(0x3e0).readS64().toString());
  if(now<=0n)now=BigInt(Date.now())*10000n+621355968000000000n;
  const rules=scheduleRules();if(rules.isNull())return;
  const minutes=rules.add(0x14).readS32();if(minutes<0||minutes>60)return;
  if(!active&&!(now>=start-BigInt(minutes)*600000000n&&now<start))return;
  // Do not invoke a spawner manually. Its next native tick consumes this flag.
  s.add(0x30).writeU8(1);
  send({event:'native_field_boss_spawn_state',map_template_id:map,instance_id:654000001,
   phase,description:active?'active_window_catch_up':'omen_window_catch_up',
   summary:'schedule_index='+schedule.add(0x28).readS32()+'; start_ticks='+start});
 }
 function checkedHook(rva,signature,callbacks){
  const expected=signature.split(' ').map(v=>parseInt(v,16));
  const bytes=new Uint8Array(base.add(rva).readByteArray(expected.length));
  if(!expected.every((v,i)=>v===bytes[i]))throw Error('Field boss hook signature mismatch: '+rva.toString(16));
  Interceptor.attach(base.add(rva),callbacks);
 }
 checkedHook(0x4052240,'48 89 5c 24 10 48 89 6c 24 18 56 57 41 56 48 83',{
  onEnter(args){this.scheduler=args[0];},
  onLeave(){try{catchUp(this.scheduler,null,'scheduler_initialized');}
   catch(e){send({event:'native_field_boss_error',phase:'spawn_initialize',error:String(e)});}}
 });
 checkedHook(0x40523b0,'40 53 48 83 ec 20 80 79 29 00 48 8b c2 48 8b d9',{
  onEnter(args){this.scheduler=args[0];this.schedule=args[1];},
  onLeave(){try{catchUp(this.scheduler,this.schedule,'schedule_notification');}
   catch(e){send({event:'native_field_boss_error',phase:'spawn_notification',error:String(e)});}}
 });
 checkedHook(0x4051550,'4c 8b dc 55 56 41 56 49 8d ab d8 fe ff ff 48 81',{
  onEnter(args){try{
   const actor=args[0],s=actor.add(0x2a0).readPointer();
   if(!schedulerActor(s))return;
   const map=localMap(actor),c=map&&currentSchedule(actor);
   if(!c||c.schedule.add(0x2c).readS32()!==654000001)return;
   this.spawn={actor,map,key:identity(actor,c.schedule)};
  }catch(e){send({event:'native_field_boss_error',phase:'spawn_observe',error:String(e)});}},
  onLeave(result){const p=this.spawn;if(!p)return;try{
   const accepted=(result.toUInt32()&255)!==0,count=p.actor.add(0x288).readS32();
   if(accepted&&count>0){completed.set(p.key,true);if(completed.size>256)completed.delete(completed.keys().next().value);}
   send({event:accepted&&count>0?'native_field_boss_spawn_state':'native_field_boss_error',
    map_template_id:p.map,instance_id:654000001,phase:'native_spawn_result',
    result:accepted,count,description:'Native spawner result; actor visibility is not inferred.'});
  }catch(e){send({event:'native_field_boss_error',phase:'spawn_result',error:String(e)});}}
 });
 // Initialization may run before the local player/account exists. Recover on
 // the spawner's own game-thread tick, and retry failed native asset spawns at
 // most once per five seconds. The schedule and completed-window guards remain.
 const tickChecks=new Map();
 Interceptor.attach(base.add(0x4051330),{onEnter(args){try{
  const actor=args[0];if(!alive(actor))return;
  const id=actor.toString()+':'+actor.add(12).readU32(),now=Date.now();
  if(now-(tickChecks.get(id)||0)<5000)return;
  tickChecks.set(id,now);if(tickChecks.size>256)tickChecks.delete(tickChecks.keys().next().value);
  catchUp(actor.add(0x2a0).readPointer(),null,'spawner_tick_retry');
 }catch(e){send({event:'native_field_boss_error',phase:'tick_retry',error:String(e)});}}});
 send({event:'native_field_boss_bridge_ready'});
})();
