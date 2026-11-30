// Pinned-client room lifecycle. Commands are consumed on the owning game tick.
// Loading this file does not create a listener or initiate travel.
const LauncherMultiplayerRoom = (() => {
 'use strict';
 const config=LAUNCH.multiplayer;
 if(!config||!config.native_session)return null;
 const base=Process.mainModule.base,session=config.native_session;
 const fn=(r,result,args)=>new NativeFunction(base.add(r),result,args);
 const accountOf=fn(0x44bfc80,'pointer',['pointer']),worldOf=fn(0x1371980,'pointer',['pointer']);
 const netMode=fn(0x6ebc350,'int',['pointer']),controllerOf=fn(0x3c25e20,'pointer',['pointer']);
 const requestJoin=fn(0x44f7750,'void',['pointer','pointer']);
 const enableListen=fn(0x7299cd0,'bool',['pointer','bool','int']);
 const assign=fn(0x4f79350,'pointer',['pointer','pointer','int']);
 const wornAt=fn(0x41065a0,'pointer',['pointer','uint8']);
 const findItem=fn(0x41052a0,'pointer',['pointer','uint8','int64']);
 const playerClass=fn(0x3676920,'pointer',[]),playerOf=fn(0x52d5410,'pointer',['pointer','pointer']);
 const reactorElement=fn(0x41fa6d0,'uint8',['pointer']);
 const componentOf=fn(0x455ba70,'pointer',['pointer']);
 const applyPreset=fn(0x4265bd0,'void',['pointer','uint8','int','int']);
 let room=null,operation=null,sequence=0,nextTick=0,bindThread=null,boundPort=null;
 const queued=[],profiles=new Map(),ready=new Set(),peerExpected=new Map();
 let profileGeneration=0,authorityWorld=null,joinedWorld=null;
 function event(name,values={}){send({event:name,session,room,...values});}
 function result(command,ok,value={}){event('native_multiplayer_room_result',{
  request:command.request,room:command.room,action:command.action,ok,result:value});}
 function id(value){if(typeof value!=='string'||!/^[1-9][0-9]{0,18}$/.test(value)||int64(value).compare(int64(0))<=0)throw Error('Invalid int64');return value;}
 function integer(value,min,max){if(!Number.isInteger(value)||value<min||value>max)throw Error('Invalid integer');return value;}
 function expected(value){
  if(!value||!Array.isArray(value.wearing)||value.wearing.length>8)throw Error('Missing profile proof');
  id(value.account_uid);id(value.character_uid);integer(value.character_tid,1,2147483647);
  integer(value.character_level,1,40);integer(value.map,1,2147483647);
  const slots=new Set(),items=new Set();
  for(const row of value.wearing){if(![0,1,2,9,10,11,12,13].includes(row.slot)||slots.has(row.slot)||items.has(row.uid))throw Error('Invalid wearing proof');
   slots.add(row.slot);items.add(id(row.uid));integer(row.tid,1,2147483647);}
  return value;
 }
 function valid(p){return !p.isNull()&&!(p.add(8).readU32()&0x60000030);}
 function context(component){
  if(!valid(component)||!component.readPointer().equals(base.add(0x9b545c8)))return null;
  const owner=component.add(0x98).readPointer(),account=accountOf(component),world=worldOf(component);
  if(!valid(owner)||account.isNull()||world.isNull())return null;
  const uid=component.add(0xf0).readS64().toString();
  if(account.add(0x28).readS64().toString()!==uid)return null;
  const pc=component.add(0x7b0).readPointer();if(!valid(pc))return null;
  return {component,owner,account,world,pc,uid,mode:netMode(owner),pawn:pc.add(0x298).readPointer()};
 }
 function equipment(c,want){
  if(c.uid!==want.account_uid||!valid(c.pawn))return false;
  const selected=c.account.add(0x2e0).readPointer();
  if(selected.isNull()||selected.add(0x30).readS64().toString()!==want.character_uid||
    selected.add(0x38).readS32()!==want.character_tid||selected.add(0x78).readS32()!==want.character_level)return false;
  let inv=c.account.add(0x318).readPointer();if(inv.isNull())inv=c.account.add(0x310).readPointer();
  if(inv.isNull())return false;
  const desired=new Map(want.wearing.map(row=>[row.slot,row]));
  for(const slot of [0,1,2,9,10,11,12,13]){
   const worn=wornAt(inv,slot),row=desired.get(slot);
   if(row){if(worn.isNull()||worn.add(0x40).readS64().toString()!==row.uid||worn.add(0x48).readS32()!==row.tid)return false;}
   else if(!worn.isNull())return false;
  }
  const player=playerOf(c.pawn,playerClass());if(player.isNull()||!player.equals(c.pawn.add(0xd10)))return false;
  const gear=player.add(0x440).readPointer(),weapons=player.add(0x450).readPointer();
  if(gear.isNull()||weapons.isNull()||!gear.add(0x98).readPointer().equals(c.pawn)||!weapons.add(0x4f0).readPointer().equals(c.pawn))return false;
  const rows=gear.add(0xd0).readPointer(),count=gear.add(0xd8).readS32();
  if(rows.isNull()||count<5||count>32||gear.add(0xe8).readPointer().isNull())return false;
  const found=new Set();
  for(let i=0;i<count;i++){
   const native=rows.add(i*40),slot=native.add(32).readU8();if(slot<9||slot>13)continue;
   if(found.has(slot))return false;found.add(slot);const row=desired.get(slot);
   if(!row){if(native.add(8).readS32()!==0)return false;continue;}
   const item=findItem(inv,2,int64(row.uid));
   if(item.isNull()||native.add(8).readS32()!==row.tid||native.readU64().toString()!==String(item.add(0xc).readU32()))return false;
   if(slot===9&&gear.add(0xf8).readU8()!==reactorElement(item))return false;
  }
  if(found.size!==5)return false;
  // Pinned 143e28c50 selects 24-byte manager+D8 rows. 143e2807d stores
  // equipment+40 UID at row+0; template+8, slot+C, weapon+10.
  // 143e2881f clears template and weapon; unused slot rows may remain.
  const weaponRows=weapons.add(0xd8).readPointer(),weaponCount=weapons.add(0xe0).readS32();
  if(weaponCount<0||weaponCount>16||(weaponCount&&weaponRows.isNull()))return false;
  const weaponSlots=new Set();
  for(let i=0;i<weaponCount;i++){
   const native=weaponRows.add(i*24),slot=native.add(12).readU8();if(slot>2)continue;
   const row=desired.get(slot);if(weaponSlots.has(slot))return false;weaponSlots.add(slot);
   if(!row){if(native.add(8).readS32()!==0||!native.add(16).readPointer().isNull())return false;continue;}
   if(native.readS64().toString()!==row.uid||native.add(8).readS32()!==row.tid||!valid(native.add(16).readPointer()))return false;
  }
  return [0,1,2].every(slot=>!desired.has(slot)||weaponSlots.has(slot));
 }
 LauncherMultiplayerProfiles.observe((component,value)=>{
  profiles.set(component.toString(),{...value,generation:++profileGeneration});
  if(profiles.size>32)profiles.delete(profiles.keys().next().value);
 });
 function profile(c,want,after){const p=profiles.get(c.component.toString());
  return !!p&&p.generation>after&&p.uid===want.account_uid&&p.map===want.map&&p.character_uid===want.character_uid;}
 function controllerIdle(c){
  const p=controllerOf(c.component);
  return valid(p)&&p.readPointer().equals(base.add(0x9b72eb0))&&!p.add(0x150).readU8()&&!p.add(0x170).readU8();
 }
 function join(c,key,privateMode=false){
  const controller=controllerOf(c.component);
  if(!valid(controller)||!controller.readPointer().equals(base.add(0x9b72eb0))||controller.add(0x150).readU8()||controller.add(0x170).readU8())throw Error('World controller is busy');
  const request=Memory.alloc(256);request.writeByteArray(new Uint8Array(256));
  request.add(4).writeS32(key[0]);request.add(8).writeS32(key[2]);request.add(12).writeU8(key[1]);request.add(16).writeS32(key[3]);
  request.add(0x51).writeU8(privateMode?1:0);
  request.add(0x90).writeByteArray(new Uint8Array(new Float32Array([0,0,0,1,0,0,0,0,1,1,1,0]).buffer));
  requestJoin(controller,request);
  if(!controller.add(0x150).readU8())throw Error('World request was rejected');
 }
 // The verified ClientTravelInternal exec calls the virtual method with RDX
 // pointing to its owned FString. Replacing that owned string preserves its
 // original destructor and all unrelated URL options.
 Interceptor.attach(base.add(0x76cbe4b),function(){
  const op=operation;if(!op||op.command.action!=='connect'||op.urlInstalled)return;
  try{
   if(!this.context.rcx.equals(op.pc))return;
   const out=this.context.rdx,n=out.add(8).readS32();if(n<1||n>4097)throw Error('Invalid travel URL');
   const url=out.readPointer().readUtf16String(n-1),parts=url.split('?');
   if(parts[0]!==op.destination)throw Error('Native travel destination mismatch');
   const kept=parts.slice(1).filter(v=>!['AccountId','LoginId','PlayerToken'].includes(v.split('=')[0]));
   const patched=[parts[0],...kept,'AccountId='+LAUNCH.account_uid,'LoginId='+LAUNCH.account_uid,'PlayerToken='+op.command.data.ticket].join('?');
   assign(out,Memory.allocUtf16String(patched),patched.length);op.urlInstalled=true;
  }catch(e){op.error=true;event('native_multiplayer_profile_error',{phase:'guest_travel'});}
 });
 const bind=Module.findExportByName('ws2_32.dll','bind');
 if(bind!==null)Interceptor.attach(bind,{onEnter(a){
  this.mine=bindThread===this.threadId;this.port=null;
  if(this.mine){const family=a[1].readU16();if(family===2||family===23)this.port=a[1].add(2).readU8()*256+a[1].add(3).readU8();}
 },onLeave(r){if(this.mine&&r.toInt32()===0&&this.port)boundPort=this.port;}});
 function apply(command,c){
  if(command.action==='close'){
   if(command.room!==room){result(command,true,{closed:true});return;}
   authorityWorld=null;joinedWorld=null;
   LauncherMultiplayerProfiles.clear();peerExpected.clear();ready.clear();
   const cancelled=operation;
   if(cancelled){result(cancelled.command,false);operation=null;}
   operation={command,world:c.world,until:command.deadline,
    pendingTravel:!!cancelled?.travelStarted,previousWorld:cancelled?.world||c.world,returnStarted:false};
   return;
  }
  if(operation?.command.action==='close')throw Error('Native room is still closing');
  if(room!==null&&room!==command.room)throw Error('Conflicting room');
  if(command.action==='running'){
   if(command.room!==room)throw Error('Room is no longer active');
   if(peerExpected.size)LauncherMultiplayerProfiles.markRunning(room);
   result(command,true);return;
  }
  if(command.action==='arm'){
   const data=command.data;
   const incoming=new Map();
   for(const member of data.members){const value=expected(member.expected);if(value.account_uid!==member.uid)throw Error('Guest proof identity mismatch');incoming.set(member.uid,value);}
   LauncherMultiplayerProfiles.arm(data);
   if(!data.refresh){peerExpected.clear();ready.clear();profiles.clear();}
   for(const [uid,value] of incoming)peerExpected.set(uid,value);
   room=command.room;result(command,true);return;
  }
  if(operation)throw Error('Native room operation is still running');
  if(!['listen','connect'].includes(command.action))throw Error('Unknown room operation');
  const data=command.data,want=expected(data.expected);
  if(want.account_uid!==LAUNCH.account_uid||data.key[0]!==want.map||data.identity&&data.identity.network_uid!==LAUNCH.account_uid)throw Error('Host proof identity mismatch');
  if(c.mode!==0)throw Error('Close the existing network world before joining');
  const op={command,expected:want,world:c.world,pc:c.pc,after:profileGeneration,until:Date.now()+80000,urlInstalled:false,
   presetReady:command.action==='connect'||data.key[4]===0};
  if(command.action==='connect'){
   if(typeof data.ticket!=='string'||!/^[A-Za-z0-9_-]{24,128}$/.test(data.ticket))throw Error('Invalid admission ticket');
   const address=data.endpoint.address;if(typeof address!=='string'||!/^[0-9a-fA-F:.]+$/.test(address))throw Error('Invalid game endpoint');
   op.destination=(address.includes(':')?'['+address+']':address)+':'+integer(data.endpoint.port,1024,65535);
  }else integer(data.port,1024,65535);
  room=command.room;operation=op;
  op.travelStarted=false;
  if(!config.matching_session){
   try{join(c,data.key);op.travelStarted=true;}catch(e){operation=null;throw e;}
  }
 }
 function advance(c,thread){
  const op=operation;if(!op)return;
  if(op.error||Date.now()>op.until){result(op.command,false);operation=null;return;}
  if(op.command.action==='close'){
   // Wait for an already accepted travel; a second request while the
   // controller is busy is rejected by the engine and can leave a live driver.
   if(!controllerIdle(c))return;
   const standalone=c.mode===0&&c.world.add(0x38).readPointer().isNull();
   const departing=op.command.data.departing===true;
   if(departing||op.returnStarted){
    // The departure notice may reach us after the city is already loaded.
    // An idle standalone controller with no NetDriver is sufficient proof.
    if(!standalone||(!departing&&c.world.equals(op.world)))return;
   }else if(op.pendingTravel||!standalone){
    if(op.pendingTravel&&c.world.equals(op.previousWorld))return;
    op.world=c.world;join(c,[610001001,0,0,0,0],true);op.returnStarted=true;return;
   }
   operation=null;room=null;profiles.clear();result(op.command,true,{closed:true});
   return;
  }
  if(!op.travelStarted){
   if(typeof LauncherMultiplayerMatching==='undefined'||!LauncherMultiplayerMatching)throw Error('Matching consumer is missing');
   if(!LauncherMultiplayerMatching.beforeTravel(room,op.command.data.key))return;
   join(c,op.command.data.key);op.travelStarted=true;return;
  }
  if(op.command.action==='connect'){
   // Guest replication is authoritative. Do not substitute its old standalone
   // profile callback as proof that the remote world has loaded successfully.
   if(op.urlInstalled&&c.mode===3&&!c.world.equals(op.world)&&equipment(c,op.expected)){
    joinedWorld=c.world;authorityWorld=null;operation=null;result(op.command,true,{connected:true,room});}
   return;
  }
  if(!op.presetReady||c.world.equals(op.world)||!profile(c,op.expected,op.after)||!equipment(c,op.expected))return;
  const instance=c.world.add(0x1c0).readPointer();if(instance.isNull())return;
  const worldContext=instance.add(0x30).readPointer();
  if(worldContext.isNull()||!worldContext.add(0x2c0).readPointer().equals(c.world))return;
  if(c.mode!==0||!c.world.add(0x38).readPointer().isNull())throw Error('Listener already exists');
  let inherited=false;const vt=instance.readPointer();
  for(let i=0;i<0x600;i+=8)if(vt.add(i).readPointer().equals(base.add(0x7299cd0))){inherited=true;break;}
  if(!inherited||bind===null)throw Error('Listener method is unavailable');
  boundPort=null;bindThread=thread;
  try{
   const ok=enableListen(instance,1,op.command.data.port);
   if(!ok||netMode(c.owner)!==2||c.world.add(0x38).readPointer().isNull()||boundPort!==op.command.data.port)throw Error('Listener did not bind the assigned port');
   joinedWorld=c.world;authorityWorld=c.world;operation=null;result(op.command,true,{room,port:boundPort,listening:true,profile_ready:true,equipment_ready:true});
  }finally{bindThread=null;}
 }
 function receive(){recv('multiplayer-room',message=>{try{
  const p=message.payload;if(!p||p.session!==session)return;
  integer(p.request,1,Number.MAX_SAFE_INTEGER);
  if(p.request<=sequence||queued.length>=16||typeof p.room!=='string'||!p.room||p.room.length>128)throw Error('Invalid room command');
  sequence=p.request;
  if(p.action==='close'){
   p.deadline=Date.now()+80000;
   // Revoking JS routing/admission does not require a live pawn or world.
   // Engine teardown itself remains exclusively on the owning game tick.
   if(p.room===room){authorityWorld=null;joinedWorld=null;LauncherMultiplayerProfiles.clear();peerExpected.clear();ready.clear();}
   for(let i=queued.length-1;i>=0;i--)if(queued[i].room===p.room){result(queued[i],false);queued.splice(i,1);}
   queued.unshift(p);
  }else queued.push(p);
 }catch(e){event('native_multiplayer_profile_error',{phase:'room_command'});}finally{receive();}});}receive();
 Interceptor.attach(base.add(0x449d540),{onEnter(a){this.component=a[0];},onLeave(){
  try{
   const c=context(this.component);if(c===null)return;
   if(c.uid!==LAUNCH.account_uid){
    const want=peerExpected.get(c.uid);
    if(room&&c.mode===2&&want&&!ready.has(c.uid)&&profile(c,want,0)&&equipment(c,want)){
     ready.add(c.uid);event('native_multiplayer_member_ready',{member:c.uid,profile_ready:true,equipment_ready:true});}
    return;
   }
   const now=Date.now();if(now<nextTick)return;nextTick=now+100;
   if(room&&!operation&&joinedWorld&&(!c.world.equals(joinedWorld)||![2,3].includes(c.mode))){
    joinedWorld=null;authorityWorld=null;event('native_multiplayer_profile_error',{phase:'world_left'});return;}
   for(let n=0;n<4&&queued.length;n++){
    const command=queued.shift();try{apply(command,c);}catch(e){result(command,false);}}
   advance(c,this.threadId);
  }catch(e){if(operation){result(operation.command,false);operation=null;}event('native_multiplayer_profile_error',{phase:'room_tick'});}
 }});
 Interceptor.attach(base.add(0x4264df0),{onEnter(a){this.instance=null;try{
  const op=operation;if(!op||op.command.action!=='listen'||op.presetReady)return;
  const k=op.command.data.key;
  if(a[1].toInt32()!==k[2]||(a[2].toInt32()&255)!==1||!a[0].readPointer().equals(base.add(0x9903a70)))return;
  this.instance={self:a[0],op};
 }catch(e){event('native_multiplayer_profile_error',{phase:'preset_capture'});}},onLeave(){try{
  const v=this.instance;if(!v||operation!==v.op)return;
  const c=context(componentOf(v.self)),k=v.op.command.data.key;
  if(!c||c.uid!==LAUNCH.account_uid||c.mode!==0||c.world.equals(v.op.world))return;
  const object=v.self.add(0xb0).readPointer();if(object.isNull()||object.add(0x40).readS32()!==k[2])return;
  applyPreset(v.self,1,k[2],k[4]);
  if(v.self.add(0xe8).readS32()!==k[2]||v.self.add(0xec).readS32()!==k[4])throw Error('Preset was not applied');
  v.op.presetReady=true;
 }catch(e){if(operation)operation.error=true;event('native_multiplayer_profile_error',{phase:'preset_apply'});}}});
 return {authority:world=>!!room&&authorityWorld!==null&&world.equals(authorityWorld),
  owns:uid=>!!room&&(uid===LAUNCH.account_uid||peerExpected.has(uid)),
  status:()=>({room,pending:queued.length,operation:operation?.command.action||null})};
})();
