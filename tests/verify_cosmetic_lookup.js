'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../backend/tools/launcher_shop_bridge.js'),'utf8');
// Fixed independently observed target addresses/bytes, not scraped from the bridge.
const SIG={0x3da44e0:'48896c24184889742420574883ec6048',0x46394f0:'48895c2408574883ec20488b01488bd9',
0x463d62b:'e8c0beffff84c0755b',0x463d1fb:'e8f0c2ffff84c07559',0x463cdfa:'e8f1c6ffff84c07514',
0x4896ac0:'4885d20f849d04000055564155488bec',0x4896f70:'4885d20f84990400005541564157488d',
0x487b1d0:'48895c2418488974242055574156488d',0x4130b90:'48895c24184c894c2420555657415441',0x413106d:'e87e84500084c00f859d000000488b06',0x4896bd1:'e8ba9f89ff8b5dd8eb0c8bdf48897dd0',0x4897030:'e8fbd150ff4885c00f84a903000033c0',0x487b28b:'e8b09052ff4885c07434488b8e780700'};
function fixture(o={}){
 const mem=new Map(),hooks=new Map(),events=[],nativeScopes=[];let now=1800000000000,forcedSP=null,traceCalls=0,traceOverride=null;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return !!p&&this.n===p.n;}
  compare(p){return this.n<p.n?-1:this.n>p.n?1:0;}toInt32(){return this.n|0;}toString(){return '0x'+this.n.toString(16);}
  readPointer(){if(o.readError&&this.n===ui.n+8)throw Error('observer failed');return new P(mem.get(this.n)||0);}
  readS32(){if(o.readError&&this.n===ui.n+8)throw Error('observer failed');return Number(mem.get(this.n)||0);}
  readU8(){return this.readS32();}readU32(){return this.readS32()>>>0;}
  readS64(){return {toString:()=>String(mem.get(this.n)||0)};}
  readByteArray(n){let hex=SIG[this.n-base.n];assert(hex,'unreviewed signature read');if(o.badSignature&&this.n===base.n+0x413106d)hex='00'+hex.slice(2);return Uint8Array.from(Buffer.from(hex,'hex').subarray(0,n)).buffer;}
 }
 const ptr=n=>new P(n),base=ptr(0x140000000),ui=ptr(0x1000),nested=ptr(0x2000),product=ptr(0x3000),pc=ptr(0x4000),comp=ptr(0x5000),account=ptr(0x6000),row=ptr(0x7000),other=ptr(0x8000);
 const put=(p,k,v)=>mem.set(p.n+k,v instanceof P?v.n:v);
 for(const p of [ui,nested,product,pc])put(p,8,0);
 put(pc,0x108,o.role??3);put(pc,0x830,comp);put(account,0x28,o.foreign?2:1);
 put(product,0x28,row);put(product,0x84,o.wrongShop?2:1);put(row,8,o.recharge?103400001:o.unknownProduct?9999:1234);
 if(o.deadProduct)put(product,8,0x60000000);if(o.deadUI)put(ui,8,0x60000000);
 const current=BigInt(now)*10000n+621355968000000000n;
 const start=o.future?String(current+10000n):'0',end=o.expired?String(current):o.expireDuring?String(current+10000n):'0';
 const ctx={LAUNCH:{account_uid:'1',shop_visibility:{enabled:true,protocol_revision:773919,client_sha256:'59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896',catalog_source_sha256:'a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316',utc_sale_window:true,catalog_sha256:'a'.repeat(64),pairs:[[1,1234,start,end]],character_slot_bundles:[],character_slot_limit:60}},
 LauncherEntrySignatures:{shopVisibilityVerified:true,cosmeticShopLookupVerified:!o.noNewGate,shopSlotPurchaseVerified:false},
 Process:{mainModule:{name:'M1-Win64-Shipping.exe',base},arch:'x64',pointerSize:8},send:e=>events.push(e),setInterval(){},Date:{now:()=>now},
 Backtracer:{ACCURATE:'accurate',FUZZY:'fuzzy'},Thread:{backtrace(context,kind){traceCalls++;assert.equal(kind,'accurate','unwind proof must not use guessed return addresses');assert(context.rsp instanceof P);if(o.badTrace)throw Error('accurate unwind unavailable');return traceOverride??(o.missingTrace?[]:(nativeScopes.length?[nativeScopes[nativeScopes.length-1].lookupReturn,...nativeScopes].reverse().map(s=>s.caller??s):[]));}},
 Interceptor:{flush(){},attach(p,h){assert(!hooks.has(p.n),'duplicate attach');hooks.set(p.n,h);return {detach(){hooks.delete(p.n);}};}},
 NativeFunction:function(p){return(...a)=>{switch(p.n-base.n){case 0x72cd890:return a[0].equals(nested)?ptr(0):o.noPlayer?ptr(0):pc;case 0x44c0f20:return o.otherAccountPointer?other:account;case 0x6ebefd0:return o.mode??0;default:throw Error('unreviewed native '+p);}};}};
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
   scope.helper.onEnter.call(scope.lookup,[object]);
  }
  return scope;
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
 return {enter,leave,unwind,visibility,setTrace:rows=>traceOverride=rows,missingContextLookup,events,hooks,put,ui,nested,product,pc,account,row,other,get traceCalls(){return traceCalls;}};
}
let total=0;function check(name,fn){try{fn();total++;}catch(error){console.error('FAILED CASE: '+name);throw error;}}
for(const [label,entry] of [['locked_outfit',0x4896ac0],['paint_entry_click',0x4896f70],['paint_X_purchase',0x487b1d0]])check(label,()=>{
 const f=fixture(),scope=f.enter(entry);assert(scope,'new scope missing');assert.equal(f.visibility(),0,'known ordinary product must remain available to native reverse lookup');f.leave(scope);assert.equal(f.visibility(),1,'scope leaked after return');
});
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
