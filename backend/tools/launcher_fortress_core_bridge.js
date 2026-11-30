// Client a601a30d only. Hard-400 Fortress ends with Assassination 23 -> Move 24.
// Give that last task its native input interaction and a cooked Iron Heart
// visual. Its original success event, mission ID, rewards and SQL receipt stay
// on the normal scheduler path. No synthetic completion request or timer.
(() => {
 'use strict';
 const base=Process.mainModule.base, nil=ptr(0), records=new Map(), inputs=new Map();
 const native=(r,ret,args)=>new NativeFunction(base.add(r),ret,args);
 const netMode=native(0x6ebc350,'int',['pointer']);
 const playerOf=native(0x72cab00,'pointer',['pointer','int']);
 const accountOf=native(0x44bfc80,'pointer',['pointer']);
 const mapOf=native(0x424bbb0,'pointer',['pointer','pointer']);
 const missionOf=native(0x43899e0,'pointer',['pointer']);
 const missionId=native(0x42b25d0,'pointer',['pointer','pointer']);
 const worldOf=native(0x6ea0730,'pointer',['pointer']);
 function authority(task){const mode=netMode(task);return mode===0||(mode===2&&typeof LauncherMultiplayerRoom!=='undefined'&&LauncherMultiplayerRoom&&LauncherMultiplayerRoom.authority(worldOf(task)));}
 const serialFor=native(0x52d0a70,'uint32',['pointer','int']);
 const classType=native(0x1146f60,'pointer',[]);
 const actorType=native(0x1169650,'pointer',[]);
 const isChildOf=native(0x1146f30,'uint8',['pointer','pointer']);
 const loadObject=native(0x52db0d0,'pointer',['pointer','pointer','pointer','pointer','uint32','pointer']);
 const spawnDeferred=native(0x415a460,'pointer',['pointer','pointer','pointer','pointer','pointer','uint8','uint8']);
 const finishSpawning=native(0x6eb8980,'void',['pointer','pointer','uint8','pointer','uint8']);
 const actorHidden=native(0x6ebc010,'void',['pointer','uint8']);
 const actorCollision=native(0x6ebc040,'void',['pointer','uint8']);
 const sceneVisible=native(0x7136940,'void',['pointer','uint8','uint8']);
 const sceneHidden=native(0x7136bc0,'void',['pointer','uint8','uint8']);
 const capsuleSize=native(0x70ad240,'void',['pointer','float','float','uint8']);
 const destroyFunction=native(0x6eb6b40,'pointer',[]);
 const processEvent=native(0x52b8220,'void',['pointer','pointer','pointer']);
 const visualPath=Memory.allocUtf16String('/Game/VisualEffect_Cinematic/06_BluePrint/IronHeart/BP_new_IronHeart.BP_new_IronHeart_C');
 const moveVtable=base.add(0x9a085c8), missionVtable=base.add(0x995b740);
 function live(p){return !p.isNull()&&!(p.add(8).readU32()&0x60000000);}
 function objectEntry(index){
  if(index<0||index>=base.add(0xb89c294).readS32())return null;
  const chunks=base.add(0xb89c280).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();
  return chunk.isNull()?null:chunk.add((index&65535)*24);
 }
 function remember(p){
  if(!live(p))throw Error('Object is unavailable');
  const index=p.add(12).readS32(),entry=objectEntry(index);
  if(!entry||!entry.readPointer().equals(p))throw Error('Object identity mismatch');
  const serial=entry.add(16).readU32()||serialFor(p,index);
  if(!serial)throw Error('Object has no serial');
  return {p,index,serial};
 }
 function same(ref){
  if(!ref)return false;
  const entry=objectEntry(ref.index);
  return !!entry&&entry.add(16).readU32()===ref.serial&&
   !(entry.add(8).readU32()&0x30200000)&&entry.readPointer().equals(ref.p)&&live(ref.p);
 }
 function target(task){
  if(!live(task)||(task.add(8).readU32()&0x30)||!task.readPointer().equals(moveVtable)||task.add(0x668).readS32()!==24||
     task.add(0x108).readU8()!==3||!authority(task))return null;
  const pc=playerOf(task,0);if(!live(pc))return null;
  const service=pc.add(0x830).readPointer();if(!live(service))return null;
  const account=accountOf(service);
  if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  const out=Memory.alloc(4);out.writeS32(0);mapOf(out,task);
  if(out.readS32()!==610005009)return null;
  const mission=missionOf(task);
  if(!live(mission)||!mission.readPointer().equals(missionVtable)||mission.add(0x371).readU8())return null;
  const definition=mission.add(0x298).readPointer();if(!live(definition))return null;
  out.writeS32(0);missionId(definition,out);
  if(out.readS32()!==620530100)return null;
  const def=task.add(0x660).readPointer(),invoker=task.add(0x468).readPointer(),world=worldOf(task);
  if(!live(def)||!live(invoker)||!live(world)||def.add(0xa8).readS32()!==24)return null;
  return {mission,def,invoker,world};
 }
 function current(task){
  const r=records.get(task.toString());
  return r&&same(r.task)&&same(r.mission)&&same(r.world)&&same(r.def)&&same(r.invoker)?r:null;
 }
 function report(r,phase,error){
  if(r&&r.errors.has(phase))return;
  if(r)r.errors.add(phase);
  send({event:'native_fortress_core_error',mission_id:620530100,phase,error:String(error)});
 }
 function destroyVisual(r){
  const ref=r.visual;r.visual=null;
  if(!same(ref))return;
  actorHidden(ref.p,1);
  const fn=destroyFunction();if(!fn.isNull())processEvent(ref.p,fn,nil);
 }
 function restore(r){
  if(same(r.def))for(const [offset,before,after] of r.patch){
   const address=r.def.p.add(offset);if(address.readU8()===after)address.writeU8(before);
  }
  if(same(r.invoker))capsuleSize(r.invoker.p,r.radius,r.height,0);
 }
 function release(r,reason,worldEnding=false){
  records.delete(r.task.p.toString());
  try{restore(r);}catch(e){report(r,'restore',e);}
  try{if(!worldEnding)destroyVisual(r);}catch(e){report(r,'destroy',e);}
  send({event:'native_fortress_core_released',mission_id:620530100,reason});
 }
 function createVisual(r){
  if(records.get(r.task.p.toString())!==r||r.completed||!same(r.task)||
     ![1,2].includes(r.task.p.add(0x460).readU8()))return;
  if(same(r.visual))return;
  if(!same(r.task)||!same(r.world)||!same(r.invoker))throw Error('Core task unloaded');
  const cls=loadObject(classType(),nil,visualPath,nil,0,nil);
  if(!live(cls)||!isChildOf(cls,actorType()))throw Error('Cooked Iron Heart actor could not be loaded');
  // This client uses FTransform3f: quaternion, translation, scale, 16 bytes each.
  const transform=Memory.alloc(48);transform.writeByteArray(new Uint8Array(48));
  transform.add(12).writeFloat(1);
  const position=r.invoker.p.add(0x1d0),xyz=[0,4,8].map(n=>position.add(n).readFloat());
  if(!xyz.every(Number.isFinite)||Math.abs(xyz[0])>20000||Math.abs(xyz[1]+93460)>20000||
     Math.abs(xyz[2]+5260)>20000)throw Error('Unexpected final-task position');
  for(let i=0;i<3;i++){
   transform.add(16+i*4).writeFloat(xyz[i]+(i===2?80:0));
   transform.add(32+i*4).writeFloat(1);
  }
  // AlwaysSpawn, MultiplyWithRoot: native UE spawn/finish owns construction,
  // components and GC. The original mission task remains the input target.
  const core=spawnDeferred(r.world.p,cls,transform,r.task.p,nil,1,1);
  if(!live(core))throw Error('Iron Heart spawn failed');
  r.visual=remember(core);
  try{
   finishSpawning(core,transform,0,nil,1);
   actorCollision(core,0);actorHidden(core,0);
   const root=core.add(0x150).readPointer();
   if(!live(root))throw Error('Iron Heart has no scene root');
   sceneVisible(root,1,2);sceneHidden(root,0,2);
  }catch(e){destroyVisual(r);throw e;}
  send({event:'native_fortress_core_ready',mission_id:620530100,task_index:24,position:xyz});
 }
 function prepare(task,c){
  let r=current(task);
  if(r&&!r.completed)return r;
  const old=records.get(task.toString());if(old)release(old,'reactivated');
  r={task:remember(task),mission:remember(c.mission),world:remember(c.world),
   def:remember(c.def),invoker:remember(c.invoker),visual:null,accepted:false,completed:false,
   patch:[],radius:c.invoker.add(0x494).readFloat(),height:c.invoker.add(0x490).readFloat(),errors:new Set()};
  records.set(task.toString(),r);
  // Patch only the instantiated final task's definition, before native
  // activation can start it. Restore original values at deactivation/EndPlay.
  for(const [offset,value] of [[0x110,1],[0x111,0],[0x113,0]]){
   r.patch.push([offset,c.def.add(offset).readU8(),value]);c.def.add(offset).writeU8(value);
  }
  capsuleSize(c.invoker,160,180,0);
  return r;
 }
 Interceptor.attach(base.add(0x4386ca0),{
  onEnter(a){
   this.core=null;this.active=!!(a[1].toInt32()&255);
   try{
    const task=a[0];
    if(!this.active){this.core=current(task);return;}
    const c=target(task);if(!c)return;
    this.core=prepare(task,c);
   }catch(e){report(this.core,'activate',e);}
  },
  onLeave(){
   const r=this.core;if(!r)return;
   if(!this.active){release(r,'deactivated');return;}
   try{createVisual(r);}catch(e){report(r,'spawn',e);}
  }
 });
 // Input-complete invokes RequestStartTask only after the native mission
 // service accepts this interaction. Observing that call is the completion
 // permit; overlap, elapsed time and a server acknowledgement cannot grant it.
 Interceptor.attach(base.add(0x43886e0),{
  onEnter(a){
   this.input=null;
   try{
    const r=current(a[0]);if(!r||r.completed||r.accepted||a[0].add(0x460).readU8()!==1||!target(a[0]))return;
    createVisual(r);
    const frame={r,started:false},stack=inputs.get(this.threadId)||[];
    stack.push(frame);inputs.set(this.threadId,stack);this.input=frame;
   }catch(e){report(null,'input',e);}
  },
  onLeave(){
   const frame=this.input;if(!frame)return;
   const stack=inputs.get(this.threadId)||[],i=stack.lastIndexOf(frame);
   if(i>=0)stack.splice(i,1);if(!stack.length)inputs.delete(this.threadId);
   if(frame.started)send({event:'native_fortress_core_interacted',mission_id:620530100,task_index:24});
  }
 });
 Interceptor.attach(base.add(0x42e7290),{onEnter(a){
  try{
   const stack=inputs.get(this.threadId)||[],frame=stack[stack.length-1];
   if(frame&&a[1].equals(frame.r.task.p)&&same(frame.r.visual)&&current(a[1])===frame.r){
    frame.r.accepted=true;frame.started=true;
   }
  }catch(e){report(null,'start',e);}
 }});
 Interceptor.attach(base.add(0x3459a00),{
  onEnter(a){
   this.hold=false;this.out=null;
   try{
    if(!live(a[0])||!a[0].readPointer().equals(moveVtable)||a[0].add(0x668).readS32()!==24)return;
    const r=current(a[0]);
    if(!r&&!target(a[0]))return;
    this.out=a[1];this.hold=!r||!r.accepted;
   }catch(e){report(null,'result',e);}
  },
  onLeave(){if(this.hold&&this.out&&!this.out.isNull()&&this.out.readU8()===3)this.out.writeU8(1);}
 });
 Interceptor.attach(base.add(0x401d430),{
  onEnter(a){this.core=current(a[0]);},
  onLeave(){
   const r=this.core;if(!r||r.completed||!r.accepted||!same(r.task)||r.task.p.add(0x460).readU8()!==3)return;
   r.completed=true;
   try{destroyVisual(r);}catch(e){report(r,'finish',e);}
   send({event:'native_fortress_core_completed',mission_id:620530100,task_index:24});
  }
 });
 // AM1MissionTaskActor::EndPlay, including travel and streamed level removal.
 Interceptor.attach(base.add(0x4384430),{onEnter(a){
  try{
   const r=records.get(a[0].toString());if(!r)return;
   // During world teardown UE destroys its actors; don't spawn or send RPCs.
   const reason=a[1].toInt32()&255;release(r,'end_play_'+reason,reason!==0&&reason!==2);
  }catch(e){report(null,'end_play',e);}
 }});
 send({event:'native_fortress_core_bridge_ready',mission_id:620530100,task_index:24});
})();
