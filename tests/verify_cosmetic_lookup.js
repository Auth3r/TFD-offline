'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../backend/tools/launcher_shop_bridge.js'),'utf8');
// Fixed independently observed target addresses/bytes, not scraped from the bridge.
const SIG={0x3e117b0:'48896c24184889742420574883ec6048',0x46e7a00:'48895c2408574883ec20488b01488bd9',
0x46ebb3b:'e8c0beffff84c0755b',0x46eb70b:'e8f0c2ffff84c07559',0x46eb30a:'e8f1c6ffff84c07514',
0x4965070:'4885d20f849d04000055564155488bec',0x4965520:'4885d20f84990400005541564157488d',
0x4946610:'48895c2418488974242055574156488d',0x41a6520:'48895c24184c894c24205556574154415541564157488d6c24f04881ec10010000',
0x41a69fd:'e8fe0f540084c00f859d000000488b06',0x4965181:'e89a1384ff8b5dd8eb0c8bdf48897dd0',0x49655e0:'e81bbf4aff4885c00f84a903000033c0',0x49466cb:'e840af4cff4885c07434488b8e780700'};
const directShopSIG={
 0x41a6b06:'488b9c24600100004881c410010000415f415e415d415c5f5e5dc3',
 0x4965080:'4883ec504c8bea488bf1e8713ef7fe4d',
 0x41a5b94:'e817603c004885c07416f7400800000060750d488b80680400004883c4205bc3'
};
const clickSIG={
 0x38dc472:'e8f93b0801488b5c2430488b742440',
 0x4960070:'4055534156488d6c24f04881ec10010000',
 0x496018a:'e8915984ff4885c0742c4c8d4c2420',
 0x49601b0:'e86b6384ff8b442438488b5c2430',
 0x49602c2:'e8595884ff4885c0742c4c8d4c2420',
 0x49602e8:'e8336284ff8b5c24584c8b642450'
};
const relatedSIG={
 0x4960621:'e8fa084bff48837da000488bd8741548',0x3e10fe0:'e8ab06da00498b06488944243048c744',
 0x4bb173c:'488b07488bd3488bcfff905005000048',0x4e1a3d0:'48895c24185556574154415541564157488dac2410feffff4881ecf0020000',
 0x390d580:'4c8bdc4883ec78488b05928253084885',0x4e1a60a:'488b47384885c074058b5848eb03418b',
 0x4e1a668:'e8b3b438ff4885c07428664489642458',0x4e1a672:'664489642458448864245b4c8d4c2458',
 0x4e1a68c:'e88fbe38ff8b4590488b7d88eb11498b'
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
  readByteArray(n){const rva=this.n-base.n;let hex=SIG[rva]||(o.directShop&&directShopSIG[rva])||(o.clickScope&&clickSIG[rva])||(o.warm&&relatedSIG[rva]);assert(hex,'unreviewed signature read');if((o.badSignature&&rva===0x41a69fd)||(o.badShopGetter&&rva===0x41a5b94)||rva===o.badClickSignature||rva===o.badRelatedSignature)hex='00'+hex.slice(2);return Uint8Array.from(Buffer.from(hex,'hex').subarray(0,n)).buffer;}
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
  put(base,0x9ed0db0,base.add(0x9ec6598));
  put(base,0x9ed0db8,base.add(o.badClickSlot?0x38dc3b0:0x38dc3a0));
 }
 if(o.warm){
  put(base,0x9e4fa70+0x550,base.add(o.badRelatedSlot?0x4e1a3d1:0x4e1a3d0));
  put(popup,0,base.add(o.badPopupVtable?0x9e4fa68:0x9e4fa70));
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
 const ctx={LAUNCH:{account_uid:'1',shop_visibility:{enabled:true,protocol_revision:782063,client_sha256:'afac4167bf8cb66ad17695795c083bf979fe9db736748c8dd14d1a2b14933919',catalog_source_sha256:'a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316',utc_sale_window:true,catalog_sha256:'a'.repeat(64),pairs:o.warm?warmProducts.map(([shop,tid,_items,saleEnd])=>
  [shop,tid,'639294587990000000',o.expired?String(current):saleEnd]):[[1,1234,start,end]],character_slot_bundles:[],character_slot_limit:60}},
 LauncherEntrySignatures:{shopVisibilityVerified:true,cosmeticShopLookupVerified:!o.noNewGate,shopSlotPurchaseVerified:false},
 Process:{mainModule:{name:'M1-Win64-Shipping.exe',base},arch:'x64',pointerSize:8},send:e=>events.push(e),setInterval(){},Date:{now:()=>now},
 Backtracer:{ACCURATE:'accurate',FUZZY:'fuzzy'},Thread:{backtrace(context,kind){traceCalls++;assert.equal(kind,'accurate','unwind proof must not use guessed return addresses');assert(context.rsp instanceof P);if(o.badTrace)throw Error('accurate unwind unavailable');return traceOverride??(o.missingTrace?[]:(nativeScopes.length?[nativeScopes[nativeScopes.length-1].lookupReturn,...nativeScopes].reverse().map(s=>s.caller??s):[]));}},
 Interceptor:{flush(){},attach(p,h){assert(!hooks.has(p.n),'duplicate attach');hooks.set(p.n,h);return {detach(){hooks.delete(p.n);}};}},
 NativeFunction:function(p){return(...a)=>{switch(p.n-base.n){case 0x73c6050:return a[0].equals(nested)||a[0].equals(shopSystem)||o.noPlayer?ptr(0):pc;case 0x456bbb0:return o.otherAccountPointer?other:account;case 0x6fb7b60:return o.mode??0;case 0x390d580:return customizingClass;default:throw Error('unreviewed native '+p);}};}};
 vm.runInNewContext(source,ctx,{timeout:1000});
 function currentSP(){return ptr(forcedSP??(nativeScopes.length?nativeScopes[nativeScopes.length-1].stack.n-0x100:0x910000));}
 function enter(entry=0x4965070,thread=7,object=ui){
  const h=hooks.get(base.n+entry);if(!h)return null;
  const stack=ptr((forcedSP??(nativeScopes.length?nativeScopes[nativeScopes.length-1].stack.n:0x900000))-0x1000);
  const caller=ptr(0x150000000+entry+nativeScopes.length*0x10),f={threadId:thread,context:{rsp:stack},returnAddress:caller};
  const scope={h,f,stack,caller,lookupReturn:base.add(({[0x4965070]:0x4965186,[0x4965520]:0x49655e5,[0x4946610]:0x49466d0})[entry])};
  nativeScopes.push(scope);h.onEnter.call(f,[object]);
  scope.helper=hooks.get(base.n+0x41a6520);
  if(scope.helper){
   scope.lookup={threadId:thread,context:{rsp:stack.add(-0x70)},returnAddress:entry===0x4965070?scope.lookupReturn:base.add(entry===0x4965520?0x3e11537:0x3e1164e)};
   const helperContext=o.directShop?(o.wrongShopSystem?other:shopSystem):object;
   scope.helper.onEnter.call(scope.lookup,[helperContext]);
  }
  return scope;
 }
 function clickQueries(options={}){
  const h=hooks.get(base.n+0x4960070),helper=hooks.get(base.n+0x41a6520);
  if(!h)return null;
  const threadId=7,stack=ptr(0x900000),caller=base.add(options.wrongOuter?0x38dc478:0x38dc477),helperStack=stack.sub(options.wrongStack?0x138:0x130);
  const outer={threadId,returnAddress:caller,context:{rsp:stack}},output=ptr(0x35000);
  put(stack,0,caller);h.onEnter.call(outer,[ui]);
  const results=[];
  for(const lookupReturn of options.returnSites??[0x49601b5,0x49602ed]){
   const lookup={threadId,returnAddress:base.add(lookupReturn),context:{rsp:helperStack}};
   helper.onEnter.call(lookup,[options.foreignSystem?other:shopSystem,output,ptr(282180084)]);
   const predicate=hooks.get(base.n+0x46e7a00);
   const state={threadId,returnAddress:base.add(0x41a6a02),context:{rsp:helperStack.sub(0x150),rbp:helperStack.sub(0x48),rsi:product}};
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
  const isPopup=view==='popup',entry=isPopup?0x4e1a3d0:0x4960070;
  const h=hooks.get(base.n+entry),helper=hooks.get(base.n+0x41a6520);
  const threadId=7,stack=ptr(0x900000),caller=base.add(isPopup?(options.wrongOuter?0x4bb174c:0x4bb174b):0x38dc477);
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
  const lookup={threadId,returnAddress:base.add(isPopup?(options.wrongCall?0x4e1a692:0x4e1a691):0x49602ed),context:{rsp:sp}};
  const system=options.foreignSystem?other:shopSystem;
  helper.onEnter.call(lookup,[system,output,ptr(requested),queryOptions]);
  const predicate=hooks.get(base.n+0x46e7a00);
  const accepted=[];
  for(const row of warmRows){
   const state={threadId:options.otherThread?threadId+1:threadId,returnAddress:base.add(0x41a6a02),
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
 function visibility(caller=0x41a6a02,thread=7,between=null){
  const h=hooks.get(base.n+0x46e7a00);if(!h)return null;
  const f={threadId:thread,returnAddress:base.add(caller),context:{rsp:currentSP()}};let value=o.original??1;
  h.onEnter.call(f,[product]);if(o.expireDuring)now+=2;if(between)between();f.context={rsp:currentSP()};
  h.onLeave.call(f,{toInt32:()=>value,replace:v=>value=v});return value;
 }
 function missingContextLookup(){const h=hooks.get(base.n+0x46e7a00),f={threadId:7,returnAddress:base.add(0x41a6a02),context:{}};let value=1;h.onEnter.call(f,[product]);h.onLeave.call(f,{toInt32:()=>value,replace:v=>value=v});return value;}
 return {enter,clickQueries,openWarmProducts,leave,unwind,visibility,setTrace:rows=>traceOverride=rows,missingContextLookup,events,hooks,put,ui,nested,product,pc,account,row,other,get traceCalls(){return traceCalls;}};
}
let total=0;function check(name,fn){try{fn();total++;}catch(error){console.error('FAILED CASE: '+name);throw error;}}
for(const [label,entry] of [['locked_outfit',0x4965070],['paint_entry_click',0x4965520],['paint_X_purchase',0x4946610]])check(label,()=>{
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
 assert.equal(f.visibility(0x41a6a02,7,()=>f.put(f.account,0x468,f.other)),1);
 f.leave(scope);
});
check('native_outfit_click_keeps_both_original_eligibility_and_dialog_queries',()=>{
 const f=fixture({directShop:true,clickScope:true});
 assert.deepEqual(f.clickQueries(),[0,0]);
 assert.deepEqual(f.events.filter(e=>e.event==='native_outfit_purchase_lookup').map(e=>[e.source,e.product_count]),
  [['click',1],['click',1]]);
 assert.equal(f.visibility(),1);
});
for(const o of [{wrongOuter:true},{wrongStack:true},{returnSites:[0x49601b6]},{foreignSystem:true},{replacedSystem:true}]){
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
for(const o of [{badClickSlot:true},{badClickSignature:0x49601b0},{badClickSignature:0x49602e8}]){
 check('native_outfit_click_pin_'+JSON.stringify(o),()=>{
  const f=fixture({directShop:true,clickScope:true,...o});
  assert.equal(f.clickQueries(),null);
  assert.equal(f.visibility(0x46ebb40),0);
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
for(const o of [{badRelatedSlot:true},{badRelatedSignature:0x4e1a68c},{badPopupVtable:true},{badBinding:true},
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
check('unwind_between_predicate_entry_and_return_preserves_result',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,7,()=>f.unwind(s,s.stack.n-0x2000)),1);});
check('backtrace_failure_keeps_original_category_path_working',()=>{const f=fixture({badTrace:true}),s=f.enter();assert.equal(f.visibility(),1);assert.equal(f.visibility(0x46ebb40),0);f.leave(s);});
check('unwound_nested_scope_keeps_live_outer_only',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4965520);f.unwind(inner);assert.equal(f.visibility(),0,'live outer scope lost after inner unwind');f.leave(outer);assert.equal(f.visibility(),1);});
check('both_scopes_unwound_deeper_unrelated_query_stays_native',()=>{const f=fixture(),outer=f.enter();f.enter(0x4965520);f.unwind(outer,outer.stack.n-0x4000);assert.equal(f.visibility(),1);});
check('new_UI_entry_prunes_old_equal_stack_after_unwind',()=>{const f=fixture(),stale=f.enter();f.unwind(stale);const fresh=f.enter(0x4946610);assert.equal(f.visibility(),0);f.leave(fresh);assert.equal(f.visibility(),1);});
check('legitimate_lower_nested_stack_remains_authorized',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4965520);assert.equal(f.visibility(),0);f.leave(inner);assert.equal(f.visibility(),0);f.leave(outer);assert.equal(f.visibility(),1);});
for(const o of [{badTrace:true},{missingTrace:true}])check('unverified_backtrace_'+JSON.stringify(o),()=>{const f=fixture(o),s=f.enter();assert.equal(f.visibility(),1);f.leave(s);});
check('missing_rsp_preserves_native_result',()=>{const f=fixture(),s=f.enter();assert.equal(f.missingContextLookup(),1);f.leave(s);});
check('old_category_callers_do_not_require_backtrace',()=>{const f=fixture({badTrace:true});for(const rva of [0x46ebb40,0x46eb710,0x46eb30f])assert.equal(f.visibility(rva),0);assert.equal(f.traceCalls,0);});
check('no_scope_preserves_native',()=>assert.equal(fixture().visibility(),1));
check('old_gate_does_not_enable_new_caller',()=>{const f=fixture({noNewGate:true});assert.equal(f.enter(),null);assert.equal(f.visibility(),1);});
for(const o of [{foreign:true},{mode:2},{mode:3},{role:2},{noPlayer:true},{deadUI:true},{deadProduct:true},{wrongShop:true},{unknownProduct:true},{recharge:true},{expired:true},{future:true},{expireDuring:true},{readError:true},{otherAccountPointer:true}])check(JSON.stringify(o),()=>{const f=fixture(o),s=f.enter();assert.equal(f.visibility(),1);f.leave(s);});
check('bad_new_signature_stops_without_hooks',()=>{const f=fixture({badSignature:true});assert.equal(f.hooks.size,0);assert(f.events.some(e=>e.reason==='signature_guard'));});
check('other_thread_has_no_scope',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,8),1);f.leave(s);});
check('unknown_caller_not_authorized_by_scope',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a03),1);f.leave(s);});
check('invalid_nested_invocation_is_barrier',()=>{const f=fixture(),outer=f.enter(),inner=f.enter(0x4965520,7,f.nested);assert.equal(f.visibility(),1);f.leave(inner);assert.equal(f.visibility(),0);f.leave(outer);assert.equal(f.visibility(),1);});
check('account_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,7,()=>f.put(f.account,0x28,2)),1);f.leave(s);});
check('product_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,7,()=>f.put(f.row,8,9999)),1);f.leave(s);});
check('shop_changed_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,7,()=>f.put(f.product,0x84,2)),1);f.leave(s);});
check('valid_nested_scope_cannot_authorize_outer_callback',()=>{const f=fixture(),s=f.enter();let inner;assert.equal(f.visibility(0x41a6a02,7,()=>inner=f.enter(0x4965520)),1);f.leave(inner);f.leave(s);});
check('scope_ended_before_return',()=>{const f=fixture(),s=f.enter();assert.equal(f.visibility(0x41a6a02,7,()=>f.leave(s)),1);});
for(const original of [0,256,257])check('low8_'+original,()=>{const f=fixture({original}),s=f.enter();assert.equal(f.visibility(),original&255?0:original);f.leave(s);});
for(const caller of [0x46ebb40,0x46eb710,0x46eb30f])check('original_category_'+caller.toString(16),()=>assert.equal(fixture({noNewGate:true}).visibility(caller),0));
console.log(JSON.stringify({status:'pass',checks:total,native_functions:'controlled substitutes',game_started:false,real_UI_clicked:false}));
