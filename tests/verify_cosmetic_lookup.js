'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../backend/tools/launcher_shop_bridge.js'),'utf8');
// Fixed independently observed target addresses/bytes, not scraped from the bridge.
const SIG={0x3da44e0:'48896c24184889742420574883ec6048',0x46394f0:'48895c2408574883ec20488b01488bd9',
0x463d62b:'e8c0beffff84c0755b',0x463d1fb:'e8f0c2ffff84c07559',0x463cdfa:'e8f1c6ffff84c07514',
0x4896ac0:'4885d20f849d04000055564155488bec',0x4896f70:'4885d20f84990400005541564157488d',
0x487b1d0:'48895c2418488974242055574156488d',0x4130b90:'48895c24184c894c24205556574154415541564157488d6c24f04881ec10010000',
0x413106d:'e87e84500084c00f859d000000488b06',0x4896bd1:'e8ba9f89ff8b5dd8eb0c8bdf48897dd0',0x4897030:'e8fbd150ff4885c00f84a903000033c0',0x487b28b:'e8b09052ff4885c07434488b8e780700'};
const directShopSIG={
 0x4131176:'488b9c24600100004881c410010000415f415e415d415c5f5e5dc3',
 0x4896ad0:'4883ec504c8bea488bf1e8f171fefe4d',
 0x4130204:'e8170d39004885c07416f7400800000060750d488b80680400004883c4205bc3'
};
const clickSIG={
 0x3880312:'e829170101488b5c2430488b742440',
 0x4891a40:'4055534156488d6c24f04881ec10010000',
 0x4891b5a:'e831e689ff4885c0742c4c8d4c2420',
 0x4891b80:'e80bf089ff8b442438488b5c2430',
 0x4891c92:'e8f9e489ff4885c0742c4c8d4c2420',
 0x4891cb8:'e8d3ee89ff8b5c24584c8b642450'
};
const relatedSIG={
 0x4891ff1:'e85a1c51ff48837da000488bd8741548',0x3da3d10:'e8dbfdd200498b06488944243048c744',
 0x4ad3b9c:'488b07488bd3488bcfff905005000048',0x4d2f290:'48895c24185556574154415541564157488dac2410feffff4881ecf0020000',
 0x38aeb70:'4c8bdc4883ec78488b05321442084885',0x4d2f4ca:'488b47384885c074058b5848eb03418b',
 0x4d2f528:'e8630c40ff4885c07428664489642458',0x4d2f532:'664489642458448864245b4c8d4c2458',
 0x4d2f54c:'e83f1640ff8b4590488b7d88eb11498b'
};
const warmHead=282080084,warmBody=282180089,sweetHead=282080085,sweetBody=282180090;
// IDs and native shop membership from M1ProductData/M1CommonShopData.
const warmProducts=[
 [103020412,103997379,[warmHead,warmBody],'0'],
 [103020412,103997380,[sweetHead,sweetBody],'0'],
 [103020906,103997381,[warmHead,warmBody,282300147],'639330875990000000'],
 [103020906,103997382,[sweetHead,sweetBody,282300147],'639330875990000000'],
 [103020906,103997383,[warmHead,warmBody,sweetHead,sweetBody],'639330875990000000'],
];
function fixture(o={}){
 const mem=new Map(),hooks=new Map(),events=[],nativeScopes=[];let now=o.warm?Date.parse('2026-12-03T05:25:57+08:00'):1800000000000,forcedSP=null,traceCalls=0,traceOverride=null;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}sub(n){return this.add(-n);}isNull(){return !this.n;}equals(p){return !!p&&this.n===p.n;}
  compare(p){return this.n<p.n?-1:this.n>p.n?1:0;}toInt32(){return this.n|0;}toString(){return '0x'+this.n.toString(16);}
  readPointer(){if(o.readError&&this.n===ui.n+8)throw Error('observer failed');return new P(mem.get(this.n)||0);}
  readS32(){if(o.readError&&this.n===ui.n+8)throw Error('observer failed');return Number(mem.get(this.n)||0);}
  readU8(){return this.readS32();}readU32(){return this.readS32()>>>0;}
  readS64(){return {toString:()=>String(mem.get(this.n)||0)};}
  readByteArray(n){const rva=this.n-base.n;let hex=SIG[rva]||(o.directShop&&directShopSIG[rva])||(o.clickScope&&clickSIG[rva])||(o.warm&&relatedSIG[rva]);assert(hex,'unreviewed signature read');if((o.badSignature&&rva===0x413106d)||(o.badShopGetter&&rva===0x4130204)||rva===o.badClickSignature||rva===o.badRelatedSignature)hex='00'+hex.slice(2);return Uint8Array.from(Buffer.from(hex,'hex').subarray(0,n)).buffer;}
 }
 const ptr=n=>new P(n),base=ptr(0x140000000),ui=ptr(0x1000),nested=ptr(0x2000),product=ptr(0x3000),pc=ptr(0x4000),comp=ptr(0x5000),account=ptr(0x6000),row=ptr(0x7000),other=ptr(0x8000);
 const shopSystem=ptr(0x9000);
 const popup=ptr(0x10000),data=ptr(0x11000),itemDefinition=ptr(0x11500);
 const customizingClass=ptr(0x12000),lineage=ptr(0x12500);
 const put=(p,k,v)=>mem.set(p.n+k,v instanceof P?v.n:v);
 for(const p of [ui,nested,product,pc])put(p,8,0);
 put(pc,0x108,o.role??3);put(pc,0x830,comp);put(account,0x28,o.foreign?2:1);
 put(account,0x468,shopSystem);put(shopSystem,8,o.deadShopSystem?0x60000000:0);
 if(o.clickScope){
  put(base,0x9d9b130,base.add(0x9da01c0));
  put(base,0x9d9b138,base.add(o.badClickSlot?0x3880250:0x3880240));
 }
 if(o.warm){
  put(base,0x9d216e0+0x550,base.add(o.badRelatedSlot?0x4d2f291:0x4d2f290));
  put(popup,0,base.add(o.badPopupVtable?0x9d216d8:0x9d216e0));
  put(popup,0x3c0,o.badBinding?other:data);
  put(data,8,o.deadItemData?0x60000000:0);
  put(data,0x10,customizingClass);
  put(data,0x38,itemDefinition);
  put(customizingClass,0x38,1);
  put(customizingClass,0x30,lineage);
  put(lineage,8,customizingClass.add(o.badDataClass?0x38:0x30));
 }
 const warmRows=warmProducts.map(([shop,tid,items,end],index)=>{
  const object=ptr(0x18000+index*0x100),definition=ptr(0x19000+index*0x100);
  put(object,0x84,shop);put(object,0x28,definition);put(definition,8,tid);
  return {object,tid,items};
 });
 put(product,0x28,row);put(product,0x84,o.wrongShop?2:1);put(row,8,o.recharge?103400001:o.unknownProduct?9999:1234);
 if(o.deadProduct)put(product,8,0x60000000);if(o.deadUI)put(ui,8,0x60000000);
 const current=BigInt(now)*10000n+621355968000000000n;
 const start=o.future?String(current+10000n):'0',end=o.expired?String(current):o.expireDuring?String(current+10000n):'0';
 const ctx={LAUNCH:{account_uid:'1',shop_visibility:{enabled:true,protocol_revision:773919,client_sha256:'59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896',catalog_source_sha256:'a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316',utc_sale_window:true,catalog_sha256:'a'.repeat(64),pairs:o.warm?warmProducts.map(([shop,tid,_items,saleEnd])=>
  [shop,tid,'639294587990000000',o.expired?String(current):saleEnd]):[[1,1234,start,end]],character_slot_bundles:[],character_slot_limit:60}},
 LauncherEntrySignatures:{shopVisibilityVerified:true,cosmeticShopLookupVerified:!o.noNewGate,shopSlotPurchaseVerified:false},
 Process:{mainModule:{name:'M1-Win64-Shipping.exe',base},arch:'x64',pointerSize:8},send:e=>events.push(e),setInterval(){},Date:{now:()=>now},
 Backtracer:{ACCURATE:'accurate',FUZZY:'fuzzy'},Thread:{backtrace(context,kind){traceCalls++;assert.equal(kind,'accurate','unwind proof must not use guessed return addresses');assert(context.rsp instanceof P);if(o.badTrace)throw Error('accurate unwind unavailable');return traceOverride??(o.missingTrace?[]:(nativeScopes.length?[nativeScopes[nativeScopes.length-1].lookupReturn,...nativeScopes].reverse().map(s=>s.caller??s):[]));}},
 Interceptor:{flush(){},attach(p,h){assert(!hooks.has(p.n),'duplicate attach');hooks.set(p.n,h);return {detach(){hooks.delete(p.n);}};}},
 NativeFunction:function(p){return(...a)=>{switch(p.n-base.n){case 0x72cd890:return a[0].equals(nested)||a[0].equals(shopSystem)||o.noPlayer?ptr(0):pc;case 0x44c0f20:return o.otherAccountPointer?other:account;case 0x6ebefd0:return o.mode??0;case 0x38aeb70:return customizingClass;default:throw Error('unreviewed native '+p);}};}};
 vm.runInNewContext(source,ctx,{timeout:1000});
 function currentSP(){return ptr(forcedSP??(nativeScopes.length?nativeScopes[nativeScopes.length-1].stack.n-0x100:0x910000));}
 function enter(entry=0x4896ac0,thread=7,object=ui){
  const h=hooks.get(base.n+entry);if(!h)return null;
  const stack=ptr((forcedSP??(nativeScopes.length?nativeScopes[nativeScopes.length-1].stack.n:0x900000))-0x1000);
  const caller=ptr(0x150000000+entry+nativeScopes.length*0x10),f={threadId:thread,context:{rsp:stack},returnAddress:caller};
  const scope={h,f,stack,caller,lookupReturn:base.add(({[0x4896ac0]:0x4896bd6,[0x4896f70]:0x4897035,[0x487b1d0]:0x487b290})[entry])};
  nativeScopes.push(scope);h.onEnter.call(f,[object]);
  scope.helper=hooks.get(base.n+0x4130b90);
  if(scope.helper){
   scope.lookup={threadId:thread,context:{rsp:stack.add(-0x70)},returnAddress:entry===0x4896ac0?scope.lookupReturn:base.add(entry===0x4896f70?0x3da4267:0x3da437e)};
   const helperContext=o.directShop?(o.wrongShopSystem?other:shopSystem):object;
   scope.helper.onEnter.call(scope.lookup,[helperContext]);
  }
  return scope;
 }
 function clickQueries(options={}){
  const h=hooks.get(base.n+0x4891a40),helper=hooks.get(base.n+0x4130b90);
  if(!h)return null;
  const threadId=7,stack=ptr(0x900000),caller=base.add(options.wrongOuter?0x3880318:0x3880317),helperStack=stack.sub(options.wrongStack?0x138:0x130);
  const outer={threadId,returnAddress:caller,context:{rsp:stack}},output=ptr(0x35000);
  put(stack,0,caller);h.onEnter.call(outer,[ui]);
  const results=[];
  for(const lookupReturn of options.returnSites??[0x4891b85,0x4891cbd]){
   const lookup={threadId,returnAddress:base.add(lookupReturn),context:{rsp:helperStack}};
   helper.onEnter.call(lookup,[options.foreignSystem?other:shopSystem,output,ptr(282180084)]);
   const predicate=hooks.get(base.n+0x46394f0);
   const state={threadId,returnAddress:base.add(0x4131072),context:{rsp:helperStack.sub(0x150),rbp:helperStack.sub(0x48),rsi:product}};
   let value=1;
   predicate.onEnter.call(state,[product]);
   if(options.replacedSystem)put(account,0x468,other);
   predicate.onLeave.call(state,{toInt32:()=>value,replace:next=>value=next});
   put(output,8,value===0?1:0);
   helper.onLeave.call(lookup);
   results.push(value);
  }
  h.onLeave.call(outer);
  return results;
 }
 function openWarmProducts(view='popup',options={}){
  const isPopup=view==='popup',entry=isPopup?0x4d2f290:0x4891a40;
  const h=hooks.get(base.n+entry),helper=hooks.get(base.n+0x4130b90);
  const threadId=7,stack=ptr(0x900000),caller=base.add(isPopup?(options.wrongOuter?0x4ad3bac:0x4ad3bab):0x3880317);
  const sp=stack.sub(isPopup?(options.wrongStack?0x338:0x330):0x130);
  const [head,body]=options.sweet?[sweetHead,sweetBody]:[warmHead,warmBody];
  const item=options.head?head:body,requested=options.otherTid?sweetBody:item;
  put(itemDefinition,0x48,item);
  const outer={threadId,returnAddress:caller,context:{rsp:stack}},output=ptr(0x35000),queryOptions=ptr(0x35500);
  put(stack,0,caller);
  put(queryOptions,0,options.wrongMode?1:0);
  put(queryOptions,1,!isPopup||options.wrongFilter?1:0);
  put(queryOptions,3,options.wrongKind?1:0);
  h?.onEnter.call(outer,[isPopup?popup:ui,data]);
  const lookup={threadId,returnAddress:base.add(isPopup?(options.wrongCall?0x4d2f552:0x4d2f551):0x4891cbd),context:{rsp:sp}};
  const system=options.foreignSystem?other:shopSystem;
  helper.onEnter.call(lookup,[system,output,ptr(requested),queryOptions]);
  const predicate=hooks.get(base.n+0x46394f0);
  const accepted=[];
  for(const row of warmRows){
   const state={threadId:options.otherThread?threadId+1:threadId,returnAddress:base.add(0x4131072),
    context:{rsp:sp.sub(0x150),rbp:sp.sub(0x48),rsi:row.object}};
   let value=1;
   predicate?.onEnter.call(state,[row.object]);
   if(options.replacedSystem)put(account,0x468,other);
   predicate?.onLeave.call(state,{toInt32:()=>value,replace:next=>value=next});
   if(value===0&&row.items.includes(requested))accepted.push(row.tid);
  }
  put(output,8,accepted.length);
  helper.onLeave.call(lookup);
  h?.onLeave.call(outer);
  return accepted;
 }
 function leave(frame){if(frame){const at=nativeScopes.indexOf(frame);if(at>=0)nativeScopes.splice(at,1);
  if(frame.helper)frame.helper.onLeave.call(frame.lookup);
  frame.f.context={rsp:frame.stack.add(8)};frame.h.onLeave.call(frame.f);}}
 function unwind(frame,nextSP=null){const at=nativeScopes.indexOf(frame);if(at>=0)nativeScopes.splice(at);forcedSP=nextSP;}
 function visibility(caller=0x4131072,thread=7,between=null){
  const h=hooks.get(base.n+0x46394f0);if(!h)return null;
  const f={threadId:thread,returnAddress:base.add(caller),context:{rsp:currentSP()}};let value=o.original??1;
  h.onEnter.call(f,[product]);if(o.expireDuring)now+=2;if(between)between();f.context={rsp:currentSP()};
  h.onLeave.call(f,{toInt32:()=>value,replace:v=>value=v});return value;
 }
 function missingContextLookup(){const h=hooks.get(base.n+0x46394f0),f={threadId:7,returnAddress:base.add(0x4131072),context:{}};let value=1;h.onEnter.call(f,[product]);h.onLeave.call(f,{toInt32:()=>value,replace:v=>value=v});return value;}
 return {enter,clickQueries,openWarmProducts,leave,unwind,visibility,setTrace:rows=>traceOverride=rows,missingContextLookup,events,hooks,put,ui,nested,product,pc,account,row,other,get traceCalls(){return traceCalls;}};
}
let total=0;function check(name,fn){try{fn();total++;}catch(error){console.error('FAILED CASE: '+name);throw error;}}
for(const [label,entry] of [['locked_outfit',0x4896ac0],['paint_entry_click',0x4896f70],['paint_X_purchase',0x487b1d0]])check(label,()=>{
 const f=fixture(),scope=f.enter(entry);assert(scope,'new scope missing');assert.equal(f.visibility(),0,'known ordinary product must remain available to native reverse lookup');f.leave(scope);assert.equal(f.visibility(),1,'scope leaked after return');
});
check('direct_outfit_uses_the_authenticated_accounts_shop_system_without_resolving_its_world',()=>{
 const f=fixture({directShop:true}),scope=f.enter();
 assert.equal(f.visibility(),0,JSON.stringify(f.events));
 f.leave(scope);
 assert.equal(f.visibility(),1);
});
for(const o of [{wrongShopSystem:true},{deadShopSystem:true},{badShopGetter:true},{foreign:true},{wrongShop:true},{expired:true}])
 check('direct_outfit_guard_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,...o}),scope=f.enter();
  assert.equal(f.visibility(),1);
  f.leave(scope);
 });
check('direct_outfit_does_not_use_a_replaced_shop_system',()=>{
 const f=fixture({directShop:true}),scope=f.enter();
 assert.equal(f.visibility(0x4131072,7,()=>f.put(f.account,0x468,f.other)),1);
 f.leave(scope);
});
check('native_outfit_click_keeps_both_original_eligibility_and_dialog_queries',()=>{
 const f=fixture({directShop:true,clickScope:true});
 assert.deepEqual(f.clickQueries(),[0,0]);
 assert.deepEqual(f.events.filter(e=>e.event==='native_outfit_purchase_lookup').map(e=>[e.source,e.product_count]),
  [['click',1],['click',1]]);
 assert.equal(f.visibility(),1);
});
for(const o of [{wrongOuter:true},{wrongStack:true},{returnSites:[0x4891b86]},{foreignSystem:true},{replacedSystem:true}]){
 check('native_outfit_click_scope_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true});
  assert(f.clickQueries(o).every(result=>result===1));
 });
}
for(const o of [{wrongShop:true},{foreign:true},{expired:true}]){
 check('native_outfit_click_eligibility_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true,...o});
  assert.deepEqual(f.clickQueries(),[1,1]);
 });
}
for(const o of [{badClickSlot:true},{badClickSignature:0x4891b80},{badClickSignature:0x4891cb8}]){
 check('native_outfit_click_pin_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true,...o});
  assert.equal(f.clickQueries(),null);
  assert.equal(f.visibility(0x463d630),0);
 });
}
check('live_repro_item_sweet_outfit_selects_its_own_set_and_shared_bundle',()=>{
 const f=fixture({directShop:true,clickScope:true,warm:true});
 const matches=[103997380,103997382,103997383];
 assert.deepEqual(f.openWarmProducts('click',{sweet:true}),matches);
 assert.deepEqual(f.openWarmProducts('popup',{sweet:true}),matches);
 assert.deepEqual(f.openWarmProducts('popup',{sweet:true,head:true}),matches);
 assert.deepEqual(f.events.filter(e=>e.event==='native_outfit_purchase_lookup').map(e=>[e.source,e.item_tid,e.product_count]),
  [['click',sweetBody,3],['related_products',sweetBody,3],['related_products',sweetHead,3]]);
});
check('warm_outfit_multi_item_click_populates_the_related_products_list',()=>{
 const f=fixture({directShop:true,clickScope:true,warm:true});
 const matches=[103997379,103997381,103997383];
 assert.deepEqual(f.openWarmProducts('click'),matches,'click must still find the three real matching products');
 assert.deepEqual(f.openWarmProducts(),matches,'the separately bound popup must receive the same matching products');
 assert.deepEqual(f.openWarmProducts('popup',{head:true}),matches);
 assert.deepEqual(f.events.filter(e=>e.event==='native_outfit_purchase_lookup').map(e=>[e.source,e.item_tid,e.product_count]),
  [['click',warmBody,3],['related_products',warmBody,3],['related_products',warmHead,3]]);
 assert.equal(f.visibility(),1,'popup authorization leaked after return');
});
for(const o of [{wrongOuter:true},{wrongCall:true},{wrongStack:true},{wrongMode:true},{wrongFilter:true},
 {wrongKind:true},{otherTid:true},{foreignSystem:true},{replacedSystem:true},{otherThread:true}]){
 check('related_products_query_guard_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true,warm:true});
  assert.deepEqual(f.openWarmProducts('popup',o),[]);
 });
}
for(const o of [{badRelatedSlot:true},{badRelatedSignature:0x4d2f54c},{badPopupVtable:true},{badBinding:true},
 {deadItemData:true},{badDataClass:true},{foreign:true},{mode:3},{expired:true}]){
 check('related_products_scope_guard_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true,warm:true,...o});
  assert.deepEqual(f.openWarmProducts(),[]);
 });
}
check('unwind_without_onLeave_equal_or_higher_stack',()=>{const f=fixture(),s=f.enter();f.unwind(s);assert.equal(f.visibility(),1,'unwound UI scope leaked into later same-thread lookup');});
for(const delta of [0,0x100])check('returned_SP_prunes_even_with_return_address_alias_'+delta,()=>{const f=fixture(),s=f.enter();f.unwind(s,s.stack.n+delta);f.setTrace([s.lookupReturn,s.caller]);assert.equal(f.visibility(),1);});
check('unwind_without_onLeave_later_lookup_deeper_stack',()=>{const f=fixture(),s=f.enter();f.unwind(s,s.stack.n-0x2000);assert.equal(f.visibility(),1,'a deeper unrelated stack is not an active UI call');});
check('stale_generic_caller_alias_without_UI_query_frame_stays_native',()=>{const f=fixture(),s=f.enter();f.unwind(s,s.stack.n-0x2000);f.setTrace([s.caller]);assert.equal(f.visibility(),1,'caller alias alone is not proof of the original UI call');});
check('unwind_between_predicate_entry_and_return_preserves_result',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,7,()=>f.unwind(s,s.stack.n-0x2000)),1);});
check('backtrace_failure_keeps_original_category_path_working',()=>{const f=fixture({badTrace:true}),s=f.enter();assert.equal(f.visibility(),1);assert.equal(f.visibility(0x463d630),0);f.leave(s);});
check('unwound_nested_scope_keeps_live_outer_only',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4896f70);f.unwind(inner);assert.equal(f.visibility(),0,'live outer scope lost after inner unwind');f.leave(outer);assert.equal(f.visibility(),1);});
check('both_scopes_unwound_deeper_unrelated_query_stays_native',()=>{const f=fixture(),outer=f.enter();f.enter(0x4896f70);f.unwind(outer,outer.stack.n-0x4000);assert.equal(f.visibility(),1);});
check('new_UI_entry_prunes_old_equal_stack_after_unwind',()=>{const f=fixture(),stale=f.enter();f.unwind(stale);const fresh=f.enter(0x487b1d0);assert.equal(f.visibility(),0);f.leave(fresh);assert.equal(f.visibility(),1);});
check('legitimate_lower_nested_stack_remains_authorized',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4896f70);assert.equal(f.visibility(),0);f.leave(inner);assert.equal(f.visibility(),0);f.leave(outer);assert.equal(f.visibility(),1);});
for(const o of [{badTrace:true},{missingTrace:true}])check('unverified_backtrace_'+JSON.stringify(o),()=>{const f=fixture(o),s=f.enter();assert.equal(f.visibility(),1);f.leave(s);});
check('missing_rsp_preserves_native_result',()=>{const f=fixture(),s=f.enter();assert.equal(f.missingContextLookup(),1);f.leave(s);});
check('old_category_callers_do_not_require_backtrace',()=>{const f=fixture({badTrace:true});for(const rva of [0x463d630,0x463d200,0x463cdff])assert.equal(f.visibility(rva),0);assert.equal(f.traceCalls,0);});
check('no_scope_preserves_native',()=>assert.equal(fixture().visibility(),1));
check('old_gate_does_not_enable_new_caller',()=>{const f=fixture({noNewGate:true});assert.equal(f.enter(),null);assert.equal(f.visibility(),1);});
for(const o of [{foreign:true},{mode:2},{mode:3},{role:2},{noPlayer:true},{deadUI:true},{deadProduct:true},{wrongShop:true},{unknownProduct:true},{recharge:true},{expired:true},{future:true},{expireDuring:true},{readError:true},{otherAccountPointer:true}])check(JSON.stringify(o),()=>{const f=fixture(o),s=f.enter();assert.equal(f.visibility(),1);f.leave(s);});
check('bad_new_signature_stops_without_hooks',()=>{const f=fixture({badSignature:true});assert.equal(f.hooks.size,0);assert(f.events.some(e=>e.reason==='signature_guard'));});
check('other_thread_has_no_scope',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,8),1);f.leave(s);});
check('unknown_caller_not_authorized_by_scope',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131073),1);f.leave(s);});
check('invalid_nested_invocation_is_barrier',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4896f70,7,f.nested);assert.equal(f.visibility(),1);f.leave(inner);assert.equal(f.visibility(),0);f.leave(outer);assert.equal(f.visibility(),1);});
check('account_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,7,()=>f.put(f.account,0x28,2)),1);f.leave(s);});
check('product_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,7,()=>f.put(f.row,8,9999)),1);f.leave(s);});
check('shop_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,7,()=>f.put(f.product,0x84,2)),1);f.leave(s);});
check('valid_nested_scope_cannot_authorize_outer_callback',()=>{const f=fixture(),s=f.enter();let inner;assert.equal(f.visibility(0x4131072,7,()=>inner=f.enter(0x4896f70)),1);f.leave(inner);f.leave(s);});
check('scope_ended_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x4131072,7,()=>f.leave(s)),1);});
for(const original of [0,256,257])check('low8_'+original,()=>{const f=fixture({original}),s=f.enter();assert.equal(f.visibility(),original&255?0:original);f.leave(s);});
for(const caller of [0x463d630,0x463d200,0x463cdff])check('original_category_'+caller.toString(16),()=>assert.equal(fixture({noNewGate:true}).visibility(caller),0));
console.log(JSON.stringify({status:'pass',checks:total,native_functions:'controlled substitutes',game_started:false,real_UI_clicked:false}));
