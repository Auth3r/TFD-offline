'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||process.env.TFD_INVENTORY_BRIDGE||path.join(__dirname,'../source/backend/tools/launcher_inventory_bridge.js'),'utf8');
const kinds=[['rune_loadout',0x3724930,0x453b6e0,0x9b8c280],['rune_bundle',0x453b310,0x453c030,0x9b8c280],
 ['rune_selection',0x453b520,0x453c0a0,0x9b8c280],['experience_item',0x44d5090,0x44d5280,0x9b67de0]];
function run(kind,options={}){
 const memory=new Map(),hooks=new Map(),events=[],calls=[];let next=0x100000;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}toInt32(){return this.n|0;}
  readPointer(){return new P(memory.get(this.n)||0);}readS64(){return BigInt(memory.get(this.n)||0);}readS32(){return Number(memory.get(this.n)||0);}readU8(){return this.readS32();}
 }
 const ptr=n=>new P(n),alloc=()=>ptr(next+=0x1000),put=(p,offset,value)=>memory.set(p.n+offset,value instanceof P?value.n:value);
 const base=ptr(0x140000000),self=alloc(),comp=alloc(),pc=alloc(),account=alloc(),payload=alloc();
 put(self,0,base.add(kind[3]+(options.badClass?8:0)));put(comp,0x98,pc);put(pc,0x108,options.role??3);put(account,0x28,options.otherAccount?2:1);
 function owner(p){put(p,0,options.otherOwner?2:1);put(p,8,2);put(p,12,211061001);}
 owner(payload);
 if(kind[0]==='rune_bundle'){const row=alloc();owner(row);put(payload,0,row);put(payload,8,1);}
 if(kind[0]==='rune_selection'){put(payload,0,alloc());put(payload,8,options.invalidArray?1000:1);}
 const resources=alloc();put(resources,0,alloc());put(resources,8,1);
 if(kind[0]==='experience_item')put(payload,0,options.reason??1);
 const context={Process:{mainModule:{base}},LauncherEntrySignatures:{inventoryBridgeVerified:true},LAUNCH:{account_uid:'1'},send:e=>events.push(e),Interceptor:{attach(p,h){hooks.set(p.n,h);}},
  NativeFunction:function(p){return(...args)=>{
   if(p.n===base.n+0x455cda0)return comp;if(p.n===base.n+0x44c0f20)return account;
   if(p.n===base.n+0x6ebefd0)return options.netMode??0;
   assert.equal(p.n,base.n+kind[2]);assert.equal(args[0].n,self.n);assert.equal(args[1].n,payload.n);
   if(kind[0]==='experience_item'){assert.equal(args[2],101000003);assert.equal(args[3],5);assert.equal(args[4].n,resources.n);}
   calls.push(kind[0]);
  };}};
 P.prototype.toString=function(){return '0x'+this.n.toString(16);};
 context.LauncherEventRouter={register(pairs,callbacks){context.Interceptor.attach(base.add(0x52b8220),callbacks);}};
 vm.runInNewContext(source,context,{timeout:1000});
 const args=[self,payload,ptr(101000003),ptr(5),resources],hook=hooks.get(base.n+kind[1]),call={threadId:7};
 hook.onEnter.call(call,args);
 if(options.nested){
  const nested={threadId:7};hook.onEnter.call(nested,args);
  hooks.get(base.n+kind[2]).onEnter.call({threadId:7},args);hook.onLeave.call(nested);
 }
 if(options.unrelatedThread)hooks.get(base.n+kind[2]).onEnter.call({threadId:8},args);
 if(options.delivered)hooks.get(base.n+(options.alternate?0x44d52d0:kind[2])).onEnter.call({threadId:7},args);
 hook.onLeave.call(call);
 assert(!events.some(e=>e.event==='native_inventory_bridge_error'),JSON.stringify(events));
 return {calls,events};
}
let scenarios=0;
for(const kind of kinds){
 for(const options of [{},{nested:true},{unrelatedThread:true}]){
  assert.deepEqual(run(kind,options).calls,[kind[0]],JSON.stringify(options));scenarios++;
 }
 for(const options of [{delivered:true},{nested:true,delivered:true},{badClass:true},{otherAccount:true},{netMode:1},{netMode:2},{netMode:3},{role:2}]){
  assert.deepEqual(run(kind,options).calls,[]);scenarios++;
 }
 if(kind[0].startsWith('rune_')&&kind[0]!=='rune_selection'){assert.deepEqual(run(kind,{otherOwner:true}).calls,[]);scenarios++;}
}
assert.deepEqual(run(kinds[2],{invalidArray:true}).calls,[]);scenarios++;
assert.deepEqual(run(kinds[3],{delivered:true,alternate:true}).calls,[]);scenarios++;
assert.deepEqual(run(kinds[3],{reason:17}).calls,['experience_item']);scenarios++;
console.log(JSON.stringify({passed:true,scenarios,normal_delivery_not_duplicated:true,nested_delivery_not_lost:true,account_bound:true,standalone_only:true,native_calls_substituted:true,live_game_verified:false}));
