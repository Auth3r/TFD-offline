'use strict';
// Execute the shipped bridge's receipt lifecycle using a deterministic memory fixture.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'launcher_mission_bridge.js'),'utf8');
const axiumSignatures=new Map([
 [0x459c740,'4c894424185541564881eca800000048'],[0x375573a,'ff90f8020000488b5c2450488b6c2458'],
 [0x3578be0,'4c8bdc4883ec78488b05d2ec8a084885'],[0x35c6890,'4c8bdc4883ec78488b05d24386084885'],
 [0x33bf750,'4c8bdc4883ec78488b050a57a7084885'],[0x434d140,'48895c24084889742410574883ec2048'],
 [0x4606e90,'48895c2408574883ec20488bd9e87eae'],[0x456bbb0,'48895c2408574883ec20448b812c0200'],
 [0x53cc720,'40534883ec203b15e88564067d1e0fb7'],[0x4087910,'4c8bdc5556498d6ba14881ecf8000000'],
 [0x4fab4d0,'405355565741564883ec70488b412849'],[0x4fa7f03,'418bd6498bcfe8f28bd6fc488b472048']
]);
const multiAssassinationSignatures=new Map([
 [0x3614d50,'4c8bdc4883ec78488b059a8281084885'],[0x4415340,'40574881ec80000000488bf9e8af0d00'],
 [0x43a1c70,'48895c2408574883ec20488bfa488bd9'],[0x44150c0,'48895c2418565741564883ec300fb602']
]);
function fixture(options={}) {
 const memory=new Map(),hooks=new Map(),events=[],calls=[];
 let now=0,next=0x100000,receiver,axiumReceiver,bridgeAllocations=0,packingFailed=false,finishAttempts=0;
 class P {
  constructor(n){this.n=n;}
  add(n){return new P(this.n+n);}
  equals(p){return this.n===p.n;}
  isNull(){return !this.n;}
  readPointer(){return memory.get(this.n)||new P(0);}
  writePointer(v){memory.set(this.n,v);}
  readS32(){return Number(memory.get(this.n)||0)|0;}
  readU32(){return this.readS32()>>>0;}
  toUInt32(){return this.n>>>0;}
  readU8(){return this.readS32()&255;}
  readS64(){return BigInt(memory.get(this.n)||0);}
  readU64(){return this.readS64();}
  writeS32(v){memory.set(this.n,v);}
  writeU32(v){memory.set(this.n,v);}
  writeS64(v){if(bridgeAllocations&&options.failPacking&&!packingFailed){packingFailed=true;throw Error('fixture packing failure');}memory.set(this.n,BigInt(v));}
  writeByteArray(v){for(let i=0;i<v.length;i++)memory.set(this.n+i,0);}
  readByteArray(size){
   assert.equal(size,16);
   const rva=this.n-base.n;
   if(options.axium&&rva!==options.invalidAxiumPrefix&&axiumSignatures.has(rva))return Uint8Array.from(Buffer.from(axiumSignatures.get(rva),'hex'));
   if(options.multiAssassination&&rva!==options.invalidMultiAssassinationPrefix&&multiAssassinationSignatures.has(rva))return Uint8Array.from(Buffer.from(multiAssassinationSignatures.get(rva),'hex'));
   return Uint8Array.from(Buffer.from('00'.repeat(16),'hex'));
  }
 }
 const base=new P(0x140000000),component=new P(0x10000),backend=new P(0x11000),
       delegate=new P(0x12000),request=new P(0x13000),accounts=new P(0x14000),
       chunks=new P(0x15000),chunk=new P(0x16000),owner=new P(0x17000);
 base.add(0xba14d00).writePointer(chunks);base.add(0xba14d14).writeS32(2);
 chunks.writePointer(chunk);chunk.add(24).writePointer(owner);chunk.add(40).writeU32(77);
 component.add(0x188).writePointer(backend);
 if(options.online)backend.add(0x30).writePointer(new P(0x20000));
 delegate.writePointer(base.add(0x438fb10));delegate.add(32).writePointer(base.add(0x91b0ae0));
 delegate.add(40).writeS32(1);delegate.add(44).writeU32(77);
 request.writePointer(accounts);request.add(8).writeS32(1);request.add(16).writeS32(620210101);
 request.add(20).writeS32(123456);accounts.writeS64(options.otherAccount?2:1);accounts.add(8).writeS32(-1);
 owner.add(0x628).writeS64(123);
 const world=new P(0x18000),pc=new P(0x21000),claimProvider=new P(0x22000),missionActor=new P(0x23000),
       missionData=new P(0x24000),rewardService=new P(0x25000),playerComponent=new P(0x26000),
       playerAccount=new P(0x27000),group=new P(0x28000),providerType=new P(0x29000),
       missionType=new P(0x2a000),pcType=new P(0x2b000),ancestry=new P(0x2c000),receiverObject=new P(0x2d000),
       receiverTable=new P(0x2e000),callback=new P(0x2f000),payload=new P(0x30000),serviceTable=base.add(0x9c96ae0);
 const retired=[],heightCalls=[];
 const maTarget=new P(0x31000),maComp=new P(0x32000),maTargetType=new P(0x33000),maForeignType=new P(0x34000),maAncestry=new P(0x35000),maActivatedBuf=new P(0x36000);
 if(options.multiAssassination){
  maTargetType.add(0x38).writeS32(0);maTargetType.add(0x30).writePointer(maAncestry);maAncestry.writePointer(maTargetType.add(0x30));
  maForeignType.add(0x38).writeS32(0);maForeignType.add(0x30).writePointer(new P(0x35100));
  maComp.add(0x98).writePointer(maTarget);
  maTarget.add(0x10).writePointer(options.maForeign?maForeignType:maTargetType);
  maTarget.add(0x108).writeU32(options.maRole??3);
  if(options.maDestroyed)maTarget.add(8).writeU32(0x20000000);
 }
 if(options.axium){
  for(const [index,object] of [[2,world],[3,pc],[4,claimProvider]]){
   chunk.add(index*24).writePointer(object);chunk.add(index*24+16).writeU32(200+index);
   object.add(12).writeS32(index);
  }
  base.add(0xba14d14).writeS32(5);
  for(const [index,object,type] of [[0,claimProvider,providerType],[1,missionActor,missionType],[2,pc,pcType]]){
   object.add(0x10).writePointer(type);type.add(0x38).writeS32(index);
   type.add(0x30).writePointer(ancestry);ancestry.add(index*8).writePointer(type.add(0x30));
  }
  claimProvider.add(0x108).writeU32(3);claimProvider.add(0x2a0).writeU32(2);
  claimProvider.add(0x2d0).writeS32(1000001);claimProvider.add(0xf8).writePointer(missionActor);
  missionActor.add(0x298).writePointer(missionData);missionData.add(0x40).writeS32(options.missionId||621500115);
  pc.add(0x108).writeU32(3);pc.add(0x830).writePointer(playerComponent);
  playerAccount.add(0x28).writeS64(options.localAccount||1);
  rewardService.writePointer(serviceTable);serviceTable.add(0x2f8).writePointer(base.add(options.invalidAxiumSlot?0x459c741:0x459c740));
  group.writeS32(options.group||1000001);receiverObject.writePointer(receiverTable);
  receiverTable.add(0x10).writePointer(base.add(0x4fa5c00));
 }
 const context={
  LauncherEntrySignatures:{missionBridgeVerified:options.signaturesVerified!==false},
  Process:{mainModule:{base}},Date:{now:()=>now},LAUNCH:{account_uid:'1',run_id:'fixture',multiplayer:options.multiplayer||null},
  Memory:{alloc(){if(++bridgeAllocations===options.failAllocation)throw Error('fixture allocation failure');next+=0x100;return new P(next);}},int64:BigInt,
  ptr:n=>new P(n),
  Interceptor:{attach(p,hook){const rva=p.n-base.n;hooks.set(rva,hook);return {detach:()=>hooks.delete(rva)};}},
  NativeFunction:function(p){
   if(p.n-base.n===0x6f9bf40)return object=>object.equals(claimProvider)&&options.wrongWorld?new P(0x3f000):world;
   if(p.n-base.n===0x6fb7b60)return ()=>options.netMode||0;
   if(options.multiAssassination){
    if(p.n-base.n===0x3614d50)return ()=>maTargetType;
    if(p.n-base.n===0x4415340)return target=>{assert(target.equals(maTarget));heightCalls.push(target);};
   }
   if(options.axium)switch(p.n-base.n){
    case 0x3578be0:return ()=>providerType;
    case 0x35c6890:return ()=>missionType;
    case 0x33bf750:return ()=>pcType;
    case 0x4606e90:return ()=>pc;
    case 0x456bbb0:return ()=>playerAccount;
    case 0x434d140:return (data,out)=>{out.writeS32(data.add(0x40).readS32());return out;};
    case 0x53cc720:return (_,index)=>chunk.add(index*24+16).readU32();
    case 0x4087910:return provider=>{assert(provider.equals(claimProvider));retired.push(now);provider.add(0x298).writeS64(1);};
   }
   assert.equal(p.n-base.n,0x436a070);return (weak,res)=>{
   finishAttempts++;if(options.failFinish)throw Error('fixture native callback failure');
   assert.equal(weak.readS32(),1);assert.equal(weak.add(4).readU32(),77);
   assert.equal(res.readS32(),1);assert.equal(res.add(16).readS32(),1);
   assert.equal(res.add(8).readPointer().readS64(),1n);
   calls.push({at:now});owner.add(0x628).writeS64(0);
  };},
  send:e=>events.push(JSON.parse(JSON.stringify(e))),
  recv(type,fn){if(type==='axium-drop-zone-c-claimed')axiumReceiver=fn;else{assert.equal(type,'mission-settlement');receiver=fn;}}
 };
 vm.runInNewContext(source,context,{timeout:1000,filename:'launcher_mission_bridge.js'});
 const capture=()=>hooks.get(0x460f230).onEnter([component,request,delegate]);
 const tick=(ms,threadId=8)=>{now+=ms;hooks.get(0x4549260).onLeave.call({threadId});};
 const requests=()=>events.filter(e=>e.event==='native_mission_settlement_requested');
 const reply=(params={})=>receiver({payload:{account_uid:'1',receipt:requests()[0].receipt,...params}});
 const receiveNative=(proc,id,ticks=123)=>{
  callback.add(8).writeU32(proc);payload.writeU32(1);payload.add(0x28).writeS64(ticks);payload.add(0x38).writeS64(1);
  const hook=hooks.get(0x4fa7f03);
  if(hook)hook.call({context:{rdi:callback,r12:payload,r15:receiverObject.add(0x38),r14:new P(id)}});
 };
 const sendClaim=(id=30,threadId=8,nested=160)=>{
  const server=hooks.get(0x459c740),broker=hooks.get(0x4fab4d0);
  if(!server||!broker)return;
  const call={threadId,returnAddress:base.add(0x3755740)},wire={threadId};
  server.onEnter.call(call,[rewardService,claimProvider,group]);
  broker.onEnter.call(wire,[rewardService,new P(nested)]);broker.onLeave.call(wire,new P(id));
  server.onLeave.call(call);
 };
 const committed=(overrides={})=>axiumReceiver?.({payload:{run_id:'fixture',account_uid:'1',entry:'5:123',request_id:30,...overrides}});
 const setOwnerMission=(comp=maComp,mission=missionActor)=>{const h=hooks.get(0x43a1c70);if(h){const c={};h.onEnter.call(c,[comp,mission]);h.onLeave.call(c);}};
 const setActivated=(flag,target=maTarget)=>{const h=hooks.get(0x44150c0);if(h){maActivatedBuf.writeU32(flag?1:0);const c={};h.onEnter.call(c,[target,maActivatedBuf]);h.onLeave.call(c);}};
 return {capture,tick,reply,requests,events,calls,owner,chunk,finishAttempts:()=>finishAttempts,
         receiveNative,sendClaim,committed,retired,claimProvider,missionData,
         setOwnerMission,setActivated,heightCalls};
}
let checks=0;
{
 const f=fixture();f.capture();f.capture();assert.equal(f.requests().length,1);
 f.tick(500);assert.equal(f.requests().length,1);f.tick(500);assert.equal(f.requests().length,2);
 assert.equal(new Set(f.requests().map(e=>e.receipt)).size,1);
 f.reply({ok:true});f.reply({ok:true});f.tick(0);assert.equal(f.calls.length,1);
 f.reply({ok:true});f.tick(8000);assert.equal(f.calls.length,1);assert.equal(f.requests().length,2);
 checks++;
}
{
 const f=fixture();f.capture();
 for(let i=0;i<40;i++){f.reply({ok:false,retry:true,reason:'Progress not ready'});f.tick(8000);}
 assert.equal(f.requests().length,41);assert.equal(new Set(f.requests().map(e=>e.receipt)).size,1);
 f.reply({ok:true});f.tick(0);assert.equal(f.calls.length,1);checks++;
}
{
 const f=fixture();f.capture();f.reply({ok:false,retry:false,reason:'Unsupported reward'});
 f.tick(120000);assert.equal(f.requests().length,1);assert.equal(f.calls.length,0);checks++;
}
{
 const f=fixture();f.capture();f.chunk.add(40).writeU32(78);
 f.reply({ok:true});f.tick(9000);assert.equal(f.calls.length,0);assert.equal(f.requests().length,1);checks++;
}
{
 const f=fixture();f.capture();f.owner.add(0x628).writeS64(456);
 f.reply({ok:true});f.tick(9000);assert.equal(f.calls.length,0);assert.equal(f.requests().length,1);checks++;
}
for(const options of [{otherAccount:true},{online:true}]) {
 const f=fixture(options);f.capture();f.tick(120000);assert.equal(f.requests().length,0);checks++;
}
// A committed receipt must survive transient allocation and packing failures.
for(const options of [{failAllocation:1},{failAllocation:2},{failAllocation:3},{failPacking:true}]){
 const f=fixture(options);f.capture();f.reply({ok:true});f.tick(0);
 assert.equal(f.finishAttempts(),0);assert.equal(f.calls.length,0);
 assert(f.events.some(e=>e.event==='native_mission_settlement_error'&&e.phase==='callback'));
 f.tick(999);assert.equal(f.finishAttempts(),0);
 f.tick(1);assert.equal(f.calls.length,1);assert.equal(f.requests().length,1);
 f.reply({ok:true});f.tick(8000);assert.equal(f.calls.length,1);
 assert.equal(f.events.filter(e=>e.event==='native_mission_settlement_applied').length,1);checks++;
}
// A possibly partially consumed native callback is never reported successful
// or replayed on a timer / duplicate ACK.
{
 const f=fixture({failFinish:true});f.capture();f.reply({ok:true});f.tick(0);
 f.tick(1000);f.reply({ok:true});f.tick(8000);
 assert.equal(f.finishAttempts(),1);assert.equal(f.calls.length,0);
 assert(!f.events.some(e=>e.event==='native_mission_settlement_applied'));checks++;
}
// A new mission attempt supersedes even a committed result awaiting packing.
{
 const f=fixture({failAllocation:1});f.capture();f.reply({ok:true});f.tick(0);
 f.owner.add(0x628).writeS64(456);f.tick(1000);
 assert.equal(f.finishAttempts(),0);assert.equal(f.calls.length,0);
 assert(f.events.some(e=>e.event==='native_mission_settlement_stale'));checks++;
}
assert.throws(()=>fixture({signaturesVerified:false}),/Mission bridge signatures were not verified/);checks++;

// Claim retirement requires the authoritative ACK and receipt by the original
// native request, both after a scoped interaction, with the same live actor.
for(const wireFirst of [true,false]){
 const f=fixture({axium:true});f.receiveNative(1400,5);f.sendClaim();
 if(wireFirst)f.receiveNative(20000,30);else f.committed();
 f.tick(0);assert.equal(f.retired.length,0);
 if(wireFirst)f.committed();else f.receiveNative(20000,30);
 f.tick(0,9);assert.equal(f.retired.length,0);
 f.tick(0);assert.equal(f.retired.length,1);
 f.committed();f.receiveNative(20000,30);f.tick(0);assert.equal(f.retired.length,1);checks++;
}
for(const options of [{missionId:621500110},{missionId:621500116},{group:1000002},{netMode:2},
                     {localAccount:2},{multiplayer:true},{wrongWorld:true},{invalidAxiumPrefix:0x4087910},
                     {invalidAxiumSlot:true}]){
 const f=fixture({axium:true,...options});f.receiveNative(1400,5);f.sendClaim();f.committed();
 f.receiveNative(20000,30);f.tick(0);assert.equal(f.retired.length,0);checks++;
}
for(const wrong of [{run_id:'other'},{account_uid:'2'},{entry:'5:124'},{request_id:31}]){
 const f=fixture({axium:true});f.receiveNative(1400,5);f.sendClaim();f.committed(wrong);
 f.receiveNative(20000,30);f.tick(0);assert.equal(f.retired.length,0);checks++;
}
for(const change of [f=>f.chunk.add(4*24+16).writeU32(999),f=>f.receiveNative(1401,6),
                     f=>f.receiveNative(1400,5,124),f=>f.tick(10001),
                     f=>f.claimProvider.add(0x298).writeS64(2),f=>f.missionData.add(0x40).writeS32(621500110)]){
 const f=fixture({axium:true});f.receiveNative(1400,5);f.sendClaim();f.committed();
 change(f);f.receiveNative(20000,30);f.tick(0);assert.equal(f.retired.length,0);checks++;
}
{
 const f=fixture({multiAssassination:true});
 f.setOwnerMission();
 assert.equal(f.heightCalls.length,1);
 assert(f.events.some(e=>e.event==='native_multi_assassination_height_synced'&&e.source==='set_owner_mission'));
 f.setActivated(true);
 assert.equal(f.heightCalls.length,2);
 assert(f.events.some(e=>e.event==='native_multi_assassination_height_synced'&&e.source==='set_activated'));
 f.setActivated(false);
 assert.equal(f.heightCalls.length,2);
 checks++;
}
for(const options of [{maForeign:true},{maRole:2},{netMode:2},{maDestroyed:true}]){
 const f=fixture({multiAssassination:true,...options});
 f.setOwnerMission();f.setActivated(true);
 assert.equal(f.heightCalls.length,0,JSON.stringify(options));
 checks++;
}
{
 const f=fixture({multiAssassination:true,invalidMultiAssassinationPrefix:0x4415340});
 f.setOwnerMission();f.setActivated(true);
 assert.equal(f.heightCalls.length,0);
 assert(f.events.some(e=>e.event==='native_multi_assassination_height_unavailable'));
 f.capture();f.reply({ok:true});f.tick(0);assert.equal(f.calls.length,1);
 checks++;
}
console.log(JSON.stringify({passed:true,checks,scope:'Actual JS bridge lifecycle, simulated memory/Frida/native callback; no in-game playthrough.'}));
