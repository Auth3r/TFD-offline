// 773919/59784: ordinary category visibility and the owned-character capacity
// gate for mixed slot bundles. Preserve native price, ownership, Product.Type
// and original purchase paths, including all recharge products.
// Based on the verified limited GPW_SHOP_VISIBILITY_COMPAT contract.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.shopVisibilityVerified!==true)
  throw Error('773919 shop signatures were not verified before hooks');
 const cfg=LAUNCH.shop_visibility||{},emit=(event,fields={})=>send({event,...fields});
 const stop=(reason,fields={})=>{emit('native_shop_visibility_stopped',{active:false,reason,...fields});return;};
 if(cfg.enabled!==true){emit('native_shop_visibility_disabled',{active:false});return;}
 const mod=Process.mainModule,b=mod.base;
 if(mod.name.toLowerCase()!=='m1-win64-shipping.exe'||Process.arch!=='x64'||Process.pointerSize!==8||
    cfg.protocol_revision!==773919||cfg.client_sha256!=='59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896'||
    cfg.catalog_source_sha256!=='a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316'||
    cfg.utc_sale_window!==true||typeof LAUNCH.account_uid!=='string'||!/^\d+$/.test(LAUNCH.account_uid)||BigInt(LAUNCH.account_uid)<=0n)
  return stop('target_or_local_identity_guard');
 const cosmeticLookupVerified=LauncherEntrySignatures.cosmeticShopLookupVerified===true;
 const paintPreviewLookupVerified=cosmeticLookupVerified&&LauncherEntrySignatures.paintPreviewLookupVerified===true;
 const cosmeticScopes=[0x4896ac0,0x4896f70,0x487b1d0],lookupFrames=new Map(),itemLookupFrames=new Map();
 if(paintPreviewLookupVerified)cosmeticScopes.push(0x487a640);
 const cosmeticLookupReturns=new Map([[0x4896ac0,0x4896bd6],[0x4896f70,0x4897035],[0x487b1d0,0x487b290]]);
 if(paintPreviewLookupVerified)cosmeticLookupReturns.set(0x487a640,0x487a70a);
 const windows=new Map(),pairs=new Map(),recharge=tid=>tid>=103400001&&tid<=103400006;
 try {
  if(!Array.isArray(cfg.pairs)||cfg.pairs.length<1||cfg.pairs.length>10000||typeof cfg.catalog_sha256!=='string'||!/^[0-9a-f]{64}$/.test(cfg.catalog_sha256))throw Error('catalog_count_or_digest');
  for(const row of cfg.pairs){
   if(!Array.isArray(row)||row.length!==4)throw Error('catalog_row');
   const [shop,tid,start,end]=row;
   if(!Number.isInteger(shop)||shop<=0||shop>2147483647||!Number.isInteger(tid)||tid<=0||tid>2147483647||
      typeof start!=='string'||typeof end!=='string'||!/^\d+$/.test(start)||!/^\d+$/.test(end))throw Error('catalog_value');
   if(recharge(tid))continue;
   const window=[BigInt(start),BigInt(end)];
   if(window[0]>9223372036854775807n||window[1]>9223372036854775807n||(window[1]!==0n&&window[1]<=window[0]))throw Error('catalog_time');
   const key=shop+':'+tid;
   if(pairs.has(key))throw Error('catalog_duplicate');
   if(windows.has(tid)&&windows.get(tid).some((value,index)=>value!==window[index]))throw Error('catalog_conflicting_time');
   windows.set(tid,window);pairs.set(key,window);
  }
  if(!pairs.size)throw Error('empty_ordinary_catalog');
 }catch(error){return stop('catalog_guard',{error:String(error)});}
 const specs=[
  ['period',0x3da44e0,'48896c24184889742420574883ec6048'],
  ['visibility',0x46394f0,'48895c2408574883ec20488b01488bd9'],
  ['shop_id_list_caller',0x463d62b,'e8c0beffff84c0755b'],
  ['category_name_list_caller',0x463d1fb,'e8f0c2ffff84c07559'],
  ['live_category_item_lookup_caller',0x463cdfa,'e8f1c6ffff84c07514']
 ];
 // A separate central gate must pin these NEW entries before their scope is
 // armed. The original shop gate alone never permits item-to-product lookup.
 if(cosmeticLookupVerified)specs.push(
  ['cosmetic_click_scope',0x4896ac0,'4885d20f849d04000055564155488bec'],
  ['paint_click_scope',0x4896f70,'4885d20f84990400005541564157488d'],
  ['paint_purchase_scope',0x487b1d0,'48895c2418488974242055574156488d'],
  ['item_product_lookup',0x4130b90,'48895c24184c894c2420555657415441'],
  ['item_product_lookup_caller',0x413106d,'e87e84500084c00f859d000000488b06'],
  ['cosmetic_query_callsite',0x4896bd1,'e8ba9f89ff8b5dd8eb0c8bdf48897dd0'],
  ['paint_click_query_callsite',0x4897030,'e8fbd150ff4885c00f84a903000033c0'],
  ['paint_buy_query_callsite',0x487b28b,'e8b09052ff4885c07434488b8e780700']
 );
 if(paintPreviewLookupVerified)specs.push(
  ['paint_preview_list_scope',0x487a640,'4055535641564157488bec4883ec704c'],
  ['paint_preview_list_query_callsite',0x487a705,'e8369c52ff4c8bf84885c074294863f7']
 );
 for(const [name,rva,hex] of specs){
  try{
   const bytes=new Uint8Array(b.add(rva).readByteArray(hex.length/2));
   if(bytes.length!==hex.length/2||bytes.some((value,index)=>value!==parseInt(hex.slice(index*2,index*2+2),16)))return stop('signature_guard',{hook:name,rva:rva.toString(16)});
  }catch(error){return stop('signature_read',{hook:name,error:String(error)});}
 }
 // The native predicate follows this same local player. All three helper
 // functions are already verified by the authenticated central entry gate.
 const playerOf=new NativeFunction(b.add(0x72cd890),'pointer',['pointer','int']);
 const accountOf=new NativeFunction(b.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(b.add(0x6ebefd0),'int',['pointer']);
 function localAccount(context){
  if(context.isNull()||(context.add(8).readU32()&0x60000030))return null;
  const pc=playerOf(context,0);if(pc.isNull()||(pc.add(8).readU32()&0x60000030)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);
  return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid?account:null;
 }
 const localOwner=context=>localAccount(context)!==null;
 function trimCosmeticScopes(thread,stackPointer){
  const stack=lookupFrames.get(thread)||[];
  // Windows x64 stacks grow down. An equal/higher SP cannot still be inside
  // that UI entry, even if native exception unwinding skipped onLeave.
  while(stack.length&&stack[stack.length-1].stack&&stack[stack.length-1].stack.compare(stackPointer)<=0)stack.pop();
  if(!stack.length)lookupFrames.delete(thread);
  syncCosmeticVisibilityHook();
  return stack;
 }
 function cosmeticOwner(context,thread,cpu){
  if(!cosmeticLookupVerified||!cpu||!cpu.rsp)return null;
  const stack=trimCosmeticScopes(thread,cpu.rsp),frame=stack[stack.length-1];
  if(!frame||!frame.account||!frame.stack||!frame.caller)return null;
  // SP alone cannot prove liveness: a later unrelated call can go deeper.
  // Only this new compatibility scope uses a real unwind; absent/truncated
  // evidence keeps the original native predicate, never a guessed/fuzzy trace.
  counts.cosmetic_unwind_calls++;
  const trace=Thread.backtrace(cpu,Backtracer.ACCURATE);
  if(!trace.some(address=>address.equals(frame.caller))||!trace.some(address=>address.equals(frame.lookupReturn)))return null;
  const uiAccount=localAccount(frame.ui),productAccount=localAccount(context);
  return uiAccount&&productAccount&&uiAccount.equals(frame.account)&&productAccount.equals(frame.account)?frame:null;
 }
 function trimItemLookups(thread,stackPointer){
  const stack=itemLookupFrames.get(thread)||[];
  while(stack.length&&stack[stack.length-1].stack&&stack[stack.length-1].stack.compare(stackPointer)<=0)stack.pop();
  if(!stack.length)itemLookupFrames.delete(thread);
  return stack;
 }
 function currentItemLookup(thread,cpu){
  if(!cpu||!cpu.rsp)return null;
  const stack=trimItemLookups(thread,cpu.rsp),helper=stack[stack.length-1];
  if(!helper||!helper.valid)return null;
  const scopes=trimCosmeticScopes(thread,cpu.rsp);
  return scopes[scopes.length-1]===helper.lookupFrame?helper:null;
 }
 function itemLookupOwner(context,thread,cpu){
  const helper=currentItemLookup(thread,cpu);if(!helper)return null;
  // Reuse only this native helper invocation's unwind proof. Current UI and
  // product account identities are still checked for every product query.
  const uiAccount=localAccount(helper.lookupFrame.ui),productAccount=localAccount(context);
  return uiAccount&&productAccount&&uiAccount.equals(helper.account)&&productAccount.equals(helper.account)?helper:null;
 }
 // Match the SQL purchase path's actual UTC range; never alter a game clock.
 function active(window){
  if(!window)return false;
  const [start,end]=window;
  if(start===0n&&end===0n)return true;
  const now=BigInt(Date.now())*10000n+621355968000000000n;
  return (start===0n||now>=start)&&(end===0n||now<end);
 }
 const callers=[0x463d630,0x463d200,0x463cdff],callerNames=callers.map(value=>'0x'+value.toString(16));
 const callerByAddress=new Map(callers.map((value,index)=>[b.add(value).toString(),callerNames[index]]));
 if(cosmeticLookupVerified)callerByAddress.set(b.add(0x4131072).toString(),'0x4131072');
 const counts={period_calls:0,period_overrides:0,visibility_calls:0,visibility_overrides:0,read_errors:0,item_lookup_calls:0,cosmetic_unwind_calls:0};
 const paintLookups={detail:0,inventory:0,preview_list:0};
 const changed=(kind,original,fields)=>{counts[kind+'_overrides']++;if(counts[kind+'_overrides']<=12)emit('native_shop_visibility_override',{kind,original_int32:original,original_low8:original&255,replacement:0,...fields});};

 // Native-only routing keeps scope-free product scans outside the JS runtime.
 // Ordinary callers retain their original JS entry/return business checks.
 const visibilityHandlers={
   onEnter(args){counts.visibility_calls++;this.allow=false;try{
    const caller=callerByAddress.get(this.returnAddress.toString());
    if(!caller)return;
    const object=args[0];
    if(caller==='0x4131072'){
     if(!lookupFrames.has(this.threadId))return;
     if(object.isNull()||(object.add(8).readU32()&0x60000030))return;
    }else if(!localOwner(object))return;
    const row=object.add(0x28).readPointer();if(row.isNull())return;this.product=object;
    this.shop=object.add(0x84).readS32();this.tid=row.add(8).readS32();if(recharge(this.tid))return;
    this.window=pairs.get(this.shop+':'+this.tid);
    if(!active(this.window))return;
    if(caller==='0x4131072'){
      this.lookupHelper=itemLookupOwner(object,this.threadId,this.context);
      if(!this.lookupHelper)return;
      this.lookupFrame=this.lookupHelper.lookupFrame;
    }
    this.caller=caller;this.allow=true;
   }catch(error){counts.read_errors++;}},
   onLeave(result){
    if(!this.allow)return;
    const original=result.toInt32();
    if(!(original&255)||!active(this.window))return;
    if(this.lookupFrame){
     try{
       if(currentItemLookup(this.threadId,this.context)!==this.lookupHelper)return;
      if(cosmeticOwner(this.product,this.threadId,this.context)!==this.lookupFrame||this.product.add(0x84).readS32()!==this.shop)return;
      const row=this.product.add(0x28).readPointer();
      if(row.isNull()||row.add(8).readS32()!==this.tid)return;
     }catch(_){counts.read_errors++;return;}
    }
    result.replace(0);changed('visibility',original,{shop_tid:this.shop,product_tid:this.tid,caller_rva:this.caller});
   }
  };
 let nativeCategoryAvailable=false,nativeFilterEverEnabled=false,visibilityRoutingReady=false,nativeCategoryModule=null,nativeCategoryHandle=null;
 let nativeVisibilityLifetime=null;
 let cosmeticVisibilityHandle=null,legacyVisibilityHandle=null,nativeStats=null,nativeGates=null;
 let nativeCallbacks=null,routeErrors=0,lastRaw=0,totalRaw=0,lastCategory=0,totalCategory=0,lastCosmetic=0,totalCosmetic=0;
 const categoryFrames=new Map();
 const categoryNativeSource=String.raw`
#include <gum/guminterceptor.h>
#include <glib.h>
extern void *gates[];
extern gint stats[];
extern void ordinary_enter(void *token,void *self,void *caller,guint thread_id);
extern int ordinary_leave(void *token,void *original);
typedef struct { int selected; } Frame;
void on_enter(GumInvocationContext *ic) {
 int i; void *ra=gum_invocation_context_get_return_address(ic);
 Frame *f=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Frame));
 g_atomic_int_add(&stats[0],1); f->selected=0;
 if(ra==gates[3]) {g_atomic_int_add(&stats[2],1);return;}
 for(i=0;i<3;i++)if(ra==gates[i]){f->selected=1;break;}
 if(!f->selected)return;
 g_atomic_int_add(&stats[1],1);
 ordinary_enter(f,gum_invocation_context_get_nth_argument(ic,0),ra,
                gum_invocation_context_get_thread_id(ic));
}
void on_leave(GumInvocationContext *ic) {
 Frame *f=gum_invocation_context_get_listener_invocation_data(ic,sizeof(Frame));
 if(f->selected&&ordinary_leave(f,gum_invocation_context_get_return_value(ic)))
  gum_invocation_context_replace_return_value(ic,NULL);
}
`;
 function routingError(phase,error){
  counts.read_errors++;if(routeErrors++<3)try{emit('native_shop_visibility_routing_error',{phase,error:String(error),
   affects:'visibility routing only',game_lifetime_action:false});}catch(_){}
 }
 function useLegacyVisibility(reason){
  nativeCategoryAvailable=false;
  // Disable old JS/C adapters before attempting detachment. Retain an
  // unconfirmed handle: an unsuccessful detach must not create two authorities.
  if(cosmeticVisibilityHandle)try{cosmeticVisibilityHandle.detach();cosmeticVisibilityHandle=null;}
   catch(error){routingError('cosmetic_fallback_detach_unconfirmed',error);}
  if(nativeCategoryHandle)try{nativeCategoryHandle.detach();nativeCategoryHandle=null;}
   catch(error){routingError('native_fallback_detach_unconfirmed',error);}
  // Retain the CModule/callbacks: an already-entered native invocation may
  // still finish its own return callback after listener detachment.
  if(!legacyVisibilityHandle)try{
   legacyVisibilityHandle=Interceptor.attach(b.add(0x46394f0),visibilityHandlers);handles.push(legacyVisibilityHandle);
   Interceptor.flush();visibilityRoutingReady=true;
   emit('native_shop_visibility_routing_fallback',{reason,mode:'original_full_JS_checks'});
  }catch(error){visibilityRoutingReady=false;routingError('legacy_visibility_attach',error);}
  return visibilityRoutingReady;
 }
 function syncCosmeticVisibilityHook(){
  if(!nativeCategoryAvailable)return;
  if(lookupFrames.size>0&&!cosmeticVisibilityHandle)try{
   cosmeticVisibilityHandle=Interceptor.attach(b.add(0x46394f0),{
    onEnter(args){this.cosmeticSelected=nativeCategoryAvailable&&this.returnAddress.equals(b.add(0x4131072));
     if(this.cosmeticSelected)visibilityHandlers.onEnter.call(this,args);},
    onLeave(result){if(nativeCategoryAvailable&&this.cosmeticSelected)visibilityHandlers.onLeave.call(this,result);}
   });Interceptor.flush();
  }catch(error){routingError('cosmetic_visibility_attach',error);useLegacyVisibility('dynamic_attach_failed');}
  else if(lookupFrames.size===0&&cosmeticVisibilityHandle){
   const handle=cosmeticVisibilityHandle;
   try{handle.detach();cosmeticVisibilityHandle=null;Interceptor.flush();}
   catch(error){routingError('cosmetic_visibility_detach',error);useLegacyVisibility('dynamic_detach_unconfirmed');}
  }
 }
 function installVisibilityRouting(){
  try{
   if(typeof CModule!=='function'||typeof NativeCallback!=='function')throw Error('Native C filter unavailable');
   nativeStats=Memory.alloc(12);nativeStats.writeByteArray(new Uint8Array(12));
   nativeGates=Memory.alloc(32);[...callers,0x4131072].forEach((rva,i)=>nativeGates.add(i*8).writePointer(b.add(rva)));
   const enter=new NativeCallback(function(token,self,caller,threadId){
    const key=token.toString();categoryFrames.delete(key);
    if(!nativeCategoryAvailable)return;
    try{
     const frame={returnAddress:ptr(caller.toString()),threadId};
     categoryFrames.set(key,frame);visibilityHandlers.onEnter.call(frame,[self]);
    }catch(error){categoryFrames.delete(key);routingError('ordinary_enter',error);}
   },'void',['pointer','pointer','pointer','uint']);
   const leave=new NativeCallback(function(token,original){
    const key=token.toString(),frame=categoryFrames.get(key);if(!frame)return 0;
    let replaceZero=false;
    try{visibilityHandlers.onLeave.call(frame,{toInt32:()=>original.toInt32(),replace:value=>{
     if(Number(value)!==0)throw Error('Unexpected nonzero visibility replacement');replaceZero=true;}});
    }catch(error){routingError('ordinary_leave',error);replaceZero=false;}
    finally{categoryFrames.delete(key);}
    // A false intent leaves the original entire RAX untouched, including high
    // bits. Never marshal the original result through a 32-bit callback.
    return replaceZero?1:0;
   },'int',['pointer','pointer']);
   nativeCallbacks=[enter,leave];
   nativeCategoryModule=new CModule(categoryNativeSource,{gates:nativeGates,stats:nativeStats,ordinary_enter:enter,ordinary_leave:leave});
   nativeVisibilityLifetime={module:nativeCategoryModule,callbacks:nativeCallbacks,gates:nativeGates,stats:nativeStats};
   nativeCategoryHandle=Interceptor.attach(b.add(0x46394f0),{onEnter:nativeCategoryModule.on_enter,onLeave:nativeCategoryModule.on_leave});
   handles.push(nativeCategoryHandle);nativeCategoryAvailable=true;nativeFilterEverEnabled=true;
   visibilityRoutingReady=true;syncCosmeticVisibilityHook();
   if(nativeCategoryAvailable)emit('native_shop_visibility_native_filter_ready',{ordinary_callers:callerNames,cosmetic_caller:'0x4131072',
    cosmetic_JS_lifetime:'While any original UI scope remains in lookupFrames',entry_and_return_checks:'unchanged',
    unwind_limit:'A scope abandoned without onLeave may retain JS overhead; original account/ACC gates still deny unproved compatibility'});
  }catch(error){routingError('native_visibility_install',error);useLegacyVisibility('native_filter_unavailable');}
  return visibilityRoutingReady;
 }
 function visibilityCounts(){
  // This timer-reachable holder keeps code, callbacks and imported allocation
  // symbols alive after installation. Native function pointers do not do so.
  const lifetime=nativeVisibilityLifetime;
  if(!nativeCategoryAvailable||!lifetime||!lifetime.module||!lifetime.callbacks||!lifetime.gates||!lifetime.stats)
   return {...counts,visibility_calls:nativeFilterEverEnabled?null:counts.visibility_calls,
    visibility_handler_entries:counts.visibility_calls,native_visibility_filter:false,raw_count_unknown:nativeFilterEverEnabled};
  try{
   const raw=lifetime.stats.readU32(),category=lifetime.stats.add(4).readU32(),cosmetic=lifetime.stats.add(8).readU32();
   totalRaw+=(raw-lastRaw)>>>0;lastRaw=raw;totalCategory+=(category-lastCategory)>>>0;lastCategory=category;
   totalCosmetic+=(cosmetic-lastCosmetic)>>>0;lastCosmetic=cosmetic;
   return {...counts,visibility_calls:totalRaw,visibility_handler_entries:counts.visibility_calls,native_category_calls:totalCategory,
    native_cosmetic_calls:totalCosmetic,native_visibility_filter:true,cosmetic_JS_listener:cosmeticVisibilityHandle!==null,
    pending_category_frames:categoryFrames.size};
  }catch(error){routingError('native_visibility_counts',error);return {...counts,visibility_calls:null,
   visibility_handler_entries:counts.visibility_calls,native_visibility_filter:true,raw_count_unknown:true};}
 }

 const handles=[];
 try {
  if(cosmeticLookupVerified)for(const entry of cosmeticScopes)handles.push(Interceptor.attach(b.add(entry),{
   onEnter(args){
    if(entry===cosmeticScopes[1])paintLookups.detail++;
    if(entry===cosmeticScopes[2])paintLookups.inventory++;
    if(entry===0x487a640)paintLookups.preview_list++;
    // Even an invalid nested UI invocation is a barrier to an outer scope.
    const frame={ui:args[0],account:null,stack:null,caller:null,lookupReturn:b.add(cosmeticLookupReturns.get(entry))};this.cosmeticFrame=frame;
    let stack=lookupFrames.get(this.threadId)||[];
    try{
     frame.stack=this.context.rsp;frame.caller=this.returnAddress;
     if(!frame.stack||frame.stack.isNull()||!frame.caller||frame.caller.isNull())throw Error('missing_ui_call_context');
     stack=trimCosmeticScopes(this.threadId,frame.stack);frame.account=localAccount(frame.ui);
    }catch(_){counts.read_errors++;}
    stack.push(frame);lookupFrames.set(this.threadId,stack);syncCosmeticVisibilityHook();
   },onLeave(){
    const frame=this.cosmeticFrame,stack=lookupFrames.get(this.threadId);if(!frame||!stack)return;
    const at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);if(!stack.length)lookupFrames.delete(this.threadId);syncCosmeticVisibilityHook();
   }
  }));
  if(cosmeticLookupVerified)handles.push(Interceptor.attach(b.add(0x4130b90),{
   onEnter(args){
    counts.item_lookup_calls++;
    const frame={stack:this.context.rsp,valid:false,lookupFrame:null,account:null};this.itemLookupFrame=frame;
    let stack=itemLookupFrames.get(this.threadId)||[];
    if(frame.stack)stack=trimItemLookups(this.threadId,frame.stack);
    // Every invocation, including an unrelated/reentrant call, is a new
    // barrier. A failed proof never borrows an outer helper's authorization.
    stack.push(frame);itemLookupFrames.set(this.threadId,stack);
    try{
     const scope=cosmeticOwner(args[0],this.threadId,this.context);
     if(scope){frame.lookupFrame=scope;frame.account=scope.account;frame.valid=true;}
    }catch(_){counts.read_errors++;}
   },onLeave(){
    const frame=this.itemLookupFrame,stack=itemLookupFrames.get(this.threadId);if(!frame||!stack)return;
    const at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);if(!stack.length)itemLookupFrames.delete(this.threadId);
   }
  }));
  handles.push(Interceptor.attach(b.add(0x3da44e0),{
   onEnter(args){counts.period_calls++;this.allow=false;try{
    if(args[1].isNull()||!localOwner(args[0]))return;
    this.tid=args[1].add(8).readS32();if(recharge(this.tid))return;
    this.window=windows.get(this.tid);this.allow=active(this.window);
   }catch(error){counts.read_errors++;}},
   onLeave(result){if(!this.allow)return;const original=result.toInt32();if(!(original&255)||!active(this.window))return;result.replace(0);changed('period',original,{product_tid:this.tid});}
  }));
  installVisibilityRouting();
 }catch(error){for(const handle of handles){try{handle.detach();}catch(_) {}}return stop('attach_failed',{error:String(error)});}
 // This gate answers only whether the purchase needs a NEW character slot.
 // The native loop includes already-owned characters. At the absolute cap,
 // those must not block a mixed bundle's other contents before its request.
 // All other eligibility, payment and final grants stay in their original flow.
 function installOwnedCharacterGate(){
  if(LauncherEntrySignatures.shopSlotPurchaseVerified!==true){emit('native_shop_slot_purchase_disabled',{reason:'unverified_signatures'});return;}
  const catalog=new Map(),limit=cfg.character_slot_limit;
  try{
   if(!Number.isInteger(limit)||limit<=0||limit>2147483647||!Array.isArray(cfg.character_slot_bundles)||cfg.character_slot_bundles.length>10000)throw Error('slot_catalog');
   for(const row of cfg.character_slot_bundles){
    if(!Array.isArray(row)||row.length!==5)throw Error('slot_row');
    const [shop,tid,characters,gift,other]=row,key=shop+':'+tid;
    if(!pairs.has(key)||recharge(tid)||!Array.isArray(characters)||!characters.length||characters.length>64||
       new Set(characters).size!==characters.length||characters.some(t=>!Number.isInteger(t)||t<=0||t>2147483647)||
       !Number.isSafeInteger(gift)||gift<=0||!Number.isSafeInteger(other)||other<=0||catalog.has(key))throw Error('slot_contents');
    catalog.set(key,{characters,window:pairs.get(key)});
   }
  }catch(error){emit('native_shop_slot_purchase_disabled',{reason:'catalog_guard',error:String(error)});return;}
  const resolveWeak=new NativeFunction(b.add(0x17893e0),'pointer',['pointer']);
  const characterByTid=new NativeFunction(b.add(0x40fa6a0),'pointer',['pointer','int']);
  const buys=new Map(),rooms=new Map(),slotHandles=[];
  const top=(map,thread)=>(map.get(thread)||[]).slice(-1)[0];
  const push=(map,thread,frame)=>{const stack=map.get(thread)||[];stack.push(frame);map.set(thread,stack);};
  const pop=(map,thread,frame)=>{const stack=map.get(thread)||[],at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);if(!stack.length)map.delete(thread);};
  const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
  function selection(ui){
   const selected=resolveWeak(ui.add(0x718));if(!live(selected))return null;
   const product=selected.add(0x40).readPointer();if(!live(product))return null;
   const row=product.add(0x28).readPointer();if(row.isNull())return null;
   const tid=row.add(8).readS32(),shop=product.add(0x84).readS32(),rule=catalog.get(shop+':'+tid);
   return rule&&active(rule.window)?{selected,product,tid,shop,rule}:null;
  }
  function stillCurrent(buy){
   const account=localAccount(buy.ui),now=selection(buy.ui);
   return !!account&&account.equals(buy.account)&&!!now&&now.selected.equals(buy.choice.selected)&&
    now.product.equals(buy.choice.product)&&now.tid===buy.choice.tid&&now.shop===buy.choice.shop;
  }
  try{
   slotHandles.push(Interceptor.attach(b.add(0x4d01220),{
    onEnter(args){
     // An invalid nested invocation is a barrier, never an outer authorization.
     const buy={valid:false,ui:args[0]};this.slotBuy=buy;push(buys,this.threadId,buy);
     try{buy.account=localAccount(buy.ui);buy.choice=buy.account&&selection(buy.ui);buy.valid=!!buy.choice;}
     catch(_){counts.read_errors++;}
    },onLeave(){if(this.slotBuy)pop(buys,this.threadId,this.slotBuy);}
   }));
   slotHandles.push(Interceptor.attach(b.add(0x40fa930),{
    onEnter(args){
     const room={valid:false};this.slotRoom=room;push(rooms,this.threadId,room);
     try{
      const buy=top(buys,this.threadId);
      if(!this.returnAddress.equals(b.add(0x4d017b6))||!buy||!buy.valid||!args[0].equals(buy.account)||!stillCurrent(buy))return;
      room.valid=true;room.buy=buy;room.account=args[0];room.count=null;room.capacity=null;
     }catch(_){counts.read_errors++;}
    },onLeave(result){
     const room=this.slotRoom;if(!room)return;pop(rooms,this.threadId,room);
     try{
      if(!room.valid||result.toInt32()!==0||top(buys,this.threadId)!==room.buy||room.count!==limit||room.capacity!==limit||!stillCurrent(room.buy))return;
      for(const tid of room.buy.choice.rule.characters){
       const character=characterByTid(room.account,tid);
       // The getter returns template objects for unowned characters as well.
       // The native owned-list builder admits only a positive instance UID.
       if(!live(character)||BigInt(character.add(0x30).readS64().toString())<=0n)return;
      }
      if(!stillCurrent(room.buy))return;
      result.replace(1);
      emit('native_shop_owned_character_purchase_continued',{shop_tid:room.buy.choice.shop,product_tid:room.buy.choice.tid,
       owned_count:room.count,capacity:room.capacity,characters_already_owned:true,server_purchase_required:true});
     }catch(_){counts.read_errors++;}
    }
   }));
   slotHandles.push(Interceptor.attach(b.add(0x40fa0c0),{
    onEnter(args){this.slotCount=null;const room=top(rooms,this.threadId);
     if(room&&room.valid&&this.returnAddress.equals(b.add(0x40fa957))&&args[0].equals(room.account))this.slotCount={room,out:args[1]};
    },onLeave(result){try{
     const sample=this.slotCount;if(!sample||top(rooms,this.threadId)!==sample.room||sample.out.isNull()||!result.equals(sample.out))return;
     const n=sample.out.add(8).readS32(),capacity=sample.out.add(12).readS32();
     if(n>=0&&capacity>=n)sample.room.count=n;
    }catch(_){counts.read_errors++;}}
   }));
   slotHandles.push(Interceptor.attach(b.add(0x4111d80),{
    onEnter(args){this.slotCapacity=null;try{const room=top(rooms,this.threadId);
     if(!room||!room.valid||!this.returnAddress.equals(b.add(0x40fa964))||(args[1].toInt32()&255)!==3)return;
     let inventory=room.account.add(0x318).readPointer();if(inventory.isNull())inventory=room.account.add(0x310).readPointer();
     if(!inventory.isNull()&&args[0].equals(inventory))this.slotCapacity=room;
    }catch(_){counts.read_errors++;}},onLeave(result){
     if(this.slotCapacity&&top(rooms,this.threadId)===this.slotCapacity)this.slotCapacity.capacity=result.toInt32();
    }
   }));
  }catch(error){for(const handle of slotHandles){try{handle.detach();}catch(_) {}}emit('native_shop_slot_purchase_disabled',{reason:'attach_failed',error:String(error)});return;}
  emit('native_shop_slot_purchase_ready',{bundles:catalog.size,character_slot_limit:limit,owned_characters_only:true,server_purchase_required:true});
 }
 installOwnedCharacterGate();
 if(visibilityRoutingReady)emit('native_shop_visibility_ready',{active:true,protocol_revision:773919,pairs:pairs.size,products:windows.size,catalog_sha256:cfg.catalog_sha256,
  country_code:cfg.country_code,policy_source:cfg.policy_source,category_caller_rvas:callerNames,utc_sale_window:true,recharge_type_unchanged:true});
 else emit('native_shop_visibility_unavailable',{active:false,reason:'All visibility routes failed',period_hook_retained:true,game_lifetime_action:false});
 setInterval(()=>emit('native_shop_visibility_counts',{...visibilityCounts(),paint_lookup_entries:{...paintLookups}}),15000);
})();
