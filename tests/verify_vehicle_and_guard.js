'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||process.env.TFD_INVENTORY_BRIDGE||path.join(__dirname,'../source/backend/tools/launcher_inventory_bridge.js'),'utf8');
let cases=0;
// Failure must precede constructing native functions, interception or routes.
for(const signature of [undefined,{}, {inventoryBridgeVerified:false},{inventoryBridgeVerified:1}]){
 let native=0,hooks=0,routes=0;
 const c={LauncherEntrySignatures:signature,Process:{mainModule:{base:{add(){throw Error('read-before-guard');}}}},
  NativeFunction:function(){native++;},Interceptor:{attach(){hooks++;}},LauncherEventRouter:{register(){routes++;}}};
 assert.throws(()=>vm.runInNewContext(source,c),/requires verified 773919 native signatures/);
 assert.deepEqual([native,hooks,routes],[0,0,0]);cases++;
}
function run(options={}){
 const memory=new Map(),hooks=new Map(),routes=new Map(),events=[],calls=[];let next=0x100000;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  toInt32(){return this.n|0;}toString(){return this.n.toString(16);}
  readPointer(){return new P(memory.get(this.n)||0);}readS64(){return BigInt(memory.get(this.n)||0);}
  readS32(){return Number(memory.get(this.n)||0);}readU8(){return this.readS32();}
 }
 const ptr=n=>new P(n),alloc=()=>ptr(next+=0x1000),put=(p,o,v)=>memory.set(p.n+o,v instanceof P?v.n:v);
 const base=ptr(0x140000000),self=alloc(),comp=alloc(),pc=alloc(),account=alloc(),payload=alloc(),fn=alloc();
 put(self,0,base.add(options.badClass?0x9c883f0:0x9c84790));put(comp,0x98,options.noController?ptr(0):pc);
 put(pc,0x108,options.role??3);put(account,0x28,options.otherAccount?2:1);
 put(payload,0,options.otherOwner?2:1);put(payload,8,options.sourceType??16);put(payload,12,101000003);
 put(payload,16,alloc());put(payload,24,1);put(fn,0xd8,base.add(0x3744840));
 const invoke=(rva,args,stock=false)=>{
  const h=hooks.get(base.n+rva),frame={threadId:7};
  h?.onEnter?.call(frame,args);calls.push(stock?'stock':rva);h?.onLeave?.call(frame);
 };
 const context={Process:{mainModule:{base}},LauncherEntrySignatures:{inventoryBridgeVerified:true},LAUNCH:{account_uid:'1'},send:e=>events.push(e),
  Interceptor:{attach(p,h){assert(!hooks.has(p.n),'duplicate interceptor');hooks.set(p.n,h);}},
  LauncherEventRouter:{register(pairs,h){for(const [vt,exec] of pairs){const k=vt+':'+exec;assert(!routes.has(k));routes.set(k,h);}}},
  NativeFunction:function(p,ret,abi){return(...args)=>{
   if(p.n===base.n+0x4606d90)return options.noComponent?ptr(0):comp;
   if(p.n===base.n+0x456bbb0)return options.noAccount?ptr(0):account;
   if(p.n===base.n+0x6fb7b60)return options.mode??0;
   assert.equal(args[0].n,self.n);
   if(p.n===base.n+0x45891f0){
    assert.equal(ret,'void');assert.deepEqual(Array.from(abi),['pointer','int','int','uint8','int']);
    assert.deepEqual(args.slice(1),[options.vehicleTid??101000003,options.skinTid??283000001,options.equipped??1,options.reason??1]);
   }else assert([0x458bad0,0x4581f60].includes(p.n-base.n));
   invoke(p.n-base.n,args);
  };}};
 vm.runInNewContext(source,context,{timeout:1000});
 if(options.notice){
  const h=routes.get(base.add(0x9c84790)+':'+base.add(0x3744840)),frame={threadId:7};h.onEnter.call(frame,[self,fn,payload]);
  if(options.delivered)invoke(0x458bad0,[self,payload],true);
  if(options.switchAccount)put(account,0x28,2);
  h.onLeave.call(frame);
 }else{
  const args=[self,ptr(options.vehicleTid??101000003),ptr(options.skinTid??283000001),ptr(options.equipped??1),ptr(options.reason??1)];
  const h=hooks.get(base.n+0x45890e0),frame={threadId:7};h.onEnter.call(frame,args);
  if(options.delivered)invoke(0x45891f0,args,true);
  if(options.switchAccount)put(account,0x28,2);
  h.onLeave.call(frame);
 }
 assert(!events.some(e=>e.event.endsWith('_error')),JSON.stringify(events));return calls;
}
for(const o of [{},{equipped:0,skinTid:0}]){assert.deepEqual(run(o),[0x45891f0]);cases++;}
assert.deepEqual(run({delivered:true}),['stock']);cases++;
for(const o of [{vehicleTid:0},{skinTid:0},{equipped:2},{reason:0},{reason:2},{badClass:true},{otherAccount:true},
 {role:2},{mode:1},{mode:2},{mode:3},{noComponent:true},{noController:true},{noAccount:true},{switchAccount:true}]){
 assert.deepEqual(run(o),[],JSON.stringify(o));cases++;
}
assert.deepEqual(run({notice:true}),[0x458bad0,0x4581f60]);cases++;
assert.deepEqual(run({notice:true,delivered:true}),['stock',0x4581f60]);cases++;
for(const o of [{otherAccount:true},{otherOwner:true},{sourceType:2},{badClass:true},{role:2},{mode:1},{mode:2},{mode:3},
 {noComponent:true},{noController:true},{noAccount:true},{switchAccount:true}]){
 assert.deepEqual(run({...o,notice:true}),[],JSON.stringify(o));cases++;
}
console.log(JSON.stringify({passed:true,cases,guard_precedes_native_access:true,vehicle_ack_abi:true,vehicle_refresh_once:true,
 wrong_accounts_rejected:true,stock_dispatch_not_duplicated:true,native_calls_substituted:true,game_started:false}));
