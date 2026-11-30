
// Exact pinned-client social entry and notification bridge. All native delivery
// runs from the private-service tick on the game's own thread.
const LauncherMultiplayerSocial = (() => {
 'use strict';
 if(!LAUNCH.multiplayer)return {status:()=>({enabled:false})};
 const base=Process.mainModule.base,config=LAUNCH.multiplayer;
 const componentOf=new NativeFunction(base.add(0x455ba70),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44bfc80),'pointer',['pointer']);
 const partyDataOf=new NativeFunction(base.add(0x4522f60),'pointer',['pointer']);
 const partyInfo=new NativeFunction(base.add(0x451c580),'void',['pointer','pointer']);
 const partyInvites=new NativeFunction(base.add(0x451c6f0),'void',['pointer','pointer']);
 const partyError=new NativeFunction(base.add(0x451c740),'void',['pointer','pointer']);
 const chatReceived=new NativeFunction(base.add(0x4493920),'void',['pointer','pointer']);
 const chatResult=new NativeFunction(base.add(0x4493b80),'void',['pointer','pointer']);
 const resultFunctions={
  'party.leave':new NativeFunction(base.add(0x451d390),'void',['pointer','pointer']),
  'party.kick':new NativeFunction(base.add(0x451d940),'void',['pointer','pointer']),
  'party.transfer':new NativeFunction(base.add(0x451dda0),'void',['pointer','pointer'])
 };
 const partyVt=base.add(0x9b76930),chatVt=base.add(0x9b5e210);
 const callbacks=[],pending=new Map(),incoming=[];
 let party=null,chat=null,component=null,state=null,dirty=false,connected=true;
 let serial=0,scan=0,nextScan=0,nextTick=0,readyKey=null;
 function event(name,values={}){send({event:name,...values});}
 function own(uid){return uid===LAUNCH.account_uid||uid===config.network_uid;}
 function local(self,vt){
  if(self.isNull()||!self.readPointer().equals(vt)||(self.add(8).readU32()&0x60000030))return false;
  const comp=componentOf(self);if(comp.isNull())return false;
  const account=accountOf(comp);
  return !account.isNull()&&own(account.add(0x28).readS64().toString());
 }
 function text(p,max=2048){
  const n=p.add(8).readS32(),q=p.readPointer();
  if(n<0||n>max+1||(n>0&&q.isNull()))throw Error('Invalid native social text');
  return n?q.readUtf16String(n-1):'';
 }
 function validText(s,max){if(typeof s!=='string'||s.length>max||s.includes('\0'))throw Error('Invalid social notification text');return s;}
 function id(s){if(typeof s!=='string'||!/^[1-9][0-9]{0,18}$/.test(s)||int64(s).compare(int64(0))<=0)throw Error('Invalid social identity');return s;}
 function int(n,lo,hi){if(!Number.isInteger(n)||n<lo||n>hi)throw Error('Invalid social integer');return n;}
 // Original handlers take const references and copy retained UI state. Keep all
 // backing allocations alive through the complete synchronous native call.
 function arena(){
  const keep=[];
  return {
   block(n){const p=Memory.alloc(n);p.writeByteArray(new Uint8Array(n));keep.push(p);return p;},
   string(p,s,max=2048){s=validText(s,max);if(!s)return;
    const q=Memory.allocUtf16String(s);keep.push(q);p.writePointer(q);p.add(8).writeS32(s.length+1);p.add(12).writeS32(s.length+1);},
   array(p,data,n){p.writePointer(data);p.add(8).writeS32(n);p.add(12).writeS32(n);},
   finish(){keep.length=0;}
  };
 }
 function respond(request,result){
  const p=pending.get(request);if(!p)return;pending.delete(request);
  const a=arena();
  try{
   if(p.action==='chat.send'){
    if(local(p.self,chatVt)){const r=a.block(4);r.writeS32(result.ok?1:0);chatResult(p.self,r);}
   }else if(local(p.self,partyVt)){
    const handler=resultFunctions[p.action];
    if(handler){
     // Native response closures combine the captured party ID and requesting
     // account ID with the 4-byte server reason into a 24-byte UI response.
     const r=a.block(24);r.writeS64(int64(p.partyUid));r.add(8).writeS64(int64(p.accountUid));
     r.add(16).writeS32(result.ok?3:int(result.reason,0,51));handler(p.self,r);
    }
    else{
     const r=a.block(72);a.string(r,'',128);r.add(16).writeS32(p.action==='party.accept'?1:0);
     r.add(24).writeS64(int64(LAUNCH.account_uid));a.string(r.add(32),p.name||'',40);
     r.add(64).writeS32(result.ok?3:int(result.reason,0,51));partyError(p.self,r);
    }
   }
  }finally{a.finish();}
 }
 function request(self,action,params){
  const n=++serial,entry={self,action,name:params.name,at:Date.now()};
  if(resultFunctions[action]){
   const data=partyDataOf(self),account=accountOf(componentOf(self));
   entry.partyUid=data.isNull()?'0':data.add(0x28).readS64().toString();
   entry.accountUid=account.add(0x28).readS64().toString();
  }
  pending.set(n,entry);
  if(!connected||pending.size>64){respond(n,{ok:false,reason:connected?25:1});return;}
  event('native_multiplayer_social_request',{request:n,action,params});
 }
 function replace(rva,types,vt,action,decode){
  const fn=new NativeFunction(base.add(rva),'void',types);
  const callback=new NativeCallback(function(...args){
   try{
    if(!local(args[0],vt)){fn(...args);return;}
    if(vt.equals(partyVt))party=args[0];else chat=args[0];
    request(args[0],action,decode(args));
   }catch(e){event('native_multiplayer_social_error',{phase:'request',action});}
  },'void',types);
  callbacks.push(callback);Interceptor.replace(base.add(rva),callback);
 }
 replace(0x451cb90,['pointer','pointer'],partyVt,'party.invite',a=>({name:text(a[1],40)}));
 replace(0x451ce10,['pointer','pointer','int'],partyVt,'party.accept',a=>({name:text(a[1],40),decision:a[2]}));
 replace(0x451cf90,['pointer'],partyVt,'party.leave',()=>({}));
 replace(0x451d530,['pointer','int64'],partyVt,'party.kick',a=>({member:a[1].toString()}));
 replace(0x451d990,['pointer','int64'],partyVt,'party.transfer',a=>({member:a[1].toString()}));
 replace(0x4492ea0,['pointer','int','pointer','pointer','pointer','int64'],chatVt,'chat.send',
  a=>({channel:a[1]&255,message:text(a[2]),receiver:''}));
 replace(0x44933f0,['pointer','pointer','pointer','pointer','pointer','int64'],chatVt,'chat.send',
  a=>({channel:1,message:text(a[2]),receiver:text(a[1],40)}));
 function deliverState(){
  if(!state||!party||!local(party,partyVt))return false;
  if(state.account_uid!==LAUNCH.account_uid)throw Error('Social state belongs to another save');
  const a=arena();
  try{
   const info=a.block(40),group=state.party;
   info.add(16).writeS64(int64(LAUNCH.account_uid));
   if(group){
    const members=group.members;if(!Array.isArray(members)||members.length<1||members.length>4)throw Error('Invalid party size');
    const rows=a.block(128*members.length),seen=new Set();
    info.writeU8(1);info.add(8).writeS64(int64(id(group.id)));
    if(!members.some(m=>m.uid===group.leader))throw Error('Party leader is not a member');
    for(let i=0;i<members.length;i++){
     const m=members[i],uid=id(m.uid),r=rows.add(i*128);
     if(seen.has(uid))throw Error('Duplicate party member');seen.add(uid);
     r.writeS64(int64(uid));a.string(r.add(8),m.name,40);
     r.add(32).writeS32(int(m.mastery_level,1,40));r.add(65).writeU8(uid===group.leader?1:0);
     r.add(96).writeU8(1);r.add(97).writeU8(1);r.add(98).writeU8(1);
    }
    if(!seen.has(LAUNCH.account_uid))throw Error('Party omits the local player');
    a.array(info.add(24),rows,members.length);
   }
   partyInfo(party,info);
   const invites=state.invitations;
   if(!Array.isArray(invites)||invites.length>64)throw Error('Invalid invitation list');
   const notification=a.block(24),rows=a.block(Math.max(1,invites.length)*128);
   notification.writeS64(int64(LAUNCH.account_uid));
   for(let i=0;i<invites.length;i++){
    const v=invites[i],r=rows.add(i*128);a.string(r,v.id,128);
    r.add(32).writeS64(int64(id(v.uid)));a.string(r.add(40),v.name,40);
    r.add(56).writeS32(int(v.mastery_level,1,40));
    r.add(72).writeS32(int(v.character_tid,0,2147483647));
    r.add(80).writeS64(int64(int(v.character_level,0,40)));
    r.add(88).writeS64(int64(int(v.elapsed,0,60)));r.add(121).writeU8(1);
   }
   a.array(notification.add(8),rows,invites.length);partyInvites(party,notification);
   return true;
  }finally{a.finish();}
 }
 function deliverChat(value){
  if(!chat||!local(chat,chatVt))return false;
  const a=arena();
  try{
   const row=a.block(304),list=a.block(16);
   row.writeU8(int(value.channel,0,6));a.string(row.add(8),value.receiver,40);
   a.string(row.add(40),value.sender,40);a.string(row.add(64),value.message);
   row.add(80).writeS64(int64(id(value.ticks)));
   a.array(list,row,1);chatReceived(chat,list);return true;
  }finally{a.finish();}
 }
 function receive(){recv('multiplayer-social',m=>{
  try{
   const p=m.payload;if(!p||p.session!==config.session)throw Error('Social notification session mismatch');
   if(p.op==='state'){state=p;dirty=true;}
   else if(p.op==='disconnected'){connected=false;state={account_uid:LAUNCH.account_uid,party:null,invitations:[]};dirty=true;
    for(const n of pending.keys())incoming.push({op:'result',request:n,ok:false,reason:1});}
   else if(p.op==='chat'||p.op==='result'){
    if(incoming.length>=128)throw Error('Social notification queue overflow');incoming.push(p);
   }else throw Error('Unknown social notification');
  }catch(e){connected=false;event('native_multiplayer_social_error',{phase:'receive'});}
  receive();
 });}
 receive();
 function discover(comp){
  const count=base.add(0xb89c294).readS32(),chunks=base.add(0xb89c280).readPointer();
  if(count<1||count>2000000||chunks.isNull())return;
  const end=Math.min(scan+2048,count);
  for(;scan<end;scan++){
   const chunk=chunks.add((scan>>>16)*8).readPointer();if(chunk.isNull())continue;
   const obj=chunk.add((scan&65535)*24).readPointer();if(obj.isNull())continue;
   const vt=obj.readPointer();
   if((!party&&vt.equals(partyVt))||(!chat&&vt.equals(chatVt))){
    if(local(obj,vt)&&componentOf(obj).equals(comp)){if(vt.equals(partyVt))party=obj;else chat=obj;}
   }
  }
  if(scan>=count){scan=0;nextScan=Date.now()+2000;}
 }
 Interceptor.attach(base.add(0x449d540),{
  onEnter(a){this.self=a[0];},
  onLeave(){
   const now=Date.now();if(now<nextTick)return;
   try{
    const self=this.self,account=accountOf(self);
    if(account.isNull()||!own(account.add(0x28).readS64().toString()))return;
    nextTick=now+100;
    if(component===null||!component.equals(self)){
     component=self;party=chat=null;scan=0;nextScan=0;readyKey=null;dirty=!!state;
    }
    if(party&&!local(party,partyVt)){party=null;readyKey=null;scan=0;}
    if(chat&&!local(chat,chatVt)){chat=null;readyKey=null;scan=0;}
    if((!party||!chat)&&now>=nextScan)discover(self);
    if(party&&chat&&readyKey!==self.toString()){
     readyKey=self.toString();event('native_multiplayer_social_ready');dirty=!!state;
    }
    if(dirty&&deliverState())dirty=false;
    for(let i=0;i<8&&incoming.length;i++){
     const p=incoming[0];
     if(p.op==='result'){respond(p.request,p);incoming.shift();}
     else if(deliverChat(p))incoming.shift();else break;
    }
    for(const [n,p] of pending)if(now-p.at>20000)respond(n,{ok:false,reason:1});
   }catch(e){event('native_multiplayer_social_error',{phase:'delivery'});}
  }
 });
 return {status:()=>({enabled:true,connected,pending:pending.size,queued:incoming.length})};
})();
