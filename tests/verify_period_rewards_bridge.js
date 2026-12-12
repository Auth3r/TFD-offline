'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'launcher_period_rewards_bridge.js'),'utf8');
const policy={pool_id:104009999,old_name:'VoidBattle_LavaCitadel_VeryHard',old_tid:653000008,name:'VoidBattle_IceMaiden_VeryHard',tid:653000004,multiplier:1};
function fixture(options={}){
 const cells=new Map(),events=[],calls=[],hooks=new Map();let cursor=0x100000;
 class P{
  constructor(n){this.n=n;}add(n){return new P(this.n+n);}equals(p){return this.n===p.n;}isNull(){return !this.n;}
  readPointer(){return cells.get(this.n)||new P(0);}writePointer(v){cells.set(this.n,v);}
  readS32(){return Number(cells.get(this.n)||0);}writeS32(v){cells.set(this.n,v);}
  readU32(){return this.readS32()>>>0;}
  readS64(){return BigInt(cells.get(this.n)||0);}
  readU64(){return BigInt(cells.get(this.n)||0);}writeU64(v){cells.set(this.n,BigInt(v));}
  writeByteArray(a){for(let i=0;i<a.length;i++)cells.delete(this.n+i);}
  readUtf16String(){return cells.get(this.n);}
 }
 const alloc=()=>new P(cursor+=0x1000),base=new P(0x140000000),manager=alloc(),map=manager.add(0x98),entries=alloc(),bits=alloc();
 const poolClass=alloc(),battleClass=alloc(),poolTable=alloc(),battleTable=alloc(),poolVt=base.add(options.wrongVtable?0x91a17d8:0x91a17d0),battleVt=base.add(0x91a1460);
 const pool=alloc(),old=alloc(),target=alloc(),link=alloc(),magnification=alloc();
 const poolFn=base.add(0x12cc8a0),battleFn=base.add(0x12cc9f0),component=alloc(),account=alloc();
 account.add(0x28).writeU64(options.otherAccount?2:1);
 base.add(0xbde9c50).writePointer(options.unregistered?new P(0):poolClass);base.add(0xbdea028).writePointer(battleClass);
 map.writePointer(entries);map.add(8).writeS32(3);map.add(0x20).writePointer(bits);bits.writeS32(options.missingTable?1:5);
 entries.writePointer(poolClass);entries.add(8).writePointer(poolTable);
 // A freed sparse slot must be ignored even if it resembles the wanted table.
 entries.add(24).writePointer(battleClass);entries.add(32).writePointer(alloc());
 entries.add(48).writePointer(battleClass);entries.add(56).writePointer(battleTable);
 poolTable.writePointer(poolVt);poolVt.add(0x300).writePointer(poolFn);
 battleTable.writePointer(battleVt);battleVt.add(0x300).writePointer(battleFn);
 pool.add(8).writeS32(policy.pool_id);old.add(8).writeS32(policy.old_tid);target.add(8).writeS32(policy.tid);
 for(const [at,data] of [[pool.add(80),link],[pool.add(96),magnification]]){at.writePointer(data);at.add(8).writeS32(1);at.add(12).writeS32(1);}
 const initial=options.corrected?2n:1n;
 link.add(40).writeU64(initial);link.add(48).writeS32(options.wrongType?4:5);magnification.writeU64(initial);magnification.add(8).writeS32(1);
 const names={1:policy.old_name,2:policy.name,3:'Unrelated'};
 const context={LauncherEntrySignatures:{scheduledExtrasVerified:options.verified!==false},Interceptor:{attach(p,h){hooks.set(p.n-base.n,h);}},LAUNCH:{account_uid:'1',period_reward_binding:policy},Process:{mainModule:{base}},Memory:{alloc},send:e=>events.push(e),
  NativeFunction:function(p){
   if(p.n===base.n+0x456bbb0)return()=>account;
   if(p.n===base.n+0x1303fd0)return()=>{calls.push('manager');return manager;};
   if(p.n===base.n+0x51e9e60)return(a,out)=>{const text=names[Number(a.readU64())],data=alloc();cells.set(data.n,text);out.writePointer(data);out.add(8).writeS32(text.length+1);};
   if(p.n===base.n+0x11474a0)return()=>{};
   if(p.n===poolFn.n||p.n===battleFn.n)return(table,out,tid)=>{const r=tid===policy.pool_id?pool:target;out.writeU64(tid===policy.pool_id?9:2);out.add(8).writePointer(r);return out;};
   if(p.n===base.n+0x13027a0)return(a)=>{calls.push('resolve');return a.add(40).readU64()===2n?(options.failResolve?new P(0):target):old;};
   throw Error('Unexpected native function '+p.n.toString(16));
  }};
 vm.runInNewContext(source,context);assert.equal(calls.length,0,'loading the bridge must not touch native tables');
 return {run:()=>{const api=context.LauncherPeriodRewards;assert(api&&typeof api.onAccountLoaded==='function','Missing native AccountLoaded trigger');api.onAccountLoaded(component);},events,calls,link,magnification,base,poolClass,bits};
}
const cases=[];
{
 const f=fixture();f.run();assert.equal(f.link.add(40).readU64(),2n);assert.equal(f.magnification.readU64(),2n);
 assert.equal(f.link.add(48).readS32(),5);assert.equal(f.magnification.add(8).readS32(),1);
 assert.equal(f.events.at(-1).event,'native_period_reward_binding_ready');const count=f.calls.length;f.run();assert.equal(f.calls.length,count);cases.push('binding_and_multiplier_together','sparse_freed_slot_ignored','once_after_ready');
}
for(const option of ['unregistered','missingTable']){
 const f=fixture({[option]:true});f.run();assert.equal(f.events.length,0);assert.equal(f.link.add(40).readU64(),1n);
 f.base.add(0xbde9c50).writePointer(f.poolClass);f.bits.writeS32(5);f.run();assert.equal(f.link.add(40).readU64(),2n);cases.push(option+'_retries_without_loading_classes');
}
for(const option of ['wrongType','failResolve','wrongVtable']){
 const f=fixture({[option]:true});f.run();assert.equal(f.link.add(40).readU64(),1n);assert.equal(f.magnification.readU64(),1n);assert.equal(f.events.at(-1).event,'native_period_reward_binding_error');cases.push(option+'_preserves_original');
}
{
 const f=fixture({corrected:true});f.run();assert.equal(f.events.at(-1).event,'native_period_reward_binding_ready');assert.equal(f.calls.filter(c=>c==='resolve').length,1);cases.push('already_correct_is_idempotent');
}
{const f=fixture({otherAccount:true});f.run();assert.equal(f.calls.length,0);assert.equal(f.link.add(40).readU64(),1n);cases.push('account_ready_for_other_uid_cannot_bind');}
assert.throws(()=>fixture({verified:false}),/Scheduled native signatures were not verified/);cases.push('prefix_gate_before_native_calls');
console.log(JSON.stringify({passed:true,cases,game_started:false,scope:'Actual bridge in instrumented native-memory fixture; AccountLoaded hook is the actual trigger; Frida/native calls are substitutes. No game consumption proven.'}));
