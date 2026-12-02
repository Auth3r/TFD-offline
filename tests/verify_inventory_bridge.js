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

function recruitment(options={}) {
 const hooks=new Map(),receivers=new Map(),memory=new Map(),events=[],calls=[];
 let cursor=0x100000,now=1;
 class Pointer {
  constructor(value){this.value=Number(value);}
  add(offset){return new Pointer(this.value+offset);}
  equals(other){return this.value===other.value;}
  isNull(){return this.value===0;}
  toInt32(){return this.value|0;}
  toString(){return '0x'+this.value.toString(16);}
  readPointer(){return new Pointer(memory.get(this.value)||0);}
  readS64(){return BigInt(memory.get(this.value)||0);}
  readS32(){return Number(memory.get(this.value)||0);}
  readU32(){return this.readS32()>>>0;}
  readU8(){return this.readU32()&255;}
  readByteArray(size){
   const signature=signatures.get(this.value-base.value);
   return Buffer.from(signature||'00'.repeat(size),'hex');
  }
  writePointer(value){memory.set(this.value,value.value);}
  writeS64(value){memory.set(this.value,value);}
  writeS32(value){memory.set(this.value,value);}
  writeU32(value){this.writeS32(value);}
  writeU8(value){this.writeS32(value);}
  writeByteArray(bytes){bytes.forEach((value,index)=>memory.set(this.value+index,value));}
 }
 const signatures=new Map([
  [0x451fb70,'44884c2420554154415541564157488d'],[0x4520050,'4055415441564881ec900000004c8be2'],
  [0x4520490,'4885c90f84ce0100005341574883ec68'],[0x451fe20,'4883ec38448b51044c8bda4c8bc94585'],
  [0x455cda0,'48895c2408574883ec20488bd9e8be1a'],[0x44c0da0,'48895c2408574883ec20488bf9e81ede'],
  [0x44c0f20,'48895c2408574883ec20448b812c0200'],[0x6ebefd0,'48895c2408574883ec20488bd9e8ce43'],
  [0x52d3380,'40534883ec203b1508e05c067d1e0fb7']
 ]);
 if(options.badSignature)signatures.delete(0x451fe20);
 const ptr=n=>new Pointer(n),alloc=()=>ptr(cursor+=0x1000),base=ptr(0x140000000);
 const party=alloc(),comp=alloc(),pc=alloc(),account=alloc(),online=alloc(),
   chunks=alloc(),chunk=alloc(),entry=chunk.add(24),nativeOption=alloc(),tag=alloc();
 party.writePointer(base.add(0x9b7a420));party.add(12).writeS32(1);
 comp.add(0x98).writePointer(pc);pc.add(0x108).writeU8(options.role??3);
 account.add(0x28).writeS64(BigInt(options.user??1));
 if(options.connected)online.add(0x40).writePointer(alloc());
 base.add(0xb8a1394).writeS32(2);base.add(0xb8a1380).writePointer(chunks);chunks.writePointer(chunk);
 entry.writePointer(party);entry.add(0x10).writeU32(11);
 tag.writeS32(730100120);nativeOption.writePointer(tag);
 nativeOption.add(8).writeS32(1);nativeOption.add(12).writeS32(1);
 nativeOption.add(0x10).writeS32(1);nativeOption.add(0x28).writeU8(1);nativeOption.add(0x29).writeU8(1);
 const saved={tags:[730100121],mastery:2,characters:[],all_language:true,all_region:false,all_latency:true};
 const launch={account_uid:'1',run_id:'fixture',solo_recruitment:{option:saved},multiplayer:options.multiplayer};
 function dataAt(p){return [p.readPointer().readS32(),p.add(0x10).readS32(),
   p.add(0x28).readU8(),p.add(0x29).readU8(),p.add(0x2a).readU8()];}
 const context={Process:{mainModule:{base}},LauncherEntrySignatures:{inventoryBridgeVerified:true},LAUNCH:launch,
  ptr,uint64:BigInt,int64:BigInt,Memory:{alloc},Date:{now:()=>now},send:e=>events.push(e),
  recv(name,fn){receivers.set(name,fn);},
  LauncherEventRouter:{register(){}},Interceptor:{attach(p,h){
   hooks.set(p.value-base.value,h);return {detach:()=>hooks.delete(p.value-base.value)};
  }},
  NativeFunction:function(address){
   return (...args)=>{
    switch(address.value-base.value){
     case 0x455cda0:return comp;
     case 0x44c0f20:return account;
     case 0x44c0da0:return online;
     case 0x6ebefd0:return options.netMode??0;
     case 0x4520490:
      assert(args[0].equals(party));calls.push(['load',...dataAt(args[1])]);break;
     case 0x451fe20:
      assert.equal(args[0].readS32(),1);assert.equal(args[0].add(4).readU32(),11);
      assert.equal(args[0].add(8).readS64(),1n);assert.equal(args[0].add(0x40).readU8(),1);
      calls.push(['save',args[1].readU8(),...dataAt(args[0].add(0x10))]);break;
     default:throw Error('Unexpected fixture native call '+address);
    }
   };
  }
 };
 vm.runInNewContext(source,context,{timeout:1000});
 function invoke(rva,args,threadId=7){
  const hook=hooks.get(rva),invocation={threadId};
  hook?.onEnter?.call(invocation,args);hook?.onLeave?.call(invocation);
 }
 return {events,calls,save:(uid=1,reason=1)=>invoke(0x451fb70,[party,ptr(uid),nativeOption,ptr(reason)]),
  load:()=>invoke(0x4520050,[party,ptr(1)]),tick:(thread=7)=>invoke(0x449e690,[comp],thread),
  select:value=>tag.writeS32(value),
  replace:()=>entry.add(0x10).writeU32(12),expire:()=>{now+=11000;},reply:(fields={})=>{
   receivers.get('solo-recruitment-save')?.({payload:{account_uid:'1',run_id:'fixture',token:1,ok:true,...fields}});
  }};
}
const requestEvents=fixture=>fixture.events.filter(e=>e.event==='native_solo_recruitment_save_requested');
const social=recruitment();
social.load();assert.deepEqual(social.calls,[['load',730100121,2,1,0,1]],JSON.stringify(social.events));
social.save();social.tick();assert.equal(social.calls.length,1);assert.equal(requestEvents(social).length,1);
social.reply({run_id:'other'});social.tick();assert.equal(social.calls.length,1);
social.reply();social.tick(8);assert.equal(social.calls.length,1);
social.tick();social.reply();social.tick();assert.equal(social.calls.length,2);
assert.deepEqual(social.calls[1],['save',1,730100120,1,1,1,0]);
social.load();assert.deepEqual(social.calls[2],['load',730100120,1,1,1,0]);
let recruitmentScenarios=6;
for(const options of [{badSignature:true},{connected:true},{user:2},{role:2},{netMode:2},{multiplayer:true}]){
 const fixture=recruitment(options);fixture.save();fixture.load();fixture.reply();fixture.tick();
 assert.equal(requestEvents(fixture).length,0);assert.deepEqual(fixture.calls,[]);recruitmentScenarios++;
}
const foreign=recruitment();foreign.save(2);foreign.save(1,2);assert.equal(requestEvents(foreign).length,0);recruitmentScenarios++;
const stale=recruitment();stale.save();stale.reply();stale.replace();stale.tick();
assert.deepEqual(stale.calls,[]);recruitmentScenarios++;
const expired=recruitment();expired.save();expired.expire();expired.reply();expired.tick();
assert.deepEqual(expired.calls,[]);recruitmentScenarios++;
const rejected=recruitment();rejected.save();rejected.reply({ok:false});rejected.tick();
assert.equal(rejected.calls[0][1],0);rejected.load();assert.deepEqual(rejected.calls[1],['load',730100121,2,1,0,1]);recruitmentScenarios++;
const overlapping=recruitment();overlapping.save();overlapping.select(730100122);overlapping.save();
overlapping.reply();overlapping.tick();assert.deepEqual(overlapping.calls,[]);
overlapping.reply({token:2,ok:false});overlapping.tick();overlapping.load();
assert.deepEqual(overlapping.calls,[['save',0,730100122,1,1,1,0],['load',730100120,1,1,1,0]]);recruitmentScenarios++;
console.log(JSON.stringify({passed:true,scenarios,recruitmentScenarios,normal_delivery_not_duplicated:true,nested_delivery_not_lost:true,account_bound:true,standalone_only:true,native_calls_substituted:true,live_game_verified:false}));
