// Pinned-build profile routing for an explicitly armed multiplayer host.
// Kept separate until the room coordinator is connected to the launcher.
// No host creation, account substitution, save writes or automatic travel.
const LauncherMultiplayerProfiles = (() => {
 'use strict';
 const image=Process.mainModule.base;
 const netMode=new NativeFunction(image.add(0x6ebc350),'int',['pointer']);
 const assignText=new NativeFunction(image.add(0x4f79350),'pointer',['pointer','pointer','int']);
 const originalProfile=new NativeFunction(image.add(0x449a2a0),'void',['pointer','pointer']);
 let enabled=false,room=null,expires=0,running=false,routes=new Map(),members=new Map();
 const claimed=new Set(),pendingClaims=new Set(),observers=new Set();
 function emit(event,data={}){send({event,room,...data});}
 function readText(p,max){
  const n=p.add(8).readS32(),q=p.readPointer();
  if(n<0||n>max||(n>0&&q.isNull()))throw Error('Invalid bounded string');
  return n?q.readUtf16String(n-1):'';
 }
 function uidText(value){
  if(typeof value!=='string'||!/^[1-9][0-9]{0,18}$/.test(value)||int64(value).compare(int64(0))<=0)
   throw Error('Account identifiers must be positive int64 decimal strings');
  return value;
 }
 function clear(){room=null;expires=0;running=false;routes.clear();members.clear();claimed.clear();pendingClaims.clear();}
 function arm(config){
  if(room!==null&&(!config||config.refresh!==true||room!==config.room))
   throw Error('Previous multiplayer profile room is still armed');
  if(!config||typeof config.room!=='string'||!config.room||config.room.length>128||
     !Number.isFinite(config.lifetime)||config.lifetime<1||config.lifetime>120||
     !Array.isArray(config.members)||config.members.length<1||config.members.length>3)
   throw Error('Invalid multiplayer profile allocation');
  const nextRoutes=new Map(),nextMembers=new Map();
  for(const member of config.members){
   const uid=uidText(member.uid),value=uidText(member.oid.Value);
   if(uid===LAUNCH.account_uid||value!==uid||nextMembers.has(uid)||
      typeof member.ticket!=='string'||!/^[A-Za-z0-9_-]{24,128}$/.test(member.ticket)||
      typeof member.oid.ExtraInfo!=='string'||!/^mp-profile:[A-Za-z0-9_-]{32,96}$/.test(member.oid.ExtraInfo))
    throw Error('Invalid multiplayer member binding');
   nextMembers.set(uid,member.ticket);
   nextRoutes.set(uid,{Value:uid,ExtraInfo:member.oid.ExtraInfo});
  }
  if(config.refresh===true){
   if(room!==config.room||members.size!==nextMembers.size)throw Error('Cannot replace an active admission list');
   for(const [uid,ticket] of members){
    const route=routes.get(uid),next=nextRoutes.get(uid);
    if(!equal(ticket,nextMembers.get(uid))||!route||!next||route.Value!==next.Value||route.ExtraInfo!==next.ExtraInfo)
     throw Error('Cannot change an active admission binding');
   }
  }
  enabled=true;room=config.room;expires=Date.now()+config.lifetime*1000;
  members=nextMembers;routes=nextRoutes;
  return {room,members:members.size};
 }
 function alive(){return room!==null&&Date.now()<expires;}
 function profileActive(){return room!==null&&(running||alive());}
 function markRunning(value){if(value!==room||!alive())throw Error('Room profile expired');running=true;}
 function equal(a,b){
  if(typeof a!=='string'||typeof b!=='string')return false;
  let different=a.length^b.length;
  for(let i=0;i<Math.max(a.length,b.length);i++)different|=(a.charCodeAt(i)||0)^(b.charCodeAt(i)||0);
  return different===0;
 }
 function options(value){
  const result=new Map();
  for(const part of value.split('?')){
   if(!part)continue;
   const at=part.indexOf('=');if(at<1)continue;
   const key=part.slice(0,at);
   if(result.has(key))throw Error('Duplicate admission option');
   result.set(key,part.slice(at+1));
  }
  return result;
 }
 Interceptor.attach(image.add(0x4243c10),{
  onEnter(a){
   this.guard=enabled;this.error=a[4];this.uid=null;
   if(!this.guard)return;
   try{
    const parsed=options(readText(a[1],4096)),uid=parsed.get('AccountId');
    if(alive()&&routes.has(uid)&&!claimed.has(uid)&&!pendingClaims.has(uid)&&equal(parsed.get('PlayerToken'),members.get(uid))){
     this.uid=uid;pendingClaims.add(uid);
    }
   }catch(e){this.uid=null;}
  },
  onLeave(){
   if(!this.guard)return;
   try{
    if(!this.uid||!alive()){
     const message='Room invitation is invalid or expired';
     assignText(this.error,Memory.allocUtf16String(message),message.length);
     emit('native_multiplayer_admission_rejected');return;
    }
    if(readText(this.error,2048)===''){
     claimed.add(this.uid);
     emit('native_multiplayer_admission_accepted',{room,member:this.uid});
    }
   }catch(e){emit('native_multiplayer_profile_error',{phase:'admission'});}
   finally{if(this.uid)pendingClaims.delete(this.uid);}
  }
 });
 // 1444993c0 constructs M1Request_EnterPrivateWorld (24 bytes). At this
 // instruction RBX is the requesting component and R13 is the request payload;
 // the original +0x350 interface call retains its own callback and ownership.
 // This avoids the old empty-Oid request that fetched the host's account.
 Interceptor.attach(image.add(0x4499507),function(){
   if(!enabled)return;
   try{
    const component=this.context.rbx,uid=component.add(0xf0).readS64().toString();
    const owner=component.add(0x98).readPointer();
    if(owner.isNull()||netMode(owner)!==2||uid===LAUNCH.account_uid)return;
    const route=profileActive()&&claimed.has(uid)?routes.get(uid):null;
    const payload=this.context.r13;
    if(route){
     payload.writeS64(int64(route.Value));
     assignText(payload.add(8),Memory.allocUtf16String(route.ExtraInfo),route.ExtraInfo.length);
     emit('native_multiplayer_profile_requested',{room,member:uid});
    }else{
     // An expired route must never silently revert to an empty host request.
     const rejected='mp-profile:expired';payload.writeS64(int64(uid));
     assignText(payload.add(8),Memory.allocUtf16String(rejected),rejected.length);
     emit('native_multiplayer_profile_error',{phase:'missing_route'});
    }
   }catch(e){emit('native_multiplayer_profile_error',{phase:'request'});}
 });
 const guardedProfile=new NativeCallback((component,response)=>{
  try{
   if(enabled){
    const owner=component.add(0x98).readPointer(),expected=component.add(0xf0).readS64().toString();
    if(!owner.isNull()&&netMode(owner)===2&&expected!==LAUNCH.account_uid){
     const actual=response.add(0x38).readS64().toString();
     if(!profileActive()||!claimed.has(expected)||!routes.has(expected)||actual!==expected){
      // The native initializer later dereferences the created account. Returning
      // mismatched host data makes that pointer null. Let the coordinator close
      // the failed room instead of entering that native initializer.
      emit('native_multiplayer_profile_error',{phase:'identity_mismatch'});return;
     }
    }
   }
   originalProfile(component,response);
   // Observe only after the original initializer accepted the exact account.
   const actual=response.add(0x38).readS64().toString();
   if(observers.size&&response.readU8()===1)for(const observer of observers)observer(component,{uid:actual,
    map:response.add(0x250).readS32(),character_uid:response.add(0x240).readS64().toString()});
  }catch(e){emit('native_multiplayer_profile_error',{phase:'initialize'});}
 },'void',['pointer','pointer']);
 Interceptor.replace(image.add(0x449a2a0),guardedProfile);
 return {arm,clear,markRunning,observe:fn=>{observers.add(fn);return ()=>observers.delete(fn);},status:()=>({enabled,room,active:alive(),running,members:members.size})};
})();
