// 773919 / 59784c80: an orphaned assassination goal can keep the Iron Heart task pending
// after every scheduled subtask succeeded. Reconcile that goal only; the native
// task scheduler, final interactions and SQL settlement continue normally.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fortressBridgeVerified!==true)throw Error('Fortress native signatures were not verified');
 const base=Process.mainModule.base;
 const nameOf=new NativeFunction(base.add(0x51e9e60),'pointer',['pointer','pointer']);
 const freeString=new NativeFunction(base.add(0x11474a0),'void',['pointer']);
 const enableTick=new NativeFunction(base.add(0x7a571f0),'void',['pointer','uint8']);
 function name(p){const s=Memory.alloc(16);nameOf(p,s);try{const n=s.add(8).readS32();return n>0&&n<128?s.readPointer().readUtf16String(n-1):'';}finally{freeString(s);}}
 const netMode=new NativeFunction(base.add(0x6fb7b60),'int',['pointer']);
 const worldOf=new NativeFunction(base.add(0x6f9bf40),'pointer',['pointer']);
 function authority(task){const mode=netMode(task);return mode===0||(mode===2&&typeof LauncherMultiplayerRoom!=='undefined'&&LauncherMultiplayerRoom&&LauncherMultiplayerRoom.authority(worldOf(task)));}
 const playerOf=new NativeFunction(base.add(0x73c6050),'pointer',['pointer','int']);
 const accountOf=new NativeFunction(base.add(0x456bbb0),'pointer',['pointer']);
 const mapOf=new NativeFunction(base.add(0x42ee280),'pointer',['pointer','pointer']);
 function finalTask(task){
  if(task.isNull()||(task.add(8).readU32()&0x60000030)||!task.readPointer().equals(base.add(0x9b1f270))||![20,21].includes(task.add(0x670).readS32())||!authority(task))return false;
  const pc=playerOf(task,0);if(pc.isNull())return false;
  const service=pc.add(0x830).readPointer();if(service.isNull())return false;
  const account=accountOf(service);if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return false;
  const out=Memory.alloc(4);out.writeS32(0);mapOf(out,task);
  // Hard 100% uses task 20; normal uses task 21. The 400% graph has a
  // separate assassination task and is not handled by this Iron Heart guard.
  return out.readS32()===610005009;
 }
 function childrenSucceeded(task){
  const children=task.add(0xa00).readPointer(),count=task.add(0xa08).readS32();
  if(count<1||count>64||children.isNull())return false;
  const seen=new Set();
  for(let i=0;i<count;i++){
   const child=children.add(i*8).readPointer();
   if(child.isNull()||(child.add(8).readU32()&0x60000030)||seen.has(child.toString())||
      child.add(0x460).readU8()!==3||child.add(0x2a0).readU8()!==3)return false;
   seen.add(child.toString());
  }
  // Every actual child has completed through its native task scheduler.
  // A normal-mode-only count/one-boss layout rejects completed hard-mode fights.
  return true;
 }
 function reconciliable(goal){
  if(goal.add(0x278).readU8()||!goal.add(0x270).readPointer().isNull())return false;
  const task=goal.add(0x268).readPointer();
  return finalTask(task)&&task.add(0x460).readU8()===2&&childrenSucceeded(task);
 }
 Interceptor.attach(base.add(0x444ccb0),{onEnter(args){try{
  const goal=args[0];if(!reconciliable(goal))return;
  goal.add(0x278).writeU8(1);
  send({event:'native_fortress_orphan_goal_reconciled',map_template_id:610005009,description:'Fortress Core native completed task'});
 }catch(error){send({event:'native_fortress_goal_error',error:String(error)});}}});
 // The Iron Heart override (43a4c60) disables ticking as soon as state becomes
 // Completed. The base completion function only queues its success phase AFTER
 // that override returns, so the following tick never drains the success event
 // and next-task delegates. Restore the original tick only for this completed
 // fight with a still-pending success phase; never mark an unfinished task won.
 Interceptor.attach(base.add(0x4090e30),{
  onEnter(args){this.task=args[0];},
  onLeave(){try{
   const task=this.task;
   if(!finalTask(task)||task.add(0x460).readU8()!==3||task.add(0x2a0).readU8()!==3||
      task.add(0x270).readU8()!==1||task.add(0x271).readU8()!==1)return;
   enableTick(task.add(0x28),1);
   send({event:'native_fortress_success_tick_restored',map_template_id:610005009,description:'Fortress Core native completed task'});
  }catch(error){send({event:'native_fortress_goal_error',phase:'success_tick',error:String(error)});}}
 });
})();
