// 773919/59784: only the two existing local instance-completion callbacks.
// Authenticated world allocation, 11312/11313 and reward commits stay native/SQL.
// The host verifies the exact image and the central prefix/vtable gate runs
// before any game hook. Never reread shared getter prefixes after installation.
(() => {
 'use strict';
 if(Process.platform!=='windows'||Process.arch!=='x64')throw Error('Unsupported session bridge platform');
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.sessionBridgeVerified!==true)
  throw Error('Instance session signatures are not verified');
 if(typeof LauncherEventRouter==='undefined'||typeof LauncherEventRouter.register!=='function')
  throw Error('Instance session event router is unavailable');
 const base=Process.mainModule.base,active=new Map(),listeners=[];
 const componentOf=new NativeFunction(base.add(0x455cda0),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const vtable=base.add(0x9b7cdf0);
 let errors=0;
 function fail(phase,error,procedure){
  if(errors++<8)send({event:'native_session_bridge_error',phase,procedure,error:String(error)});
 }
 function live(p){return !p.isNull()&&!(p.add(8).readU32()&0x60000030);}
 function local(self){
  if(!live(self)||!self.readPointer().equals(vtable))return false;
  const component=componentOf(self);if(!live(component))return false;
  const pc=component.add(0x98).readPointer();
  if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const account=accountOf(component);
  return live(account)&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function array(p,max){
  const count=p.add(8).readS32(),capacity=p.add(12).readS32();
  return count>=0&&count<=max&&capacity>=count&&(count===0||!p.readPointer().isNull());
 }
 // Bounds are inherited callback-read budgets. A skipped callback does not
 // classify a game record as illegal, close its connection or stop its process.
 const specs=[
  {name:'void_complete',procedure:11304,entry:base.add(0x3711180),impl:0x4519420,
   check:p=>p.readS32()>0&&p.add(4).readU8()<=1&&array(p.add(56),4096)},
  {name:'instance_complete',procedure:11322,entry:base.add(0x3710fa0),impl:0x4519a50,
   check:p=>p.add(24).readS32()>=0&&p.add(24).readS32()<=4&&array(p.add(8),256)&&array(p.add(32),256)}
 ];
 for(const spec of specs)spec.apply=new NativeFunction(base.add(spec.impl),'void',['pointer','pointer']);
 const byEntry=new Map(specs.map(s=>[s.entry.toString(),s]));
 try{
  for(const spec of specs)listeners.push(Interceptor.attach(base.add(spec.impl),{onEnter(a){
   // UHT may copy payloads to its stack. Match the innermost route/service,
   // rather than pointer identity, so native delivery is never replayed.
   const stack=active.get(this.threadId)||[];
   for(let i=stack.length-1;i>=0;i--)if(stack[i].spec===spec&&stack[i].self.equals(a[0])){
    stack[i].delivered=true;break;
   }
  }}));
  LauncherEventRouter.register(specs.map(s=>[vtable,s.entry]),{
   onEnter(a){
    this.sessionCall=null;
    try{
     if(a[0].isNull()||a[1].isNull()||a[2].isNull())return;
     const spec=byEntry.get(a[1].add(0xd8).readPointer().toString());
     if(!spec||!local(a[0])||!spec.check(a[2]))return;
     const call={spec,self:a[0],payload:a[2],delivered:false};this.sessionCall=call;
     const stack=active.get(this.threadId)||[];stack.push(call);active.set(this.threadId,stack);
    }catch(error){fail('capture',error);}
   },
   onLeave(){
    const call=this.sessionCall;if(!call)return;
    try{
     if(!call.delivered&&local(call.self)&&call.spec.check(call.payload)){
      call.spec.apply(call.self,call.payload);
      send({event:'native_session_reply_delivered',procedure:call.spec.procedure,phase:call.spec.name});
     }
    }catch(error){fail('delivery',error,call.spec.procedure);}
    finally{
     const stack=active.get(this.threadId)||[],index=stack.lastIndexOf(call);
     if(index>=0)stack.splice(index,1);
     if(!stack.length)active.delete(this.threadId);
    }
   }
  });
 }catch(error){
  for(const listener of listeners)try{listener.detach();}catch(_){}
  throw error;
 }
 send({event:'native_session_bridge_ready',scope:'instance-completion-only',procedures:specs.map(s=>s.procedure)});
})();
