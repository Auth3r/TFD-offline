// Complete the original account-loaded title callback when its platform readiness
// gate returns false. The native callback only changes the login widget state;
// selection, confirmation, character creation and Start Game remain native UI.
(()=>{'use strict';
const base=Process.mainModule.base,loads=new Map(),waits=new Map();
const platformOf=new NativeFunction(base.add(0x3caa060),'pointer',['pointer']);
const worldOf=new NativeFunction(base.add(0x6ea33b0),'pointer',['pointer']);
const invoke=new NativeFunction(base.add(0x1147740),'void',['pointer']);
const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
function push(map,id,value){const rows=map.get(id)||[];rows.push(value);map.set(id,rows);}
function pop(map,id,value){const rows=map.get(id);if(rows){if(value){const at=rows.lastIndexOf(value);if(at>=0)rows.splice(at,1);}else rows.pop();if(!rows.length)map.delete(id);}}
function top(map,id){const rows=map.get(id);return rows&&rows[rows.length-1];}
function safeDelegate(frame){
 const cb=frame.callback,w=frame.widget;
 if(!live(w)||!cb.readPointer().equals(base.add(0x4ab4650))||!cb.add(16).readPointer().isNull()||
    !cb.add(32).readPointer().equals(base.add(0x90b0158)))return false;
 const index=cb.add(40).readS32(),serial=cb.add(44).readS32();
 const count=base.add(0xb8a1394).readS32(),chunks=base.add(0xb8a1380).readPointer();
 if(index<0||index>=count||count>2000000||serial<=0||chunks.isNull())return false;
 const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return false;
 const item=chunk.add((index&65535)*24);
 return item.readPointer().equals(w)&&item.add(16).readS32()===serial&&
   !(item.add(8).readU32()&0x30200000)&&w.add(0xc).readS32()===index&&
   w.add(0x769).readU8()===1&&w.add(0x7a0).readU8()===frame.creation;
}
// Generic UI owner/delegate functions are also used during gameplay. Keep
// their JavaScript observers scoped to the authenticated title wait that needs
// them; a completed login must leave no observers on these shared hot paths.
const observers=[];let observerDepth=0;
function armObservers(){
 if(observerDepth){observerDepth++;return;}
 try{
// Observe the owner's original return. Calling this virtual getter again from
// the wait function's onEnter re-enters the UI while its dispatch is suspended.
observers.push(Interceptor.attach(base.add(0x4ad1a20),{
 onEnter(a){const frame=top(waits,this.threadId);this.titleFrame=frame&&frame.accepting&&frame.observing&&frame.widget.equals(a[0])?frame:null;},
 onLeave(owner){
  const frame=this.titleFrame;if(!frame)return;
  // Frida recycles the return-value wrapper after this callback.
  // Preserve its address across the following readiness callback.
  try{frame.owner=ptr(owner.toString());frame.eligible=live(owner)&&live(frame.load.component)&&owner.add(0x830).readPointer().equals(frame.load.component)&&safeDelegate(frame);}
  catch(e){send({event:'native_title_creation_error',description:String(e)});}
 }
}));
observers.push(Interceptor.attach(base.add(0x4484c90),{
 onLeave(result){const frame=top(waits,this.threadId);if(frame&&frame.accepting&&frame.observing){frame.gateSeen=true;frame.blocked=(result.toInt32()&255)===0;}}
}));
observers.push(Interceptor.attach(base.add(0x1147740),{
 onEnter(a){const frame=top(waits,this.threadId);if(frame&&frame.accepting&&frame.observing&&a[0].equals(frame.callback))frame.invoked=true;}
}));
  Interceptor.flush();observerDepth=1;
 }catch(error){
  for(const observer of observers.splice(0))observer.detach();
  Interceptor.flush();throw error;
 }
}
function disarmObservers(){
 if(--observerDepth===0){for(const observer of observers.splice(0))observer.detach();Interceptor.flush();}
}

Interceptor.attach(base.add(0x44a64c0),{
 onEnter(a){
  const count=a[1].add(0x70).readS32();
  const authenticated=count>=0&&count<=10000&&a[1].readS64().toString()===String(LAUNCH.account_uid);
  // Original 1444a5370 also permits an explicit creation flag at component+140.
  const creation=Number(count===0||a[0].add(0x140).readU8()!==0);
  push(loads,this.threadId,{component:a[0],authenticated,creation});
 },onLeave(){pop(loads,this.threadId);}
});
Interceptor.attach(base.add(0x4aab800),{
 onEnter(a){
  this.frame={widget:a[0],callback:a[1],accepting:true,blocked:false,gateSeen:false,invoked:false,eligible:false};
  push(waits,this.threadId,this.frame);
  try{
   const load=top(loads,this.threadId);
   if(!load||!load.authenticated||!live(a[0]))return;
   this.frame.creation=load.creation;
   this.frame.load=load;
   this.frame.candidate=safeDelegate(this.frame);
   if(this.frame.candidate){armObservers();this.frame.observing=true;}
  }catch(e){send({event:'native_title_creation_error',description:String(e)});}
 },onLeave(){
  const frame=this.frame;frame.accepting=false;
  // Keep a closed sentinel on the stack while native compensation runs.
  // Its helper/delegate calls must not be attributed to an outer title wait.
  try{
   if(!frame.eligible||!frame.gateSeen||frame.invoked)return;
   if(!live(frame.owner))return;
   const world=worldOf(frame.owner);if(world.isNull())return;
   // The native wait function obtains GameInstance from UWorld+0x1c0.
   // Its platform getter is an instance method and requires this pointer.
   const instance=world.add(0x1c0).readPointer();if(!live(instance))return;
   const platform=platformOf(instance);
   if(platform.isNull()||platform.add(0xe0).readU8()!==0||!safeDelegate(frame))return;
   if(!frame.blocked&&!platform.add(0xf0).readPointer().isNull())return;
   // False readiness, or the absent offline platform service, returns without
   // invoking or queuing this callback (native wait function 144aa94a0).
   // Its stack-owned functor remains alive until our caller 144aab740 resumes.
   invoke(frame.callback);
   send({event:'native_title_creation_platform_released',creation_required:!!frame.creation,manual_start_required:true});
  }catch(e){send({event:'native_title_creation_error',description:String(e)});}
  finally{pop(waits,this.threadId,frame);if(frame.observing){frame.observing=false;disarmObservers();}}
 }
});
send({event:'native_title_creation_bridge_ready'});
})();
