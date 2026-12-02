// Exact-build local wheel callbacks. Persisted ownership belongs to GameService.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.cosmeticExtrasVerified!==true)
  throw Error('Cosmetic helpers require verified 773919 native signatures');
 const base=Process.mainModule.base,vt=base.add(0x9b643b0),entry=base.add(0x36f5750);
 const componentOf=new NativeFunction(base.add(0x455cda0),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const apply=new NativeFunction(base.add(0x44df4f0),'void',['pointer','int','int','int','uint8','int']);
 const active=new Map();
 function local(self){
  if(self.isNull()||!self.readPointer().equals(vt))return false;
  const component=componentOf(self);if(component.isNull())return false;
  const pc=component.add(0x98).readPointer();if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const account=accountOf(component);return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function payload(p){return !p.isNull()&&p.readS32()>=0&&p.add(4).readS32()>=0&&p.add(4).readS32()<4&&
  p.add(8).readS32()>=0&&p.add(8).readS32()<8&&p.add(12).readU8()<=1&&p.add(16).readS32()>=0&&p.add(16).readS32()<256;}
 Interceptor.attach(base.add(0x44df4f0),{onEnter(a){
  const stack=active.get(this.threadId)||[];
  for(let i=stack.length-1;i>=0;i--)if(stack[i].self.equals(a[0])){stack[i].delivered=true;break;}
 }});
 LauncherEventRouter.register([[vt,entry]],{
  onEnter(a){this.wheelCall=null;try{
   if(!local(a[0])||a[1].isNull()||!a[1].add(0xd8).readPointer().equals(entry)||!payload(a[2]))return;
   const call={self:a[0],p:a[2],delivered:false};this.wheelCall=call;
   const stack=active.get(this.threadId)||[];stack.push(call);active.set(this.threadId,stack);
  }catch(e){send({event:'native_inventory_bridge_error',operation:'wheel',phase:'capture',error:String(e)});}},
  onLeave(){const call=this.wheelCall;if(!call)return;try{
   if(!call.delivered&&local(call.self)&&payload(call.p)){
    const p=call.p;apply(call.self,p.readS32(),p.add(4).readS32(),p.add(8).readS32(),p.add(12).readU8(),p.add(16).readS32());
    send({event:'native_inventory_reply_delivered',operation:'wheel',page:p.add(4).readS32(),slot:p.add(8).readS32(),equipped:!!p.add(12).readU8(),reason:p.add(16).readS32()});
   }
  }catch(e){send({event:'native_inventory_bridge_error',operation:'wheel',phase:'delivery',error:String(e)});}
  finally{const stack=active.get(this.threadId)||[],index=stack.lastIndexOf(call);if(index>=0)stack.splice(index,1);if(!stack.length)active.delete(this.threadId);}}
 });
})();
