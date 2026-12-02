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
 const categoryScopes=[
  [0x463cd80,'48895c240848896c24104889742418574883ec20418b5808'],
  [0x463ce30,'4055535657488dac2458fcffff4881eca8040000488b05dd'],
  [0x463d3e0,'488954241048894c2408535741554881ec900000004c8be9']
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
 // The native reverse lookup checks sale and visibility before it copies and
 // filters every candidate's contents. The ordinary product implementation
 // cannot add an item outside its raw rows. Uncertain references still use
 // the original checks.
 function matchCode(address,expected){
  const actual=Array.from(new Uint8Array(b.add(address).readByteArray(expected.length/2)),value=>value.toString(16).padStart(2,'0')).join('');
  if(actual!==expected)throw Error('instruction_'+address.toString(16));
 }
 const targetProductLayout=(()=>{
  if(!cosmeticLookupVerified)return null;
  try{
   for(const [address,expected] of [[0x4130bc0,'418bf8488bf1e8c5cc19034533ed488b'],
    [0x413105d,'e87e34c7ff84c00f85ad000000488bce'],[0x4131084,'ff90d0020000488b18486340084c69f0'],
    [0x41310a7,'e89492c5ff3938740e4881c398000000'],[0x46391b0,'405741564883ec484c8bf2488bf9488b'],
    [0x1275770,'48895c24084889742410574883ec2041'],[0x12757f0,'4d8908488d8098000000488b4af84d8d'],
    [0x3d8a340,'40534883ec20440fb64a30488bd9c701'],[0x12d5ec0,'40534883ec20488bd9e8221800004885'],
    [0x1152da0,'488b4128488902488bc2c3cccccccccc'],[0x12d76f0,'448b0d9d539a0a4585c9744a488b058d']])matchCode(address,expected);
   if(!b.add(0x8f9edc8).readPointer().equals(b.add(0x1152da0)))throw Error('item_name_slot');
   return {readRegistry:new NativeFunction(b.add(0x12d76f0),'pointer',[]),
    rawItems:b.add(0x46391b0),periodReturn:b.add(0x4131062)};
  }catch(error){emit('native_shop_target_filter_unavailable',{reason:String(error)});return null;}
 })();
 const itemCopyLookup=(()=>{
  if(!targetProductLayout)return null;
  try{
   matchCode(0x12757db,'4c8d1dde95d207488d3da79acf070f1f');
   matchCode(0x1275849,'4d899868ffffff0fb64a88888838ff');
   matchCode(0x12d61f0,'4889742418574883ec30488bf9e8ee');
   matchCode(0x12eccd0,'0fb641303c010f84249ef1ff3c020f84');
   const vtable=b.add(0x8f9edc0);
   if(!vtable.add(0x10).readPointer().equals(b.add(0x12eccd0)))throw Error('item_type_slot');
   return {vtable,readTid:new NativeFunction(b.add(0x3d8a340),'pointer',['pointer','pointer'])};
  }catch(error){emit('native_shop_unresolved_item_filter_unavailable',{reason:String(error)});return null;}
 })();
 const itemTidTags=new Set([1,2,3,4,5,7,8,9,10,12,13,15,16]);
 const itemTidCache=new Map();
 let itemRegistry=null,itemVersion=-1;
 let periodRouter=null;
 function resolvedItemTid(item,type,version,name){
  if(item.add(8).readPointer().isNull()||item.add(0x20).readU32()!==version||
     !item.add(0x10).readPointer().equals(name))return 0;
  const reference=item.add(0x18).readPointer();
  return reference.isNull()?0:reference.add(type===4?0x10:8).readS32();
 }
 function lookupItemTid(item,type,registry,version,helper){
  const name=item.add(0x28).readPointer();
  if(name.isNull())return 0;
  const raw=resolvedItemTid(item,type,version,name);
  if(raw>0)return raw;
  if(!itemCopyLookup)return 0;
  if(!itemRegistry||!itemRegistry.equals(registry)||itemVersion!==version){
   itemTidCache.clear();itemRegistry=registry;itemVersion=version;
  }
  const key=type+':'+name,known=itemTidCache.get(key);
  if(known!==undefined){counts.target_item_tid_cache_hits++;return known;}
  if(!helper.itemCopy)helper.itemCopy=Memory.alloc(0x9c);
  const copy=helper.itemCopy,out=copy.add(0x98);
  Memory.copy(copy,item,0x98);copy.writePointer(itemCopyLookup.vtable);
  // The original array-copy constructor uses this vtable and these fields.
  // Resolve the copied reference as the original matcher would, never the row.
  counts.target_item_tid_resolves++;
  if(!itemCopyLookup.readTid(out,copy).equals(out))return 0;
  const current=targetProductLayout.readRegistry();
  if(current.isNull()||!current.equals(registry)||current.add(0x30).readU32()!==version||
     !item.add(0x28).readPointer().equals(name)||item.add(0x30).readU8()!==type)return 0;
  const tid=out.readS32();
  if(tid<=0||tid!==resolvedItemTid(copy,type,version,name))return 0;
  if(itemRegistry.equals(registry)&&itemVersion===version){
   if(itemTidCache.size>=32768)itemTidCache.clear();
   itemTidCache.set(key,tid);
  }
  return tid;
 }
 function excludesTarget(product,row,helper){
  if(!targetProductLayout||!helper||helper.itemTid<=0)return false;
  try{
   const vtable=product.readPointer();
   if(vtable.isNull()||!vtable.add(0x2d0).readPointer().equals(targetProductLayout.rawItems))return false;
   const count=row.add(0x50).readS32(),capacity=row.add(0x54).readS32(),items=row.add(0x48).readPointer();
   if(count<0||count>128||capacity<count)return false;
   if(count===0)return true;
   if(items.isNull())return false;
   const registry=targetProductLayout.readRegistry();if(registry.isNull())return false;
   const version=registry.add(0x30).readU32();
   for(let index=0;index<count;index++){
    const item=items.add(index*0x98),type=item.add(0x30).readU8();
    if(!itemTidTags.has(type))return false;
    const tid=lookupItemTid(item,type,registry,version,helper);
    if(tid<=0||tid===helper.itemTid)return false;
   }
   const current=targetProductLayout.readRegistry();
   return current.equals(registry)&&current.add(0x30).readU32()===version;
  }catch(_){return false;}
 }
 const exactProductFrames=(()=>{
  const paths=new Map();
  if(!cosmeticLookupVerified)return paths;
  try{
   matchCode(0x4130b90,'48895c24184c894c24205556574154415541564157488d6c24f04881ec10010000');
   matchCode(0x4131176,'488b9c24600100004881c410010000415f415e415d415c5f5e5dc3');
  }catch(error){emit('native_shop_exact_frame_unavailable',{reason:String(error)});return paths;}
  // The outfit click calls the helper directly. Both paint wrappers have a
  // saved, unhooked return slot, but their exact return addresses differ.
  for(const [helperReturn,uiReturns,direct,body,bodyBytes,call,callBytes] of [
   [0x4896bd6,[0x4896bd6],true,0x4896ad0,'4883ec504c8bea488bf1e8f171fefe4d',0x4896bd1,'e8ba9f89ff8b5dd8eb0c8bdf48897dd0'],
   [0x3da4267,[0x4897035],false,0x3da4230,'44884c2420534883ec308bdae84fbf38',0x3da4262,'e829c93800837c242800488d4c24207e'],
   [0x3da437e,[0x487b290,0x487a70a],false,0x3da4340,'48895c240844884c2420574883ec308b',0x3da4379,'e812c83800488b442428488b5c242085']
  ]){
   try{
    matchCode(body,bodyBytes);matchCode(call,callBytes);
    paths.set(b.add(helperReturn).toString(),{direct,uiReturns:uiReturns.map(rva=>b.add(rva))});
   }catch(error){emit('native_shop_exact_frame_unavailable',{reason:String(error)});}
  }
  return paths;
 })();
 function exactLookupPath(scope,stack,caller){
  const path=exactProductFrames.get(caller?.toString());
  if(!path||!path.uiReturns.some(address=>address.equals(scope.lookupReturn)))return null;
  try{
   if(path.direct)return stack.add(0x70).equals(scope.stack)?path:null;
   const wrapperReturn=stack.add(0x40);
   return wrapperReturn.compare(scope.stack)<0&&wrapperReturn.readPointer().equals(scope.lookupReturn)?path:null;
  }catch(_){return null;}
 }
 function hasNativeProductFrame(helper,product,cpu){
  // Frida provides the predicate's saved entry SP to both callbacks.
  if(!helper.uiReturn||helper.uiReturn.isNull()||!cpu||!cpu.rbp||!cpu.rsi)return false;
  try{
   const path=exactLookupPath(helper.lookupFrame,helper.stack,helper.caller);
   // Gum can replace the helper's own return slot after onEnter.
   // The recorded logical return and the enclosing UI slot stay stable.
   return cpu.rsp.equals(helper.stack.sub(0x150))&&cpu.rbp.equals(helper.stack.sub(0x48))&&cpu.rsi.equals(product)&&
    !!path&&
    helper.lookupFrame.stack.readPointer().equals(helper.uiReturn);
  }catch(_){return false;}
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
 function trimFrames(frames,thread,stackPointer){
  const stack=frames.get(thread)||[];
  // Windows x64 stacks grow down. An equal/higher SP cannot still be inside
  // that UI entry, even if native exception unwinding skipped onLeave.
  let trimmed=false;
  while(stack.length&&stack[stack.length-1].stack&&stack[stack.length-1].stack.compare(stackPointer)<=0){
   stack.pop();trimmed=true;
  }
  if(!stack.length)frames.delete(thread);
  if(trimmed&&frames===itemLookupFrames&&periodRouter)periodRouter.select(thread,stack[stack.length-1]?.periodScope);
  return stack;
 }
 function cosmeticOwner(context,thread,cpu,helperCaller){
  if(!cosmeticLookupVerified||!cpu||!cpu.rsp)return null;
  const stack=trimFrames(lookupFrames,thread,cpu.rsp),frame=stack[stack.length-1];
  if(!frame||!frame.account||!frame.stack||!frame.caller)return null;
  // A deeper stack alone does not prove this UI call is active. Unknown
  // layouts keep the original full unwind and exact return-address checks.
  if(!exactLookupPath(frame,cpu.rsp,helperCaller)){
   counts.cosmetic_unwind_calls++;
   const trace=Thread.backtrace(cpu,Backtracer.ACCURATE);
   if(!trace.some(address=>address.equals(frame.caller))||!trace.some(address=>address.equals(frame.lookupReturn)))return null;
  }
  const uiAccount=localAccount(frame.ui),productAccount=localAccount(context);
  return uiAccount&&productAccount&&uiAccount.equals(frame.account)&&productAccount.equals(frame.account)?frame:null;
 }
 function currentItemLookup(thread,cpu){
  if(!cpu||!cpu.rsp)return null;
  const stack=trimFrames(itemLookupFrames,thread,cpu.rsp),helper=stack[stack.length-1];
  if(!helper||!helper.valid)return null;
  const scopes=trimFrames(lookupFrames,thread,cpu.rsp);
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
 const counts={period_calls:0,period_overrides:0,visibility_calls:0,visibility_overrides:0,read_errors:0,item_lookup_calls:0,cosmetic_unwind_calls:0,
  target_period_exclusions:0,target_visibility_exclusions:0,cosmetic_exact_return_frames:0,
  target_period_skips:0,target_visibility_skips:0,target_item_tid_resolves:0,target_item_tid_cache_hits:0};
 const paintLookups={detail:0,inventory:0,preview_list:0};
 let outfitLookupReports=0;
 const changed=(kind,original,fields)=>{counts[kind+'_overrides']++;if(counts[kind+'_overrides']<=12)emit('native_shop_visibility_override',{kind,original_int32:original,original_low8:original&255,replacement:0,...fields});};

 function skipUnrelatedProduct(call,object,row,kind){
  const helper=currentItemLookup(call.threadId,call.context);
  if(!excludesTarget(object,row,helper))return false;
  counts['target_'+kind+'_exclusions']++;
  // These two exact predicate results only branch to the same native next
  // candidate. With no requested item, its product cannot enter the results.
  if(hasNativeProductFrame(helper,object,call.context))call.targetSkip={helper,object,row};
  return true;
 }
 function applyTargetSkip(call,result,kind){
  const skip=call.targetSkip;if(!skip)return;
  try{
   if(currentItemLookup(call.threadId,call.context)!==skip.helper||
      !hasNativeProductFrame(skip.helper,skip.object,call.context)||
      !skip.object.add(0x28).readPointer().equals(skip.row))return;
   if(!(result.toInt32()&255)&&excludesTarget(skip.object,skip.row,skip.helper)){
    result.replace(1);counts['target_'+kind+'_skips']++;
   }
  }catch(_){counts.read_errors++;}
 }

 // Scope tracking only controls when the listener is needed. This handler
 // still makes every decision using the original callers and account checks.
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
      if(skipUnrelatedProduct(this,object,row,'visibility'))return;
      this.lookupHelper=itemLookupOwner(object,this.threadId,this.context);
      if(!this.lookupHelper)return;
      this.lookupFrame=this.lookupHelper.lookupFrame;
      this.exactProductFrame=hasNativeProductFrame(this.lookupHelper,object,this.context);
    }
    this.caller=caller;this.allow=true;
   }catch(error){counts.read_errors++;}},
   onLeave(result){
    if(this.targetSkip){applyTargetSkip(this,result,'visibility');return;}
    if(!this.allow)return;
    const original=result.toInt32();
    if(!(original&255)||!active(this.window))return;
    if(this.lookupFrame){
     try{
      if(currentItemLookup(this.threadId,this.context)!==this.lookupHelper)return;
      if(this.exactProductFrame&&hasNativeProductFrame(this.lookupHelper,this.product,this.context)){
       counts.cosmetic_exact_return_frames++;
       if(itemLookupOwner(this.product,this.threadId,this.context)!==this.lookupHelper)return;
      }else if(cosmeticOwner(this.product,this.threadId,this.context)!==this.lookupFrame)return;
      if(this.product.add(0x84).readS32()!==this.shop)return;
      const row=this.product.add(0x28).readPointer();
      if(row.isNull()||row.add(8).readS32()!==this.tid)return;
     }catch(_){counts.read_errors++;return;}
    }
    result.replace(0);changed('visibility',original,{shop_tid:this.shop,product_tid:this.tid,caller_rva:this.caller});
   }
  };
 let scopedVisibility=false,visibilityHandle=null,visibilityRoutingReady=false,routingErrors=0;
 const categoryFrames=new Map();
 function routingError(phase,error){
  counts.read_errors++;if(routingErrors++<3)try{emit('native_shop_visibility_routing_error',{phase,error:String(error),
   affects:'visibility routing only',game_lifetime_action:false});}catch(_){}
 }
 function keepGlobalVisibility(reason){
  scopedVisibility=false;
  try{
   if(!visibilityHandle)visibilityHandle=Interceptor.attach(b.add(0x46394f0),visibilityHandlers);
   Interceptor.flush();visibilityRoutingReady=true;
   emit('native_shop_visibility_routing_fallback',{reason,mode:'original_full_JS_checks'});
  }catch(error){visibilityRoutingReady=false;routingError('global_visibility_attach',error);}
 }
 function syncVisibilityHook(){
  if(!scopedVisibility)return;
  const needed=lookupFrames.size>0||categoryFrames.size>0;
  if(needed&&!visibilityHandle)try{
   visibilityHandle=Interceptor.attach(b.add(0x46394f0),visibilityHandlers);
   Interceptor.flush();
  }catch(error){routingError('scoped_visibility_attach',error);keepGlobalVisibility('dynamic_attach_failed');}
  else if(!needed&&visibilityHandle)try{
   visibilityHandle.detach();visibilityHandle=null;
   Interceptor.flush();
  }catch(error){routingError('scoped_visibility_detach',error);keepGlobalVisibility('dynamic_detach_unconfirmed');}
 }
 function installVisibilityRouting(){
  const scopeHandles=[];
  try{
   // Also pin the containing function entries before using them to scope the
   // existing exact category callers. Unknown entries retain the old route.
   for(const [rva,hex] of categoryScopes){
    const bytes=new Uint8Array(b.add(rva).readByteArray(hex.length/2));
    if(bytes.length!==hex.length/2||bytes.some((value,index)=>value!==parseInt(hex.slice(index*2,index*2+2),16)))
     throw Error('category_scope_signature_'+rva.toString(16));
   }
   for(const [rva] of categoryScopes)scopeHandles.push(Interceptor.attach(b.add(rva),{
    onEnter(){
     const stackPointer=this.context&&this.context.rsp;
     if(!stackPointer||stackPointer.isNull()){keepGlobalVisibility('category_scope_context_missing');return;}
     trimFrames(lookupFrames,this.threadId,stackPointer);
     const stack=trimFrames(categoryFrames,this.threadId,stackPointer);
     const frame={stack:stackPointer};this.categoryFrame=frame;
     stack.push(frame);categoryFrames.set(this.threadId,stack);syncVisibilityHook();
    },
    onLeave(){
     const frame=this.categoryFrame,stack=categoryFrames.get(this.threadId);if(!frame||!stack)return;
     const at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);
     if(!stack.length)categoryFrames.delete(this.threadId);
     syncVisibilityHook();
    }
   }));
   Interceptor.flush();scopedVisibility=true;visibilityRoutingReady=true;syncVisibilityHook();
   if(scopedVisibility)emit('native_shop_visibility_scoped_ready',{ordinary_callers:callerNames,cosmetic_caller:'0x4131072'});
  }catch(error){
   for(const handle of scopeHandles)try{handle.detach();}catch(detachError){routingError('category_scope_detach',detachError);}
   routingError('category_scope_install',error);keepGlobalVisibility('category_scope_unavailable');
  }
 }

 const periodHandlers={
  onEnter(args){counts.period_calls++;this.allow=false;try{
   if(args[1].isNull())return;
   this.tid=args[1].add(8).readS32();if(recharge(this.tid))return;
   this.window=windows.get(this.tid);
   if(!active(this.window))return;
   if(targetProductLayout&&this.returnAddress?.equals(targetProductLayout.periodReturn)&&!args[0].isNull()&&
      args[0].add(0x28).readPointer().equals(args[1])&&skipUnrelatedProduct(this,args[0],args[1],'period'))return;
   this.allow=localOwner(args[0]);
  }catch(error){counts.read_errors++;}},
  onLeave(result){
   if(this.targetSkip){applyTargetSkip(this,result,'period');return;}
   if(!this.allow)return;const original=result.toInt32();if(!(original&255)||!active(this.window))return;
   result.replace(0);changed('period',original,{product_tid:this.tid});
  }
 };

 function installPeriodRouter(address){
  if(!targetProductLayout||!exactProductFrames.size||typeof CModule==='undefined')return null;
  let replaced=false;
  try{
   // Reuse the pinned reverse lookup. The blocked branch leads directly to
   // its next candidate, before content construction or purchase eligibility.
   const catalog=Array.from(windows.keys()).sort((a,b)=>a-b);
   const tids=Memory.alloc(catalog.length*4),slots=Memory.alloc(64*64),stats=Memory.alloc(16);
   for(let i=0;i<catalog.length;i++)tids.add(i*4).writeS32(catalog[i]);
   const readSelf=Module.getExportByName('kernel32.dll','ReadProcessMemory');
   const getLastError=Module.getExportByName('kernel32.dll','GetLastError');
   const setLastError=Module.getExportByName('kernel32.dll','SetLastError');
   const checkBlocked=new NativeCallback((object,row,raw,caller,thread,rsp,rbp,rsi)=>{
    try{
     const call={threadId:thread,returnAddress:caller,context:{rsp,rbp,rsi}};
     const args=[object,row];
     // The original predicate reads time and game state. For a blocked
     // result apply the existing authenticated window check before returning.
     periodHandlers.onEnter.call(call,args);
     let value=raw;
     periodHandlers.onLeave.call(call,{toInt32:()=>value,replace:next=>{value=next;}});
     return value;
    }catch(_){counts.read_errors++;return raw;}
   },'int',['pointer','pointer','int','pointer','uint','pointer','pointer','pointer']);
   const native=new CModule(
    '#include <glib.h>\n'+
    '#include <gum/guminterceptor.h>\n'+
    'typedef guint64 Word;\n'+
    'typedef struct { Word sp, ui_sp, ui_return, helper_slot, helper_return; guint tid, thread; } Scope;\n'+
    'typedef struct { volatile gint lock, disabled; Scope scope; } Slot;\n'+
    'extern Slot lookup_slots[];\n'+
    'extern gint counters[];\n'+
    'extern const gint catalog_tids[];\n'+
    'extern guint8 raw_items;\n'+
    'extern guint8 period_return;\n'+
    'extern guint8 *read_registry(void);\n'+
    'extern gint read_self(gpointer, const void *, void *, Word, Word *);\n'+
    'extern guint get_last_error(void);\n'+
    'extern void set_last_error(guint);\n'+
    'extern gint stock_period(guint8 *, guint8 *);\n'+
    'extern gint check_blocked(guint8 *, guint8 *, gint, gpointer, guint, Word, Word, Word);\n'+
    'static gboolean lock_slot(Slot *slot) {\n'+
    ' if (g_atomic_int_add(&slot->lock, 1) == 0) return TRUE;\n'+
    ' g_atomic_int_add(&slot->lock, -1); return FALSE;\n'+
    '}\n'+
    'void select_scope(guint thread, const Scope *scope) {\n'+
    ' Slot *slot = lookup_slots + (thread & 63u);\n'+
    ' if (!lock_slot(slot)) { g_atomic_int_add(&slot->disabled, 1); return; }\n'+
    ' if (g_atomic_int_add(&slot->disabled, 0) == 0) {\n'+
    '  if (scope != 0) slot->scope = *scope;\n'+
    '  else if (slot->scope.thread == thread) slot->scope.thread = 0;\n'+
    ' }\n'+
    ' g_atomic_int_add(&slot->lock, -1);\n'+
    '}\n'+
    'static gboolean read_scope(guint thread, Scope *scope) {\n'+
    ' Slot *slot = lookup_slots + (thread & 63u);\n'+
    ' if (!lock_slot(slot)) return FALSE;\n'+
    ' *scope = slot->scope;\n'+
    ' g_atomic_int_add(&slot->lock, -1);\n'+
    ' return g_atomic_int_add(&slot->disabled, 0) == 0 && scope->thread == thread && scope->tid > 0;\n'+
    '}\n'+
    'static gboolean in_catalog(gint tid) {\n'+
    ' guint lo = 0, hi = '+catalog.length+'u;\n'+
    ' while (lo < hi) { guint mid = lo + (hi - lo) / 2u;\n'+
    '  if (catalog_tids[mid] == tid) return TRUE;\n'+
    '  if (catalog_tids[mid] < tid) lo = mid + 1u; else hi = mid; }\n'+
    ' return FALSE;\n'+
    '}\n'+
    'static gboolean safe_read(const void *source, void *dest, Word size) {\n'+
    ' return read_self((gpointer) ~(Word) 0, source, dest, size, 0) != 0;\n'+
    '}\n'+
    'static gboolean unrelated(GumCpuContext *cpu, guint thread, guint8 *product, guint8 *row) {\n'+
    ' Scope scope; guint8 *vtable, *getter, *items, *registry; guint version, after; gint count, i;\n'+
    ' guint8 content[16 * 0x98];\n'+
    ' if (!product || !row || cpu->rsi != (Word) product || !read_scope(thread, &scope) ||\n'+
    '     cpu->rsp + 0x150 != scope.sp || cpu->rbp + 0x48 != scope.sp || (guint) cpu->rdi != scope.tid ||\n'+
    '     scope.ui_sp <= scope.sp || scope.ui_sp - scope.sp > 0x100000 ||\n'+
    '     (!scope.helper_slot && scope.sp + 0x70 != scope.ui_sp) ||\n'+
    '     (scope.helper_slot && *(Word *) scope.helper_slot != scope.helper_return) ||\n'+
    '     *(Word *) scope.ui_sp != scope.ui_return ||\n'+
    '     (*(guint *) (product + 8) & 0x60000030u) || *(guint8 **) (product + 0x28) != row ||\n'+
    '     !in_catalog(*(gint *) (row + 8))) return FALSE;\n'+
    ' vtable = *(guint8 **) product;\n'+
    ' if (!vtable || !safe_read(vtable + 0x2d0, &getter, sizeof(getter)) || getter != &raw_items) return FALSE;\n'+
    ' count = *(gint *) (row + 0x50);\n'+
    ' if (count < 0 || count > 16 || *(gint *) (row + 0x54) < count) return FALSE;\n'+
    ' if (count == 0) return TRUE;\n'+
    ' items = *(guint8 **) (row + 0x48); registry = read_registry();\n'+
    ' if (!items || !registry || !safe_read(registry + 0x30, &version, sizeof(version)) ||\n'+
    '     !safe_read(items, content, count * 0x98)) return FALSE;\n'+
    ' for (i = 0; i < count; i++) {\n'+
    '  guint8 *item = content + (i * 0x98), *reference; guint tag = item[0x30]; gint tid;\n'+
    '  if (tag > 16 || ((0x1b7beu >> tag) & 1u) == 0 || !*(Word *) (item + 0x08) ||\n'+
    '      *(guint *) (item + 0x20) != version || !*(Word *) (item + 0x28) ||\n'+
    '      *(Word *) (item + 0x10) != *(Word *) (item + 0x28)) return FALSE;\n'+
    '  reference = *(guint8 **) (item + 0x18);\n'+
    '  if (!reference || !safe_read(reference + (tag == 4 ? 0x10 : 8), &tid, sizeof(tid))) return FALSE;\n'+
    '  if (tid <= 0 || (guint) tid == scope.tid) return FALSE;\n'+
    ' }\n'+
    ' return read_registry() == registry && safe_read(registry + 0x30, &after, sizeof(after)) && after == version;\n'+
    '}\n'+
    'gint route_period(guint8 *product, guint8 *row) {\n'+
    ' GumInvocationContext *ic = gum_interceptor_get_current_invocation();\n'+
    ' gpointer caller; GumCpuContext *cpu; guint thread, error; gint result;\n'+
    ' g_atomic_int_add(counters, 1);\n'+
    ' if (!ic || !ic->cpu_context) return stock_period(product, row);\n'+
    ' cpu = ic->cpu_context; caller = gum_invocation_context_get_return_address(ic);\n'+
    ' thread = gum_invocation_context_get_thread_id(ic);\n'+
    ' if (caller == &period_return) {\n'+
    '  gboolean skip;\n'+
    '  error = get_last_error(); skip = unrelated(cpu, thread, product, row); set_last_error(error);\n'+
    '  if (skip) { g_atomic_int_add(counters + 1, 1); return 1; }\n'+
    ' }\n'+
    ' result = stock_period(product, row);\n'+
    ' if ((result & 255) == 0) { g_atomic_int_add(counters + 2, 1); return result; }\n'+
    ' g_atomic_int_add(counters + 3, 1);\n'+
    ' error = get_last_error();\n'+
    ' result = check_blocked(product, row, result, caller, thread, cpu->rsp, cpu->rbp, cpu->rsi);\n'+
    ' set_last_error(error); return result;\n'+
    '}\n',
    {lookup_slots:slots,counters:stats,catalog_tids:tids,raw_items:targetProductLayout.rawItems,
     period_return:targetProductLayout.periodReturn,read_registry:b.add(0x12d76f0),read_self:readSelf,
     get_last_error:getLastError,set_last_error:setLastError,
     stock_period:address,check_blocked:checkBlocked});
   const selectScope=new NativeFunction(native.select_scope,'void',['uint','pointer']);
   Interceptor.replace(address,native.route_period);replaced=true;Interceptor.flush();
   emit('native_shop_period_router_ready',{active:true,cosmetic_caller:'0x4131062',native_blocked_only:true});
   return {
    native,checkBlocked,tids,slots,stats,
    select(thread,scope){selectScope(thread,scope||ptr(0));},
    scope(frame,path,thread){
     if(!path||frame.itemTid<=0||!frame.uiReturn||frame.uiReturn.isNull())return null;
     const slot=path.direct?ptr(0):frame.stack.add(0x40);
     const original=path.direct?ptr(0):slot.readPointer();
     if(!path.direct&&original.isNull())return null;
     const data=Memory.alloc(48);
     data.writePointer(frame.stack);
     data.add(8).writePointer(frame.lookupFrame.stack);
     data.add(16).writePointer(frame.uiReturn);
     data.add(24).writePointer(slot);
     data.add(32).writePointer(original);
     data.add(40).writeU32(frame.itemTid);
     data.add(44).writeU32(thread);
     return data;
    },
    detach(){Interceptor.revert(address);Interceptor.flush();},
    report(){
     return {period_calls:stats.readU32(),native_period_skips:stats.add(4).readU32(),
      native_period_stock_passes:stats.add(8).readU32(),native_period_js_decisions:stats.add(12).readU32()};
    }
   };
  }catch(error){
   if(replaced)try{Interceptor.revert(address);Interceptor.flush();}catch(_){}
   try{emit('native_shop_period_router_unavailable',{reason:String(error)});}catch(_){}
   return null;
  }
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
     stack=trimFrames(lookupFrames,this.threadId,frame.stack);
     trimFrames(categoryFrames,this.threadId,frame.stack);
     frame.account=localAccount(frame.ui);
    }catch(_){counts.read_errors++;}
    stack.push(frame);lookupFrames.set(this.threadId,stack);syncVisibilityHook();
   },onLeave(){
    const frame=this.cosmeticFrame,stack=lookupFrames.get(this.threadId);if(!frame||!stack)return;
    const at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);if(!stack.length)lookupFrames.delete(this.threadId);syncVisibilityHook();
   }
  }));
  if(cosmeticLookupVerified)handles.push(Interceptor.attach(b.add(0x4130b90),{
   onEnter(args){
    counts.item_lookup_calls++;
    const frame={stack:this.context.rsp,caller:this.returnAddress,valid:false,lookupFrame:null,account:null};this.itemLookupFrame=frame;
    let stack=itemLookupFrames.get(this.threadId)||[];
    if(frame.stack){
     stack=trimFrames(itemLookupFrames,this.threadId,frame.stack);
     trimFrames(categoryFrames,this.threadId,frame.stack);
    }
    // Every invocation, including an unrelated/reentrant call, is a new
    // barrier. A failed proof never borrows an outer helper's authorization.
    stack.push(frame);itemLookupFrames.set(this.threadId,stack);
    if(periodRouter)periodRouter.select(this.threadId,null);
    try{
     const scope=cosmeticOwner(args[0],this.threadId,this.context,frame.caller);
     if(scope){
      frame.lookupFrame=scope;frame.account=scope.account;frame.valid=true;frame.itemTid=args[2]?.toInt32()||0;
      const path=exactLookupPath(scope,frame.stack,frame.caller);
      if(path){
       frame.uiReturn=scope.stack.readPointer();
       if(path.direct)frame.outfitResults=args[1];
       if(periodRouter)frame.periodScope=periodRouter.scope(frame,path,this.threadId);
      }
     }
    }catch(_){counts.read_errors++;}
    if(periodRouter&&frame.periodScope)periodRouter.select(this.threadId,frame.periodScope);
    syncVisibilityHook();
   },onLeave(){
    const frame=this.itemLookupFrame,stack=itemLookupFrames.get(this.threadId);if(!frame||!stack)return;
    if(outfitLookupReports<8&&frame.outfitResults&&!frame.outfitResults.isNull())try{
     const scope=frame.lookupFrame;
     if(scope.stack.readPointer().equals(frame.uiReturn)&&localAccount(scope.ui)?.equals(frame.account)){
      const productCount=frame.outfitResults.add(8).readS32();
      if(productCount>=0){outfitLookupReports++;emit('native_outfit_purchase_lookup',{item_tid:frame.itemTid,product_count:productCount});}
     }
    }catch(_){counts.read_errors++;}
    const at=stack.lastIndexOf(frame);if(at>=0)stack.splice(at,1);if(!stack.length)itemLookupFrames.delete(this.threadId);
    if(periodRouter)periodRouter.select(this.threadId,stack[stack.length-1]?.periodScope);
   }
  }));
  const periodAddress=b.add(0x3da44e0);
  periodRouter=installPeriodRouter(periodAddress);
  handles.push(periodRouter||Interceptor.attach(periodAddress,periodHandlers));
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
 setInterval(()=>emit('native_shop_visibility_counts',{...counts,...(periodRouter?periodRouter.report():{}),
  visibility_count_scope:scopedVisibility?'active_compatibility_scopes':'global_handler',
  visibility_interceptor_armed:visibilityHandle!==null,paint_lookup_entries:{...paintLookups}}),15000);
})();
