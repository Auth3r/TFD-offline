// Public queue UI. Travel belongs to LauncherMultiplayerRoom and never starts
// merely because RequestMatching returned a successful queue acknowledgement.
const LauncherMultiplayerMatching = (() => {
 'use strict';
 const config=LAUNCH.multiplayer;if(!config?.matching_session)return null;
 const base=Process.mainModule.base,session=config.matching_session;
 const fn=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const componentOf=fn(0x455ba70,'pointer',['pointer']),accountOf=fn(0x44bfc80,'pointer',['pointer']);
 const mode=fn(0x6ebc350,'int',['pointer']);
 const receive=fn(0x4513ee0,'void',['pointer','pointer','pointer']);
 const started=fn(0x4514e70,'void',['pointer','pointer']),succeeded=fn(0x4514fa0,'void',['pointer','pointer']);
 const cancelled=fn(0x4515050,'void',['pointer','pointer']);
 let manager=null,pending=null,room=null,cursor=0,nextTick=0,cancel=null;
 const outgoing=new Map(),delivered=new Set(),messages=[];
 const authorized=new Set();
 function error(phase){send({event:'native_multiplayer_matching_error',session,phase});}
 function owned(p){
  if(p===null||p.isNull()||(p.add(8).readU32()&0x60000030)||!p.readPointer().equals(base.add(0x9b7a050)))return false;
  const c=componentOf(p);if(c.isNull())return false;
  const pc=c.add(0x98).readPointer();if(pc.isNull()||mode(pc)!==0)return false;
  const a=accountOf(c);return !a.isNull()&&a.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function text(p){const n=p.add(8).readS32();if(n<1||n>200||p.readPointer().isNull())return '';return p.readPointer().readUtf16String(n-1);}
 function string(p,s){p.writePointer(Memory.allocUtf16String(s));p.add(8).writeS32(s.length+1);p.add(12).writeS32(s.length+1);}
 function zero(n){const p=Memory.alloc(n);p.writeByteArray(new Uint8Array(n));return p;}
 function key(v){return Array.isArray(v)&&v.length===5&&v.every(n=>Number.isInteger(n)&&n>=0&&n<=2147483647);}
 function equal(a,b){return a.every((n,i)=>n===b[i]);}
 function discover(){
  if(owned(manager))return;
  manager=null;const count=base.add(0xb89c294).readS32(),chunks=base.add(0xb89c280).readPointer();
  if(count<0||count>2000000||chunks.isNull())return;
  for(let i=0;i<16384&&i<count;i++){
   if(cursor>=count)cursor=0;
   const index=cursor++,chunk=chunks.add(Math.floor(index/65536)*8).readPointer();if(chunk.isNull())continue;
   const p=chunk.add((index%65536)*24).readPointer();
   if(owned(p)){manager=p;return;}
  }
 }
 Interceptor.attach(base.add(0x4512600),{onEnter(a){try{
  if(!owned(a[0])||a[1].add(80).readU8())return;
  const count=a[2].add(8).readS32(),members=a[2].readPointer();
  if(count<1||count>4||members.isNull())return;
  let own=false;for(let i=0;i<count;i++)own=own||members.add(i*8).readS64().toString()===LAUNCH.account_uid;
  if(!own)return;
  manager=a[0];outgoing.set(manager.toString(),{map:a[1].add(4).readS32(),id:a[1].add(8).readS32(),
   type:a[1].add(12).readU8(),difficulty:a[1].add(24).readS32()});
  delivered.delete(manager.toString());
  if(outgoing.size>16)outgoing.delete(outgoing.keys().next().value);
 }catch(e){error('capture');}}});
 Interceptor.attach(base.add(0x4513ee0),{onEnter(a){delivered.add(a[0].toString());if(delivered.size>32)delivered.delete(delivered.values().next().value);}});
 Interceptor.attach(base.add(0x45136c0),{onEnter(a){this.reply=null;try{
  const self=a[0],res=a[1],info=a[3],req=outgoing.get(self.toString());
  const reason=res.readS32();
  if(!req||!owned(self)||reason<1||reason>36||res.add(4).readU8()||res.add(5).readU8())return;
  const ticket=text(res.add(16));if(reason===1&&(!/^mp-match:[a-f0-9]{32}$/.test(ticket)||!authorized.has(ticket)))return;
  if(info.add(4).readS32()!==req.map||info.add(8).readU8()!==req.type||info.add(12).readS32()!==req.id||
     info.add(16).readS32()!==req.difficulty||info.add(20).readU8()||info.add(21).readU8())return;
  const state=self.add(0x230).readU8();if(![0,3,6].includes(state))return;
  this.reply={self,res,info,ticket,state,reason};
 }catch(e){error('reply');}},onLeave(){const r=this.reply;if(!r)return;try{
  if(!delivered.has(r.self.toString())&&owned(r.self)&&r.self.add(0x230).readU8()===r.state)receive(r.self,r.res,r.info);
  if(r.reason!==1){outgoing.delete(r.self.toString());managerTicket=null;return;}
  if(r.self.add(0x230).readU8()!==4)throw Error('Queue acknowledgement rejected');
  manager=r.self;outgoing.delete(manager.toString());
  // Store only the ticket and manager. RPC-owned structure pointers expire
  // when this callback returns and must never escape to a later game tick.
  managerTicket={manager:r.self,ticket:r.ticket};
 }catch(e){error('delivery');}}});
 let managerTicket=null;
 function start(){
  if(!pending||pending.started||!owned(manager))return;
  if(pending.initiated&&(!managerTicket||!managerTicket.manager.equals(manager)||managerTicket.ticket!==pending.ticket))return;
  const k=pending.key,p=zero(56);p.writeS64(int64(LAUNCH.account_uid));p.add(8).writeS32(k[0]);
  p.add(12).writeS32(k[2]);p.add(16).writeU8(k[1]);p.add(20).writeS32(k[3]);string(p.add(40),pending.ticket);
  started(manager,p);if(manager.add(0x230).readU8()!==5)throw Error('Queue UI did not start');
  pending.started=true;
 }
 function consume(p){
  if(p.action==='queued'){
   if(!key(p.key)||typeof p.ticket!=='string'||!/^mp-match:[A-Za-z0-9_-]{16,128}$/.test(p.ticket)||typeof p.initiated!=='boolean')throw Error('Invalid queue');
   if(pending&&pending.ticket===p.ticket)return;
   if(pending)throw Error('Concurrent queues');
   pending={ticket:p.ticket,key:p.key,initiated:p.initiated,started:false};room=null;cancel=null;
  }else if(p.action==='preparing'){
   if(!pending||!key(p.key)||!equal(p.key,pending.key)||typeof p.room!=='string')throw Error('Room queue mismatch');
   room=p.room;
  }else if(p.action==='cancel'){
   if(p.ticket&&pending&&p.ticket!==pending.ticket)return;
   cancel=pending?.ticket||p.ticket||'';pending=null;room=null;managerTicket=null;
  }else throw Error('Unknown matching action');
 }
 function listen(){recv('multiplayer-matching',m=>{try{
  const p=m.payload;if(!p||p.session!==session)return;if(messages.length>=64)throw Error('Matching consumer unavailable');
  if(p.action==='queued'&&p.initiated===true){
   if(!key(p.key)||typeof p.ticket!=='string'||!/^mp-match:[a-f0-9]{32}$/.test(p.ticket))throw Error('Invalid native queue');
   authorized.add(p.ticket);if(authorized.size>16)authorized.delete(authorized.values().next().value);
   send({event:'native_multiplayer_matching_received',session,ticket:p.ticket});
  }else if(p.action==='cancel'){
   if(p.ticket)authorized.delete(p.ticket);else authorized.clear();
  }
  messages.push(p);
 }catch(e){error('message');}finally{listen();}});}listen();
 Interceptor.attach(base.add(0x449d540),{onEnter(a){this.c=a[0];},onLeave(){try{
  if(this.c.add(0xf0).readS64().toString()!==LAUNCH.account_uid)return;
  const now=Date.now();if(now<nextTick)return;nextTick=now+100;
  for(let n=0;n<8&&messages.length;n++)consume(messages.shift());
  if(!pending&&cancel===null)return;discover();
  if(cancel!==null&&owned(manager)){
   const p=zero(32);p.writeS64(int64(LAUNCH.account_uid));p.add(8).writeS32(1);string(p.add(16),cancel);
   cancelled(manager,p);cancel=null;
  }
  start();
 }catch(e){error('tick');}}});
 send({event:'native_multiplayer_matching_ready',session});
 return {beforeTravel(id,k){
  if(room!==id||!pending||!pending.started||!equal(k,pending.key)||!owned(manager))return false;
  const p=zero(16);p.writeS64(int64(LAUNCH.account_uid));p.add(12).writeS32(k[0]);succeeded(manager,p);
  if(manager.add(0x230).readU8()!==6)throw Error('Matching UI did not complete');
  authorized.delete(pending.ticket);pending=null;managerTicket=null;return true;
 }};
})();
