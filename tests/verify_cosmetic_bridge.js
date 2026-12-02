'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||process.env.TFD_INVENTORY_BRIDGE||path.join(__dirname,'../source/backend/tools/launcher_inventory_bridge.js'),'utf8');
const kinds=[
 ['character_cosmetic_loadout',0x36f3300,0x44e2450],['fellow_cosmetic_loadout',0x36f3210,0x44e2780],
 ['skin_paints',0x36f36c0,0x44e1700],['character_paints',0x36f3560,0x44e31e0],
 ['cosmetic_inventory',0x36f33f0,0x44e34d0],['skin_bound_dyes',0x36f3c80,0x44e1520],
 ['character_bound_dyes',0x36f3b20,0x44e1640]
];
function run(kind,options={}){
 const memory=new Map(),hooks=new Map(),events=[],calls=[];let next=0x100000;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  toInt32(){return this.n|0;}
  check(n){for(const p of [payload,innerPayload])if(this.n>=p.n&&this.n<p.n+0x1000)
   assert(this.n+n<=p.n+payloadSize,`${kind[0]} read beyond ${payloadSize}-byte UHT payload: +${this.n-p.n}`);}
  readPointer(){this.check(8);return new P(memory.get(this.n)||0);}
  readS64(){this.check(8);return BigInt(memory.get(this.n)||0);}
  readS32(){this.check(4);return Number(memory.get(this.n)||0);}readU8(){this.check(1);return Number(memory.get(this.n)||0);}
 }
 const ptr=n=>new P(n),alloc=()=>ptr(next+=0x1000),put=(p,o,v)=>memory.set(p.n+o,v instanceof P?v.n:v);
 const base=ptr(0x140000000),self=alloc(),comp=alloc(),pc=alloc(),account=alloc(),fn=alloc(),payload=alloc(),innerPayload=alloc();
 const payloadSize={character_cosmetic_loadout:24,fellow_cosmetic_loadout:24,skin_paints:120,
  character_paints:24,cosmetic_inventory:32,skin_bound_dyes:48,character_bound_dyes:32}[kind[0]];
 put(self,0,base.add(options.badClass?0x9b67de0:0x9b643b0));put(comp,0x98,pc);
 put(pc,0x108,options.role??3);put(account,0x28,options.otherAccount?2:1);
 put(fn,0xd8,base.add(options.unknownFunction?0x36bb421:kind[1]));
 function init(p){
  put(p,0,options.otherOwner?2:1);
  if(kind[0].endsWith('_loadout')){
   put(p,8,options.invalid?-1:101000003);put(p,12,options.slot??1);put(p,16,options.maxSlots??3);
  }else if(kind[0]==='cosmetic_inventory'){
   put(p,8,options.inventoryType??5);put(p,12,101000003);put(p,16,options.nullArray?0:alloc());put(p,24,options.invalid?4097:1);
  }else if(kind[0].endsWith('_dyes')){
   put(p,8,283000001);put(p,16,options.nullArray?0:alloc());put(p,24,options.invalid?4097:1);
  }else{put(p,8,options.nullArray?0:alloc());put(p,16,options.invalid?4097:1);}
 }
 init(payload);init(innerPayload);
 const context={Process:{mainModule:{base}},LauncherEntrySignatures:{inventoryBridgeVerified:true},LAUNCH:{account_uid:'1'},send:e=>events.push(e),
  Interceptor:{attach(p,h){hooks.set(p.n,h);}},NativeFunction:function(p){return(...args)=>{
   if(p.n===base.n+0x455cda0)return options.noComponent?ptr(0):comp;
   if(p.n===base.n+0x44c0f20)return account;
   if(p.n===base.n+0x6ebefd0)return options.netMode??0;
   assert.equal(p.n,base.n+kind[2]);assert.equal(args[0].n,self.n);assert.equal(args[1].n,payload.n);
   calls.push(kind[0]);hooks.get(p.n).onEnter.call({threadId:7},args);
  };}};
 P.prototype.toString=function(){return '0x'+this.n.toString(16);};
 context.LauncherEventRouter={register(pairs,callbacks){context.Interceptor.attach(base.add(0x52b8220),callbacks);}};
 vm.runInNewContext(source,context,{timeout:1000});
 const args=[self,fn,options.nullPayload?ptr(0):payload],hook=hooks.get(base.n+0x52b8220),call={threadId:7};
 hook.onEnter.call(call,args);
 if(options.nested){
  const nested={threadId:7};hook.onEnter.call(nested,[self,fn,innerPayload]);
  hooks.get(base.n+kind[2]).onEnter.call({threadId:7},[self,innerPayload]);hook.onLeave.call(nested);
 }
 if(options.delivered)hooks.get(base.n+kind[2]).onEnter.call({threadId:7},[self,options.copiedPayload?innerPayload:payload]);
 if(options.unrelatedThread)hooks.get(base.n+kind[2]).onEnter.call({threadId:8},[self,payload]);
 if(options.switchAccount)put(account,0x28,2);
 hook.onLeave.call(call);
 assert(!events.some(e=>e.event==='native_inventory_bridge_error'),JSON.stringify(events));
 return calls;
}
let scenarios=0;
for(const kind of kinds){
 for(const options of [{},{nested:true},{unrelatedThread:true}]){assert.deepEqual(run(kind,options),[kind[0]]);scenarios++;}
 for(const options of [{delivered:true},{delivered:true,copiedPayload:true},{delivered:true,copiedPayload:true,nested:true},{badClass:true},{otherAccount:true},{otherOwner:true},{netMode:1},{netMode:2},{netMode:3},
  {role:2},{unknownFunction:true},{nullPayload:true},{noComponent:true},{switchAccount:true},{invalid:true}]){
  assert.deepEqual(run(kind,options),[],`${kind[0]} ${JSON.stringify(options)}`);scenarios++;
 }
 if(kind[0].endsWith('_loadout')){
  for(const options of [{slot:-1},{slot:3},{maxSlots:65},{maxSlots:0}]){assert.deepEqual(run(kind,options),[]);scenarios++;}
 }else{assert.deepEqual(run(kind,{nullArray:true}),[]);scenarios++;}
}
assert.deepEqual(run(kinds[4],{inventoryType:2}),[]);scenarios++;
for(const inventoryType of [12,16]){assert.deepEqual(run(kinds[4],{inventoryType}),[kinds[4][0]]);scenarios++;}
console.log(JSON.stringify({passed:true,scenarios,operations:kinds.length,nested_delivery_not_lost:true,normal_delivery_not_duplicated:true,
 account_bound:true,standalone_only:true,strict_reflected_payload_widths:true,native_calls_substituted:true,live_game_verified:false}));
