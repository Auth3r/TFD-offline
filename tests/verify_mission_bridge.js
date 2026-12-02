'use strict';
// Execute the shipped bridge's receipt lifecycle using a deterministic memory fixture.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'launcher_mission_bridge.js'),'utf8');
function fixture(options={}) {
 const memory=new Map(),hooks=new Map(),events=[],calls=[];
 let now=0,next=0x100000,receiver,bridgeAllocations=0,packingFailed=false,finishAttempts=0;
 class P {
  constructor(n){this.n=n;}
  add(n){return new P(this.n+n);}
  equals(p){return this.n===p.n;}
  isNull(){return !this.n;}
  readPointer(){return memory.get(this.n)||new P(0);}
  writePointer(v){memory.set(this.n,v);}
  readS32(){return Number(memory.get(this.n)||0)|0;}
  readU32(){return this.readS32()>>>0;}
  readU8(){return this.readS32()&255;}
  readS64(){return BigInt(memory.get(this.n)||0);}
  readU64(){return this.readS64();}
  writeS32(v){memory.set(this.n,v);}
  writeU32(v){memory.set(this.n,v);}
  writeS64(v){if(bridgeAllocations&&options.failPacking&&!packingFailed){packingFailed=true;throw Error('fixture packing failure');}memory.set(this.n,BigInt(v));}
  writeByteArray(v){for(let i=0;i<v.length;i++)memory.set(this.n+i,0);}
 }
 const base=new P(0x140000000),component=new P(0x10000),backend=new P(0x11000),
       delegate=new P(0x12000),request=new P(0x13000),accounts=new P(0x14000),
       chunks=new P(0x15000),chunk=new P(0x16000),owner=new P(0x17000);
 base.add(0xb8a1380).writePointer(chunks);base.add(0xb8a1394).writeS32(2);
 chunks.writePointer(chunk);chunk.add(24).writePointer(owner);chunk.add(40).writeU32(77);
 component.add(0x188).writePointer(backend);
 if(options.online)backend.add(0x30).writePointer(new P(0x20000));
 delegate.writePointer(base.add(0x42d0740));delegate.add(32).writePointer(base.add(0x90b0158));
 delegate.add(40).writeS32(1);delegate.add(44).writeU32(77);
 request.writePointer(accounts);request.add(8).writeS32(1);request.add(16).writeS32(620210101);
 request.add(20).writeS32(123456);accounts.writeS64(options.otherAccount?2:1);accounts.add(8).writeS32(-1);
 owner.add(0x628).writeS64(123);
 const context={
  LauncherEntrySignatures:{missionBridgeVerified:options.signaturesVerified!==false},
  Process:{mainModule:{base}},Date:{now:()=>now},LAUNCH:{account_uid:'1',run_id:'fixture'},
  Memory:{alloc(){if(++bridgeAllocations===options.failAllocation)throw Error('fixture allocation failure');next+=0x100;return new P(next);}},int64:BigInt,
  Interceptor:{attach(p,hook){hooks.set(p.n-base.n,hook);}},
  NativeFunction:function(p){
   if(p.n-base.n===0x6ea33b0)return ()=>new P(0x18000);
   if(p.n-base.n===0x6ebefd0)return ()=>0;
   assert.equal(p.n-base.n,0x42c8cc0);return (weak,res)=>{
   finishAttempts++;if(options.failFinish)throw Error('fixture native callback failure');
   assert.equal(weak.readS32(),1);assert.equal(weak.add(4).readU32(),77);
   assert.equal(res.readS32(),1);assert.equal(res.add(16).readS32(),1);
   assert.equal(res.add(8).readPointer().readS64(),1n);
   calls.push({at:now});owner.add(0x628).writeS64(0);
  };},
  send:e=>events.push(JSON.parse(JSON.stringify(e))),
  recv(type,fn){assert.equal(type,'mission-settlement');receiver=fn;}
 };
 vm.runInNewContext(source,context,{timeout:1000,filename:'launcher_mission_bridge.js'});
 const capture=()=>hooks.get(0x4564fd0).onEnter([component,request,delegate]);
 const tick=ms=>{now+=ms;hooks.get(0x449e690).onLeave();};
 const requests=()=>events.filter(e=>e.event==='native_mission_settlement_requested');
 const reply=(params={})=>receiver({payload:{account_uid:'1',receipt:requests()[0].receipt,...params}});
 return {capture,tick,reply,requests,events,calls,owner,chunk,finishAttempts:()=>finishAttempts};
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
console.log(JSON.stringify({passed:true,checks,scope:'Actual JS bridge lifecycle, simulated memory/Frida/native callback; no in-game playthrough.'}));
