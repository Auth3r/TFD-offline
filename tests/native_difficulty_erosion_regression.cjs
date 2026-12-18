'use strict';
// Target JS control-flow regression only. Sparse memory and every native call
// below are explicit substitutes; no Frida/native/game/UI/network API runs.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const [mode,difficultyFile,sessionFile,part='all',only='']=process.argv.slice(2);
assert(['baseline','previous','candidate'].includes(mode));
const PROFILES={
 baseline:{
  difficulty:{
   playerOf:0x7a1a800,accountOf:0x44c0f20,netMode:0x6ebefd0,
   history:0x422b250,historyServiceMidpoint:0x422b320,
   select:0x422b140,get:0x4229b70,
   gmapCmp:0x4e1de98,mapInitialRead:0x4e1deae,mapInitialSelect:0x4e1deb8,
   worldSelectionReturns:[0x4e161f0,0x481e918,0x481f6ca],
   instanceSelectionReturn:0x4e2f49e,
   currentWriteCached:0x4229c7c,currentWriteDirect:0x4229c7c,currentWriteSites:[0x4229c7c],
   waypointPins:[
    [0x4e02a40,'40574883ec20488bf9e8d2efccff4885'],[0x4e02b10,'48895c2408574883ec30488bf9e8feee'],
    [0x4e03af6,'e845efffff84c00f847205000048899c'],[0x4e03b77,'e894efffff84c00f84e1040000498bce'],
    [0x4dff6fc,'e83f33000084c00f84db030000488bcf'],[0x4dff70c,'e8ff33000084c00f84cb030000488bcf'],
    [0x4e03c3e,'398a600300000f851b040000488bcee8'],[0x4dffa26,'3999600300000f85bc000000488b5d30'],
    [0x422b451,'e81ae7ffff8b08e82369b1ff33f64885'],[0x422b47d,'e8eee6ffff8b08e8f768b1ff4885c074'],
    [0x4229bbc,'84c0751d38436874188b43648907488b'],[0x4229c7c,'890f488bc7488b5c2438488b74244048'],
    [0x424cd00,'48895c2408574883ec20c70100000000'],[0x38da3f0,'4c8bdc4883ec78488b05ca7c3f084885'],
    [0x4ad1a20,'48895c2408574883ec20488b01488bd9'],[0x3c26bb0,'48895c24084889742410574883ec2048'],
    [0x6ea33b0,'4883ec288b41084c8bc1c1e804a80175'],
   ],
   mapWidgetClass:0x38da3f0,mapOwner:0x4ad1a20,ownerWorld:0x6ea33b0,joinControllerOf:0x3c26bb0,mapOf:0x424cd00,
   waypointCompare:0x4e02b10,selectedReturn:0x422b456,currentReturn:0x422b482,
   zoneHint:0x4e03c3e,zoneAction:0x4dffa26,difficultyHint:0x4e03b7c,difficultyAction:0x4dff711,
  },
  session:{
   componentVtableSlot:0x44bc930,erosionVtable:0x9b90cb0,
   componentOf:0x455cda0,accountOf:0x44c0f20,netMode:0x6ebefd0,
   sessionOf:0x44c0da0,invasionServiceOf:0x40e2000,requestInvasion:0x44f7500,
   erosionServiceOf:0x4337c70,erosionStep:0x4133110,requestErosion:0x4553500,
   erosionRequestEntry:0x3731380,erosionRequestImpl:0x4553560,
   erosionEntranceEntry:0x3731210,erosionEntranceImpl:0x4553950,
   otherSpecImpls:[0x4519420,0x4519a50,0x44f6990,0x44f6d50,0x44f7550,0x44f7950,0x44e6840,0x44e62b0],
   tick:0x449e690,
   timeTrialPins:[],timeTrialBindings:[],
  },
 },
 previous:{
  difficulty:{
   playerOf:0x7b12400,accountOf:0x456bbb0,netMode:0x6fb7b60,
   history:0x42c6310,historyServiceMidpoint:0x42c63e0,
   select:0x42c6210,get:0x42c4c10,
   gmapCmp:0x4f0be08,mapInitialRead:0x4f0be1e,mapInitialSelect:0x4f0be28,
   worldSelectionReturns:[0x4f03730,0x48ee9e0,0x48ef832],
   instanceSelectionReturn:0x4f1df9e,
   currentWriteCached:0x42c4d15,currentWriteDirect:0x42c4d49,currentWriteSites:[0x42c4d15,0x42c4d49],
   waypointPins:[
    [0x4ef9d60,'40574883ec20488bf9e85258cbff4885'],[0x4eed520,'48895c2408574883ec30488bf9e88e20'],
    [0x4eedf16,'e845be000084c00f847205000048899c'],[0x4eedf97,'e884f5ffff84c00f84e1040000498bce'],
    [0x4eea2ec,'e86ffa000084c00f84db030000488bcf'],[0x4eea2fc,'e81f32000084c00f84cb030000488bcf'],
    [0x4eee05e,'398a600300000f851b040000488bcee8'],[0x4eea616,'3999600300000f85bc000000488b5d30'],
    [0x42c6511,'e8fae6ffff8b08e86352aeff33f64885'],[0x42c653d,'e8cee6ffff8b08e83752aeff4885c074'],
    [0x42c4c5c,'84c0751d38436874188b43648907488b'],
    [0x42c4d15,'8937488bc7488b5c2438488b74244048'],[0x42c4d49,'890f488b5c2438488b7424404883c420'],
    [0x42ee280,'48895c2408574883ec20c70100000000'],[0x39114e0,'4c8bdc4883ec78488b053a6653084885'],
    [0x4baf5c0,'48895c2408574883ec20488b01488bd9'],[0x3c8bbd0,'48895c24084889742410574883ec2048'],
    [0x6f9bf40,'4883ec288b41084c8bc1c1e804a80175'],
   ],
   mapWidgetClass:0x39114e0,mapOwner:0x4baf5c0,ownerWorld:0x6f9bf40,joinControllerOf:0x3c8bbd0,mapOf:0x42ee280,
   waypointCompare:0x4eed520,selectedReturn:0x42c6516,currentReturn:0x42c6542,
   zoneHint:0x4eee05e,zoneAction:0x4eea616,difficultyHint:0x4eedf9c,difficultyAction:0x4eea301,
  },
  session:{
   componentVtableSlot:0x45675c0,erosionVtable:0x9cba228,
   componentOf:0x4606d90,accountOf:0x456bbb0,netMode:0x6fb7b60,
   sessionOf:0x456ba30,invasionServiceOf:0x4149f50,requestInvasion:0x459fff0,
   erosionServiceOf:0x43f3e10,erosionStep:0x41a8aa0,requestErosion:0x45fd550,
   erosionRequestEntry:0x3785220,erosionRequestImpl:0x45fd5b0,
   erosionEntranceEntry:0x37850b0,erosionEntranceImpl:0x45fd9a0,
   otherSpecImpls:[0x45c1db0,0x45c23e0,0x459f480,0x459f840,0x45a0040,0x45a0440,0x458eef0,0x458e960],
   tick:0x4549260,
   timeTrialPins:[
    [0x4715230,'4055574883ec38488b81b8000000488b'],[0x4715420,'40534883ec20488bd9448bc2488bd348'],
    [0x4715920,'48896c2420564883ec20488b81b80000'],[0x47154a0,'48895c24184889742420574883ec4048'],
    [0x4714500,'40554883ec30488be9e852368a0283f8'],
   ],
   timeTrialBindings:[0x47154a0,0x4714500,0x7b12400,0x6f9bf40],
  },
 },
 candidate:{
  difficulty:{
   playerOf:0x7b205f0,accountOf:0x45771a0,netMode:0x6fc5960,
   history:0x42d1870,historyServiceMidpoint:0x42d1940,
   select:0x42d1770,get:0x42d0170,
   gmapCmp:0x4f19518,mapInitialRead:0x4f1952e,mapInitialSelect:0x4f19538,
   worldSelectionReturns:[0x4f10e40,0x48faa90,0x48fb8e2],
   instanceSelectionReturn:0x4f2b6ae,
   currentWriteCached:0x42d0275,currentWriteDirect:0x42d02a9,currentWriteSites:[0x42d0275,0x42d02a9],
   waypointPins:[
    [0x4f07470,'40574883ec20488bf9e8d244cbff4885'],[0x4efa550,'48895c2408574883ec30488bf9e8ee13'],
    [0x4efaf46,'e825c5000084c00f847205000048899c'],[0x4efafc7,'e884f5ffff84c00f84e1040000498bce'],
    [0x4ef731c,'e84f01010084c00f84db030000488bcf'],[0x4ef732c,'e81f32000084c00f84cb030000488bcf'],
    [0x4efb08e,'398a600300000f851b040000488bcee8'],[0x4ef7646,'3999600300000f85bc000000488b5d30'],
    [0x42d1a71,'e8fae6ffff8b08e89328aeff33f64885'],[0x42d1a9d,'e8cee6ffff8b08e86728aeff4885c074'],
    [0x42d01bc,'84c0751d38436874188b43648907488b'],
    [0x42d0275,'8937488bc7488b5c2438488b74244048'],[0x42d02a9,'890f488b5c2438488b7424404883c420'],
    [0x42f9740,'48895c2408574883ec20c70100000000'],[0x39150c0,'4c8bdc4883ec78488b05724154084885'],
    [0x4bbb950,'48895c2408574883ec20488b01488bd9'],[0x3c8fa00,'48895c24084889742410574883ec2048'],
    [0x6fa9d40,'4883ec288b41084c8bc1c1e804a80175'],
   ],
   mapWidgetClass:0x39150c0,mapOwner:0x4bbb950,ownerWorld:0x6fa9d40,joinControllerOf:0x3c8fa00,mapOf:0x42f9740,
   waypointCompare:0x4efa550,selectedReturn:0x42d1a76,currentReturn:0x42d1aa2,
   zoneHint:0x4efb08e,zoneAction:0x4ef7646,difficultyHint:0x4efafcc,difficultyAction:0x4ef7331,
  },
  session:{
   componentVtableSlot:0x4572bb0,erosionVtable:0x9cc7bb8,
   componentOf:0x46123e0,accountOf:0x45771a0,netMode:0x6fc5960,
   sessionOf:0x4577020,invasionServiceOf:0x4152c30,requestInvasion:0x45ab620,
   erosionServiceOf:0x43ff580,erosionStep:0x41b17b0,requestErosion:0x4608ba0,
   erosionRequestEntry:0x37888b0,erosionRequestImpl:0x4608c00,
   erosionEntranceEntry:0x3788740,erosionEntranceImpl:0x4608ff0,
   otherSpecImpls:[0x45cd3e0,0x45cda10,0x45aaab0,0x45aae70,0x45ab670,0x45aba70,0x459a520,0x4599f90],
   tick:0x4554850,
   timeTrialPins:[
    [0x4720fa0,'4055574883ec38488b81b8000000488b'],[0x4721190,'40534883ec20488bd9448bc2488bd348'],
    [0x4721690,'48896c2420564883ec20488b81b80000'],[0x4721210,'48895c24184889742420574883ec4048'],
    [0x4720270,'40554883ec30488be9e8e2568a0283f8'],
   ],
   timeTrialBindings:[0x4721210,0x4720270,0x7b205f0,0x6fa9d40],
  },
 },
};
const A=PROFILES[mode];
const base=0x140000000,results=[],contracts=[];
const hash=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function test(name,run){if(only&&!name.includes(only))return;try{run();results.push({name,passed:true});}catch(error){results.push({name,passed:false,error:String(error.stack||error)});}}
function machine(file){
 const regions=[],hooks=new Map(),listeners=new Map(),events=[],bindings=new Map(),code=new Map();let next=0x100000,now=1800000000000,constructors=0;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+Number(n));}isNull(){return this.n===0;}equals(p){return p instanceof P&&this.n===p.n;}compare(p){return Math.sign(this.n-p.n);}toString(){return '0x'+this.n.toString(16);}toInt32(){return this.n|0;}
  at(size){const row=regions.find(r=>this.n>=r.start&&this.n+size<=r.start+r.data.length);assert(row,'unmapped synthetic read '+this);return row.data.subarray(this.n-row.start,this.n-row.start+size);}
  readPointer(){return new P(Number(this.at(8).readBigUInt64LE()));}writePointer(p){this.at(8).writeBigUInt64LE(BigInt(p.n));return this;}
  readU8(){return this.at(1).readUInt8();}writeU8(n){this.at(1).writeUInt8(n);return this;}
  readS32(){return this.at(4).readInt32LE();}writeS32(n){this.at(4).writeInt32LE(n);return this;}
  readU32(){return this.at(4).readUInt32LE();}writeU32(n){this.at(4).writeUInt32LE(n);return this;}
  readS64(){return this.at(8).readBigInt64LE();}writeS64(n){this.at(8).writeBigInt64LE(BigInt(n));return this;}
  readByteArray(size){const bytes=code.get(this.n-base);assert(bytes&&bytes.length===size,'undeclared native code '+this);return bytes;}
 }
 const p=n=>new P(n),alloc=(size=0x1000)=>{const q=p(next);regions.push({start:next,data:Buffer.alloc(size)});next+=size+0x100;return q;};
 const flags={fieldDifficultyBridgeVerified:true,erosionDifficultyIsolationVerified:true,sessionBridgeVerified:true,activityQueriesVerified:true,vesselBridgeVerified:true,erosionBridgeVerified:true,erosionBootstrapVerified:true};
 const clock=class extends Date{static now(){return now;}};
 const context={Process:{platform:'windows',arch:'x64',mainModule:{base:p(base)}},LAUNCH:{account_uid:'1',field_map_ids:[610002002]},LauncherEntrySignatures:flags,
  NativeFunction:function(address){constructors++;const rva=address.n-base;assert(bindings.has(rva),'undeclared native substitute0x'+rva.toString(16));return bindings.get(rva);},
  Interceptor:{attach(address,callbacks){
   const rva=address.n-base;assert(!hooks.has(rva),'duplicate hook');
   assert(typeof callbacks==='function'||callbacks&&typeof callbacks==='object','unsupported listener API');
   // Frida16.7.19: a JS function selects JSProbeListener (native on_leave=NULL).
   // An object selects JSCallListener, whose native on_leave is non-null even
   // when the object has no JS onLeave. This records API selection only: no
   // Gum trampoline, return-slot rewrite or native CPU execution is simulated.
   listeners.set(rva,{callback_kind:typeof callbacks==='function'?'probe-function':'call-object',native_on_leave:typeof callbacks!=='function'});
   hooks.set(rva,callbacks);return {detach(){hooks.delete(rva);listeners.delete(rva);}};
  }},
  Memory:{alloc},ptr:p,Date:clock,send:event=>events.push(event)};
 const hit=(rva,state,args)=>{const hook=hooks.get(rva);if(typeof hook==='function')hook.call(state,args);else if(hook&&hook.onEnter)hook.onEnter.call(state,args);};
 return {P,p,alloc,hooks,listeners,hit,events,bindings,code,flags,context,get now(){return now;},advance(ms){now+=ms;},get constructors(){return constructors;},
  load(){vm.runInNewContext(fs.readFileSync(file,'utf8'),context,{filename:file});},
  before(rva,args,caller=0,registers={}){const state={threadId:7,returnAddress:p(base+caller),context:{rsp:p(0x70000000),...registers}};hit(rva,state,args);return state;},
  after(rva,state){const hook=hooks.get(rva);if(hook&&hook.onLeave)hook.onLeave.call(state,p(0));}};
}
function difficulty(){
 const D=A.difficulty;
 const f=machine(difficultyFile);f.world=f.alloc();f.pc=f.alloc();f.component=f.alloc();f.account=f.alloc();f.net=0;f.broadcasts=[];
 f.pc.add(0x108).writeU8(3);f.pc.add(0x830).writePointer(f.component);f.account.add(0x28).writeS64(1);f.account.add(0x360).writeS32(610001001);
 f.bindings.set(D.playerOf,()=>f.pc);f.bindings.set(D.accountOf,()=>f.account);f.bindings.set(D.netMode,()=>f.net);
 f.bindings.set(0x1111000,()=>f.world);
 f.model=kind=>{const model=f.alloc(),table=f.alloc();model.writePointer(table);table.add(0x188).writePointer(f.p(base+0x1111000));model.add(0x58).writeU8(kind);return model;};
 f.history=(model,value,options={})=>{
  model.add(0x60).writeS32(value); // Existing upstream native instance cache.
  const args=[model,f.p(value)],state=f.before(D.history,args,0x44faf3c,{rsp:f.p(options.rsp||0x70000000)}),accepted=args[1].toInt32(),kind=model.add(0x58).readU8();
  // Proven native history setter: default/types incl 6 issue field-service RDX, then
  // store EBX in 3a0; types 5/7/10 have independent slots. The instruction hook
  // can alter RDX without altering EBX/model's actual instance difficulty.
  const special={5:0x3a8,7:0x3a4,10:0x3ac};let serviceArg=null;
  if(!(kind in special)){
   const instruction={threadId:7,context:{rdi:model,rbp:f.p(kind),rdx:f.p(accepted),rbx:f.p(accepted),rsp:f.p(0x6fffff80)}};
   f.hit(D.historyServiceMidpoint,instruction,[]);
   serviceArg=instruction.context.rdx.toInt32();assert.equal(instruction.context.rbx.toInt32(),accepted,'EBX must keep instance difficulty');
  }
  f.account.add(special[kind]||0x3a0).writeS32(accepted);
  if(options.inside)options.inside();if(!options.unwind)f.after(D.history,state);return {instanceArgument:accepted,instanceCache:model.add(0x60).readS32(),serviceArg,field:f.account.add(0x3a0).readS32()};
 };
 f.get=(model,force=false,caller=0,missionActive=false)=>{
  const out=f.alloc(4),state=f.before(D.get,[model,out,f.p(force?1:0)],caller);
  const cachedCurrent=!!model.add(0x54).readU8();
  const current=cachedCurrent?model.add(0x50).readS32():f.account.add(0x370).readS32();
  // Stock getter checks the active-mission predicate before checking +68.
  const selected=!force&&!missionActive&&model.add(0x68).readU8();
  if(!selected){
   f.hit(cachedCurrent?D.currentWriteCached:D.currentWriteDirect,{threadId:state.threadId,context:{
    rsp:state.context.rsp.add(-0x28),rbx:model,rdi:out,
   }},[]);
  }
  out.writeS32(selected?model.add(0x64).readS32():current);
  f.after(D.get,state);return out.readS32();
 };
 f.select=(model,value,caller)=>{const args=[model,f.p(value)],state=f.before(D.select,args,caller),chosen=args[1].toInt32();model.add(0x64).writeS32(chosen);model.add(0x68).writeU8(1);f.broadcasts.push({chosen,caller});f.after(D.select,state);return model.add(0x64).readS32();};
 f.Gmap=model=>{f.hit(D.gmapCmp,{threadId:7,context:{rbx:model}},[]);if(!model.add(0x68).readU8())f.select(model,f.get(model,true,D.mapInitialRead),D.mapInitialSelect);return f.get(model);};
 return f;
}
if(['all','difficulty'].includes(part)){
 test('actual Type6 join/default-slot overwrite -> G map; keep instance1 and field-service/worldHard2 separate',()=>{
  const f=difficulty();f.account.add(0x3a0).writeS32(2);f.account.add(0x370).writeS32(1);f.account.add(0x36c).writeU8(6);f.load();
  const instance=f.model(6),world=f.model(0),after=f.history(instance,1);f.account.add(0x36c).writeU8(0);
  assert.equal(after.instanceArgument,1);assert.equal(after.instanceCache,1);
  const actual={service:after.serviceArg,instance:after.instanceCache,field:after.field,Gmap:f.Gmap(world)},goal={service:2,instance:1,field:2,Gmap:2};
  contracts.push({name:'Type6/default field-history and G selection',actual,goal,satisfied:JSON.stringify(actual)===JSON.stringify(goal)});
  const wanted=mode==='baseline'?1:2;assert.equal(after.serviceArg,wanted);assert.equal(after.field,wanted);assert.equal(actual.Gmap,wanted);
 });
 for(const [saved,kind,value] of [[1,6,2],[2,3,3],[2,1,5],[2,5,2],[1,7,5],[2,10,3]])test('native model'+kind+'/difficulty'+value+' keeps original argument/cache and unmodified unrelated slots',()=>{
  const f=difficulty();f.account.add(0x3a0).writeS32(saved);f.account.add(0x370).writeS32(1);f.load();const result=f.history(f.model(kind),value);
  assert.equal(result.instanceArgument,value);assert.equal(result.instanceCache,value);
  // This patch isolates the proven type6 path. Other native model kinds retain
  // their original writes/arguments; no3/5-to-field2 coercion is authorized.
  assert.equal(result.field,kind===6?(mode==='baseline'?value:saved):[5,7,10].includes(kind)?saved:value);
 });
 for(const caller of A.difficulty.worldSelectionReturns)for(const [saved,manual] of [[2,1],[1,2]])test('manual world Normal/Hard remains intentional '+manual+' at'+caller.toString(16),()=>{
  const f=difficulty();f.account.add(0x3a0).writeS32(saved);f.account.add(0x370).writeS32(saved);f.load();const model=f.model(0);
  assert.equal(f.select(model,manual,caller),manual);assert.equal(f.Gmap(model),manual);assert.equal(f.history(model,manual).field,manual);
 });
 test('instanceUI selected1 stays1 until G-map cmp refreshes stale choice from fieldHard2',()=>{
  const f=difficulty();f.account.add(0x3a0).writeS32(2);f.account.add(0x370).writeS32(1);f.load();const model=f.model(0);
  f.select(model,1,A.difficulty.instanceSelectionReturn);assert.equal(f.get(model),1);assert.equal(f.account.add(0x3a0).readS32(),2);
  assert.equal(f.Gmap(model),mode==='baseline'?1:2);assert.equal(model.add(0x64).readS32(),mode==='baseline'?1:2);assert.equal(model.add(0x68).readU8(),1);
  assert.equal(f.broadcasts.length,mode==='baseline'?1:2);if(mode==='candidate')assert.deepEqual(f.broadcasts[1],{chosen:2,caller:A.difficulty.mapInitialSelect});
 });
 for(const guard of ['foreign-owner','network','role','dead-model'])test('history guard leaves unowned native path unchanged '+guard,()=>{
  const f=difficulty();f.account.add(0x3a0).writeS32(2);f.load();const model=f.model(6);
  if(guard==='foreign-owner')f.account.add(0x28).writeS64(2);if(guard==='network')f.net=1;if(guard==='role')f.pc.add(0x108).writeU8(2);if(guard==='dead-model')model.add(8).writeU32(0x10);
  const result=f.history(model,1);assert.equal(result.field,1);assert.equal(result.serviceArg,1);
 });
 if(mode==='candidate')test('missing or false central isolation flag refuses new hooks before native construction',()=>{for(const flag of [false,undefined]){const f=difficulty();if(flag===undefined)delete f.flags.erosionDifficultyIsolationVerified;else f.flags.erosionDifficultyIsolationVerified=flag;assert.throws(f.load,/signatures/);assert.equal(f.hooks.size,0);assert.equal(f.constructors,0);}});
 if(mode==='candidate'){
  test('same-thread nested erosion histories preserve original instance values and outer field snapshot',()=>{const f=difficulty();f.account.add(0x3a0).writeS32(2);f.load();let inner;const outer=f.history(f.model(6),1,{inside(){inner=f.history(f.model(6),1,{rsp:0x6fffff00});}});for(const value of [inner,outer]){assert.equal(value.serviceArg,2);assert.equal(value.instanceArgument,1);assert.equal(value.instanceCache,1);assert.equal(value.field,2);}});
  test('omitted onLeave then same-stack call never reuses unwound snapshot after manual/new owner',()=>{for(const replaceOwner of [false,true]){const f=difficulty();f.account.add(0x3a0).writeS32(2);f.load();f.history(f.model(6),1,{unwind:true});if(replaceOwner){f.account=f.alloc();f.world=f.alloc();f.account.add(0x28).writeS64(1);f.account.add(0x360).writeS32(610001001);}f.account.add(0x3a0).writeS32(1);f.history(f.model(0),1);const value=f.history(f.model(6),2);assert.equal(value.serviceArg,1);assert.equal(value.field,1);assert.equal(value.instanceArgument,2);}});
  test('logging failure does not cancel native history isolation or G-map recovery',()=>{const f=difficulty();f.account.add(0x3a0).writeS32(2);f.account.add(0x370).writeS32(1);f.load();f.context.send=()=>{throw Error('simulated observation failure');};const value=f.history(f.model(6),1);assert.equal(value.serviceArg,2);assert.equal(value.field,2);assert.equal(value.instanceCache,1);assert.equal(f.Gmap(f.model(0)),2);});
 }
}

function fieldWaypoint(field=610002005,entered=2,zone=301){
 const D=A.difficulty;
 const f=difficulty(),view=f.model(0),model=f.model(0),owner=f.pc,cached=3-entered;
 // Image prefixes checked against the exact target in the waypoint evidence.
 for(const [rva,hex] of D.waypointPins)f.code.set(rva,Buffer.from(hex,'hex'));
 f.context.LAUNCH.field_map_ids=[field];
 // The reported Kingston join leaves LastBattleZoneId and join metadata at
 // zero even when the accepted private world reservation has a positive zone.
 f.entry={map:field,zone,component:f.component};
 f.context.LauncherFieldLoot={currentWaypointEntry:()=>f.entry};
 f.account.add(0x360).writeS32(0);f.account.add(0x370).writeS32(entered);
 f.pc.add(0x298).writePointer(f.alloc());
 model.add(0x50).writeS32(cached);model.add(0x54).writeU8(1);
 const join=f.alloc(),widget=f.alloc(),type=f.alloc(),supers=f.alloc();
 const info=f.alloc(),definition=f.alloc(),row=f.alloc();
 view.add(0x3c0).writePointer(widget);
 widget.add(0x10).writePointer(type);type.add(0x30).writePointer(supers);supers.writePointer(type.add(0x30));
 widget.add(0x38).writePointer(info);info.add(0x28).writePointer(definition);
 definition.add(0x28).writePointer(row);row.add(8).writeS32(field);
 f.bindings.set(D.mapWidgetClass,()=>type);f.bindings.set(D.mapOwner,()=>owner);
 f.bindings.set(D.ownerWorld,player=>{assert(player.equals(owner));return f.world;});
 f.bindings.set(D.joinControllerOf,()=>join);
 // Native mapOf writes to the provided slot. In Frida's QuickJS the borrowed
 // return pointer cannot keep a temporary caller allocation alive.
 f.bindings.set(D.mapOf,(out,player)=>{
  assert(player.equals(owner));
  out.writeS32(field);
  return {readS32:()=>0};
 });
 f.load();
 function operands(caller,missionActive=false,afterScopeEnter){
  const compare=D.waypointCompare;
  assert(f.hooks.has(compare),'Field waypoint hook did not install');
  const state=f.before(compare,[view],caller);
  afterScopeEnter?.();
  const values=[f.get(model,false,D.selectedReturn,missionActive),f.get(model,true,D.currentReturn)];
  f.after(compare,state);
  return values;
 }
 function targetMatches(origin,target){
  const hint=origin==='hint',targetReg=hint?'rcx':'rbx';
  const context={[hint?'rsi':'rdi']:view,[hint?'rdx':'rcx']:f.account,[targetReg]:f.p(target)};
  f.hit(hint?D.zoneHint:D.zoneAction,{threadId:7,context},[]);
  return context[targetReg].toInt32()===f.account.add(0x360).readS32();
 }
 return {model,operands,targetMatches,account:f.account,join,listeners:f.listeners,
  setEntry(entry){f.entry=entry&&{component:f.component,...entry};},
  replaceFirstPlayer(){
   const other=f.alloc();
   other.add(0x108).writeU8(3);
   other.add(0x830).writePointer(f.alloc());
   f.pc=other;
  }};
}

if(part==='waypoint')for(const [origin,caller] of [['hint',A.difficulty.difficultyHint],['action',A.difficulty.difficultyAction]]){
 test('Fortress '+origin+': an unset difficulty selection uses the entered difficulty for both operands',()=>{
  const f=fieldWaypoint();
  assert.deepEqual(f.operands(caller),[2,2]);
  assert.equal(f.model.add(0x68).readU8(),0);
  assert.equal(f.model.add(0x50).readS32(),1);
 });
 test('Fortress '+origin+': an explicit Normal selection still differs from the entered Hard field',()=>{
  const f=fieldWaypoint();
  f.model.add(0x64).writeS32(1);f.model.add(0x68).writeU8(1);
  assert.deepEqual(f.operands(caller),[1,2]);
  assert.equal(f.model.add(0x64).readS32(),1);
  assert.equal(f.model.add(0x68).readU8(),1);
 });
 for(const entered of [1,2])test('Kingston '+origin+': difficulty '+entered+' uses the native mission fallback with a populated selection',()=>{
  const f=fieldWaypoint(610002002,entered),cached=3-entered;
  f.model.add(0x64).writeS32(cached);f.model.add(0x68).writeU8(1);
  assert.deepEqual(f.operands(caller,true),[entered,entered]);
  assert.deepEqual(f.operands(caller),[cached,entered],'Native selected branch must keep its value');
  assert.equal(f.model.add(0x50).readS32(),cached);
  assert.equal(f.model.add(0x64).readS32(),cached);
  assert.equal(f.model.add(0x68).readU8(),1);
  for(const site of A.difficulty.currentWriteSites)
   assert.deepEqual(f.listeners.get(site),{callback_kind:'probe-function',native_on_leave:false});
  f.model.add(0x54).writeU8(0);
  assert.deepEqual(f.operands(caller,true),[entered,entered]);
  f.model.add(0x54).writeU8(1);
 });
 for(const entered of [1,2])test('Kingston '+origin+': difficulty '+entered+' keeps map and battle zone distinct',()=>{
  const field=610002002,zone=301,f=fieldWaypoint(field,entered,zone);
  assert.equal(f.targetMatches(origin,zone),true);
  assert.equal(f.targetMatches(origin,field),false,'A map ID does not identify the target battle zone');
  assert.equal(f.targetMatches(origin,303),false,'Another zone in Kingston remains denied');
  assert.deepEqual(f.operands(caller),[entered,entered]);
  assert.equal(f.account.add(0x360).readS32(),0,'LastBattleZoneId stays native');
  assert.equal(f.account.add(0x374).readS32(),0,'Account join metadata stays native');
  assert.equal(f.join.add(0x74).readS32(),0,'Join controller metadata stays native');
  f.account.add(0x360).writeS32(303);
  assert.equal(f.targetMatches(origin,zone),false,'A stock positive mismatch remains denied');
  assert.equal(f.targetMatches(origin,303),true,'A stock positive match remains available');
  f.account.add(0x360).writeS32(0);
  f.setEntry({map:610002005,zone});
  assert.equal(f.targetMatches(origin,zone),false,'An accepted zone on a different map remains denied');
  f.setEntry(null);
  assert.equal(f.targetMatches(origin,zone),false,'Invalidated entry cannot open waypoints');
  f.setEntry({map:field,zone});
  if(entered===2){
   f.replaceFirstPlayer();
   assert.equal(f.targetMatches(origin,zone),true,'The local map owner can mark its zone when the first world player differs');
  }
  f.join.add(0x150).writeU8(1);
  assert.equal(f.targetMatches(origin,zone),false,'A pending join remains denied');
 });
 test('Kingston '+origin+': entry replacement invalidates a pending difficulty comparison',()=>{
  const field=610002002,zone=301,f=fieldWaypoint(field,2,zone);
  assert.deepEqual(f.operands(caller,false,()=>f.setEntry({map:field,zone})),[1,1]);
 });
}

const midpointApi=[];
if(part==='listener')for(const rva of [A.difficulty.historyServiceMidpoint,A.difficulty.gmapCmp])test('instruction probe API contract at0x'+rva.toString(16),()=>{
 const f=difficulty();f.load();const registration=f.listeners.get(rva);
 assert(registration,'required midpoint missing');
 midpointApi.push({rva:'0x'+rva.toString(16),...registration});
 assert.equal(typeof f.hooks.get(rva),'function','MIDPOINT_CALL_LISTENER_FORBIDDEN: callbacks object requests native return trapping at an instruction site');
 assert.equal(registration.callback_kind,'probe-function');assert.equal(registration.native_on_leave,false);
});

// Values come from actual synthetic Store settlement10802 then cold1327
// queries: normal2/Last1, hard1/Last0. No quest, time rule or reward is changed.
const replies={1:{step:2,last:1,tids:[622300801,622300802,622300803,622200804,622300805,622300806,622300807,622200808,622300809,622100833]},2:{step:1,last:0,tids:[622540801,622540802,622540803,622540804,622540805]}};
function session(){
 const S=A.session;
 const f=machine(sessionFile);f.net=0;f.routes=null;f.sent=[];f.pending=[];f.delivered=[];f.wrappers=[];f.views=new Map();
 for(const [rva,hex] of S.timeTrialPins)f.code.set(rva,Buffer.from(hex,'hex'));
 for(const rva of S.timeTrialBindings)f.bindings.set(rva,()=>f.p(0));
 f.pc=f.alloc();f.pc.add(0x108).writeU8(3);f.component=f.alloc();f.session=f.alloc();f.session.add(0x38).writePointer(f.alloc());
 f.componentTable=f.alloc(0x800);f.componentTable.add(0x6c0).writePointer(f.p(base+S.componentVtableSlot));
 f.component.writePointer(f.componentTable);f.component.add(0x98).writePointer(f.pc);
 f.newCache=()=>{const cache=f.alloc();f.views.set(cache.n,new Map());return cache;};f.cache=f.newCache();
 f.invasionCache=f.alloc();f.invasionCache.add(0x40).writeS32(1);f.invasionCache.add(0x30).writeS64(BigInt(f.now)*10000n+621355968000000000n+1000000000000n);
 f.newAccount=()=>{const a=f.alloc();a.add(0x28).writeS64(1);a.add(0x4a8).writePointer(f.cache);a.add(0x4a0).writePointer(f.invasionCache);return a;};f.account=f.newAccount();
 f.service=()=>{const s=f.alloc();s.writePointer(f.p(base+S.erosionVtable));s.add(0x20).writePointer(f.component);s.add(0x38).writeU8(1);return s;};f.erosionService=f.service();
 f.context.LauncherEventRouter={register(pairs,callbacks){assert.equal(f.routes,null);f.routes={pairs,callbacks};}};
 f.bindings.set(S.componentOf,self=>self.add(0x20).readPointer());f.bindings.set(S.accountOf,()=>f.account);f.bindings.set(S.netMode,()=>f.net);
 f.bindings.set(S.sessionOf,()=>f.session);f.bindings.set(S.invasionServiceOf,()=>f.p(0));f.bindings.set(S.requestInvasion,()=>{});
 f.bindings.set(S.erosionServiceOf,()=>f.erosionService);f.bindings.set(S.erosionStep,(cache,arg)=>{if(f.readThrows)throw Error('simulated cache observation failure');assert(arg instanceof f.P);const row=f.views.get(cache.n).get(arg.readU8());return row?row.step:-1;});
 f.dispatch=(entry,payload,original=false)=>{
  const fn=f.alloc(0x100),state={threadId:7};fn.add(0xd8).writePointer(f.p(base+entry));
  f.routes.callbacks.onEnter.call(state,[f.erosionService,fn,payload]);
  if(original)f.nativeReply(f.erosionService,payload);
  f.routes.callbacks.onLeave.call(state);
 };
 f.bindings.set(S.requestErosion,(self,arg)=>{assert(arg instanceof f.P,'request ABI must use pointer-to-u8');f.wrappers.push(arg.readU8());f.dispatch(S.erosionRequestEntry,arg);});
 const originalRequest=(self,arg)=>{assert(arg instanceof f.P);f.before(S.erosionRequestImpl,[self,arg]);f.sent.push(arg.readU8());f.pending.push(arg.readU8());};
 f.bindings.set(S.erosionRequestImpl,originalRequest);
 f.fill=(difficulty,step,last,reason=2)=>{
  if(reason!==2)return;
  const cache=f.account.add(0x4a8).readPointer(),views=f.views.get(cache.n);views.set(difficulty,{step,last});
  const rows=[...views.keys()].flatMap(d=>replies[d].tids.map((tid,i)=>({difficulty:d,step:i+1,tid}))),data=f.alloc(rows.length*12||1);
  rows.forEach((row,i)=>{data.add(i*12).writeU8(row.difficulty);data.add(i*12+4).writeS32(row.step);data.add(i*12+8).writeS32(row.tid);});
  cache.add(0xd0).writePointer(data);cache.add(0xd8).writeS32(rows.length);cache.add(0xdc).writeS32(rows.length);cache.add(0xe0).writeS64(BigInt(f.now)*10000n+621355968000000000n+468000000000n);
 };
 f.nativeReply=(self,payload)=>{f.before(S.erosionEntranceImpl,[self,payload]);f.delivered.push({difficulty:payload.add(4).readU8(),step:payload.add(8).readS32()});f.fill(payload.add(4).readU8(),payload.add(8).readS32(),payload.add(12).readS32(),payload.readS32());};
 f.bindings.set(S.erosionEntranceImpl,f.nativeReply);
 for(const rva of S.otherSpecImpls)f.bindings.set(rva,(...args)=>f.before(rva,args));
 f.reply=(difficulty,reason=2,original=false)=>{
  const value=replies[difficulty],payload=f.alloc(),rows=f.alloc(value.tids.length*8);
  payload.writeS32(reason);payload.add(4).writeU8(difficulty);payload.add(8).writeS32(value.step);payload.add(12).writeS32(value.last);payload.add(16).writeS32(46800);
  value.tids.forEach((tid,i)=>{rows.add(i*8).writeS32(i+1);rows.add(i*8+4).writeS32(tid);});payload.add(24).writePointer(rows);payload.add(32).writeS32(value.tids.length);payload.add(36).writeS32(value.tids.length);
  f.dispatch(S.erosionEntranceEntry,payload,original);
 };
 f.drain=()=>{const pending=f.pending.splice(0);for(const d of pending)f.reply(d);};
 f.tick=()=>{const state=f.before(S.tick,[f.component]);f.after(S.tick,state);};
 return f;
}
if(['all','erosion'].includes(part)){
 test('cold login without menu click: request1/2 -> real reply shapes -> retained normalFloor2/hardFloor1',()=>{
  const f=session();f.load();f.tick();for(let i=0;i<7;i++){f.advance(1000);f.tick();}
  contracts.push({name:'cold query before manual input',actual:f.sent.slice(),goal:[1,2],satisfied:JSON.stringify(f.sent)==='[1,2]'});
  if(mode==='baseline'){
   assert.deepEqual(f.sent,[]);assert.equal(f.views.get(f.cache.n).size,0);f.reply(1);assert.equal(f.views.get(f.cache.n).get(1).step,2);
  }else{
   assert.deepEqual(f.sent,[1,2]);assert.deepEqual(f.wrappers,[1,2]);f.drain();f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2]);
   assert.equal(f.views.get(f.cache.n).get(1).step,2);assert.equal(f.views.get(f.cache.n).get(2).step,1);
  }
 });
 test('manual/normally delivered1327 payload is not replayed as cold-start proof',()=>{const f=session();f.load();f.reply(1,2,true);assert.equal(f.delivered.length,1);assert.equal(f.views.get(f.cache.n).get(1).step,2);});
 for(const guard of ['owner','net','role','session','connection','cache','service-owner','service-not-ready','class','world-state'])test('cold request scope rejects '+guard,()=>{
  const f=session();f.load();if(guard==='owner')f.account.add(0x28).writeS64(2);if(guard==='net')f.net=1;if(guard==='role')f.pc.add(0x108).writeU8(2);if(guard==='session')f.session=f.p(0);if(guard==='connection')f.session.add(0x38).writePointer(f.p(0));if(guard==='cache')f.account.add(0x4a8).writePointer(f.p(0));if(guard==='service-owner')f.erosionService.add(0x20).writePointer(f.alloc());if(guard==='service-not-ready')f.erosionService.add(0x38).writeU8(0);if(guard==='class')f.erosionService.writePointer(f.p(0));if(guard==='world-state')f.account.add(0x36c).writeU8(4);f.tick();assert.deepEqual(f.sent,[]);
 });
 if(mode==='candidate'){
  test('warm per-difficulty cache suppresses network, then expiry refreshes current two states',()=>{const f=session();f.fill(1,2,1);f.fill(2,1,0);f.load();f.tick();assert.deepEqual(f.sent,[]);f.cache.add(0xe0).writeS64(1);f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2]);});
  test('unanswered queries have bounded3 attempts per difficulty separated by15seconds',()=>{const f=session();f.load();for(let i=0;i<5;i++){f.tick();f.advance(16000);}assert.deepEqual(f.sent,[1,2,1,2,1,2]);});
  test('explicit non-success remains rejected in this identity generation',()=>{const f=session();f.load();f.tick();f.pending=[];f.reply(1,4);f.reply(2,4);f.advance(60000);f.tick();assert.deepEqual(f.sent,[1,2]);});
  test('incomplete initial session is retried after readiness without menu input',()=>{const f=session(),connection=f.session.add(0x38).readPointer();f.session.add(0x38).writePointer(f.p(0));f.load();f.tick();assert.deepEqual(f.sent,[]);f.session.add(0x38).writePointer(connection);f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2]);});
  test('erosion class state6 is allowed and initialization flag0 defers rather than spends query budget',()=>{const f=session();f.account.add(0x36c).writeU8(6);f.erosionService.add(0x38).writeU8(0);f.load();f.tick();assert.deepEqual(f.sent,[]);f.erosionService.add(0x38).writeU8(1);f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2]);});
  for(const previous of ['budget','rejection'])test('explicit ready-loss then same-pointer reauthentication starts fresh '+previous,()=>{
   const f=session();f.load();
   if(previous==='budget'){for(let i=0;i<4;i++){f.tick();f.advance(16000);}}
   else{f.tick();f.reply(1,4);f.reply(2,4);f.advance(1000);}
   const before=f.sent.slice(),connection=f.session.add(0x38).readPointer();f.session.add(0x38).writePointer(f.p(0));f.tick();f.session.add(0x38).writePointer(connection);f.advance(1000);f.tick();assert.deepEqual(f.sent,[...before,1,2]);
  });
  test('read-budget failure does not erase an exhausted same-session retry budget',()=>{const f=session();f.load();for(let i=0;i<4;i++){f.tick();f.advance(16000);}const before=f.sent.slice();f.cache.add(0xd8).writeS32(129);f.cache.add(0xdc).writeS32(129);f.tick();f.cache.add(0xd8).writeS32(0);f.cache.add(0xdc).writeS32(0);f.advance(1000);f.tick();assert.deepEqual(f.sent,before);});
  test('ordinary cache read exception does not reset rejected or exhausted owner state',()=>{const f=session();f.load();for(let i=0;i<4;i++){f.tick();f.advance(16000);}const before=f.sent.slice();f.readThrows=true;f.tick();f.readThrows=false;f.advance(6000);f.tick();assert.deepEqual(f.sent,before);assert(f.events.some(e=>e.event==='native_session_bridge_error'));});
  test('cross-world with same successful cache never discards floor progress or refreshes',()=>{const f=session();f.load();f.tick();f.drain();f.account.add(0x360).writeS32(610002002);f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2]);assert.equal(f.views.get(f.cache.n).get(1).step,2);});
  for(const identity of ['component','account','session','connection','cache','service'])test('rebuilt '+identity+' starts its own cold generation',()=>{
   const f=session();f.load();f.tick();f.pending=[];
   if(identity==='component'){f.component=f.alloc();f.component.writePointer(f.componentTable);f.component.add(0x98).writePointer(f.pc);f.erosionService.add(0x20).writePointer(f.component);}
   if(identity==='account')f.account=f.newAccount();if(identity==='session'){const connection=f.session.add(0x38).readPointer();f.session=f.alloc();f.session.add(0x38).writePointer(connection);}
   if(identity==='connection')f.session.add(0x38).writePointer(f.alloc());if(identity==='cache'){f.cache=f.newCache();f.account.add(0x4a8).writePointer(f.cache);}if(identity==='service')f.erosionService=f.service();
   f.advance(1000);f.tick();assert.deepEqual(f.sent,[1,2,1,2]);
  });
  test('missing central bootstrap flag refuses module before any hook',()=>{const f=session();f.flags.erosionBootstrapVerified=false;assert.throws(f.load,/signatures/);assert.equal(f.hooks.size,0);});
 }
}
assert(results.length>0,'No matching regression case ran');
const report={mode,part,passed:results.every(r=>r.passed),tests:results,contracts,midpoint_listener_api:midpointApi,old_product_contract_passed:mode==='baseline'?contracts.every(c=>c.satisfied):undefined,source_sha256:{difficulty:hash(difficultyFile),session:hash(sessionFile)},
 baseline_requires_two_real_script_failures:mode==='baseline',native_functions_and_cache_writes_simulated:true,
 proof_scope:'Actual JS guards, call arguments, instance/field separation, cold request queuing and callback/cache interaction; midpoint callback kind selects the documented Frida16.7.19 listener API. Not actual Gum execution, ABI/trampoline/return-slot validation, target memory, protocol transport, loading safety or G-map/floor UI acceptance.',
 game_started:false,Frida_used:false,network_used:false,user_database_opened:false};
console.log(JSON.stringify(report));if(!report.passed)process.exitCode=1;
