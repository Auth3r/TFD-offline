// Resume only an original mission-success callback discarded by the absent
// backend. SQL commits first; the original callback emits normal quest events.
// Target773919: 1442c8960 -> 144564fd0 -> 1442d0740 -> 1442c8cc0.
// Host prelude verifies original target code before the first hook.
// Static ABI correspondence and offline fixtures do not prove live gameplay.
// Original 56-byte member rows and actor timer +0x628 are unchanged.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.missionBridgeVerified!==true)
  throw Error('Mission bridge signatures were not verified');
 const image=Process.mainModule.base;
 const finish=new NativeFunction(image.add(0x43757e0),'void',['pointer','pointer']);
 const pending=new Map();
 // One indexed deadline per retained receipt; ACKs use an intrusive FIFO.
 // No per-frame map traversal, shift(), or stale timer nodes on repeated replies.
 const scheduled=[];let readyHead=null,readyTail=null,preferReady=true;
 function swap(a,b){const e=scheduled[a];scheduled[a]=scheduled[b];scheduled[b]=e;scheduled[a].heapAt=a;e.heapAt=b;}
 function up(i){while(i>0){const p=(i-1)>>>1;if(scheduled[p].due<=scheduled[i].due)break;swap(p,i);i=p;}return i;}
 function down(i){for(;;){let c=i*2+1;if(c>=scheduled.length)return;
  if(c+1<scheduled.length&&scheduled[c+1].due<scheduled[c].due)c++;
  if(scheduled[i].due<=scheduled[c].due)return;swap(i,c);i=c;}}
 function unschedule(e){const i=e.heapAt;if(i===undefined)return;
  const last=scheduled.pop();delete e.heapAt;if(i===scheduled.length)return;
  scheduled[i]=last;last.heapAt=i;down(up(i));}
 function schedule(e,at){if(e.queued)return;unschedule(e);e.due=at;e.heapAt=scheduled.length;scheduled.push(e);up(e.heapAt);}
 function enqueue(e){if(e.queued)return;unschedule(e);e.queued=true;e.nextReady=null;
  if(readyTail)readyTail.nextReady=e;else readyHead=e;readyTail=e;}
 function take(now){const due=scheduled[0];
  // Persist the turn across ticks, including a slice with one costly item.
  if(readyHead&&(!due||due.due>now||preferReady)){
   preferReady=false;
   const e=readyHead;readyHead=e.nextReady;if(!readyHead)readyTail=null;e.nextReady=null;e.queued=false;return e;}
  if(due&&due.due<=now){preferReady=true;unschedule(due);return due;}return null;
 }

 const retryDelay=e=>Math.min(1000*e.attempts,8000);
 const worldOf=new NativeFunction(image.add(0x6fa9d40),'pointer',['pointer']);
 const netMode=new NativeFunction(image.add(0x6fc5960),'int',['pointer']);
 function sharedRoom(owner){
  if(typeof LauncherMultiplayerRoom==='undefined'||!LauncherMultiplayerRoom||netMode(owner)!==2)return null;
  return LauncherMultiplayerRoom.authority(worldOf(owner))?LauncherMultiplayerRoom.status().room:null;
 }
 function actor(index,serial){
  if(!Number.isInteger(index)||index<0||index>=image.add(0xba26314).readS32()||!serial)return null;
  const chunks=image.add(0xba26300).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const entry=chunk.add((index&65535)*24);
  if(entry.add(16).readU32()!==serial||(entry.add(8).readU32()&0x30200000))return null;
  const value=entry.readPointer();return value.isNull()?null:value;
 }
 Interceptor.attach(image.add(0x461a880),{onEnter(a){try{
  const backend=a[0].add(0x188).readPointer();if(backend.isNull()||!backend.add(0x30).readPointer().isNull())return;
  const d=a[2];
  if(!d.readPointer().equals(image.add(0x439b280))||!d.add(16).readPointer().isNull()||
     !d.add(32).readPointer().equals(image.add(0x91bf5b8)))return;
  const index=d.add(40).readS32(),serial=d.add(44).readU32(),owner=actor(index,serial);if(owner===null)return;
  const q=a[1],n=q.add(8).readS32(),accounts=q.readPointer();
  const room=sharedRoom(owner);
  if((room===null&&(n!==1||accounts.isNull()||accounts.readS64().toString()!==LAUNCH.account_uid))||
     (room!==null&&(n<1||n>4||accounts.isNull()))){
   send({event:'native_mission_settlement_rejected',reason:'Only the bound local player can settle this mission'});return;
  }
  const request={account_uid:LAUNCH.account_uid,mission_id:q.add(16).readS32(),clear_time_ms:q.add(20).readS32(),
   unique_entry_count:q.add(24).readU8(),clear_score:q.add(28).readS32(),grade:accounts.add(8).readS32()};
  if(room!==null){
   request.room=room;request.players=[];const seen=new Set();
   for(let i=0;i<n;i++){const row=accounts.add(i*16),uid=row.readS64().toString();
    if(!LauncherMultiplayerRoom.owns(uid)||seen.has(uid))throw Error('Mission participant is not owned by this room');
    seen.add(uid);request.players.push({account_uid:uid,grade:row.add(8).readS32()});}
  }
  const timer=owner.add(0x628).readU64().toString();
  const receipt=[LAUNCH.run_id,index,serial,request.mission_id,request.clear_time_ms,timer].join(':');
  if(pending.has(receipt))return;
  const now=Date.now();
  const e={receipt,index,serial,request,timer,lastAttempt:now,attempts:1,retry:true};
  pending.set(receipt,e);schedule(e,now+1000);
  send({event:'native_mission_settlement_requested',receipt,request});
 }catch(e){send({event:'native_mission_settlement_error',phase:'capture',error:String(e)});}}});
 function receive(){recv('mission-settlement',m=>{try{
  const p=m.payload,entry=pending.get(p.receipt);
  if(p.account_uid!==LAUNCH.account_uid||!entry||entry.applied)return;
  if(entry.request.room){
   if(p.room!==entry.request.room)return;
   if(p.ok&&(!Array.isArray(p.members)||p.members.length!==entry.request.players.length||
      p.members.some((uid,i)=>uid!==entry.request.players[i].account_uid)))throw Error('Mission callback participant mismatch');
  }
  if(p.ok){if(!entry.committed){entry.committed=true;enqueue(entry);}}
  else{entry.retry=!!p.retry;entry.lastAttempt=Date.now();
   if(!entry.committed)schedule(entry,entry.lastAttempt+Math.min(1000,entry.retry?retryDelay(entry):1000));
   send({event:'native_mission_settlement_waiting',mission_id:entry.request.mission_id,reason:p.reason});}
 }catch(e){send({event:'native_mission_settlement_error',phase:'response',error:String(e)});}finally{receive();}});}receive();

 function installAxiumDropZoneC(){
  if(LAUNCH.multiplayer)return null;
  const missionId=621500115,rewardTid=1000001,hooks=[];
  const activeClaims=new Map(),sending=new Map();
  let enabled=false,worldEntry=null;
  const report=(event,values={})=>{try{send({event,mission_id:missionId,...values});}catch(_){}};
  try{
   for(const [offset,expected] of [
    [0x45a7d70,'4c894424185541564881eca800000048'],[0x3758dca,'ff90f8020000488b5c2450488b6c2458'],
    [0x357c400,'4c8bdc4883ec78488b05c2cc8b084885'],[0x35ca060,'4c8bdc4883ec78488b053a2487084885'],
    [0x33c1930,'4c8bdc4883ec78488b05ca4da8084885'],[0x43587b0,'48895c24084889742410574883ec2048'],
    [0x46124e0,'48895c2408574883ec20488bd9e89e31'],[0x45771a0,'48895c2408574883ec20448b812c0200'],
    [0x53d9f40,'40534883ec203b15c8c364067d1e0fb7'],[0x4090560,'4c8bdc5556498d6ba14881ecf8000000'],
    [0x4fb8be0,'405355565741564883ec70488b412849'],[0x4fb5613,'418bd6498bcfe8f2d1d5fc488b472048']
   ]){
    const actual=Array.from(new Uint8Array(image.add(offset).readByteArray(16)),b=>b.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected Axium instruction at '+image.add(offset));
   }
   const serviceVtable=image.add(0x9ca6c28);
   if(!serviceVtable.add(0x2f8).readPointer().equals(image.add(0x45a7d70)))
    throw Error('Unexpected Axium reward dispatch');
   const fn=(r,result,args)=>new NativeFunction(image.add(r),result,args);
   const providerClass=fn(0x357c400,'pointer',[]),missionClass=fn(0x35ca060,'pointer',[]),
         playerClass=fn(0x33c1930,'pointer',[]),playerOf=fn(0x46124e0,'pointer',['pointer']),
         accountOf=fn(0x45771a0,'pointer',['pointer']),missionTid=fn(0x43587b0,'pointer',['pointer','pointer']),
         serialFor=fn(0x53d9f40,'uint',['pointer','int']),scheduleDespawn=fn(0x4090560,'void',['pointer']);
   const live=object=>!object.isNull()&&!(object.add(8).readU32()&0x60000030);
   function isA(object,klass){
    if(!live(object)||klass.isNull())return false;
    const type=object.add(0x10).readPointer(),depth=klass.add(0x38).readS32();
    if(type.isNull()||depth<0||type.add(0x38).readS32()<depth)return false;
    const ancestry=type.add(0x30).readPointer();
    return !ancestry.isNull()&&ancestry.add(depth*8).readPointer().equals(klass.add(0x30));
   }
   function bind(object){
    const index=object.add(12).readS32();
    if(index<0||index>=image.add(0xba26314).readS32())return null;
    const serial=serialFor(ptr(0),index);
    return actor(index,serial)?.equals(object)?{index,serial}:null;
   }
   const resolve=ref=>actor(ref.index,ref.serial);
   function localWorld(pc){
    if(!isA(pc,playerClass())||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
    const component=pc.add(0x830).readPointer();if(!live(component))return null;
    const account=accountOf(component);if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
    const world=worldOf(pc);
    return live(world)?world:null;
   }
   function matches(provider,world){
    if(!isA(provider,providerClass())||provider.add(0x108).readU8()!==3||
       provider.add(0x2a0).readU8()!==2||provider.add(0x2d0).readS32()!==rewardTid||
       !worldOf(provider).equals(world))return false;
    const owner=provider.add(0xf8).readPointer();
    if(!isA(owner,missionClass())||!worldOf(owner).equals(world))return false;
    const data=owner.add(0x298).readPointer();if(!live(data))return false;
    const tid=Memory.alloc(4);
    return missionTid(data,tid).equals(tid)&&tid.readS32()===missionId;
   }
   hooks.push(Interceptor.attach(image.add(0x45a7d70),{
    onEnter(args){try{
     if(!enabled||!worldEntry||!this.returnAddress.equals(image.add(0x3758dd0)))return;
     const service=args[0],provider=args[1],group=args[2];
     if(!live(service)||!service.readPointer().equals(serviceVtable)||group.isNull()||group.readS32()!==rewardTid)return;
     const pc=playerOf(service),world=localWorld(pc);
     if(!world||!matches(provider,world))return;
     const providerRef=bind(provider),pcRef=bind(pc),worldRef=bind(world);
     if(!providerRef||!pcRef||!worldRef)return;
     this.scoped=true;this.previous=sending.get(this.threadId);
     sending.set(this.threadId,{providerRef,pcRef,worldRef,entry:worldEntry,thread:this.threadId,until:Date.now()+10000});
    }catch(error){report('native_axium_drop_zone_c_cleanup_unavailable',{phase:'interaction',reason:String(error)});}},
    onLeave(){if(this.scoped){if(this.previous)sending.set(this.threadId,this.previous);else sending.delete(this.threadId);}}
   }));
   // The original broker returns the exact request id stored in its pending table.
   hooks.push(Interceptor.attach(image.add(0x4fb8be0),{
    onEnter(args){if(enabled&&(args[1].toUInt32()&65535)===160)this.claim=sending.get(this.threadId);},
    onLeave(result){
     const claim=this.claim,id=result.toUInt32();
     if(claim&&id<=0x7fffffff&&claim.entry===worldEntry&&activeClaims.size<16&&!activeClaims.has(id))activeClaims.set(id,claim);
    }
   }));
   // This instruction follows the native request/procedure match, immediately
   // before dispatch. It does not change the native response or its callback.
   hooks.push(Interceptor.attach(image.add(0x4fb5613),function(){try{
    if(!enabled)return;
    const c=this.context;
    if(c.rdi.isNull()||c.r15.isNull()||c.r12.isNull())return;
    const procedure=c.rdi.add(8).readU32()&65535;
    if(procedure!==1400&&procedure!==1401&&(procedure!==20000||!activeClaims.size))return;
    const vtable=c.r15.add(-0x38).readPointer();
    if(vtable.isNull()||!vtable.add(0x10).readPointer().equals(image.add(0x4fb3310)))return;
    const id=c.r14.toUInt32();if(id>0x7fffffff)return;
    if(procedure===20000){
     const attempt=activeClaims.get(id);
     if(attempt&&attempt.entry===worldEntry)attempt.received=true;
     return;
    }
    worldEntry=null;activeClaims.clear();
    if(procedure===1400&&c.r12.readU8()===1&&c.r12.add(0x38).readS64().toString()===LAUNCH.account_uid)
     worldEntry=id+':'+c.r12.add(0x28).readS64().toString();
   }catch(error){report('native_axium_drop_zone_c_cleanup_unavailable',{phase:'response',reason:String(error)});}}));
   function receiveClaim(){recv('axium-drop-zone-c-claimed',message=>{
    try{
     const info=message.payload,claim=activeClaims.get(info.request_id);
     if(claim&&enabled&&info.run_id===LAUNCH.run_id&&info.account_uid===LAUNCH.account_uid&&
        info.entry===worldEntry&&info.entry===claim.entry)claim.committed=true;
    }catch(error){report('native_axium_drop_zone_c_cleanup_unavailable',{phase:'claim',reason:String(error)});}
    finally{receiveClaim();}
   });}receiveClaim();
   enabled=true;
   return thread=>{
    if(!activeClaims.size)return;
    const now=Date.now();
    for(const [id,claim] of activeClaims){
     if(claim.until<now||claim.entry!==worldEntry){activeClaims.delete(id);continue;}
     if(!claim.committed||!claim.received||thread!==claim.thread)continue;
     activeClaims.delete(id);
     try{
      const provider=resolve(claim.providerRef),pc=resolve(claim.pcRef),world=resolve(claim.worldRef);
      if(!provider||!pc||!world||!localWorld(pc)?.equals(world)||!matches(provider,world)||
         provider.add(0x298).readU64().toString()!=='0')continue;
      // The normal provider-expiry function uses the actor's configured delay
      // and native transition. Never replace the mesh or reward result.
      scheduleDespawn(provider);
      report('native_axium_drop_zone_c_cleanup_scheduled',{request_id:id});
     }catch(error){report('native_axium_drop_zone_c_cleanup_unavailable',{phase:'despawn',reason:String(error)});}
    }
   };
  }catch(error){
   for(const hook of hooks)try{hook.detach();}catch(_){}
   report('native_axium_drop_zone_c_cleanup_unavailable',{phase:'install',reason:String(error)});
   return null;
  }
 }
 const retireAxiumReward=installAxiumDropZoneC();
 const tick={onLeave(){
  if(retireAxiumReward)retireAxiumReward(this.threadId);
  if(!readyHead&&!scheduled.length)return;
  const now=Date.now(),deadline=now+2;
  for(let checked=0;checked<64&&(checked===0||Date.now()<deadline);checked++){
   const e=take(now);if(e===null)break;const receipt=e.receipt;
   try{
    const owner=actor(e.index,e.serial);
    if(owner===null){pending.delete(receipt);send({event:'native_mission_settlement_stale',receipt});continue;}
    // A new mission attempt on the same actor cannot receive an old result.
    if(owner.add(0x628).readU64().toString()!==e.timer){pending.delete(receipt);send({event:'native_mission_settlement_stale',receipt});continue;}
    if(e.request.room&&sharedRoom(owner)!==e.request.room){pending.delete(receipt);continue;}
    // Applied/rejected receipts remain dedupe guards while the attempt lives.
    if(e.applied)continue;
    if(!e.committed){
     if(e.retry&&now-e.lastAttempt>=retryDelay(e)){
      e.lastAttempt=now;e.attempts++;send({event:'native_mission_settlement_requested',receipt,request:e.request});
     }
     continue;
    }
    if(e.callbackDone)continue;
    const members=e.request.players?e.request.players.map(p=>p.account_uid):[LAUNCH.account_uid];
    const weak=Memory.alloc(8),res=Memory.alloc(32),rows=Memory.alloc(56*members.length);
    weak.writeS32(e.index);weak.add(4).writeU32(e.serial);res.writeByteArray(new Uint8Array(32));rows.writeByteArray(new Uint8Array(56*members.length));
    members.forEach((uid,i)=>rows.add(i*56).writeS64(int64(uid)));
    res.writeS32(members.length);res.add(8).writePointer(rows);res.add(16).writeS32(members.length);res.add(20).writeS32(members.length);
    // Packing failure is safe to retry. Once native code starts, it may
    // consume part of the result even if it throws; never replay that call.
    // Retain the pointed-to rows until the synchronous callback returns.
    const keep=[weak,res,rows];
    e.callbackDone=true;
    try{
     finish(weak,res);e.applied=true;
     send({event:'native_mission_settlement_applied',receipt,mission_id:e.request.mission_id});
    }finally{keep.length=0;}
   }catch(err){send({event:'native_mission_settlement_error',phase:'callback',error:String(err)});}
   finally{
    if(e.applied&&!e.compacted){e.request={room:e.request.room,mission_id:e.request.mission_id};e.compacted=true;}
    if(pending.get(receipt)===e&&!e.queued){const at=Date.now();
     schedule(e,e.retry&&!e.committed?Math.min(at+1000,e.lastAttempt+retryDelay(e)):at+1000);}
   }
  }
 }};
 Interceptor.attach(image.add(0x4554850),tick);
 function installMultiAssassinationMeshHeight(){
  const live=object=>!object.isNull()&&!(object.add(8).readU32()&0x60000030);
  function isA(object,klass){
   if(!live(object)||klass.isNull())return false;
   const type=object.add(0x10).readPointer(),depth=klass.add(0x38).readS32();
   if(type.isNull()||depth<0||type.add(0x38).readS32()<depth)return false;
   const ancestry=type.add(0x30).readPointer();
   return !ancestry.isNull()&&ancestry.add(depth*8).readPointer().equals(klass.add(0x30));
  }
  try{
   for(const [offset,expected] of [
    [0x3618490,'4c8bdc4883ec78488b05926382084885'],
    [0x4420ab0,'40574881ec80000000488bf9e8af0d00'],
    [0x43ad3e0,'48895c2408574883ec20488bfa488bd9'],
    [0x4420830,'48895c2418565741564883ec300fb602']
   ]){
    const actual=Array.from(new Uint8Array(image.add(offset).readByteArray(16)),b=>b.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected MultiAssassination signature at '+image.add(offset));
   }
   const targetClass=new NativeFunction(image.add(0x3618490),'pointer',[]);
   const adjustMeshHeight=new NativeFunction(image.add(0x4420ab0),'void',['pointer']);
   let syncing=false,heightErrors=0,heightReports=0,heightEnabled=true;
   function syncHeight(target,source){
    if(!heightEnabled||syncing||!live(target))return;
    const cls=targetClass();if(cls.isNull()||!isA(target,cls))return;
    if(target.add(0x108).readU8()!==3)return;
    const w=worldOf(target);if(w.isNull()||netMode(target)!==0)return;
    syncing=true;
    try{
     adjustMeshHeight(target);
     if(heightReports++<16)send({event:'native_multi_assassination_height_synced',target:target.toString(),source,game_lifetime_action:false});
    }catch(error){
     if(heightErrors++<3)send({event:'native_multi_assassination_height_error',error:String(error),source,game_lifetime_action:false});
     if(heightErrors>=3)heightEnabled=false;
    }finally{syncing=false;}
   }
   Interceptor.attach(image.add(0x43ad3e0),{
    onEnter(args){this.comp=args[0];},
    onLeave(){if(heightEnabled&&this.comp&&live(this.comp))syncHeight(this.comp.add(0x98).readPointer(),'set_owner_mission');}
   });
   Interceptor.attach(image.add(0x4420830),{
    onEnter(args){this.target=args[0];this.activated=!args[1].isNull()&&args[1].readU8()!==0;},
    onLeave(){if(heightEnabled&&this.activated&&this.target)syncHeight(this.target,'set_activated');}
   });
  }catch(error){
   try{send({event:'native_multi_assassination_height_unavailable',error:String(error),game_lifetime_action:false});}catch(_){}
  }
 }
 installMultiAssassinationMeshHeight();
})();

// CASE16: keep a live local PlayerState's dynamic map entity out of the
// loaded-actor spatial fallback. All other matching and registration stay native.
(() => {
 'use strict';
 const base=Process.mainModule.base,caller=base.add(0x3d4cb56);
 const classCells={ps:0xbe46e40,entity:0xbe6a788,inGamePC:0xbe46708};
 const signatures=[
  [0x3d57b80,'48895c24184889742420555741544156'],
  [0x3d4cb51,'e82ab0000084c0'],
  [0x370f230,'4c8bdc4883ec78488b05027c73084885'],
  [0x3afecb0,'4c8bdc4883ec78488b05caba36084885'],
  [0x33c1930,'4c8bdc4883ec78488b05ca4da8084885'],
  [0x428de58,'488bbbf8000000'],
  [0x42727d6,'4883b96002000000'],
  [0x42e86b8,'488b86b8080000']
 ];
 let listener=null,disabled=false,blocked=0;
 function report(event,fields){try{send({event,...fields});}catch(_){} }
 function disable(phase,error){
  disabled=true;if(listener)try{listener.detach();}catch(_){}
  report('native_self_entity_protection_unavailable',{phase,error:String(error),
   affects:'case16_spatial_match_hook_only',result:'unknown',game_lifetime_action:false});
 }
 function slot(index){
  const count=base.add(0xba26314).readS32();if(index<0||index>=count)return null;
  const chunks=base.add(0xba26300).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();
  return chunk.isNull()?null:chunk.add((index&65535)*24);
 }
 function live(object){
  if(object.isNull()||(object.add(8).readU32()&0x60000030))return false;
  const index=object.add(0xc).readS32(),entry=slot(index);
  // A directly supplied UObject may not have received a lazy weak serial yet.
  // Nonzero serial is required only for the entity's saved weak Actor below.
  return !!entry&&entry.readPointer().equals(object)&&!(entry.add(8).readU32()&0x30200000);
 }
 function type(object,kind){
  if(!live(object))return false;
  const expected=base.add(classCells[kind]).readPointer(),actual=object.add(0x10).readPointer();
  if(expected.isNull()||actual.isNull())return false;
  const depth=expected.add(0x38).readS32();
  if(depth<0||depth>128||actual.add(0x38).readS32()<depth)return false;
  const supers=actual.add(0x30).readPointer();
  return !supers.isNull()&&supers.add(depth*8).readPointer().equals(expected.add(0x30));
 }
 function boundActor(entity){
  const index=entity.add(0x30).readS32(),serial=entity.add(0x34).readU32(),entry=slot(index);
  if(serial===0||!entry||entry.add(16).readU32()!==serial||(entry.add(8).readU32()&0x30200000))return null;
  const actor=entry.readPointer();
  return !actor.isNull()&&actor.add(0xc).readS32()===index&&live(actor)?actor:null;
 }
 function identity(object){const index=object.add(0xc).readS32(),entry=slot(index);
  return {address:object.toString(),index,serial:entry?entry.add(16).readU32():null,
   class_address:object.add(0x10).readPointer().toString()};
 }
 try{
  if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.missionBridgeVerified!==true||
     typeof LAUNCH==='undefined'||!/^[1-9][0-9]*$/.test(String(LAUNCH.account_uid)))
   throw Error('Authenticated existing mission bridge gate absent');
  for(const [rva,hex] of signatures){
   const expected=hex.match(/../g).map(value=>parseInt(value,16));
   const actual=new Uint8Array(base.add(rva).readByteArray(expected.length));
   if(expected.some((value,index)=>value!==actual[index]))throw Error('Self entity signature '+rva.toString(16));
  }
  listener=Interceptor.attach(base.add(0x3d57b80),{
   onEnter(args){
    if(disabled)return;
    try{if(!this.returnAddress.equals(caller))return;
     this.scoped=true;this.entity=args[0];this.incoming=args[1];
    }catch(error){disable('predicate_enter',error);}
   },
   onLeave(result){
    if(disabled||!this.scoped||!(result.toInt32()&255))return;
    try{
     const entity=this.entity,incoming=this.incoming;
     if(!type(entity,'entity')||!entity.add(0x28).readPointer().isNull()||!live(incoming)||type(incoming,'ps'))return;
     const state=boundActor(entity);
     if(state===null||!type(state,'ps')||state.equals(incoming)||state.add(0x3b8).readS32()<0)return;
     // Native A-producer reads this PC UID before it writes State.AccountUid.
     // Level/mastery/State UID may still be pending while loaded NPCs register.
     const owner=state.add(0xf8).readPointer();
     if(!type(owner,'inGamePC')||!owner.add(0x260).readPointer().equals(state)||
        owner.add(0x8b8).readS64().toString()!==String(LAUNCH.account_uid))return;
     const evidence={
      caller_rva:'0x3d4cb56',entity:identity(entity),state:identity(state),owner:identity(owner),incoming:identity(incoming),
      player_index:state.add(0x3b8).readS32(),character_level:null,
      mastery_rank:null,team_id:null,diagnostic_fields_unverified:['character_level','mastery_rank','team_id'],
      state_account_sentinel:state.add(0x440).readS64().toString()==='-1',
      owner_account_matches_launch:true,original_match:true,replacement_match:false,
      preserved:'Native caller continues matching or creates the incoming actor entity'};
     result.replace(0);blocked++;
     if(blocked<=32)report('native_self_entity_spatial_match_rejected',evidence);
     else if(blocked===33)report('native_self_entity_protection_log_limit',{
      limit:32,protection_remains_active:true,meaning:'Only repeated diagnostic output is limited'});
    }catch(error){disable('predicate_return',error);}
   }
  });
  report('native_self_entity_protection_ready',{revision:'case16-dynamic-self-entity-v1',
   scope:'Exact loaded-actor spatial fallback; live session-owned PlayerState dynamic entity only'});
 }catch(error){disable('installation',error);}
})();
