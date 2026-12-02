// Complete local inventory notifications whose stock RPC route requires a
// dedicated world. Call the original implementation only if it was not called
// synchronously by that route. SQL mutations remain owned by the local service.
(() => {
 'use strict';
 // 773919 / 59784c80: checked paired code, service vtables and UHT fields.
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.inventoryBridgeVerified!==true)
  throw new Error('Inventory bridge requires verified 773919 native signatures');
 const image=Process.mainModule.base;
 const componentOf=new NativeFunction(image.add(0x455cda0),'pointer',['pointer']);
 const accountOf=new NativeFunction(image.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(image.add(0x6ebefd0),'int',['pointer']);
 const runeVtable=image.add(0x9b8c280),consumableVtable=image.add(0x9b67de0);
 function local(self,vtable){
  if(self.isNull()||!self.readPointer().equals(vtable))return false;
  const component=componentOf(self);if(component.isNull())return false;
  const pc=component.add(0x98).readPointer();
  if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const account=accountOf(component);
  return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function array(p,max){
  const n=p.add(8).readS32();return n>=0&&n<=max&&(n===0||!p.readPointer().isNull());
 }
 function owner(p){
  return p.readS64().toString()===LAUNCH.account_uid&&[2,5].includes(p.add(8).readU8())&&
   p.add(12).readS32()>0&&array(p.add(0x18),64)&&array(p.add(0x28),64)&&array(p.add(0x38),256);
 }
 function install(name,wrapper,impl,observed,vtable,types,check){
  const active=new Map(),apply=new NativeFunction(image.add(impl),'void',types);
  for(const offset of observed)Interceptor.attach(image.add(offset),{onEnter(a){
   const stack=active.get(this.threadId)||[];
   // A nested notification only completes its own wrapper. Marking every
   // matching service frame also suppresses an undelivered outer callback.
   for(let i=stack.length-1;i>=0;i--)if(stack[i].args[0].equals(a[0])){
    stack[i].delivered=true;break;
   }
  }});
  Interceptor.attach(image.add(wrapper),{
   onEnter(a){
    this.call=null;
    try{
     if(!local(a[0],vtable)||!check(a))return;
     const args=types.map((type,i)=>type==='int'||type==='uint8'?a[i].toInt32():a[i]);
     this.call={args,delivered:false};
     const stack=active.get(this.threadId)||[];stack.push(this.call);active.set(this.threadId,stack);
    }catch(e){send({event:'native_inventory_bridge_error',operation:name,phase:'capture',error:String(e)});}
   },
   onLeave(){
    const call=this.call;if(!call)return;
    const stack=active.get(this.threadId)||[];stack.splice(stack.lastIndexOf(call),1);
    if(!stack.length)active.delete(this.threadId);
    try{
     if(!call.delivered&&local(call.args[0],vtable)){
      apply(...call.args);
      send({event:'native_inventory_reply_delivered',operation:name});
     }
    }catch(e){send({event:'native_inventory_bridge_error',operation:name,phase:'delivery',error:String(e)});}
   }
  });
 }
 install('rune_loadout',0x3724930,0x453b6e0,[0x453b6e0],runeVtable,['pointer','pointer'],a=>owner(a[1]));
 install('rune_bundle',0x453b310,0x453c030,[0x453c030],runeVtable,['pointer','pointer'],a=>{
  if(!array(a[1],1024))return false;
  const data=a[1].readPointer(),n=a[1].add(8).readS32();
  for(let i=0;i<n;i++)if(!owner(data.add(i*80)))return false;
  return true;
 });
 install('rune_selection',0x453b520,0x453c0a0,[0x453c0a0],runeVtable,['pointer','pointer'],a=>array(a[1],64));
 install('experience_item',0x44d5090,0x44d5280,[0x44d5280,0x44d52d0],consumableVtable,
  ['pointer','pointer','int','uint8','pointer'],a=>
   a[1].readS32()>0&&a[2].toInt32()>0&&[2,5,12].includes(a[3].toInt32())&&array(a[4],64));

 // These notifications use ProcessEvent directly, rather than a separate RPC
 // wrapper. Its UFunction native entry (+0xd8) identifies the exact operation.
 // Complete a skipped local dispatch once, on the same thread and stack frame.
 const cosmeticVtable=image.add(0x9b643b0),cosmeticActive=new Map();
 const refreshVehicle=new NativeFunction(image.add(0x44d9960),'void',['pointer']);
 // The vehicle ACK updates the skin category and refreshes the model/UI.
 // A 1579 inventory notification alone only changes the cached skin list.
 install('vehicle_cosmetic',0x44e0ae0,0x44e0bf0,[0x44e0bf0],cosmeticVtable,
  ['pointer','int','int','uint8','int'],a=>a[1].toInt32()>0&&
   a[2].toInt32()>=(a[3].toInt32()?1:0)&&[0,1].includes(a[3].toInt32())&&a[4].toInt32()===1);
 const accountPayload=p=>!p.isNull()&&p.readS64().toString()===LAUNCH.account_uid;
 const loadoutPayload=p=>accountPayload(p)&&p.add(8).readS32()>0&&
  p.add(12).readS32()>=0&&p.add(12).readS32()<p.add(16).readS32()&&p.add(16).readS32()<=64;
 const skinBoundPayload=p=>accountPayload(p)&&p.add(8).readS32()>0&&array(p.add(16),4096)&&array(p.add(32),4096);
 // Character binding has one array in its 32-byte UHT structure; skin has two.
 const characterBoundPayload=p=>accountPayload(p)&&p.add(8).readS32()>0&&array(p.add(16),4096);
 const reason=p=>p.readS32()>=0&&p.readS32()<256;
 // 59784c80 UHT ACK entries: the original implementations broadcast the
 // selection/rename completion after the earlier inventory notification.
 const cosmetics=[
  ['rune_select_ack',0x37246b0,0x4534a10,reason,runeVtable],
  ['rune_rename_ack',0x3723a40,0x4536390,reason,runeVtable],
  ['character_cosmetic_loadout',0x36f3300,0x44e2450,loadoutPayload],
  ['fellow_cosmetic_loadout',0x36f3210,0x44e2780,loadoutPayload],
  ['skin_paints',0x36f36c0,0x44e1700,p=>accountPayload(p)&&[8,24,40,56,72,88,104].every(o=>array(p.add(o),4096))],
  ['character_paints',0x36f3560,0x44e31e0,p=>accountPayload(p)&&array(p.add(8),4096)],
  ['cosmetic_inventory',0x36f33f0,0x44e34d0,p=>accountPayload(p)&&[5,12,16].includes(p.add(8).readU8())&&p.add(12).readS32()>0&&array(p.add(16),4096)],
  ['skin_bound_dyes',0x36f3c80,0x44e1520,skinBoundPayload],
  ['character_bound_dyes',0x36f3b20,0x44e1640,characterBoundPayload]
 ].map(([name,exec,impl,check,vtable=cosmeticVtable])=>({name,exec:image.add(exec),impl,check,vtable,apply:new NativeFunction(image.add(impl),'void',['pointer','pointer'])}));
 for(const spec of cosmetics)Interceptor.attach(image.add(spec.impl),{onEnter(a){
  this.vehicleService=null;
  if(spec.name==='cosmetic_inventory')try{
   if(local(a[0],cosmeticVtable)&&spec.check(a[1])&&a[1].add(8).readU8()===16)this.vehicleService=a[0];
  }catch(e){send({event:'native_inventory_bridge_error',operation:'vehicle_model',phase:'capture',error:String(e)});}
  // UHT copies reflected structures onto its own stack. Match the innermost
  // operation and service; payload pointer identity is not preserved.
  const stack=cosmeticActive.get(this.threadId)||[];
  for(let i=stack.length-1;i>=0;i--)if(stack[i].spec===spec&&stack[i].self.equals(a[0])){
   stack[i].delivered=true;break;
  }
 },onLeave(){
  // 1444e34d0 updates cache only. Refresh after the restored original skin is
  // committed to it, including the notice sent after an unequip ACK.
  if(this.vehicleService)try{
   if(local(this.vehicleService,cosmeticVtable))refreshVehicle(this.vehicleService);
  }catch(e){send({event:'native_inventory_bridge_error',operation:'vehicle_model',phase:'delivery',error:String(e)});}
 }});
 LauncherEventRouter.register(cosmetics.map(s=>[s.vtable,s.exec]),{
  onEnter(a){
   this.cosmeticCall=null;
   try{
    if(a[0].isNull()||a[1].isNull()||a[2].isNull())return;
    const entry=a[1].add(0xd8).readPointer(),spec=cosmetics.find(s=>s.exec.equals(entry));
    if(!spec||!local(a[0],spec.vtable)||!spec.check(a[2]))return;
    const call={self:a[0],payload:a[2],spec,delivered:false};this.cosmeticCall=call;
    const stack=cosmeticActive.get(this.threadId)||[];stack.push(call);cosmeticActive.set(this.threadId,stack);
   }catch(e){send({event:'native_inventory_bridge_error',operation:'cosmetics',phase:'capture',error:String(e)});}
  },
  onLeave(){
   const call=this.cosmeticCall;if(!call)return;
   const stack=cosmeticActive.get(this.threadId)||[];stack.splice(stack.lastIndexOf(call),1);
   if(!stack.length)cosmeticActive.delete(this.threadId);
   try{
    if(!call.delivered&&local(call.self,call.spec.vtable)&&call.spec.check(call.payload)){
     call.spec.apply(call.self,call.payload);
     send({event:'native_inventory_reply_delivered',operation:call.spec.name});
    }
   }catch(e){send({event:'native_inventory_bridge_error',operation:call.spec.name,phase:'delivery',error:String(e)});}
  }
 });
 send({event:'native_inventory_bridge_ready'});
})();
