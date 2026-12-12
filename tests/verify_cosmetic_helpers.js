'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const sources={};for(const kind of ['name_display','wheel','weapon_paint']){
 const flag='--'+kind,index=process.argv.indexOf(flag),p=index<0?path.join(__dirname,'../source/backend/tools/launcher_'+kind+'_bridge.js'):process.argv[index+1];
 sources[kind]=fs.readFileSync(p,'utf8');
}
// Fixed target constants, independently reviewed against SHA59784. No expected
// RVA, ABI, field or vtable value is derived from the bridge under test.
const SIG={0x4551100:'4889542410555657488bec4883ec5048',0x456bbb0:'48895c2408574883ec20448b812c0200',
 0x356c780:'4c8bdc4883ec78488b058aa98b084885',0x36d4290:'4c8bdc4883ec78488b051af275084885',
 0x4d349a0:'48895c2408574883ec208bf9e89ffd81',0x517dce0:'48896c24184889742420574883ec2048',
 0x3c6a1f0:'4885d20f84d4090000488bc455564154',0x36d41a0:'40534883ec20488b01488d5970ff90d0',
 0x38df810:'48895c24104889742418574883ec20',0x417d9b0:'48895c2408574883ec308bda488bf9',
 0x4179cc0:'48895c2420895424105556574883ec40',0x417b880:'40534883ec204c63c2b207e8',0x4585fd0:'48895c240848896c2410488974241857'};
function environment(kind,o={}){
 const mem=new Map(),hooks=new Map(),routes=new Map(),events=[],calls=[],constructed=[];let next=0x100000;
 class I64{constructor(v){this.v=BigInt(v);}toString(){return this.v.toString();}compare(x){return this.v<x.v?-1:this.v>x.v?1:0;}}
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  toInt32(){return this.n|0;}toString(){return '0x'+this.n.toString(16);}
  readPointer(){return new P(mem.get(this.n)||0);}readS32(){return Number(mem.get(this.n)||0)|0;}
  readU32(){return this.readS32()>>>0;}readU8(){return this.readS32()&255;}readU16(){return this.readS32()&65535;}
  readS64(){return new I64(mem.get(this.n)||0);}
  writeU8(v){mem.set(this.n,Number(v)&255);return this;}
  readByteArray(n){const hex=SIG[this.n-base.n];if(!hex)throw Error('unreviewed signature address');
   return Uint8Array.from(Buffer.from(o.badSignature===this.n-base.n?'00'.repeat(n):hex.slice(0,n*2),'hex')).buffer;}
 }
 const ptr=n=>new P(n),alloc=()=>ptr(next+=0x1000),put=(p,k,v)=>mem.set(p.n+k,v instanceof P?v.n:v),base=ptr(0x140000000);
 function klass(){const c=alloc(),chain=alloc();put(c,0x38,2);put(c,0x30,chain);put(chain,16,c.add(0x30));return c;}
 const component=alloc(),pc=alloc(),account=alloc(),cache=alloc(),self=alloc(),ui=alloc(),selected=alloc(),data=alloc();
 put(component,0x98,pc);put(pc,0x108,o.role??3);put(pc,0x830,component);put(account,0x28,o.foreign?2:1);
 put(account,o.fallback?0x310:0x318,cache);put(self,0,base.add(o.badVtable?0x9c883f0:0x9c84790));
 const context={Process:{mainModule:{base}},LAUNCH:{account_uid:'1',default_weapon_skins:{'211074001':o.ambiguous?[282309105,282309106]:[282309105]}},
  LauncherEntrySignatures:{cosmeticExtrasVerified:o.gate===undefined?true:o.gate,nameDisplayAccountLoaded:{rva:0x4551100,signature:'4889542410555657488bec4883ec5048'}},ptr,int64:v=>new I64(v),send:e=>events.push(e),
  Interceptor:{attach(p,h){assert(!hooks.has(p.n),'duplicate hook');hooks.set(p.n,h);}},
  LauncherEventRouter:{register(pairs,h){for(const [vt,entry] of pairs){const k=vt+':'+entry;assert(!routes.has(k),'duplicate route');routes.set(k,h);}}}};
 const funcs=new Map(),abi=new Map();
 const fn=(r,ret,args,action)=>{funcs.set(r,action);abi.set(r,[ret,args]);};
 fn(0x456bbb0,'pointer',['pointer'],()=>o.noAccount?ptr(0):account);
 fn(0x4606d90,'pointer',['pointer'],()=>o.noComponent?ptr(0):component);
 fn(0x6fb7b60,'int',['pointer'],()=>o.mode??0);
 context.NativeFunction=function(p,ret,args){const r=p.n-base.n;constructed.push(r);
  assert(abi.has(r),'unexpected native address '+r.toString(16));assert.deepEqual([ret,Array.from(args)],abi.get(r));
  return(...a)=>funcs.get(r)(...a);
 };
 return {mem,hooks,routes,events,calls,constructed,ptr,alloc,put,base,context,fn,klass,component,pc,account,cache,self,ui,selected,data,P,I64};
}
function runName(o={}){
 const e=environment('name_display',o),{alloc,put,ptr,base,context,fn,hooks,component,account,calls,klass}=e;
 const engine=alloc(),settings=alloc(),option=alloc(),vt=alloc(),settingsClass=klass(),optionClass=klass(),otherClass=klass();
 put(base,0xbf1fec0,o.noEngine?ptr(0):engine);put(engine,0x2a0,o.noSettings?ptr(0):settings);
 put(settings,0x10,o.badSettingsClass?otherClass:settingsClass);put(settings,0x56f,o.configured??1);
 put(option,0x10,o.badOptionClass?otherClass:optionClass);put(option,0x38,o.feature??166);put(option,0,vt);
 for(const [off,target] of [[0x2c8,0x4635f50],[0x2d0,0x17c2400],[0x2f0,0x36d41a0]])put(vt,off,base.add(o.badSlot===off?target+1:target));
 const strings=new Map();
 function setCache(value){const p=alloc();strings.set(p.n,!!value);put(option,0x28,p);put(option,0x30,o.badCount?65:2);put(option,0x34,o.badCapacity?1:2);put(p,2,o.noTerminator?1:0);}
 setCache(o.cached??0);
 fn(0x356c780,'pointer',[],()=>settingsClass);fn(0x36d4290,'pointer',[],()=>optionClass);
 fn(0x4d349a0,'pointer',['int'],id=>{assert.equal(id,166);return option;});
 fn(0x517dce0,'uint8',['pointer'],p=>strings.get(p.n)?1:0);
 fn(0x3c6a1f0,'void',['pointer','pointer'],(s,p)=>{assert(s.equals(settings)&&p.equals(option));calls.push('sync');if(!o.noSyncEffect)setCache(o.configured??1);});
 fn(0x36d41a0,'void',['pointer'],p=>{assert(p.equals(option));calls.push('notify');if(o.reentrant)hooks.get(base.n+0x4551100).onEnter.call({},[component]);});
 vm.runInNewContext(sources.name_display,context,{timeout:1000});assert(hooks.has(base.n+0x4551100),'missing AccountLoaded hook');
 for(let i=0;i<(o.repeats??1);i++)hooks.get(base.n+0x4551100).onEnter.call({},[component]);
 assert.equal(settings.add(0x56f).readU8(),o.configured??1,'privacy setting was overwritten');return e;
}
function runWheel(o={}){
 const e=environment('wheel',o),{alloc,put,ptr,base,self,context,fn,hooks,routes,calls}=e;
 const functionObject=alloc(),payload=alloc();put(functionObject,0xd8,base.add(o.wrongEntry?0x3746ba1:0x3746ba0));
 const values=[o.tid??282000001,o.page??0,o.slot??7,o.equipped??1,o.reason??1];[0,4,8,12,16].forEach((off,i)=>put(payload,off,values[i]));
 fn(0x4587af0,'void',['pointer','int','int','int','uint8','int'],(...args)=>{assert(args[0].equals(self));assert.deepEqual(args.slice(1),values);calls.push('wheel');});
 vm.runInNewContext(sources.wheel,context,{timeout:1000});const h=routes.get(base.add(0x9c84790)+':'+base.add(0x3746ba0));assert(h,'missing wheel native route');
 const frame={threadId:7};h.onEnter.call(frame,[self,functionObject,o.nullPayload?ptr(0):payload]);
 if(o.nested){const inner={threadId:7};h.onEnter.call(inner,[self,functionObject,payload]);hooks.get(base.n+0x4587af0).onEnter.call({threadId:7},[self]);h.onLeave.call(inner);}
 if(o.delivered)hooks.get(base.n+0x4587af0).onEnter.call({threadId:7},[self]);
 if(o.otherThread)hooks.get(base.n+0x4587af0).onEnter.call({threadId:8},[self]);
 if(o.switchAccount)put(e.account,0x28,2);h.onLeave.call(frame);return e;
}
function runPaint(o={}){
 const e=environment('weapon_paint',o),{alloc,put,ptr,base,context,fn,hooks,calls,klass,ui,selected,data,cache,pc,component,self}=e;
 const type=klass(),other=klass(),owned=alloc(),mapping=alloc();let current=o.existing===undefined?ptr(0):mapping;
 put(ui,0xa58,o.noSelection?ptr(0):selected);put(selected,0x3c0,o.noData?ptr(0):data);put(data,0x10,o.badDataClass?other:type);put(data,0x38,o.weapon??211074001);
 put(mapping,4,o.existing??0);put(owned,8,o.deadOwned?0x60000000:0);put(owned,0x48,o.badSkinTid?1:282309105);put(owned,0x4c,o.badType?3:7);put(owned,0x30,o.stack??1);
 fn(0x4baf5c0,'pointer',['pointer'],()=>o.noController?ptr(0):pc);fn(0x3901580,'pointer',[],()=>type);
 fn(0x417d9b0,'pointer',['pointer','int'],(c,t)=>{assert(c.equals(cache));return current;});
 fn(0x417b880,'pointer',['pointer','int'],(c,t)=>{assert(c.equals(cache));assert.equal(t,282309105);return o.noOwned?ptr(0):owned;});
 fn(0x4179cc0,'void',['pointer','int','int','uint8'],(c,t,s,equipped)=>{
  assert(c.equals(cache));assert.deepEqual([t,s,equipped],[211074001,282309105,1]);calls.push('set');put(mapping,4,s);current=mapping;
 });
 vm.runInNewContext(sources.weapon_paint,context,{timeout:1000});assert(hooks.has(base.n+0x38df810)&&hooks.has(base.n+0x4585fd0),'missing native weapon paint hooks');
 if(o.ack){
  if(o.badComponentLink)put(pc,0x830,alloc());
  const args=[self,ptr(o.weapon??211074001),ptr(o.skin??0),ptr(o.equipped??1),ptr(o.reason??1)];hooks.get(base.n+0x4585fd0).onEnter.call({},args);e.ackSkin=args[2].toInt32();
 }else for(let i=0;i<(o.repeats??1);i++)hooks.get(base.n+0x38df810).onEnter.call({},[ui]);
 return e;
}
const counts={name_display:0,wheel:0,weapon_paint:0,gate:0};
for(const kind of Object.keys(sources))for(const value of [false,1,null]){
 const e=environment(kind,{gate:value});assert.throws(()=>vm.runInNewContext(sources[kind],e.context),/require verified 773919/);assert.equal(e.constructed.length,0);assert.equal(e.hooks.size,0);assert.equal(e.routes.size,0);counts.gate++;
}
for(const o of [{},{configured:0,cached:1},{reentrant:true},{repeats:2}]){assert.deepEqual(runName(o).calls,['sync','notify']);counts.name_display++;}
for(const o of [{configured:1,cached:1},{configured:0,cached:0},{foreign:true},{noAccount:true},{noEngine:true},{noSettings:true},
 {badSettingsClass:true},{badOptionClass:true},{feature:165},{badSlot:0x2c8},{badSlot:0x2d0},{badSlot:0x2f0}]){assert.deepEqual(runName(o).calls,[]);counts.name_display++;}
for(const o of [{badCount:true},{badCapacity:true},{noTerminator:true},{noSyncEffect:true}]){const e=runName(o);assert(e.events.some(v=>v.event==='native_name_display_bridge_error'));assert(!e.calls.includes('notify'));counts.name_display++;}
for(const o of [{},{nested:true},{otherThread:true},{tid:0,equipped:0}]){assert.deepEqual(runWheel(o).calls,['wheel']);counts.wheel++;}
for(const o of [{delivered:true},{nested:true,delivered:true},{foreign:true},{badVtable:true},{mode:1},{mode:2},{mode:3},{role:2},{noAccount:true},
 {noComponent:true},{wrongEntry:true},{nullPayload:true},{page:4},{page:-1},{slot:8},{slot:-1},{equipped:2},{reason:256},{switchAccount:true}]){assert.deepEqual(runWheel(o).calls,[]);counts.wheel++;}
for(const o of [{},{existing:0},{fallback:true},{repeats:2}]){assert.deepEqual(runPaint(o).calls,['set']);counts.weapon_paint++;}
for(const o of [{existing:282309222},{foreign:true},{mode:1},{mode:2},{mode:3},{role:2},{noController:true},{noAccount:true},{noSelection:true},{noData:true},
 {badDataClass:true},{noOwned:true},{deadOwned:true},{badSkinTid:true},{badType:true},{stack:0},{stack:-1},{ambiguous:true},{weapon:211074002}]){assert.deepEqual(runPaint(o).calls,[]);counts.weapon_paint++;}
for(const o of [{ack:true},{ack:true,fallback:true}]){const e=runPaint(o);assert.equal(e.ackSkin,282309105);assert.deepEqual(e.calls,[]);counts.weapon_paint++;}
for(const o of [{foreign:true},{mode:1},{mode:2},{mode:3},{role:2},{noComponent:true},{noOwned:true},{deadOwned:true},{badSkinTid:true},{badType:true},{stack:0},
 {stack:-1},{ambiguous:true},{badVtable:true},{badComponentLink:true},{equipped:0},{reason:43}]){assert.equal(runPaint({...o,ack:true}).ackSkin,0,JSON.stringify(o));counts.weapon_paint++;}
assert.equal(runPaint({ack:true,skin:282309222}).ackSkin,282309222);counts.weapon_paint++;
console.log(JSON.stringify({passed:true,cases:counts,total:Object.values(counts).reduce((a,b)=>a+b,0),privacy_setting_unchanged:true,
 wheel_original_delivery_not_duplicated:true,owned_catalog_defaults_only:true,native_functions_substituted:true,game_started:false,ui_rendering_verified:false}));
