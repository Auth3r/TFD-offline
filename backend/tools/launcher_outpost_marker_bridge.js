// 773919 / 59784c80: Steal targets and Explosion labels have separate layouts.
// Recover an unset native marker index only from the task's actual paired
// subtasks and registered target identity. Keep native widgets/localization.
// Power-device Blueprint inherits Interaction: its interface overrides the
// base getter and reads actor+838, not the base optional at +7e0/+7e4.
// Static evidence: round8/work/mission-list and round10/work/native-review.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.characterExtrasVerified!==true)throw Error('Character and marker native signatures were not verified');
 let explosionVerified=LauncherEntrySignatures.outpostExplosionMarkerVerified===true;
 const base=Process.mainModule.base;
 const native=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const taskClass=native(0x35ef110,'pointer',[]);
 const destructionClass=native(0x35b6490,'pointer',[]);
 const stealClass=native(0x35b86f0,'pointer',[]);
 const targetClass=native(0x35b8b70,'pointer',[]);
 const interactionClass=native(0x35cb870,'pointer',[]);
 const explosionClass=explosionVerified?native(0x35c9280,'pointer',[]):null;
 const explosionComponentClass=explosionVerified?native(0x35fca10,'pointer',[]):null;
 const explosionTaskClass=explosionVerified?native(0x35e46c0,'pointer',[]):null;
 const pairedSubtask=native(0x43c4f20,'pointer',['pointer','pointer']);
 const markerIndex=native(0x435ca00,'int',['pointer']);
 const interactionIndex=native(0x43704f0,'int',['pointer']);
 const worldOf=native(0x6ea33b0,'pointer',['pointer']);
 const netMode=native(0x6ebefd0,'int',['pointer']);
 const listeners=[];
 const markerGetter=base.add(0x435ca00),interactionGetter=base.add(0x43704f0);
 let enabled=true,repairing=false,errors=0,reports=0,explosionErrors=0,cached=null,cachedErrors=0;
 const markerBindings=new Map();
 function publish(value){try{send(value);}catch(_){}}
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function isA(p,wanted){
  if(!live(p)||wanted.isNull())return false;
  const actual=p.add(0x10).readPointer();if(actual.isNull())return false;
  const depth=wanted.add(0x38).readS32(),count=actual.add(0x38).readS32();
  if(depth<0||depth>count||count>128)return false;
  const chain=actual.add(0x30).readPointer();
  return !chain.isNull()&&chain.add(depth*8).readPointer().equals(wanted.add(0x30));
 }
 function arrayOf(owner,offset){
  const array=owner.add(offset),count=array.add(8).readS32(),capacity=array.add(12).readS32();
  if(count<0||count>4096||capacity<count||capacity>65536)return null;
  const data=array.readPointer();if(count&&data.isNull())return null;
  return {data,count};
 }
 function contains(array,target){
  for(let i=0;i<array.count;i++)if(array.data.add(i*8).readPointer().equals(target))return true;
  return false;
 }
 function currentIdentity(object){
  if(!live(object))return null;
  const index=object.add(0xc).readS32(),count=base.add(0xb8a1394).readS32();
  if(index<0||index>=count)return null;
  const chunks=base.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const entry=chunk.add((index&65535)*24);
  if(!entry.readPointer().equals(object)||(entry.add(8).readU32()&0x30200000))return null;
  // Direct arguments are held by this synchronous native stack. Do not create
  // lazy weak serials; compare the current serial (including zero) before write.
  return {index,serial:entry.add(16).readU32(),type:object.add(0x10).readPointer(),flags:entry.add(8).readU32()};
 }
 function sameIdentity(object,before){
  const now=currentIdentity(object);
  return !!now&&now.index===before.index&&now.serial===before.serial&&now.type.equals(before.type);
 }
 function uniqueIndex(array,target){
  let found=-1;
  for(let i=0;i<array.count;i++)if(array.data.add(i*8).readPointer().equals(target)){
   if(found!==-1)return -1;
   found=i;
  }
  return found;
 }
 function weak(object){
  const before=currentIdentity(object);if(!before)return null;
  const serial=before.serial||cached.allocateSerial(ptr(0),before.index),now=currentIdentity(object);
  if(!serial||!now||now.index!==before.index||now.serial!==serial||now.flags!==before.flags||!now.type.equals(before.type))return null;
  return {object,...now};
 }
 function validWeak(value){return value&&value.serial!==0&&sameIdentity(value.object,value);}
 function markerOwner(widget){
  const pc=cached.playerOf(widget);
  if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=pc.add(0x830).readPointer();if(!live(component))return null;
  const account=cached.accountOf(component),world=worldOf(pc);
  if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid||!live(world))return null;
  const values=[pc,component,account,world].map(weak);
  return values.every(validWeak)?{pc:values[0],component:values[1],account:values[2],world:values[3]}:null;
 }
 function sameMarkerOwner(widget,before){
  if(!before||!Object.values(before).every(validWeak))return false;
  const pc=cached.playerOf(widget);if(!live(pc)||!pc.equals(before.pc.object))return false;
  const component=pc.add(0x830).readPointer();if(!live(component)||!component.equals(before.component.object))return false;
  return cached.accountOf(component).equals(before.account.object)&&
   before.account.object.add(0x28).readS64().toString()===LAUNCH.account_uid&&
   worldOf(pc).equals(before.world.object)&&pc.add(0x108).readU8()===3&&netMode(pc)===0;
 }
 function boundActor(widget,target){
  return widget.add(0x720).readS32()===target.index&&widget.add(0x724).readU32()===target.serial;
 }
 function captureMarker(widget,target,before){
  if(!cached||!before||!validWeak(before.widget)||!validWeak(before.target)||
     !sameMarkerOwner(widget,before.owner)||!boundActor(widget,before.target))return;
  const label=widget.add(0x738).readPointer();
  if(!isA(label,cached.textClass())||!isA(widget,cached.goalClass()))return;
  const labelId=weak(label);
  if(!validWeak(labelId)||!validWeak(before.widget)||!validWeak(before.target)||
     !sameMarkerOwner(widget,before.owner)||!worldOf(target).equals(before.owner.world.object)||
     markerKind(target,before.owner.world.object)!==before.kind||!widget.add(0x738).readPointer().equals(label)||
     !boundActor(widget,before.target))return;
  const binding={...before,label:labelId};markerBindings.set(widget.toString(),binding);
  // A valid owner may arrive after the first native bind. The same-actor
  // native branch does not rebuild its key, so synchronize only this newly
  // authenticated binding to the current original getter (never change it).
  const index=(before.kind===2?interactionIndex:markerIndex)(target.add(0x380));
  if(index>=0)refreshMarkers(target,index,before.kind,binding);
 }
 function liveBinding(binding){
  if(!cached||!validWeak(binding.widget)||!validWeak(binding.target)||!validWeak(binding.label))return false;
  const widget=binding.widget.object,target=binding.target.object;
  return markerBindings.get(widget.toString())===binding&&
   isA(widget,cached.goalClass())&&isA(binding.label.object,cached.textClass())&&
   sameMarkerOwner(widget,binding.owner)&&boundActor(widget,binding.target)&&
   widget.add(0x738).readPointer().equals(binding.label.object)&&
   markerKind(target,binding.owner.world.object)===binding.kind;
 }
 function pruneMarkerBindings(){
  for(const [key,binding] of [...markerBindings])try{
   if(!liveBinding(binding)&&markerBindings.get(key)===binding)markerBindings.delete(key);
  }catch(_){
   if(markerBindings.get(key)===binding)markerBindings.delete(key);
   cachedFailure('binding_check');
  }
 }
 function validBinding(binding,target,index,kind){
  if(!liveBinding(binding)||!binding.target.object.equals(target)||binding.kind!==kind)return false;
  return (kind===2?interactionIndex:markerIndex)(target.add(0x380))===index;
 }
 function cachedFailure(phase){
  if(cachedErrors++<3)publish({event:'native_outpost_marker_text_error',phase,game_lifetime_action:false});
 }
 function refreshMarkers(target,index,kind,onlyBinding=null){
  if(!cached)return;
  pruneMarkerBindings();
  for(const binding of [...markerBindings.values()]){
   if((onlyBinding&&binding!==onlyBinding)||!binding.target.object.equals(target))continue;
   let prefix=null,key=null;
   try{
    if(!validBinding(binding,target,index,kind))continue;
    // Match 4b296a3..4b296fc: native FName -> FString -> %s_%d ->
    // SetLocalizedTextKey copies the key and resolves the original FText.
    prefix=Memory.alloc(16);prefix.writeByteArray(new Uint8Array(16));
    key=Memory.alloc(16);key.writeByteArray(new Uint8Array(16));
    const settings=cached.settings();if(!live(settings))continue;
    cached.nameToString(settings.add(0x1278),prefix);
    const data=prefix.readPointer();if(data.isNull()||prefix.add(8).readS32()<=0)continue;
    cached.format(key,base.add(0x9256288),data,index+1);
    const keyData=key.readPointer(),length=key.add(8).readS32();if(keyData.isNull()||length<=0)continue;
    if(!validBinding(binding,target,index,kind))continue;
    const current=binding.label.object.add(0x300),currentData=current.readPointer();
    if(current.add(8).readS32()===length&&!currentData.isNull()&&
       currentData.readUtf16String(length-1)===keyData.readUtf16String(length-1))continue;
    cached.setKey(binding.label.object,key,0);
    if(validBinding(binding,target,index,kind))publish({event:'native_outpost_marker_text_refreshed',index,kind,
      native_localized_key_setter:true,game_lifetime_action:false});
   }catch(_){cachedFailure('refresh');}
   finally{
    for(const value of [key,prefix])if(value)try{cached.release(value);}catch(_){cachedFailure('string_release');}
   }
  }
 }
 function installCachedMarkers(){
  if(LauncherEntrySignatures.outpostCachedMarkerVerified!==true)return;
  try{
   cached={goalClass:native(0x396d740,'pointer',[]),textClass:native(0x368b1a0,'pointer',[]),
    playerOf:native(0x4ad1a20,'pointer',['pointer']),accountOf:native(0x44c0f20,'pointer',['pointer']),
    allocateSerial:native(0x52d3380,'uint32',['pointer','int']),settings:native(0x3c60e40,'pointer',[]),
    nameToString:native(0x50f0b50,'pointer',['pointer','pointer']),
    format:native(0x4f7f240,'pointer',['pointer','pointer','pointer','int']),
    setKey:native(0x4d836b0,'void',['pointer','pointer','uint8']),release:native(0x1125360,'void',['pointer'])};
   if(base.add(0x9256288).readUtf16String(6)!=='%s_%d')throw Error('Unreviewed marker formatter');
   listeners.push(Interceptor.attach(base.add(0x4b29460),{
    onEnter(args){
     this.marker=null;this.widget=args[0];this.target=args[1];
     try{
      pruneMarkerBindings();
      if(!cached||!isA(this.widget,cached.goalClass()))return;
      // The native null-target branch is a no-op, retaining its current weak
      // actor and label. Keep that binding only while native identity remains.
      if(this.target.isNull())return;
      const owner=markerOwner(this.widget);if(!owner)return;
      const kind=markerKind(this.target,owner.world.object);if(!kind)return;
      const widget=weak(this.widget),target=weak(this.target);
      if(validWeak(widget)&&validWeak(target)&&sameMarkerOwner(this.widget,owner))this.marker={widget,target,owner,kind};
     }catch(_){cachedFailure('bind_enter');}
    },
    onLeave(){try{captureMarker(this.widget,this.target,this.marker);pruneMarkerBindings();}catch(_){cachedFailure('bind_leave');}}
   }));
  }catch(_){cached=null;markerBindings.clear();publish({event:'native_outpost_cached_marker_unavailable',game_lifetime_action:false});}
 }
 function repairExplosion(component,target){
  if(!enabled||!explosionVerified||repairing)return;
  repairing=true;
  try{
   const componentId=currentIdentity(component),targetId=currentIdentity(target);
   if(!componentId||!targetId||!isA(component,explosionComponentClass())||
      !isA(target,explosionClass())||target.add(0x4b8).readS32()!==-1)return;
   // 43da8ea reads the owning task at +98. Limit this repair to the direct
   // Explosion task / component pair used at 43b2026, never a schedule index.
   const task=component.add(0x98).readPointer(),taskId=currentIdentity(task);
   if(!taskId||!isA(task,explosionTaskClass())||!task.add(0x9f8).readPointer().equals(component)||
      task.add(0x108).readU8()!==3)return;
   const world=worldOf(task);
   if(world.isNull()||netMode(task)!==0||!worldOf(target).equals(world))return;
   const targets=arrayOf(component,0x188);if(!targets)return;
   const index=uniqueIndex(targets,target);if(index<0)return;
   if(!sameIdentity(component,componentId)||!sameIdentity(target,targetId)||!sameIdentity(task,taskId)||
      !component.add(0x98).readPointer().equals(task)||!task.add(0x9f8).readPointer().equals(component)||
      target.add(0x4b8).readS32()!==-1)return;
   const current=arrayOf(component,0x188);
   if(!current||current.count!==targets.count||!current.data.equals(targets.data)||uniqueIndex(current,target)!==index)return;
   // Native 43e61a9 copies ExplosionTargets.Num to actor+4b8 before appending.
   // The duplicate-registration branch skips that assignment. Only restore
   // the actor's unique existing list position before the same native delegates.
   target.add(0x4b8).writeS32(index);
   report('native_outpost_explosion_marker_index_restored',target,index,'explosion');
  }catch(error){
   if(explosionErrors++<3)publish({event:'native_outpost_explosion_marker_error',error:String(error),game_lifetime_action:false});
   if(explosionErrors>=3)explosionVerified=false;
  }finally{repairing=false;}
 }
 function pairMapReady(task){
  // Native 43c3dd0 uses this TMap, including its native weak-pointer checks.
  const count=task.add(0xa38).readS32(),free=task.add(0xa64).readS32();
  const hashes=task.add(0xa78).readS32();
  return count>0&&count<=4096&&free>=0&&free<count&&
   hashes>0&&hashes<=16384&&(hashes&(hashes-1))===0&&
   !task.add(0xa30).readPointer().isNull();
 }
 function context(task){
  if(!isA(task,taskClass()))return null;
  const world=worldOf(task);if(world.isNull()||netMode(task)!==0)return null;
  // Native target registration assigns this index before marker consumption.
  // It needs no player/account/map metadata. Those can still be pending
  // at either lifecycle callback, so do not gate target identity on them.
  const subtasks=arrayOf(task,0x9f8),rows=arrayOf(task,0xa20);
  if(!subtasks||!subtasks.count||!rows||!rows.count||!pairMapReady(task))return null;
  return {task,world,subtasks,rowCount:rows.count};
 }
 function markerKind(target,world){
  if(!isA(target,targetClass())||!worldOf(target).equals(world))return 0;
  const vtable=target.add(0x380).readPointer();if(vtable.isNull())return 0;
  const getter=vtable.add(0x10).readPointer();
  // Resolve the actual interface implementation before reading or writing.
  // Unknown overrides must not be treated as either known storage layout.
  if(getter.equals(interactionGetter)&&isA(target,interactionClass()))return 2;
  return getter.equals(markerGetter)?1:0;
 }
 function report(event,target,index,kind){
  if(reports++<16)publish({event,target:target.toString(),index,kind});
 }
 function failure(error){
  if(errors++<3)publish({event:'native_outpost_marker_error',error:String(error)});
  if(errors>=3)enabled=false;
 }
 function repair(task,onlyTarget){
  if(!enabled||repairing)return;
  repairing=true;
  try{
   const c=context(task);if(!c)return;
   if(onlyTarget&&!markerKind(onlyTarget,c.world))return;
   const candidates=new Map();let targetBudget=16384;
   for(let i=0;i<c.subtasks.count;i++){
    const destruction=c.subtasks.data.add(i*8).readPointer();
    if(!isA(destruction,destructionClass())||!worldOf(destruction).equals(c.world))continue;
    const index=destruction.add(0x738).readS32();
    if(index<0||index>=c.rowCount)continue;
    const steal=pairedSubtask(task,destruction);
    if(!isA(steal,stealClass())||!contains(c.subtasks,steal)||
       !worldOf(steal).equals(c.world)||steal.add(0x738).readS32()!==index||
       !pairedSubtask(task,steal).equals(destruction))continue;
    const targets=arrayOf(destruction,0x758);if(!targets)continue;
    targetBudget-=targets.count;if(targetBudget<0)return;
    for(let j=0;j<targets.count;j++){
     const target=targets.data.add(j*8).readPointer();
     if(onlyTarget&&!target.equals(onlyTarget))continue;
     const kind=markerKind(target,c.world);if(!kind)continue;
     const key=target.toString(),previous=candidates.get(key);
     if(previous){
      if(previous.index!==index||previous.kind!==kind||!previous.destruction.equals(destruction))previous.conflict=true;
     }else candidates.set(key,{target,destruction,steal,index,kind,conflict:false});
    }
   }
   for(const item of candidates.values()){
    const {target,destruction,steal,index,kind}=item;
    if(item.conflict){report('native_outpost_marker_ambiguous_target',target,-1,kind);continue;}
    // Revalidate the real getter and task identity before a layout-specific write.
    if(markerKind(target,c.world)!==kind||!live(destruction)||!live(steal)||
       destruction.add(0x738).readS32()!==index||steal.add(0x738).readS32()!==index||
       !pairedSubtask(task,destruction).equals(steal)||
       !pairedSubtask(task,steal).equals(destruction))continue;
    const targets=arrayOf(destruction,0x758);
    if(!targets||!contains(targets,target))continue;
    const getter=kind===2?interactionIndex:markerIndex;
    if(getter(target.add(0x380))!==-1)continue;
    // The row index is the verified paired SubTaskScheduleIndex, never the
    // position of an actor in an array. Keep already initialized indices.
    if(kind===2){
     // Interaction ctor 436fc66 initializes this int to -1; 43704f0 reads it.
     // Native 43aba01 also assigns this int directly, without a UI callback.
     target.add(0x838).writeS32(index);
    }else{
     // Base implementation: same optional assignment as 434c28d..434c2a7.
     target.add(0x7e0).writeS32(index);
     target.add(0x7e4).writeU8(1);
    }
    refreshMarkers(target,index,kind);
    report('native_outpost_marker_index_restored',target,index,kind);
   }
  }catch(error){failure(error);}finally{repairing=false;}
 }
 try{
  // Check all called native functions and the copied assignment before hooks.
  for(const [r,hex] of [
   [0x35ef110,'4c8bdc4883ec78488b0532a26c084885c00f859200000048'],
   [0x35b6490,'4c8bdc4883ec78488b05b21270084885c00f859200000048'],
   [0x35b86f0,'4c8bdc4883ec78488b0592f66f084885c00f859200000048'],
   [0x35b8b70,'4c8bdc4883ec78488b052aef6f084885c00f859200000048'],
   [0x35cb870,'4c8bdc4883ec78488b0502cc6e084885c00f859200000048'],
   [0x43c4f20,'48895c2408574883ec20488bfa4c8bc14885d274608b8138'],
   [0x435ca00,'4883ec2880b96404000000740b8b81600400004883c428c3'],
   [0x43704f0,'8b81b8040000c3'],
   [0x436fcbd,'488d05cc40670548898780030000'],
   [0x43aba01,'898238080000'],
   [0x6ea33b0,'4883ec288b41084c8bc1c1e804a8017561488b51204885d2'],
   [0x6ebefd0,'48895c2408574883ec20488bd9e8ce43feff4c8b83000100'],
   [0x43c47b0,'40555356574154415541564157488bec4883ec588bb9280a'],
   [0x43c2ee0,'48895c2420555657488dac24b0fcffff4881ec5004000048'],
   [0x434c28d,'418b8638070000488d4c24484881c6e0070000483bce74068906c6460401']]){
   const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)
    throw Error('Outpost marker native signature mismatch: '+r.toString(16));
  }
  if(explosionVerified)try{
   for(const [r,hex] of [
   [0x35c9280,'4c8bdc4883ec78488b0582f26e084885'],
   [0x35fca10,'4c8bdc4883ec78488b057ad36b084885'],
   [0x35e46c0,'4c8bdc4883ec78488b05ba496d084885'],
   [0x43e60a0,'4885d20f84c901000056574883ec3848'],
   [0x43e60e0,'4839380f84f10000004883c008483bc2'],
   [0x43e61a9,'8b86900100008987b804000048636b08'],
   [0x43e61da,'488bd6488d8f68040000e8b78ad5fc48'],
   [0x436ba6c,'c783b8040000ffffffff4088b3d80400'],
   [0x436d60c,'448b8eb80400004c8d050649be0441ff'],
   [0x43b2026,'488bb1f80900004885f60f84ab000000'],
   [0x43da8ea,'488b9998000000488bf94885db0f84a8']]){
    const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
    if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)
     throw Error('Explosion marker native signature mismatch: '+r.toString(16));
   }
  }catch(error){
   explosionVerified=false;
   publish({event:'native_outpost_explosion_marker_unavailable',error:String(error),game_lifetime_action:false});
  }
  // Base initialization visits the subtasks before Steal builds the pair map.
  // This pass covers registrations made while that map was not ready yet.
  listeners.push(Interceptor.attach(base.add(0x43c47b0),{
   onEnter(args){this.task=args[0];},
   onLeave(){if(enabled)repair(this.task,null);}
  }));
  // A later target notification visits all subtasks before returning here.
  listeners.push(Interceptor.attach(base.add(0x43c2ee0),{
   onEnter(args){this.task=args[0];this.target=args[1];},
   onLeave(){if(enabled)repair(this.task,this.target);}
  }));
  if(explosionVerified)try{listeners.push(Interceptor.attach(base.add(0x43e61da),{
   // Mid-function register ABI, confirmed by 43e60a0..43e61da: RSI is
   // the component and RDI the primary actor, not interface-adjusted pointers.
   onEnter(){if(enabled&&explosionVerified&&this.context)repairExplosion(this.context.rsi,this.context.rdi);}
  }));}catch(error){
   explosionVerified=false;
   publish({event:'native_outpost_explosion_marker_unavailable',error:String(error),game_lifetime_action:false});
  }
  installCachedMarkers();
 }catch(error){
  enabled=false;
  for(const listener of listeners)listener.detach();
  failure(error);
 }
})();
