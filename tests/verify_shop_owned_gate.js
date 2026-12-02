'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../source/backend/tools/launcher_shop_bridge.js'),'utf8');
// All addresses and field offsets are fixed by the independently reviewed
// target contract, not extracted from the implementation under test.
const SIG={0x3da44e0:'48896c24184889742420574883ec6048',0x46394f0:'48895c2408574883ec20488b01488b01',
 0x463d62b:'e8c0beffff84c0755b',0x463d1fb:'e8f0c2ffff84c07559',0x463cdfa:'e8f1c6ffff84c07514'};
SIG[0x46394f0]='48895c2408574883ec20488b01488bd9';
function run(o={}){
 const mem=new Map(),hooks=new Map(),events=[],native=[];let next=0x100000;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  toInt32(){return this.n|0;}toString(){return '0x'+this.n.toString(16);}
  readPointer(){if(o.badRead&&this.n===out.n+8)throw Error('observation unavailable');return new P(mem.get(this.n)||0);}
  readS32(){if(o.badRead&&this.n===out.n+8)throw Error('observation unavailable');return Number(mem.get(this.n)||0);}
  readU8(){return this.readS32();}readU32(){return this.readS32()>>>0;}
  // Match Frida's Int64 wrapper: consumers must explicitly parse its string.
  readS64(){const s=String(mem.get(this.n)||0);return {toString:()=>s,valueOf:()=>{throw Error('implicit Int64 conversion');}};}
  readByteArray(n){const hex=SIG[this.n-base.n];assert(hex,'unreviewed local signature');return Uint8Array.from(Buffer.from(hex,'hex')).buffer;}
 }
 const ptr=n=>new P(n),alloc=()=>ptr(next+=0x1000),put=(p,k,v)=>mem.set(p.n+k,v instanceof P?v.n:v);
 const base=ptr(0x140000000),ui=alloc(),pc=alloc(),comp=alloc(),account=alloc(),selected=alloc(),product=alloc(),row=alloc(),inventory=alloc(),out=alloc(),otherAccount=alloc();
 for(const p of [ui,pc,selected,product,account,otherAccount])put(p,8,0);
 put(pc,0x108,o.role??3);put(pc,0x830,comp);put(account,0x28,o.foreignAccount?2:1);put(account,0x318,inventory);
 put(ui,0x718,selected);put(selected,0x40,product);put(product,0x28,row);put(product,0x84,103020960);put(row,8,103958017);
 put(out,0,alloc());put(out,8,o.count??60);put(out,12,o.arrayCapacity??60);
 const char1=alloc(),char2=alloc();for(const c of [char1,char2])put(c,8,0);
 put(char1,0x30,o.uid??9007199254740993n);put(char2,0x30,o.secondUnowned?0:2);
 if(o.deadCharacter)put(char1,8,0x60000000);
 const chars=o.multiple?[101000010,101000011]:[101000010];
 const cfg={enabled:true,protocol_revision:773919,client_sha256:'59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896',
  catalog_source_sha256:'a601a30da965e1b0e7826ba52b957173f47ab41bb29273611cbc4c4ca95ce316',utc_sale_window:true,
  pairs:[[103020960,103958017,'0','0']],catalog_sha256:'a'.repeat(64),character_slot_limit:60,
  character_slot_bundles:o.noBundle?[]:[[103020960,103958017,chars,o.noGift?0:1,o.noOther?0:4]]};
 const context={LAUNCH:{account_uid:'1',shop_visibility:cfg},LauncherEntrySignatures:{shopVisibilityVerified:true,shopSlotPurchaseVerified:!o.unverified},
  Process:{mainModule:{name:'M1-Win64-Shipping.exe',base},arch:'x64',pointerSize:8},send:e=>events.push(e),setInterval(){},
  Interceptor:{attach(p,h){assert(!hooks.has(p.n),'duplicate hook');hooks.set(p.n,h);return {detach(){hooks.delete(p.n);}};}},
  NativeFunction:function(p){native.push(p.n-base.n);return(...args)=>{
   switch(p.n-base.n){
    case 0x72cd890:return o.noPlayer?ptr(0):pc;
    case 0x44c0f20:return account;
    case 0x6ebefd0:return o.mode??0;
    case 0x17893e0:assert(args[0].equals(ui.add(0x718)));return ptr(mem.get(ui.n+0x718)||0);
    case 0x40fa6a0:assert(args[0].equals(account));return o.nullCharacter?ptr(0):args[1]===101000010?char1:char2;
    default:throw Error('unreviewed NativeFunction '+(p.n-base.n).toString(16));
   }
  };}};
 vm.runInNewContext(source,context,{timeout:1000});
 if(o.unverified||o.noGift||o.noOther){assert(!hooks.has(base.n+0x4d01220));return {result:0,events,native};}
 for(const r of [0x4d01220,0x40fa930,0x40fa0c0,0x4111d80])assert(hooks.has(base.n+r),'missing owned-character hook '+r.toString(16));
 function room(thread=7,wrongCaller=false){
  const h=hooks.get(base.n+0x40fa930),f={threadId:thread,returnAddress:base.add(wrongCaller?0x4d017b7:0x4d017b6)};
  h.onEnter.call(f,[o.wrongAccountPointer?otherAccount:account]);
  if(!o.skipCount){
   const a=hooks.get(base.n+0x40fa0c0),cf={threadId:thread,returnAddress:base.add(o.wrongCountCaller?0x40fa958:0x40fa957)};
   a.onEnter.call(cf,[account,out]);a.onLeave.call(cf,o.wrongOutReturn?ptr(1):out);
  }
  if(!o.skipCapacity){
   const a=hooks.get(base.n+0x4111d80),cf={threadId:thread,returnAddress:base.add(o.wrongCapacityCaller?0x40fa965:0x40fa964)};
   a.onEnter.call(cf,[o.wrongInventory?ptr(9):inventory,ptr(o.wrongInventoryType?2:3)]);a.onLeave.call(cf,ptr(o.capacity??60));
  }
  if(o.switchAccount)put(account,0x28,2);
  if(o.switchProduct)put(row,8,99999999);
  let value=o.original??0;const ret={toInt32:()=>value,replace:n=>value=n};h.onLeave.call(f,ret);return value;
 }
 const buy=hooks.get(base.n+0x4d01220),bf={threadId:7};buy.onEnter.call(bf,[ui]);
 if(o.nestedInvalid){
  put(row,8,99999999);const nf={threadId:7};buy.onEnter.call(nf,[ui]);assert.equal(room(),0,'invalid nested purchase inherited outer permission');buy.onLeave.call(nf);put(row,8,103958017);
 }
 if(o.otherThread)assert.equal(room(8),0,'other thread inherited permission');
 const result=room(7,o.wrongCaller);buy.onLeave.call(bf);
 if(o.afterLeave)assert.equal(room(),0,'completed purchase leaked permission');
 // Original category scope and caller distinctions remain independently live.
 for(const caller of [0x463d630,0x463d200,0x463cdff,0x463d631]){
  put(account,0x28,o.foreignAccount?2:1);put(row,8,103958017);
  const h=hooks.get(base.n+0x46394f0),f={returnAddress:base.add(caller)};let value=1;
  h.onEnter.call(f,[product]);h.onLeave.call(f,{toInt32:()=>value,replace:v=>value=v});
  assert.equal(value,o.foreignAccount||o.mode||o.role===2||o.noPlayer?1:caller===0x463d631?1:0,'category visibility scope changed');
 }
 return {result,events,native};
}
const checks=[];
for(const o of [{},{multiple:true},{nestedInvalid:true},{otherThread:true},{afterLeave:true}]){
 const r=run(o);assert.equal(r.result,1,JSON.stringify(o));assert.equal(r.events.filter(e=>e.event==='native_shop_owned_character_purchase_continued').length,1);checks.push(o);
}
for(const o of [{uid:0},{uid:-1},{multiple:true,secondUnowned:true},{deadCharacter:true},{nullCharacter:true},
 {count:61},{capacity:61},{count:59},{count:10,capacity:10},{skipCount:true},{skipCapacity:true},{arrayCapacity:59},
 {wrongCaller:true},{wrongCountCaller:true},{wrongCapacityCaller:true},{wrongAccountPointer:true},{wrongInventory:true},{wrongInventoryType:true},
 {foreignAccount:true},{role:2},{mode:1},{mode:2},{mode:3},{noPlayer:true},{switchAccount:true},{switchProduct:true},{badRead:true},{noBundle:true}]){
 const r=run(o);assert.equal(r.result,0,JSON.stringify(o));assert.equal(r.events.filter(e=>e.event==='native_shop_owned_character_purchase_continued').length,0);checks.push(o);
}
for(const o of [{unverified:true},{noGift:true},{noOther:true}]){
 const r=run(o);assert.equal(r.result,0);assert(!r.native.includes(0x17893e0)&&!r.native.includes(0x40fa6a0));checks.push(o);
}
const unchanged=run({original:1});assert.equal(unchanged.result,1);assert(!unchanged.events.some(e=>e.event==='native_shop_owned_character_purchase_continued'));checks.push({original:1});
console.log(JSON.stringify({passed:true,cases:checks.length,old_visibility_callers_retained:true,all_characters_live_owned_only:true,
 same_frame_thread_account_and_exact_callers:true,no_native_allocation_or_free:true,native_functions_substituted:true,game_started:false}));
