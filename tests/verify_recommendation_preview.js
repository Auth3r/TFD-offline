'use strict';
// Actual module/frame control flow; the native decoder is a typed substitute.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2],'utf8');
const moduleRule=(sub,cost,capacity=0,extra={})=>({sub,kind:'ordinary',tier:1,rune_class:1,players:[],limited_class:0,socket:1,group:'',levels:{0:[cost,capacity,0]},...extra});
const rules={cost:{RuneCostReduceValue:.5,RuneCostIncreaseValue:.25,CapacityIncreaseCorrection:.5,CapacityReduceCorrection:.25},
 weapons:{'200':[2,1]},modules:{'100':moduleRule(1,0,10),'101':moduleRule(0,20),'102':moduleRule(0,5,0,{group:'exclusive'}),
 '103':moduleRule(0,5,0,{group:'exclusive',tier:2}),'104':moduleRule(3,1),'105':moduleRule(0,1,0,{kind:'ancestor'}),
 '106':moduleRule(0,5,0,{rune_class:2,limited_class:1}),'107':moduleRule(0,5,0,{players:[999]}),
 '108':moduleRule(0,30),'109':moduleRule(0,5,0,{levels:{0:[5,0,30]}})}};
const held=(...ids)=>ids.map(tid=>({tid,enchantlevel:0})),slot=(type,index)=>({type,index,socket:['Neutral']});
const request=(modules=held(100,101),slots=[slot('CharacterSub',0),slot('Main',1)],capacity=15)=>({mastery_rank:10,module_capacity:capacity,module_hold:modules,module_slots:slots});
function fixture(options={}){
 const cells=new Map(),hooks=new Map(),events=[],responses=[];let cursor=0x100000,thread=1;
 class P{
  constructor(n){this.n=n;}add(n){return new P(this.n+n);}sub(n){return new P(this.n-n);}equals(p){return this.n===p.n;}isNull(){return !this.n;}toInt32(){return this.n|0;}
  readPointer(){return cells.get(this.n)||new P(0);}writePointer(p){cells.set(this.n,p);}readS32(){return Number(cells.get(this.n)||0)|0;}writeS32(v){cells.set(this.n,v);}
  readU8(){return this.readS32()&255;}writeU8(v){cells.set(this.n,v);}readS64(){return BigInt(cells.get(this.n)||0);}writeS64(v){cells.set(this.n,BigInt(v));}
  readUtf16String(){return cells.get(this.n);}writeByteArray(a){for(let i=0;i<a.length;i++)cells.delete(this.n+i);}
 }
 const alloc=n=>{const p=new P(cursor);cursor+=n+256;return p;},base=new P(0x140000000),self=alloc(512),pc=alloc(4096),online=alloc(1024),account=alloc(1024),owner=alloc(256),klass=alloc(64);
 pc.add(0x10).writePointer(klass);pc.add(0x830).writePointer(online);account.add(0x28).writeS64(options.otherAccount?2:1);
 account.add(0x358).writePointer(options.otherComponent?alloc(32):self);owner.add(0x84).writeU8(options.triggerOpen?1:0);
 const context={LAUNCH:{account_uid:'1',recommendation_rules:rules},LauncherEntrySignatures:{recommendationPreviewVerified:options.verified!==false},
  Process:{mainModule:{base},getCurrentThreadId:()=>thread},send:e=>events.push(JSON.parse(JSON.stringify(e))),
  Memory:{alloc,allocUtf16String(text){const p=alloc(text.length*2+2);cells.set(p.n,text);return p;}},
  Interceptor:{attach(p,h){hooks.set(p.n-base.n,h);}},NativeFunction:function(p){const r=p.n-base.n;
   if(r===0x73c6050)return()=>pc;
   if(r===0x33bf750)return()=>klass;
   if(r===0x11692b0)return()=>options.wrongClass?0:1;
   if(r===0x456bbb0)return()=>account;
   if(r===0x6fb7b60)return()=>options.netMode??0;
   if(r===0x41ab120)return()=>owner;
   if(r===0x41cdc70)return(str,out)=>{
    if(options.decoderReject)return false;
    const value=JSON.parse(str.readPointer().readUtf16String(str.add(8).readS32()-1));
    assert.equal(typeof value.description,'string');assert(Array.isArray(value.results));
    for(const result of value.results){assert.equal(typeof result.theme_index,'number');assert.equal(typeof result.theme_name,'string');assert(Array.isArray(result.items));
     for(const item of result.items){assert.equal(typeof item.slot.type,'number');assert.equal(typeof item.slot.index,'number');assert.equal(typeof item.module.tid,'number');}}
    responses.push(value);out.add(24).writeS32(value.results.length);return true;
   };
   throw Error('Unexpected native target 0x'+r.toString(16));
  }};
 vm.runInNewContext(source,context,{filename:'launcher_gameplay_observer.js',timeout:1000});
 // Passive mission/HTTP probes must never be installed in the functional module.
 assert.deepEqual([...hooks.keys()].sort((a,b)=>a-b),[0x41ad1e0,0x41adcc6,0x41ae4fb,0x41ae52c]);
 function enter(input=request(),settings={}){
  const rbp=alloc(1024).add(256),rsp=alloc(512),frame={};thread=settings.thread??thread;
  hooks.get(0x41ad1e0).onEnter.call(frame,[self,new P(settings.ownerType??1),new P(settings.ownerTid??123)]);
  const json=typeof input==='string'?input:JSON.stringify(input),chars=alloc(json.length*2+2);cells.set(chars.n,json);
  rbp.add(0x48).writePointer(chars);rbp.add(0x50).writeS32(json.length+1);rbp.add(0x54).writeS32(json.length+1);
  return {frame,context:{rbp,rsp},thread,settings};
 }
 function input(frame){thread=frame.thread;hooks.get(0x41adcc6).call({context:frame.context});}
 function finish(frame,missing=true){thread=frame.thread;
  if(missing)hooks.get(0x41ae4fb).call({context:frame.context});
  hooks.get(0x41ae52c).call({context:frame.context});
  const success=frame.context.rsp.add(0x30).readU8();hooks.get(0x41ad1e0).onLeave.call(frame.frame);return success;
 }
 function run(value=request(),settings={}){const frame=enter(value,settings);input(frame);return finish(frame,settings.missing!==false);}
 return {run,enter,input,finish,events,responses,cells,account,owner};
}
const cases=[];
{
 const f=fixture();assert.equal(f.run(),1);const items=f.responses[0].results[0].items;
 assert.deepEqual(items.map(i=>i.module.tid),[100,101]);assert.deepEqual(items.map(i=>i.slot.type),[1,0]);cases.push('capacity_granting_owned_submodule_allows_main_preview');
}
{
 const f=fixture();assert.equal(f.run(request(held(101),[slot('Main',0)],15)),0);assert.equal(f.responses.length,0);cases.push('over_capacity_never_fabricates_success');
}
{
 const f=fixture();assert.equal(f.run(request(held(102,103,105,107,109),[slot('Main',0),slot('Main',1)],20)),1);
 assert.deepEqual(f.responses[0].results[0].items.map(i=>i.module.tid),[103]);cases.push('owned_group_mastery_character_and_ancestor_filters');
}
for(const triggerOpen of [false,true]){
 const f=fixture({triggerOpen});assert.equal(f.run(request(held(104),[slot('Trigger',0)],20)),triggerOpen?1:0);
 assert.equal(f.responses.length,triggerOpen?1:0);cases.push('native_trigger_slot_'+triggerOpen);
}
{
 const f=fixture();assert.equal(f.run(request(held(101,106),[slot('Main',0)],20),{ownerType:2,ownerTid:200}),1);
 assert.deepEqual(f.responses[0].results[0].items.map(i=>i.module.tid),[106]);cases.push('weapon_class_uses_owned_compatible_modules');
}
for(const options of [{otherAccount:true},{otherComponent:true},{netMode:2},{wrongClass:true},{decoderReject:true}]){
 const f=fixture(options);assert.equal(f.run(),0);assert.equal(f.responses.length,0);assert(!f.events.some(e=>e.event==='native_rune_recommendation_local'));cases.push('preserve_native_failure_'+JSON.stringify(options));
}
{
 const f=fixture();assert.equal(f.run('{'),0);assert.equal(f.run(request(),{missing:false}),0);assert.equal(f.responses.length,0);cases.push('invalid_json_and_online_endpoint_do_not_inject');
}
{
 const f=fixture(),outer=f.enter(request()),inner=f.enter(request(held(103),[slot('Main',0)],20));
 f.input(inner);assert.equal(f.finish(inner),1);f.input(outer);assert.equal(f.finish(outer),1);
 assert.deepEqual(f.responses.map(r=>r.results[0].items.map(i=>i.module.tid)),[[103],[100,101]]);cases.push('nested_requests_keep_distinct_native_frames');
}
{
 const f=fixture(),a=f.enter(request(),{thread:11}),b=f.enter(request(held(103),[slot('Main',0)],20),{thread:22});
 f.input(a);f.input(b);assert.equal(f.finish(a),1);assert.equal(f.finish(b),1);cases.push('native_threads_keep_distinct_request_frames');
}
assert.throws(()=>fixture({verified:false}),/Recommendation native signatures were not verified/);cases.push('signature_gate');
console.log(JSON.stringify({passed:true,cases,game_started:false,scope:'Actual JavaScript and Win64 frame addresses; native queries/decoder substituted. No module grant or equip operation exists in this bridge.'}));
