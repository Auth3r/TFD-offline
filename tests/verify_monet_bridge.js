'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||path.join(__dirname,'../../source/backend/tools/launcher_monet_bridge.js'),'utf8');
const missing='Toast_Monet_Rune01_Active1_NoTarget',fallback='Key_UI_Character_NoTarget',cases=[];
function fixture(opts={}){
 const bytes=Buffer.alloc(0x40000),hooks=new Map(),events=[];let next=0x18000;
 class P{
  constructor(n){this.n=n;}add(n){return new P(this.n+n);}isNull(){return !this.n;}equals(p){return this.n===p.n;}
  readU8(){return bytes.readUInt8(this.n);}readU32(){return bytes.readUInt32LE(this.n);}readS32(){return bytes.readInt32LE(this.n);}
  readS64(){return bytes.readBigInt64LE(this.n);}readPointer(){if(this.n===0x140000000+0xbe547f0)return opts.noClass?new P(0):klass;if(this.n===0x140000000+0xa0f6c40+0x188)return new P(0x140000000+(opts.componentWorldGetter?0x13a0050:0x6c15dc0));return new P(Number(bytes.readBigUInt64LE(this.n)));}
  writePointer(p){bytes.writeBigUInt64LE(BigInt(p.n),this.n);return this;}writeS32(n){bytes.writeInt32LE(n,this.n);return this;}
  readUtf16String(n){return bytes.subarray(this.n,this.n+n*2).toString('utf16le');}
 }
 const alloc=n=>{const p=new P(next);next+=(n+15)&~15;return p;};
 const text=s=>{const p=alloc((s.length+1)*2);bytes.write(s+'\0',p.n,'utf16le');return p;};
 const base=new P(0x140000000),view=new P(0x100),data=new P(0x1000),toast=new P(0x2000),pc=new P(0x4000),comp=new P(0x5000),account=new P(0x6000),world=new P(0x7000),klass=new P(0x8000),chain=new P(0x9000);
 view.writePointer(base.add(0xa0f6c40));view.add(0x3c0).writePointer(data);data.add(0x38).writePointer(toast);data.add(0x10).writePointer(klass);
 klass.add(0x30).writePointer(chain);klass.add(0x38).writeS32(0);chain.writePointer(opts.wrongClass?new P(0):klass.add(0x30));
 toast.add(0x30).writePointer(new P(opts.hasRow?0xa000:0));
 const key=opts.key??(opts.hasRow?'':missing);toast.add(0x38).writePointer(text(key));toast.add(0x40).writeS32(opts.length??key.length+1);toast.add(0x44).writeS32(opts.capacity??key.length+1);
 // Keep nonempty argument storage and gameplay sentinels intact. No ability hook is registered.
 toast.add(0x48).writePointer(new P(0xb000));toast.add(0x50).writeS32(1);bytes.fill(0x5a,0xb000,0xb100);
 bytes.writeUInt8(opts.role??3,pc.n+0x108);pc.add(0x830).writePointer(comp);bytes.writeBigInt64LE(BigInt(opts.uid??'9007199254740993'),account.n+0x28);
 bytes.writeUInt32LE(opts.destroyed?0x20000000:0,view.n+8);
 const before=Buffer.from(bytes.subarray(0,0x18000));
 vm.runInNewContext(source,{LauncherEntrySignatures:opts.gate===null?undefined:{characterExtrasVerified:opts.gate??true},Process:{mainModule:{base}},LAUNCH:{account_uid:'9007199254740993'},send:e=>events.push(e),
  Memory:{alloc,allocUtf16String:text,copy(dst,src,n){bytes.copy(bytes,dst.n,src.n,src.n+n);}},
  Interceptor:{attach(p,h){hooks.set(p.n-base.n,h);}},NativeFunction:function(p){switch(p.n-base.n){
   case 0x6c15dc0:return p=>{assert(p.equals(view));return world;};case 0x7b12400:return ()=>pc;case 0x456bbb0:return ()=>account;case 0x6fb7b60:return ()=>opts.mode??0;
   default:throw Error('Unexpected native function '+p.n.toString(16));
  }} });
 assert.deepEqual([...hooks.keys()],[0x48e5c90,0x48e5600]);
 const ui=hooks.get(0x48e5c90),format=hooks.get(0x48e5600);
 function enter(thread=1){const c={threadId:thread};ui.onEnter.call(c,[view,data]);return c;}
 function leave(c){ui.onLeave.call(c);}
 function invoke(thread=1,object=toast){const c={threadId:thread},args=[object,new P(0xc000)];format.onEnter.call(c,args);const ptr=args[0],value=ptr.add(0x38).readPointer().readUtf16String(ptr.add(0x40).readS32()-1);format.onLeave.call(c);return {changed:!ptr.equals(object),value,ptr};}
 function intact(){assert.deepEqual(bytes.subarray(0,0x18000),before);}
 return {enter,leave,invoke,intact,events,toast,view,data,bytes,P};
}
function check(name,opts,expected){const f=fixture(opts),s=f.enter(),r=f.invoke();f.leave(s);f.intact();assert.equal(r.changed,expected,name);if(expected)assert.equal(r.value,fallback);cases.push({name,replaced:r.changed,original_state_unchanged:true});}
check('missing_monet_row_uses_existing_localized_key',{},true);
check('missing_monet_row_with_native_default_toast_row',{hasRow:true,key:missing},true);
for(const opts of [{hasRow:true},{key:'Toast_Keelan_Active1_NoTarget'},{key:missing+'_Other'},{capacity:0},{noClass:true},{wrongClass:true},{componentWorldGetter:true},{uid:'9007199254740992'},{role:2},{mode:1},{mode:2},{mode:3},{destroyed:true}])check('preserve_'+JSON.stringify(opts),opts,false);
{
 const f=fixture();assert.equal(f.invoke().changed,false);
 const outer=f.enter(1);assert.equal(f.invoke(2).changed,false);assert.equal(f.invoke(1).changed,true);
 const inner=f.enter(1);f.leave(inner);assert.equal(f.invoke(1).changed,true);f.leave(outer);
 assert.equal(f.invoke(1).changed,false);f.intact();assert.equal(f.events.length,1);
 cases.push({name:'scope_thread_nested_cleanup_and_single_diagnostic',original_state_unchanged:true});
}
{
 const f=fixture(),s=f.enter();const other=new f.P(0xd000);assert.equal(f.invoke(1,other).changed,false);f.leave(s);f.intact();
 cases.push({name:'different_toast_in_same_ui_scope_unchanged',original_state_unchanged:true});
}
const report={cases,method:'Actual bridge UI/formatter callbacks in JS fixture; no target collection or ability callback replaced'};
for(const gate of [false,null,1])assert.throws(()=>fixture({gate}),/not verified/);
console.log(JSON.stringify({passed:true,cases:cases.length+3,game_started:false,scope:report.method,native_calls_substituted:true}));
