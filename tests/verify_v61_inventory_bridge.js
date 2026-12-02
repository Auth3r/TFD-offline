'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||process.env.TFD_INVENTORY_BRIDGE||path.join(__dirname,'../source/backend/tools/launcher_inventory_bridge.js'),'utf8');
const specs=[['rune_select_ack',0x37246b0,0x4534a10,0x9b8c280],['rune_rename_ack',0x3723a40,0x4536390,0x9b8c280]];
function run(spec,options={}){
 const mem=new Map(),hooks=new Map(),routes=new Map(),events=[],calls=[];let next=0x10000;
 class P{
  constructor(n){this.n=n;}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  toString(){return this.n.toString(16);}toInt32(){return this.n|0;}
  readPointer(){return new P(mem.get(this.n)||0);}readS64(){return BigInt(mem.get(this.n)||0);}
  readS32(){return mem.get(this.n)||0;}readS16(){return this.readS32();}readU8(){return this.readS32();}
 }
 const alloc=()=>new P(next+=0x1000),put=(p,o,v)=>mem.set(p.n+o,v instanceof P?v.n:v);
 const base=new P(0x140000000),self=alloc(),service=alloc(),pc=alloc(),account=alloc(),fn=alloc(),payload=alloc();
 put(self,0,base.add(spec[3]));put(service,0x98,pc);put(pc,0x108,options.role??3);put(account,0x28,options.foreign?2:1);
 put(fn,0xd8,base.add(spec[1]));
 put(payload,0,options.reason??1);
 const context={Process:{mainModule:{base}},LauncherEntrySignatures:{inventoryBridgeVerified:true},LAUNCH:{account_uid:'1'},send:e=>events.push(e),
  Interceptor:{attach(p,h){hooks.set(p.n,h);}},
  LauncherEventRouter:{register(pairs,h){for(const [vt,entry] of pairs){const k=vt+':'+entry;assert(!routes.has(k));routes.set(k,h);}}},
  NativeFunction:function(p){return(...args)=>{
   if(p.n===base.n+0x455cda0)return service;if(p.n===base.n+0x44c0f20)return account;if(p.n===base.n+0x6ebefd0)return options.mode??0;
   assert.equal(p.n,base.n+spec[2]);assert.equal(args[0].n,self.n);assert.equal(args[1].n,payload.n);
   hooks.get(p.n)?.onEnter.call({threadId:7},args);calls.push(spec[0]);
  };}};
 vm.runInNewContext(source,context);
 const route=routes.get(base.add(spec[3])+':'+base.add(spec[1]));assert(route,'Missing native route '+spec[0]);
 const frame={threadId:7};route.onEnter.call(frame,[self,fn,payload]);
 if(options.delivered){calls.push('stock');hooks.get(base.n+spec[2]).onEnter.call({threadId:7},[self,alloc()]);}
 if(options.nested){const inner={threadId:7};route.onEnter.call(inner,[self,fn,payload]);hooks.get(base.n+spec[2]).onEnter.call({threadId:7},[self,alloc()]);route.onLeave.call(inner);}
 if(options.otherThread)hooks.get(base.n+spec[2]).onEnter.call({threadId:8},[self,alloc()]);
 route.onLeave.call(frame);assert(!events.some(e=>e.event.endsWith('_error')),JSON.stringify(events));return calls;
}
let cases=0;
for(const spec of specs){
 assert.deepEqual(run(spec),[spec[0]]);cases++;
 assert.deepEqual(run(spec,{delivered:true}),['stock']);cases++;
 assert.deepEqual(run(spec,{nested:true}),[spec[0]]);cases++;
 assert.deepEqual(run(spec,{otherThread:true}),[spec[0]]);cases++;
 for(const opts of [{foreign:true},{mode:1},{mode:2},{mode:3},{role:2}]){assert.deepEqual(run(spec,opts),[]);cases++;}
 assert.deepEqual(run(spec,{reason:43}),[spec[0]]);cases++;
 assert.deepEqual(run(spec,{reason:256}),[]);cases++;
}
console.log(JSON.stringify({passed:true,cases,stock_dispatch_not_duplicated:true,nested_and_threads:true,native_calls_substituted:true,game_started:false}));
