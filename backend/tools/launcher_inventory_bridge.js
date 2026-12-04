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

// Retire a consumed guarantee before the native result data is first bound.
// Initial selection and result-page Confirm share the sender/response service,
// but use different native data creators. No synthetic request or second bind.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.vaultExitVerified!==true||
    LauncherEntrySignatures.vaultInitialResultVerified!==true)return;
 const base=Process.mainModule.base,pending=new Map(),stageCounts=new Map();
 const playerOf=new NativeFunction(base.add(0x4ad1a20),'pointer',['pointer']);
 const ownerPlayerOf=new NativeFunction(base.add(0x455cea0),'pointer',['pointer']);
 const packageOf=new NativeFunction(base.add(0x400e3e0),'pointer',['pointer']);
 const worldOf=new NativeFunction(base.add(0x6ea33b0),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const atCeiling=new NativeFunction(base.add(0x40fcd80),'uint8',['pointer','int']);
 const allocateSerial=new NativeFunction(base.add(0x52d3380),'uint32',['pointer','int']);
 const pageVtable=base.add(0xa144850),dataVtable=base.add(0x9e16020);
 function notify(value){try{send(value);}catch(_){}}
 function stage(phase,reason,tid,bonus,detail={}){
  if(bonus<=0)return;
  const key=phase+':'+reason,count=stageCounts.get(key)||0;if(count>=3)return;
  stageCounts.set(key,count+1);
  notify({event:'native_vault_stage',phase,reason,material_tid:tid,reward_tid:bonus,...detail});
 }
 function reject(phase,reason,tid,bonus){stage(phase,reason,tid,bonus);return null;}
 function byte(value){return value.toInt32()&255;}
 function alive(p){return p&&!p.isNull()&&(p.add(8).readU32()&0x60000000)===0;}
 function objectEntry(index){
  const count=base.add(0xb8a1394).readS32();
  if(index<0||index>=count)return null;
  const chunks=base.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  return chunk.add((index&0xffff)*24);
 }
 function stamp(p,persistent=false){
  if(!alive(p))return null;
  const index=p.add(0xc).readS32();let entry=objectEntry(index);
  if(!entry||!entry.readPointer().equals(p))return null;
  const entryFlags=entry.add(8).readU32();if((entryFlags&0x30200000)!==0)return null;
  let serial=entry.add(0x10).readU32();
  if(persistent&&serial===0)serial=allocateSerial(ptr(0),index)>>>0;
  entry=objectEntry(index);
  if((persistent&&serial===0)||!alive(p)||p.add(0xc).readS32()!==index||!entry||
     !entry.readPointer().equals(p)||entry.add(0x10).readU32()!==serial||entry.add(8).readU32()!==entryFlags)return null;
  return index+':'+serial;
 }
 function owner(service){
  if(!alive(service))return null;
  const pc=ownerPlayerOf(service);
  if(!alive(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=pc.add(0x830).readPointer();
  if(!alive(component)||!packageOf(component).equals(service))return null;
  const world=worldOf(pc);if(!alive(world))return null;
  const account=accountOf(component);
  if(!alive(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  const objects=[service,pc,component,account,world],stamps=objects.map(p=>stamp(p,true));
  if(stamps.some(x=>x===null)||objects.some((p,i)=>stamp(p)!==stamps[i]))return null;
  const [serviceStamp,pcStamp,componentStamp,accountStamp,worldStamp]=stamps;
  return {service,pc,component,account,world,serviceStamp,pcStamp,componentStamp,accountStamp,worldStamp};
 }
 function sameOwner(a,b){return a&&b&&a.service.equals(b.service)&&a.pc.equals(b.pc)&&
  a.component.equals(b.component)&&a.account.equals(b.account)&&a.world.equals(b.world)&&a.serviceStamp===b.serviceStamp&&
  a.pcStamp===b.pcStamp&&a.componentStamp===b.componentStamp&&a.accountStamp===b.accountStamp&&a.worldStamp===b.worldStamp;}
 function emptyKeys(keys){
  if(keys.isNull()||keys.add(8).readS32()!==0)return false;
  const data=keys.readPointer(),capacity=keys.add(12).readS32();
  return capacity>=0&&(capacity===0?data.isNull():!data.isNull());
 }
 function ownedPage(page){
  if(!alive(page)||!page.readPointer().equals(pageVtable))return null;
  const pc=playerOf(page);if(!alive(pc))return null;
  const component=pc.add(0x830).readPointer();if(!alive(component))return null;
  const service=packageOf(component),owned=owner(service),pageStamp=stamp(page);
  return owned&&owned.pc.equals(pc)&&pageStamp!==null?{...owned,page,pageStamp}:null;
 }
 function stateFor(owned){
  const key=owned.service.toString();let state=pending.get(key);
  if(!state||!sameOwner(state.owner,owned)){
   state={owner:owned,epoch:0,responseEpoch:0,groups:new Map(),ack:null};pending.set(key,state);
  }
  return state;
 }
 function resultOf(result){
  if(result.isNull()||result.readS32()!==1||result.add(0x18).readS32()!==0||result.add(0x10).readS32()!==1)return null;
  const item=result.add(8).readPointer();if(item.isNull())return null;
  const value={kind:item.add(4).readU8(),tid:item.add(8).readS32(),count:item.add(12).readS32(),level:item.add(16).readS32()};
  return value.tid>0&&value.count>0?value:null;
 }
 function sameResult(a,b){return a&&b&&a.kind===b.kind&&a.tid===b.tid&&a.count===b.count&&a.level===b.level;}
 function materialOf(data){
  const item=data.add(0x38).readPointer();if(!alive(item))return 0;
  const definition=item.add(0x38).readPointer();return definition.isNull()?0:definition.add(0x48).readS32();
 }
 function take(page,result,tid,bonus,continuous,ceilingContinuous,phase){
  const owned=ownedPage(page);if(!owned)return reject(phase,'owner_missing',tid,bonus);
  const state=pending.get(owned.service.toString()),ack=state&&state.ack;
  if(!ack)return reject(phase,'token_missing',tid,bonus);
  if(!sameOwner(state.owner,owned))return reject(phase,'owner_changed',tid,bonus);
  if(ack.epoch!==state.epoch||ack.tid!==tid||ack.bonus!==bonus||ack.continuous!==continuous||ack.ceilingContinuous!==ceilingContinuous)
   return reject(phase,'request_changed',tid,bonus);
  if(!sameResult(ack.result,resultOf(result)))return reject(phase,'result_mismatch',tid,bonus);
  if(atCeiling(owned.account,tid)!==0)return reject(phase,'ceiling_pending',tid,bonus);
  state.ack=null;
  stage(phase,'token_taken',tid,bonus);
  return {...owned,state,epoch:state.epoch,responseEpoch:state.responseEpoch,tid,bonus,continuous,ceilingContinuous};
 }
 function retire(request,data,dataStamp,initial){
  if(!request)return;
  const phase=initial?'initial_retire':'updated_retire',fail=reason=>stage(phase,reason,request.tid,request.bonus);
  if(!alive(data)||!data.readPointer().equals(dataVtable)||dataStamp===null||stamp(data)!==dataStamp){fail('data_invalid');return;}
  const now=ownedPage(request.page);
  if(!now||now.pageStamp!==request.pageStamp||!sameOwner(now,request)){fail('owner_changed');return;}
  if(request.state.epoch!==request.epoch||request.state.responseEpoch!==request.responseEpoch||
     pending.get(now.service.toString())!==request.state){fail('request_changed');return;}
  if(atCeiling(now.account,request.tid)!==0){fail('ceiling_pending');return;}
  if(
     (!initial&&!now.page.add(0x3c0).readPointer().equals(data))||materialOf(data)!==request.tid||
     data.add(0x68).readU8()!==request.continuous||data.add(0x69).readU8()!==request.ceilingContinuous||
     data.add(0x6c).readS32()!==request.bonus){fail('data_mismatch');return;}
  data.add(0x6c).writeS32(0);data.add(0x69).writeU8(0);
  if(data.add(0x6c).readS32()!==0||data.add(0x69).readU8()!==0||data.add(0x68).readU8()!==request.continuous){fail('readback_failed');return;}
  notify({event:'native_vault_consumed_bonus_retired',material_tid:request.tid,reward_tid:request.bonus,
        phase:initial?'initial_data_before_bind':'updated_data_before_bind',native_result_data_rebound:false});
 }
 Interceptor.attach(base.add(0x36fb660),{
  onEnter(args){this.tid=args[1].toInt32();this.bonus=args[5].toInt32();try{
   const tid=this.tid,bonus=this.bonus,owned=owner(args[0]);if(!owned){stage('sender','owner_missing',tid,bonus);return;}
   const state=stateFor(owned);state.epoch++;state.ack=null;
   const continuous=byte(args[3]),ceilingContinuous=byte(args[4]);
   if(tid<=0||bonus<0||continuous<0||continuous>1||ceilingContinuous<0||ceilingContinuous>1){stage('sender','invalid_parameters',tid,bonus);return;}
   const key=tid+':'+bonus,previous=state.groups.get(key);
   if(previous){previous.count++;previous.ambiguous=true;stage('sender','overlap',tid,bonus);return;}
   const eligible=bonus>0&&emptyKeys(args[2])&&atCeiling(owned.account,tid)!==0;
   state.groups.set(key,{count:1,ambiguous:false,epoch:state.epoch,tid,bonus,continuous,ceilingContinuous,
    eligible});
   stage('sender',eligible?'captured_eligible':'captured_ineligible',tid,bonus,{eligible});
  }catch(_){stage('sender','observation_error',this.tid,this.bonus);}}
 });
 Interceptor.attach(base.add(0x44e5c80),{
  onEnter(args){this.tid=0;this.bonus=args[4].toInt32();try{
   const result=args[1];this.tid=result.add(0x24).readS32();
   const tid=this.tid,bonus=this.bonus,owned=owner(args[0]);if(!owned){stage('ack','owner_missing',tid,bonus);return;}
   const state=pending.get(owned.service.toString());if(!state||!sameOwner(state.owner,owned)){stage('ack','owner_changed',tid,bonus);return;}
   state.responseEpoch++;state.ack=null;
   const key=tid+':'+bonus,group=state.groups.get(key),ackReason=result.readS32();
   if(!group){stage('ack','unmatched',tid,bonus,{ack_reason:ackReason,matched:false});return;}
   const unique=group.count===1&&!group.ambiguous&&group.epoch===state.epoch;
   group.count--;if(group.count===0)state.groups.delete(key);
   const value=resultOf(result);
   if(unique&&group.eligible&&group.continuous===byte(args[2])&&group.ceilingContinuous===byte(args[3])&&
      value&&value.tid===bonus)state.ack={...group,result:value};
   stage('ack',state.ack?'matched_success':group.ambiguous?'ambiguous':ackReason!==1?'matched_failure':'not_eligible',tid,bonus,
    {ack_reason:ackReason,matched:true,ambiguous:group.ambiguous});
   // The native body updates +5c0 before broadcasting. take() grants the
   // one-use token only when that update is visible and ceiling is false.
  }catch(_){stage('ack','observation_error',this.tid,this.bonus);}}
 });
 Interceptor.attach(base.add(0x4934f80),{
  onEnter(args){this.request=null;this.tid=0;this.bonus=0;try{
   this.tid=args[1].readS32();this.bonus=args[6].readS32();
   this.request=take(args[0],args[2],this.tid,this.bonus,byte(args[4]),byte(args[5]),'factory');
  }catch(_){stage('factory','observation_error',this.tid,this.bonus);}},
  onLeave(data){try{retire(this.request,data,stamp(data),true);}
   catch(_){stage('initial_retire','observation_error',this.tid,this.bonus);}}
 });
 Interceptor.attach(base.add(0x49359d0),{
  onEnter(args){this.request=null;this.tid=0;this.bonus=args[5].toInt32();try{
   const data=args[0];if(!alive(data)||!data.readPointer().equals(dataVtable)||!args[1].add(0x3c0).readPointer().equals(data)){
    stage('updater','data_invalid',this.tid,this.bonus);return;}
   this.data=data;this.dataStamp=stamp(data);
   this.tid=materialOf(data);
   if(this.dataStamp!==null)this.request=take(args[1],args[2],this.tid,this.bonus,byte(args[3]),byte(args[4]),'updater');
   else stage('updater','data_invalid',this.tid,this.bonus);
  }catch(_){stage('updater','observation_error',this.tid,this.bonus);}},
  onLeave(){try{retire(this.request,this.data,this.dataStamp,false);}
   catch(_){stage('updated_retire','observation_error',this.tid,this.bonus);}}
 });
})();
// Standalone has no DedicatedServerService for the personal recruitment
// option. Restore the original local callbacks after the bound save commits.
(() => {
 'use strict';
 if(!LAUNCH.solo_recruitment||LAUNCH.multiplayer||LauncherEntrySignatures.inventoryBridgeVerified!==true)return;
 const base=Process.mainModule.base,partyVtable=base.add(0x9b7a420);
 const signatures=[
  [0x451fb70,'44884c2420554154415541564157488d'],
  [0x4520050,'4055415441564881ec900000004c8be2'],
  [0x4520490,'4885c90f84ce0100005341574883ec68'],
  [0x451fe20,'4883ec38448b51044c8bda4c8bc94585'],
  [0x455cda0,'48895c2408574883ec20488bd9e8be1a'],
  [0x44c0da0,'48895c2408574883ec20488bf9e81ede'],
  [0x44c0f20,'48895c2408574883ec20448b812c0200'],
  [0x6ebefd0,'48895c2408574883ec20488bd9e8ce43'],
  [0x52d3380,'40534883ec203b1508e05c067d1e0fb7']
 ];
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 const report=phase=>{try{send({event:'native_solo_recruitment_unavailable',phase});}catch(_){}};
 const handles=[],awaiting=new Map();
 let active=false,pending=null,serial=0,committedToken=0,committed=LAUNCH.solo_recruitment.option||null;
 try{
  for(const [rva,expected] of signatures){
   const bytes=new Uint8Array(base.add(rva).readByteArray(expected.length/2));
   if(Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')!==expected)
    throw Error('Recruitment option signature mismatch');
  }
  const native=(r,t,args)=>new NativeFunction(base.add(r),t,args);
  const componentOf=native(0x455cda0,'pointer',['pointer']);
  const accountOf=native(0x44c0f20,'pointer',['pointer']);
  const onlineSystemOf=native(0x44c0da0,'pointer',['pointer']);
  const netMode=native(0x6ebefd0,'int',['pointer']);
  const allocateSerial=native(0x52d3380,'uint32',['pointer','int']);
  const loadOriginal=native(0x4520490,'void',['pointer','pointer']);
  const saveOriginal=native(0x451fe20,'void',['pointer','pointer']);
  const accountMatches=value=>uint64(value.toString()).toString()===LAUNCH.account_uid;
  function component(party){
   if(!live(party)||!party.readPointer().equals(partyVtable))return null;
   const state=componentOf(party);if(!live(state))return null;
   const pc=state.add(0x98).readPointer();
   if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
   const account=accountOf(state);
   if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
   const online=onlineSystemOf(state);
   // Leave the original service in charge if its own transport exists.
   return live(online)&&online.add(0x40).readPointer().isNull()?state:null;
  }
  function objectEntry(index){
   if(index<0||index>=base.add(0xb8a1394).readS32())return null;
   const chunks=base.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
   const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
   const entry=chunk.add((index&65535)*24);
   return entry.add(8).readU32()&0x30200000?null:entry;
  }
  function array(p,max){
   const count=p.add(8).readS32(),data=p.readPointer();
   if(count<0||count>max||count>p.add(12).readS32()||(count&&data.isNull()))throw Error('Invalid recruitment array');
   return Array.from({length:count},(_,i)=>data.add(i*4).readS32());
  }
  function optionAt(p){
   return {tags:array(p,1),mastery:p.add(0x10).readS32(),characters:array(p.add(0x18),4),
    all_language:p.add(0x28).readU8()===1,all_region:p.add(0x29).readU8()===1,all_latency:p.add(0x2a).readU8()===1};
  }
  function pack(p,option){
   const buffers=[];
   function writeArray(out,items,limit){
    if(!Array.isArray(items)||items.length>limit||items.some(t=>!Number.isInteger(t)||t<=0||t>2147483647))
     throw Error('Invalid stored recruitment ids');
    if(!items.length)return;
    const data=Memory.alloc(items.length*4);buffers.push(data);
    items.forEach((item,i)=>data.add(i*4).writeS32(item));
    out.writePointer(data);out.add(8).writeS32(items.length);out.add(12).writeS32(items.length);
   }
   if(!Number.isInteger(option.mastery)||option.mastery<0||option.mastery>40||
      [option.all_language,option.all_region,option.all_latency].some(v=>typeof v!=='boolean'))
    throw Error('Invalid stored recruitment option');
   writeArray(p,option.tags,1);writeArray(p.add(0x18),option.characters,4);
   p.add(0x10).writeS32(option.mastery);
   [option.all_language,option.all_region,option.all_latency].forEach((v,i)=>p.add(0x28+i).writeU8(v?1:0));
   return buffers;
  }
  handles.push(Interceptor.attach(base.add(0x4520050),{
   onEnter(args){this.party=null;
    try{if(active&&committed&&accountMatches(args[1])&&component(args[0]))this.party=args[0];}
    catch(_){report('load_scope');}
   },
   onLeave(){
    if(!this.party||pending)return;
    try{
     if(!component(this.party))return;
     const memory=Memory.alloc(0x30);memory.writeByteArray(new Uint8Array(0x30));
     const buffers=pack(memory,committed);
     try{loadOriginal(this.party,memory);}finally{buffers.length=0;}
    }catch(_){report('load_callback');}
   }
  }));
  handles.push(Interceptor.attach(base.add(0x451fb70),{onEnter(args){
   if(!active)return;
   try{
    const party=args[0],reason=args[3].toInt32()&255;
    if(!accountMatches(args[1])||!component(party))return;
    // The native pending option has already changed. Only its latest save may
    // broadcast an ACK, including when a different native action supersedes it.
    pending=null;
    if(reason!==1||args[2].isNull())return;
    const index=party.add(0xc).readS32(),entry=objectEntry(index);
    if(!entry||!entry.readPointer().equals(party))return;
    const generation=entry.add(0x10).readU32()||allocateSerial(ptr(0),index);
    if(!generation||entry.add(0x10).readU32()!==generation)return;
    const option=optionAt(args[2]),token=++serial,now=Date.now();
    for(const [old,request] of awaiting)if(request.expires<now)awaiting.delete(old);
    pending={index,generation,token,option,reason,thread:this.threadId,expires:now+10000};
    awaiting.set(token,pending);
    send({event:'native_solo_recruitment_save_requested',run_id:LAUNCH.run_id,
     account_uid:LAUNCH.account_uid,token,option});
   }catch(_){report('save_capture');}
  }}));
  handles.push(Interceptor.attach(base.add(0x449e690),{
   onEnter(args){this.component=args[0];},
   onLeave(){
    const request=pending;
    if(!request)return;
    if(Date.now()>request.expires){pending=null;report('save_timeout');return;}
    if(request.ok===undefined||request.thread!==this.threadId)return;
    try{
     const entry=objectEntry(request.index);
     if(!entry||entry.add(0x10).readU32()!==request.generation){pending=null;return;}
     const party=entry.readPointer(),current=component(party);
     if(!current||!current.equals(this.component))return;
     pending=null;
     const closure=Memory.alloc(0x48),ack=Memory.alloc(1);
     closure.writeByteArray(new Uint8Array(0x48));ack.writeU8(request.ok?1:0);
     closure.writeS32(request.index);closure.add(4).writeU32(request.generation);
     closure.add(8).writeS64(int64(LAUNCH.account_uid));closure.add(0x40).writeU8(request.reason);
     const buffers=pack(closure.add(0x10),request.option);
     try{saveOriginal(closure,ack);}finally{buffers.length=0;}
    }catch(_){pending=null;report('save_callback');}
   }
  }));
  function receive(){recv('solo-recruitment-save',message=>{
   const reply=message.payload;
   if(reply&&reply.run_id===LAUNCH.run_id&&reply.account_uid===LAUNCH.account_uid&&typeof reply.ok==='boolean'){
    const request=awaiting.get(reply.token);
    if(request){
     awaiting.delete(reply.token);
     if(request===pending)pending.ok=reply.ok;
     if(reply.ok&&reply.token>committedToken){committedToken=reply.token;committed=request.option;}
    }
   }
   receive();
  });}
  receive();active=true;
 }catch(_){
  for(const handle of handles)try{handle.detach();}catch(_){}
  report('install');
 }
})();
