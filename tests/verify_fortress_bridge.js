const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(process.argv[2]||path.resolve(__dirname,'../source/backend/tools'),'launcher_fortress_bridge.js'),'utf8');
function fixture(change,completion=false,signatureGate=true){
 const m=new Map(),events=[],ticks=[],hooks=new Map(),base=0x140000000;let allocation=0x700000;
 class P{constructor(v){this.v=Number(v);}add(v){return new P(this.v+Number(v));}isNull(){return this.v===0;}equals(p){return this.v===p.v;}toString(){return '0x'+this.v.toString(16);}readPointer(){return new P(m.get(this.v)||0);}readU8(){return m.get(this.v)||0;}readU32(){return m.get(this.v)||0;}readS32(){return m.get(this.v)||0;}readS64(){return BigInt(m.get(this.v)||0);}writeU8(v){m.set(this.v,v);}writeS32(v){m.set(this.v,v);}}
 const a={goal:0x10000,task:0x20000,children:0x40000,pc:0x150000,service:0x160000,account:0x170000};
 const {goal,task,children,pc,service,account}=a;
 m.set(goal+0x268,task);m.set(task,base+0x9b1f270);m.set(task+0x460,2);m.set(task+0x670,21);m.set(task+0xa00,children);m.set(task+0xa08,4);
 m.set(pc+0x830,service);m.set(account+0x28,1);m.set('map',610005009);m.set('netMode',0);
 for(let i=0;i<4;i++){const child=0x80000+i*0x10000;m.set(children+i*8,child);m.set(child+0x460,3);m.set(child+0x2a0,3);}
 if(completion){m.set(task+0x460,3);m.set(task+0x2a0,3);m.set(task+0x270,1);m.set(task+0x271,1);}
 if(change)change(m,a);
 const context={LauncherEntrySignatures:{fortressBridgeVerified:true},LauncherMultiplayerRoom:{authority:w=>!!m.get('authority')&&w.v===0x180000},Process:{mainModule:{base:new P(base)}},LAUNCH:{account_uid:'1'},Memory:{alloc(){allocation+=32;return new P(allocation);}},send:e=>events.push(e),Interceptor:{attach(p,h){hooks.set(p.v-base,h);}},NativeFunction:function(p){switch(p.v-base){
  case 0x51e9e60:case 0x11474a0:return ()=>{};
  case 0x7a571f0:return (p,v)=>ticks.push([p.v,v]);
  case 0x6fb7b60:return ()=>m.get('netMode');
  case 0x6f9bf40:return ()=>new P(m.get('otherWorld')?0x190000:0x180000);
  case 0x73c6050:return ()=>new P(m.get('noPlayer')?0:pc);
  case 0x456bbb0:return ()=>new P(m.get('noAccount')?0:account);
  case 0x42ee280:return out=>{out.writeS32(m.get('map'));return out;};
  default:throw Error('Unexpected native '+p);
 }}};
 if(signatureGate===null)delete context.LauncherEntrySignatures;
 else context.LauncherEntrySignatures.fortressBridgeVerified=signatureGate;
 vm.runInNewContext(source,context);const hook=hooks.get(completion?0x4090e30:0x444ccb0);
 hook.onEnter([new P(completion?task:goal)]);if(completion)hook.onLeave();
 return {m,events,ticks,goal,task,hook,P};
}
let checked=0;
function noGoal(change){const f=fixture(change);assert.equal(f.m.get(f.goal+0x278)||0,0);assert.equal(f.events.length,0);checked++;}
function noTick(change){const f=fixture(change,true);assert.equal(f.ticks.length,0);assert.equal(f.events.length,0);checked++;}
for(const stage of [20,21]){
 let f=fixture((m,a)=>m.set(a.task+0x670,stage));assert.equal(f.m.get(f.goal+0x278),1);assert.equal(f.events[0].event,'native_fortress_orphan_goal_reconciled');f.hook.onEnter([new f.P(f.goal)]);assert.equal(f.events.length,1);checked++;
 f=fixture((m,a)=>m.set(a.task+0x670,stage),true);assert.deepEqual(f.ticks,[[f.task+0x28,1]]);assert.equal(f.events[0].event,'native_fortress_success_tick_restored');f.m.set(f.task+0x270,3);f.hook.onLeave();assert.equal(f.ticks.length,1);checked++;
}
for(const completion of [false,true]){const f=fixture(m=>{m.set('netMode',2);m.set('authority',1);},completion);assert.equal(f.events.length,1);assert.equal(f.ticks.length,completion?1:0);checked++;}
const guards=[
 (m,a)=>m.set(a.task,0x1498f0000),(m,a)=>m.set(a.task+8,0x20000000),
 (m,a)=>m.set(a.task+0x670,19),(m,a)=>m.set(a.task+0x670,22),
 m=>m.set('map',610001001),m=>m.set('netMode',2),m=>{m.set('netMode',3);m.set('authority',1);},
 m=>{m.set('netMode',2);m.set('authority',1);m.set('otherWorld',1);},m=>m.set('noPlayer',1),m=>m.set('noAccount',1),
 (m,a)=>m.set(a.pc+0x830,0),(m,a)=>m.set(a.account+0x28,2)
];
for(const guard of guards){noGoal(guard);noTick(guard);}
for(const change of [
 (m,a)=>m.set(a.goal+0x270,0x99000),(m,a)=>m.set(a.task+0x460,1),
 (m,a)=>m.set(a.task+0xa08,0),(m,a)=>m.set(a.task+0xa08,65),(m,a)=>m.set(a.task+0xa00,0),
 (m,a)=>m.set(a.children,0),(m,a)=>m.set(a.children+8,m.get(a.children)),
 m=>m.set(0x80000+8,0x20000000),m=>m.set(0x80000+0x2a0,2),m=>m.set(0x80000+0x460,2)
])noGoal(change);
// A completed hard-mode child list need not match the normal four-child layout.
let f=fixture((m,a)=>m.set(a.task+0xa08,3));assert.equal(f.m.get(f.goal+0x278),1);checked++;
for(const change of [
 (m,a)=>m.set(a.task+0x460,2),(m,a)=>m.set(a.task+0x2a0,2),
 (m,a)=>m.set(a.task+0x270,2),(m,a)=>m.set(a.task+0x271,0)
])noTick(change);
for(const gate of [false,null,1]){assert.throws(()=>fixture(null,false,gate),/not verified/);checked++;}
console.log(JSON.stringify({passed:true,cases:checked,game_started:false,source:process.argv[2]||'candidate',scope:'Actual bridge JS control flow with native calls substituted; not gameplay acceptance'}));
