// a601a30d: Steal power devices use M1BaseMissionTargetInterface, not Explosion.
// Recover an unset native marker index only from the task's actual paired
// subtasks and registered target identity. Keep native widgets/localization.
// Power-device Blueprint inherits Interaction: its interface overrides the
// base getter and reads actor+838, not the base optional at +7e0/+7e4.
// Static evidence: round8/work/mission-list and round10/work/native-review.
(() => {
 'use strict';
 const base=Process.mainModule.base;
 const native=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const taskClass=native(0x35ee890,'pointer',[]);
 const destructionClass=native(0x35b5be0,'pointer',[]);
 const stealClass=native(0x35b7e40,'pointer',[]);
 const targetClass=native(0x35b82c0,'pointer',[]);
 const interactionClass=native(0x35cafc0,'pointer',[]);
 const pairedSubtask=native(0x43c3dd0,'pointer',['pointer','pointer']);
 const markerIndex=native(0x435b8b0,'int',['pointer']);
 const interactionIndex=native(0x436f3a0,'int',['pointer']);
 const worldOf=native(0x6ea0730,'pointer',['pointer']);
 const netMode=native(0x6ebc350,'int',['pointer']);
 const listeners=[];
 const markerGetter=base.add(0x435b8b0),interactionGetter=base.add(0x436f3a0);
 let enabled=true,repairing=false,errors=0,reports=0;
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
  // Native 434ace0/434b0e0 assigns this index during target registration.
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
  if(reports++<16)send({event,target:target.toString(),index,kind});
 }
 function failure(error){
  if(errors++<3)send({event:'native_outpost_marker_error',error:String(error)});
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
     // Interaction ctor 436eb16 initializes this int to -1; 436f3a0 reads it.
     // Native 43aa8b1 also assigns this int directly, without a UI callback.
     target.add(0x838).writeS32(index);
    }else{
     // Base implementation: same optional assignment as 434b13d..434b157.
     target.add(0x7e0).writeS32(index);
     target.add(0x7e4).writeU8(1);
    }
    report('native_outpost_marker_index_restored',target,index,kind);
   }
  }catch(error){failure(error);}finally{repairing=false;}
 }
 try{
  // Check all called native functions and the copied assignment before hooks.
  for(const [r,hex] of [
   [0x35ee890,'4c8bdc4883ec78488b0532596c084885c00f859200000048'],
   [0x35b5be0,'4c8bdc4883ec78488b054ac96f084885c00f859200000048'],
   [0x35b7e40,'4c8bdc4883ec78488b05aaad6f084885c00f859200000048'],
   [0x35b82c0,'4c8bdc4883ec78488b054aa66f084885c00f859200000048'],
   [0x35cafc0,'4c8bdc4883ec78488b058a836e084885c00f859200000048'],
   [0x43c3dd0,'48895c2408574883ec20488bfa4c8bc14885d274608b8138'],
   [0x435b8b0,'4883ec2880b96404000000740b8b81600400004883c428c3'],
   [0x436f3a0,'8b81b8040000c3'],
   [0x436eb6d,'488d05bc1c670548898780030000'],
   [0x43aa8b1,'898238080000'],
   [0x6ea0730,'4883ec288b41084c8bc1c1e804a8017561488b51204885d2'],
   [0x6ebc350,'48895c2408574883ec20488bd9e8ce43feff4c8b83000100'],
   [0x43c3660,'40555356574154415541564157488bec4883ec588bb9280a'],
   [0x43c1d90,'48895c2420555657488dac24b0fcffff4881ec5004000048'],
   [0x434b13d,'418b8638070000488d4c24484881c6e0070000483bce74068906c6460401']]){
   const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)
    throw Error('Outpost marker native signature mismatch: '+r.toString(16));
  }
  // Base initialization visits the subtasks before Steal builds the pair map.
  // This pass covers registrations made while that map was not ready yet.
  listeners.push(Interceptor.attach(base.add(0x43c3660),{
   onEnter(args){this.task=args[0];},
   onLeave(){if(enabled)repair(this.task,null);}
  }));
  // A later target notification visits all subtasks before returning here.
  listeners.push(Interceptor.attach(base.add(0x43c1d90),{
   onEnter(args){this.task=args[0];this.target=args[1];},
   onLeave(){if(enabled)repair(this.task,this.target);}
  }));
 }catch(error){
  enabled=false;
  for(const listener of listeners)listener.detach();
  failure(error);
 }
})();
