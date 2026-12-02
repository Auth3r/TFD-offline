'use strict';
const fs=require('node:fs'),path=require('node:path');
const targetBytes=JSON.parse(fs.readFileSync(path.join(__dirname,'character-target-bytes.json'),'utf8'));
function memory(options={}){
 const cells=new Map(),strings=new Map(),events=[],hooks=new Map(),calls=[];let heap=0x100000,index=0;
 class P{
  constructor(n){this.n=Number(n);}add(n){return new P(this.n+Number(n));}sub(n){return this.add(-Number(n));}
  isNull(){return this.n===0;}equals(p){return !!p&&this.n===p.n;}toString(){return '0x'+this.n.toString(16);}toInt32(){return this.n|0;}
  readPointer(){return new P(cells.get(this.n)||0);}writePointer(p){cells.set(this.n,p.n);return this;}
  readU8(){return Number(cells.get(this.n)||0)&255;}readU32(){return Number(cells.get(this.n)||0)>>>0;}readS32(){return Number(cells.get(this.n)||0)|0;}
  readFloat(){return Number(cells.get(this.n)||0);}writeFloat(v){cells.set(this.n,v);return this;}
  readS64(){const v=BigInt(cells.get(this.n)||0);return {toString:()=>v.toString(),valueOf(){throw Error('Implicit Int64 conversion');}};}
  readU64(){return this.readS64();}writeU8(v){cells.set(this.n,v&255);return this;}writeU32(v){cells.set(this.n,v>>>0);return this;}writeS32(v){cells.set(this.n,v|0);return this;}
  writeByteArray(v){for(let i=0;i<v.length;i++)cells.set(this.n+i,v[i]);return this;}
  readUtf16String(n){return (strings.get(this.n)||'').slice(0,n);}
  readByteArray(n){const rva=this.n-base.n,hex=targetBytes[String(rva)];if(!hex||hex.length<n*2)throw Error('Unreviewed code read '+rva.toString(16));const b=Buffer.from(hex.slice(0,n*2),'hex');if(options.badSignature)b[0]^=1;return Uint8Array.from(b).buffer;}
 }
 const ptr=n=>new P(n),base=ptr(0x140000000),chunks=ptr(0x7000000),objects=ptr(0x7100000);
 base.add(0xb8a1380).writePointer(chunks);chunks.writePointer(objects);base.add(0xb8a1394).writeS32(10000);
 function alloc(n=0x1000){const p=ptr(heap);heap+=(n+15)&~15;return p;}
 function text(s){const p=alloc((s.length+1)*2);strings.set(p.n,s);return p;}
 function object(){const p=alloc(0x2000),id=++index;p.add(12).writeS32(id);objects.add(id*24).writePointer(p);objects.add(id*24+16).writeU32(100+id);return p;}
 function array(at,items){const p=alloc(Math.max(items.length*8,8));items.forEach((v,i)=>p.add(i*8).writePointer(v));at.writePointer(p);at.add(8).writeS32(items.length);at.add(12).writeS32(items.length);return p;}
 function entry(p){return objects.add(p.add(12).readS32()*24);}
 function context(native){return {Process:{mainModule:{base}},LAUNCH:{account_uid:'9007199254740993'},LauncherEntrySignatures:{characterExtrasVerified:true},ptr,
  send:e=>events.push(e),Memory:{alloc,allocUtf16String:text,copy(dst,src,n){for(const [k,v] of [...cells])if(k>=src.n&&k<src.n+n)cells.set(dst.n+k-src.n,v);}},
  NativeFunction:function(p,ret,args){return native(p.n-base.n,ret,args);},
  Interceptor:{attach(p,h){hooks.set(p.n-base.n,h);return {detach(){hooks.delete(p.n-base.n);}};}}};}
 function enter(r,args,threadId=7){const h=hooks.get(r);if(!h)throw Error('Missing hook '+r.toString(16));const frame={threadId};h.onEnter.call(frame,args);return {h,frame};}
 function leave(c){if(c.h.onLeave)c.h.onLeave.call(c.frame);}
 return {cells,strings,events,hooks,calls,P,ptr,base,alloc,text,object,array,entry,context,enter,leave};
}
module.exports={memory};
