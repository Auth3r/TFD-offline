// 773919 isolated candidate; exact-target evidence: instance-address-audit.json.
// Complete the local risk-info callback when ProcessEvent omits the client RPC.
// Native implementation retains ownership of the cache and menu delegates.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.instanceBridgeVerified!==true)
   throw Error('773919 instance signatures were not verified before hooks');
 const image=Process.mainModule.base,active=new Map();
 const componentOf=new NativeFunction(image.add(0x4606d90),'pointer',['pointer']);
 const accountOf=new NativeFunction(image.add(0x456bbb0),'pointer',['pointer']);
 const netMode=new NativeFunction(image.add(0x6fb7b60),'int',['pointer']);
 const impl=image.add(0x45c2db0),exec=image.add(0x3762390),vtable=image.add(0x9c9d048);
 const apply=new NativeFunction(impl,'void',['pointer','pointer']);
 function local(self){
  if(self.isNull()||!self.readPointer().equals(vtable))return false;
  const comp=componentOf(self);if(comp.isNull())return false;
  const pc=comp.add(0x98).readPointer();if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const account=accountOf(comp);return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function valid(p){
  if(p.isNull()||p.readS32()<=0)return false;
  const n=p.add(24).readS32(),a=p.add(16).readPointer();
  if(n<0||n>64||(n>0&&a.isNull()))return false;
  for(let i=0;i<n;i++){
   const row=a.add(i*40),slots=row.add(32).readS32();
   if(slots<0||slots>64||(slots>0&&row.add(24).readPointer().isNull()))return false;
  }
  return true;
 }
 Interceptor.attach(impl,{onEnter(a){
  // 14370fb20 copies the reflected payload onto its stack before calling
  // 1445190f0. Correlate the innermost service call, not the copied pointer.
  const stack=active.get(this.threadId)||[];
  for(let i=stack.length-1;i>=0;i--)if(stack[i].self.equals(a[0])){
   stack[i].delivered=true;break;
  }
 }});
 LauncherEventRouter.register([[vtable,exec]],{
  onEnter(a){
   this.call=null;
   try{
    if(!local(a[0])||a[1].isNull()||!a[1].add(0xd8).readPointer().equals(exec)||!valid(a[2]))return;
    this.call={self:a[0],payload:a[2],delivered:false};
    const stack=active.get(this.threadId)||[];stack.push(this.call);active.set(this.threadId,stack);
   }catch(e){send({event:'native_instance_query_error',phase:'capture',error:String(e)});}
  },
  onLeave(){
   const c=this.call;if(!c)return;
   const stack=active.get(this.threadId)||[];stack.splice(stack.lastIndexOf(c),1);
   if(!stack.length)active.delete(this.threadId);
   try{
    if(!c.delivered&&local(c.self)){apply(c.self,c.payload);send({event:'native_instance_query_delivered',procedure:11500});}
   }catch(e){send({event:'native_instance_query_error',phase:'delivery',error:String(e)});}
  }
 });
})();
