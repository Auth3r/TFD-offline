// Offline hook fixture: native calls substituted; no game startup.
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(path.join(process.argv[2]||path.resolve(__dirname,'../source/backend/tools'),'launcher_fortress_core_bridge.js'),'utf8');
function fixture(change=()=>{},signatureGate=true){
 const cells=new Map(),hooks=new Map(),events=[],sizes=[];let heap=0x100000,idx=1;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+Number(n));}isNull(){return !this.n;}equals(p){return this.n===p.n;}toString(){return '0x'+this.n.toString(16);}
  readPointer(){return new P(cells.get(this.n)||0);}writePointer(p){cells.set(this.n,p.n);}
  readU8(){return cells.get(this.n)||0;}readS32(){return this.readU8();}readU32(){return this.readU8();}readFloat(){return this.readU8();}readS64(){return BigInt(this.readU8());}
  writeU8(v){cells.set(this.n,v);}writeS32(v){this.writeU8(v);}writeFloat(v){this.writeU8(v);}writeByteArray(v){for(let i=0;i<v.length;i++)cells.delete(this.n+i);}
 }
 const base=new P(0x140000000),nil=new P(0),chunks=new P(0x700000),objects=new P(0x800000);
 base.add(0xba14d00).writePointer(chunks);chunks.writePointer(objects);base.add(0xba14d14).writeS32(1000);
 function alloc(){const p=new P(heap);heap+=0x2000;return p;}
 function object(){const p=alloc(),id=idx++;p.add(12).writeS32(id);objects.add(id*24).writePointer(p);objects.add(id*24+16).writeS32(99+id);return p;}
 const a={task:object(),world:object(),def:object(),invoker:object(),mission:object(),definition:object(),pc:object(),service:object(),account:object()};
 a.task.writePointer(base.add(0x9b302e0));a.task.add(0x670).writeS32(24);a.task.add(0x108).writeU8(3);
 a.task.add(0x668).writePointer(a.def);a.task.add(0x468).writePointer(a.invoker);a.def.add(0xa8).writeS32(24);
 a.def.add(0x111).writeU8(1);a.def.add(0x113).writeU8(1);
 a.invoker.add(0x494).writeFloat(70);a.invoker.add(0x490).writeFloat(80);a.invoker.add(0x1d4).writeFloat(-93460);a.invoker.add(0x1d8).writeFloat(-5260);
 a.mission.writePointer(base.add(0x9a814f0));a.mission.add(0x298).writePointer(a.definition);a.pc.add(0x830).writePointer(a.service);a.account.add(0x28).writeS32(1);
 const state={mode:0,authority:false,map:610005009,missionId:620530100,otherWorld:false};change(a,state);
 const ctx={LauncherEntrySignatures:{fortressBridgeVerified:true},Process:{mainModule:{base}},ptr:n=>new P(n),LAUNCH:{account_uid:'1'},send:e=>events.push(e),
  LauncherMultiplayerRoom:{authority:w=>state.authority&&!state.otherWorld&&w.equals(a.world)},
  Memory:{alloc,allocUtf16String:alloc},Interceptor:{attach:(p,h)=>hooks.set(p.n-base.n,h)},
  NativeFunction:function(p){switch(p.n-base.n){
   case 0x6fb7b60:return()=>state.mode;case 0x73c6050:return()=>a.pc;case 0x456bbb0:return()=>a.account;
   case 0x42ee280:return out=>out.writeS32(state.map);case 0x4424150:return()=>a.mission;case 0x434d140:return(d,out)=>out.writeS32(state.missionId);
   case 0x6f9bf40:return()=>a.world;case 0x53cc720:return()=>99;case 0x11692e0:case 0x1183be0:return object;case 0x11692b0:return()=>1;
   case 0x53d6d80:return object;case 0x41ce290:return()=>{const p=object();p.add(0x150).writePointer(object());return p;};
   case 0x71a89d0:return(p,r,h)=>{sizes.push([r,h]);p.add(0x494).writeFloat(r);p.add(0x490).writeFloat(h);};
   case 0x6fb2350:return object;
   case 0x6fb4190:case 0x6fb7820:case 0x6fb7850:case 0x72320d0:case 0x7232350:case 0x53b3ed0:return()=>{};
   default:throw Error('Unexpected native '+p.toString());
  }}};
 if(signatureGate===null)delete ctx.LauncherEntrySignatures;
 else ctx.LauncherEntrySignatures.fortressBridgeVerified=signatureGate;
 vm.runInNewContext(source,ctx);
 function call(r,args,after=()=>{},threadId=7){const h=hooks.get(r),c={threadId};h.onEnter.call(c,args);after(c);if(h.onLeave)h.onLeave.call(c);return c;}
 function activate(){call(0x44213d0,[a.task,{toInt32:()=>1}]);}
 function result(){const out=alloc();out.writeU8(3);call(0x34982f0,[a.task,out]);return out.readU8();}
 return {a,state,activate,result,call,alloc,sizes,events,objects,cells};
}
let cases=0;
for(const mode of [0,2]){
 const f=fixture((a,s)=>{s.mode=mode;s.authority=mode===2;a.task.add(0x460).writeU8(1);});f.activate();
 assert.equal(f.a.def.add(0x110).readU8(),1);assert.equal(f.a.def.add(0x111).readU8(),0);assert.equal(f.result(),1,'Boss completion alone cannot finish core');
 assert(f.events.some(e=>e.event==='native_fortress_core_ready'));assert.equal(f.events.filter(e=>e.event.endsWith('_error')).length,0);
 f.call(0x4422e10,[f.a.task]);assert.equal(f.result(),1,'Unaccepted native input remains pending');
 f.call(0x4422e10,[f.a.task],()=>f.call(0x4382dd0,[f.a.service,f.a.task]));assert.equal(f.result(),3,'Native accepted interaction permits completion');
 f.a.task.add(0x460).writeU8(3);f.call(0x4090e30,[f.a.task]);assert.equal(f.events.filter(e=>e.event==='native_fortress_core_completed').length,1);
 f.call(0x4090e30,[f.a.task]);assert.equal(f.events.filter(e=>e.event==='native_fortress_core_completed').length,1);
 f.call(0x441eb10,[f.a.task,{toInt32:()=>1}]);assert.equal(f.a.def.add(0x110).readU8(),0);assert.equal(f.a.def.add(0x111).readU8(),1);assert.equal(f.a.invoker.add(0x494).readFloat(),70);cases+=7;
}
for(const change of [(a,s)=>s.mode=2,(a,s)=>{s.mode=3;s.authority=true;},(a,s)=>{s.mode=2;s.authority=true;s.otherWorld=true;},
 (a,s)=>s.map=610001001,(a,s)=>s.missionId=620530101,(a,s)=>a.task.add(0x108).writeU8(2),(a,s)=>a.account.add(0x28).writeS32(2)]){
 const f=fixture(change);f.activate();assert.equal(f.a.def.add(0x110).readU8(),0);assert.equal(f.result(),3);assert.equal(f.sizes.length,0);cases++;
}
for(const gate of [false,null,1]){assert.throws(()=>fixture(()=>{},gate),/not verified/);cases++;}
for(const change of [a=>a.task.add(8).writeU8(0x20000000),a=>a.task.add(0x670).writeS32(23),
 a=>a.mission.add(0x371).writeU8(1),a=>a.def.add(0xa8).writeS32(23)]){
 const f=fixture(change);f.activate();assert.equal(f.sizes.length,0);cases++;
}
for(const otherThread of [false,true]){
 const f=fixture(a=>a.task.add(0x460).writeU8(1));f.activate();
 f.call(0x4422e10,[f.a.task],()=>f.call(0x4382dd0,[f.a.service,otherThread?f.a.task:f.a.mission],()=>{},otherThread?8:7));
 assert.equal(f.result(),1,'Another task or thread cannot grant native interaction');cases++;
}
{
 const f=fixture(a=>a.task.add(0x460).writeU8(1));f.activate();
 const index=f.a.task.add(12).readS32();f.objects.add(index*24+16).writeS32(999999);
 assert.equal(f.result(),1,'A recycled UObject cannot inherit accepted interaction');
 f.call(0x4090e30,[f.a.task]);assert(!f.events.some(e=>e.event==='native_fortress_core_completed'));cases++;
}
{
 const f=fixture(a=>a.task.add(0x460).writeU8(1));f.activate();
 f.call(0x44213d0,[f.a.task,{toInt32:()=>0}]);
 assert.equal(f.a.def.add(0x110).readU8(),0);assert.equal(f.a.invoker.add(0x494).readFloat(),70);
 assert(!f.events.some(e=>e.event==='native_fortress_core_completed'));cases++;
}
console.log(JSON.stringify({passed:true,cases,game_started:false,source:process.argv[2]||'candidate',scope:'Actual bridge JS control flow; native calls substituted; interaction, identities and restore guards; not gameplay acceptance'}));
