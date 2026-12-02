// 773919 / 59784: preserve the original monster/field-object spawn and pickup chain.
// Keep native rule selection, spawning, collision, pickup and UI effects.
const LauncherFieldLoot = (() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.fieldLootBridgeVerified!==true)
   throw Error('773919 field-loot signatures were not verified before hooks');
 const b=Process.mainModule.base,zero=ptr(0),boxes=new Set(LAUNCH.field_boxes||[]);
 const fn=(r,result,args)=>new NativeFunction(b.add(r),result,args);
 // Both the controller and the box are Actors, not ActorComponents.
 const worldOf=fn(0x6ea33b0,'pointer',['pointer']),netMode=fn(0x6ebefd0,'int',['pointer']);
 // GetGameState's current reflected implementation reads World + 0x160.
 // Both callers pass Actors, so reuse their already verified world accessor.
 const gameState=actor=>{const world=worldOf(actor);return world.isNull()?zero:world.add(0x160).readPointer();};
 const accountOf=fn(0x44c0f20,'pointer',['pointer']);
 const stateClass=fn(0x35257c0,'pointer',[]),dropClass=fn(0x34b20c0,'pointer',[]);
 const serialFor=fn(0x52d3380,'uint',['pointer','int']);
 const spawn=fn(0x3e2bee0,'void',['pointer','pointer','pointer']);
 const spawnMonster=fn(0x3e2b5b0,'void',['pointer','pointer','pointer']);
 const pending=new Map(),issued=new Map(),seenDrops=new Map();let resumingOid=null,nextPump=0,nextSweep=0,sweep=null;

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

 const retryDelay=e=>e.spawned?Math.min(1000*Math.pow(2,Math.min(e.attempts,6)),60000):Math.min(1000*e.attempts,8000);
 function defer(e){if(pending.get(e.queueId)!==e||e.queued||e.heapAt!==undefined)return;
  const now=Date.now();schedule(e,e.response&&!e.applied?now+16:
   e.retry&&!e.applied?Math.min(now+1000,e.last+retryDelay(e)):now+1000);}
 const report=(event,fields={})=>send({event,...fields});
 // An accepted ClientService 1400 callback identifies a private-world entry.
 // At 144eb353d the request has matched its procedure and left the pending map;
 // rdi is its callback, r15=receiver+0x38, r14d=request id, rdx=decoded payload.
 // Keep the int64 server ticks as text, never as a lossy JavaScript Number.
 let localNativeEntry=null,waypointEntry=null;
 const currentEntry=e=>!!e.room||e.entry===localNativeEntry;
 // This is an instruction probe, not a function-entry/return listener.
 Interceptor.attach(b.add(0x4eb353d),function(){try{
  const c=this.context;if(c.rdi.isNull()||c.r15.isNull()||c.rdx.isNull())return;
  const procedure=c.rdi.add(8).readU32()&65535;
  if(procedure!==1400)return;
  const receiver=c.r15.add(-0x38),vtable=receiver.readPointer(),payload=c.rdx;
  if(vtable.isNull()||!vtable.add(0x10).readPointer().equals(b.add(0x4eb1210)))return;
  if(payload.readU8()!==1||payload.add(0x38).readS64().toString()!==LAUNCH.account_uid)return;
  const rid=c.r14.toUInt32(),ticks=payload.add(0x28).readS64().toString();
  if(rid<=2147483647&&/^(0|[1-9][0-9]{0,18})$/.test(ticks))localNativeEntry=rid+':'+ticks;
 }catch(e){report('native_field_loot_error',{phase:'entry',reason:String(e)});}});

 function observeWaypointEntry(){
  if(LAUNCH.multiplayer)return;
  const hooks=[],seen=new Set();
  const fields=new Set(LAUNCH.field_map_ids||[]);
  const entryApplied=b.add(0x449b3f0),entryReturns=[b.add(0x449ac91),b.add(0x449b233)];
  function observe(stage,details={}){
   if(!LAUNCH.waypoint_diagnostic||seen.size>=12)return;
   const key=JSON.stringify({stage,...details});if(seen.has(key))return;
   seen.add(key);
   report('native_waypoint_gate_observation',{stage,...details});
  }
  try{
   const pins=[
    [0x449b3f0,'4c8bdc49894b0855574156498dab58fc'],
    [0x449ac83,'488b4e08488d542450e85f070000488d'],
    [0x449b226,'40382f740d488bd7e8bd010000e97b01'],
    [0x4eb3377,'e8a4c2e7fc4885db742ebfffffffff8b'],
   ];
   for(const [rva,hex] of pins){
    const actual=Array.from(new Uint8Array(b.add(rva).readByteArray(16)),v=>v.toString(16).padStart(2,'0')).join('');
    if(actual!==hex)throw Error('Unreviewed waypoint entry instruction');
   }
   // Observe the authenticated account response where the client applies it
   // to this world, after it resolves the owning AccountSystem.
   hooks.push(Interceptor.attach(entryApplied,{
    onEnter(args){try{
     if(!entryReturns.some(address=>this.returnAddress.equals(address)))return;
     const component=args[0],payload=args[1];
     if(component.isNull()||payload.isNull()||payload.readU8()!==1||payload.add(0x38).readS64().toString()!==LAUNCH.account_uid)return;
     const owner=component.add(0x98).readPointer();
     if(owner.isNull()||owner.add(0x108).readU8()!==3||netMode(owner)!==0||!owner.add(0x830).readPointer().equals(component))return;
     const map=payload.add(0x250).readS32(),zone=payload.add(0x254).readS32();
     this.waypointEntry={map,zone,component};
    }catch(_){observe('native_entry_read_failed');}},
    onLeave(){
     const entry=this.waypointEntry;if(!entry)return;
     waypointEntry=fields.has(entry.map)&&entry.zone>0?entry:null;
     observe('native_entry_applied',{map:entry.map,zone:entry.zone,field:waypointEntry!==null});
    },
   }));
   // Procedure 1401's bool response uses a separate callback dispatcher.
   hooks.push(Interceptor.attach(b.add(0x4eb3377),function(){try{
    const c=this.context;if(c.rdi.isNull()||c.r14.isNull()||c.rdx.isNull())return;
    if((c.rdi.add(8).readU32()&65535)!==1401||c.rdx.readU8()!==1)return;
    const vtable=c.r14.add(-0x38).readPointer();
    if(vtable.isNull()||!vtable.add(0x10).readPointer().equals(b.add(0x4eb1210)))return;
    waypointEntry=null;
    observe('native_entry_cleared');
   }catch(_){observe('native_leave_read_failed');}}));
   observe('native_entry_observer_ready');
  }catch(_){
   for(const hook of hooks)try{hook.detach();}catch(_){}
   observe('native_entry_observer_unavailable');
  }
 }
 observeWaypointEntry();
 function isA(object,klass){
  if(object.isNull()||klass.isNull())return false;
  const type=object.add(0x10).readPointer(),depth=klass.add(0x38).readS32();
  return depth>=0&&depth<128&&!type.isNull()&&type.add(0x38).readS32()>=depth&&
   type.add(0x30).readPointer().add(depth*8).readPointer().equals(klass.add(0x30));
 }
 function entry(index){
  if(index<0||index>=b.add(0xb8a1394).readS32())return null;
  const chunks=b.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();return chunk.isNull()?null:chunk.add((index&65535)*24);
 }
 function weak(object){
  if(object.isNull())throw Error('Missing native object');
  const index=object.add(12).readS32(),e=entry(index);
  if(e===null||!e.readPointer().equals(object)||(e.add(8).readU32()&0x30200000))throw Error('Invalid native object');
  return {index,serial:serialFor(zero,index)};
 }
 const key=w=>w.index+':'+w.serial;
 function resolve(w){
  const e=entry(w.index);
  if(e===null||!w.serial||e.add(16).readU32()!==w.serial||(e.add(8).readU32()&0x30200000))return null;
  const p=e.readPointer();return p.isNull()?null:p;
 }
 function member(pc){
  if(pc.isNull())return null;
  const mode=netMode(pc);if(mode!==0&&mode!==2)return null;
  const component=pc.add(0x830).readPointer();if(component.isNull())return null;
  const account=accountOf(component);if(account.isNull())return null;
  const uid=account.add(0x28).readS64().toString(),world=worldOf(pc);if(world.isNull())return null;
  let room=null;
  if(mode===0){if(uid!==LAUNCH.account_uid)return null;}
  else{
   if(typeof LauncherMultiplayerRoom==='undefined'||!LauncherMultiplayerRoom||
      !LauncherMultiplayerRoom.authority(world)||!LauncherMultiplayerRoom.owns(uid))return null;
   room=LauncherMultiplayerRoom.status().room;
  }
  const gameMode=world.add(0x158).readPointer();if(gameMode.isNull())return null;
  const service=gameMode.add(0x350).readPointer();if(service.isNull()||service.add(0x188).readPointer().isNull())return null;
  return {uid,world,room,pc,entry:room?null:localNativeEntry};
 }
 function local(pc){return member(pc)?.world||null;}
 function eligible(players){
  const n=players.add(8).readS32(),data=players.readPointer(),values=[];if(n<1||n>16||data.isNull())return values;
  const seen=new Set();for(let i=0;i<n;i++){const m=member(data.add(i*8).readPointer());
   if(m&&!seen.has(m.uid)){seen.add(m.uid);values.push(m);if(values.length===4)break;}}
  return values;
 }
 function receiptFor(m,parts){
  return [m.room?'mp_'+m.room:LAUNCH.run_id,...(m.room?[m.uid]:m.entry?['entry',m.entry]:[]),...parts].join(':');
 }
 function request(action,receipt,e){
  e.last=Date.now();e.attempts++;e.queueId=action+':'+receipt;
  schedule(e,Math.min(e.last+1000,e.last+retryDelay(e)));
  const dropEvent=e.source==='monster'?'native_monster_drop_requested':e.vault?'native_field_vault_drop_requested':'native_field_drop_requested';
  report(action==='drop'?dropEvent:'native_field_pickup_requested',{
   receipt,request:{account_uid:e.account,world:key(e.world),...(e.room?{room:e.room}:e.entry?{entry:e.entry}:{}),...(action==='drop'?(e.source==='monster'?e.monster:e.vault||{field_tid:e.tid}):{})}});
 }
 function installVault(){
  if(LAUNCH.multiplayer){report('native_field_vault_bridge_unavailable',{reason:'Multiplayer launch'});return null;}
  const hooks=[], vaults=new Set(LAUNCH.field_vaults||[]);
  let ready=false;
  function attach(rva,callback){
   const guarded=typeof callback==='function'?function(){if(ready)callback.call(this);}:{
    onEnter(args){if(ready)callback.onEnter.call(this,args);},
    onLeave(result){if(ready)callback.onLeave.call(this,result);}
   };
   hooks.push(Interceptor.attach(b.add(rva),guarded));
  }
  try{
   const entries=[[0x3385c10,'4c8bdc4883ec78488b05baa093084885'],[0x34dd4d0,'4c8bdc4883ec78488b0582397d084885'],
    [0x357c700,'4c8bdc4883ec78488b05b29473084885'],[0x40541d0,'48896c24104889742418574883ec2033'],
    [0x40542da,'ff90c0020000488b9e800400004863be'],[0x403c2dd,'4d897e504c8b7c2460488b9c24a00000'],
    [0x4056a10,'40564883ec60488b050bbf60074833c4'],[0x4054309,'4883c310483bdf75ee488b5c2430488b'],
    [0x4eb6b04,'89442428e8e34c0000488d4c24304889'],[0x71b0521,'ff908807000088034883c4205bc3cc40'],
    [0x409b9d0,'4889742418574883ec20807a0802488b'],[0x409bb8d,'e81e87d7ff488bcbe8b6652dfd488bf0'],
    [0x409c100,'40574883ec504c8bd1488bfa488b8980'],[0x409c21e,'f30f115f08488b742468488bc74883c4'],
    [0x1352550,'448b492c4585c974458b412885c0783e'],
    [0x3e2c340,'48895c2408488974241048897c241855'],[0x3e2c409,'488d4424400f10000f1145b7f20f1048']];
   for(const [offset,expected] of entries){
    const actual=Array.from(new Uint8Array(b.add(offset).readByteArray(16)),x=>x.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected field vault instruction at '+b.add(offset));
   }
   for(const [slot,target] of [[0x98902d8,0x403bda0],[0xa207cd8,0x4056a10],[0x9962e38,0x409ba70],[0x9962e40,0x409b960]])
    if(!b.add(slot).readPointer().equals(b.add(target)))throw Error('Unexpected field vault dispatch at '+b.add(slot));
   const fieldClass=fn(0x34dd4d0,'pointer',[]),minigameClass=fn(0x357c700,'pointer',[]),pcClass=fn(0x3385c10,'pointer',[]);
   const spawnNative=fn(0x3e2c340,'void',['pointer','pointer','pointer']);
   const activation=new Map(),payment=new Map(),completion=new Map(),spawn=new Map();
   let activeVault=null;
   function scope(frames,call,frame){
    call.frames=frames;call.previous=frames.get(call.threadId);frames.set(call.threadId,frame);
   }
   function closeScope(call){
    if(!call.frames)return;
    if(call.previous===undefined)call.frames.delete(call.threadId);
    else call.frames.set(call.threadId,call.previous);
   }
   const weakAt=p=>({index:p.readS32(),serial:p.add(4).readU32()});
   function localMember(pc){
    if(!isA(pc,pcClass()))return null;
    const m=member(pc);if(!m||m.room||!m.entry)return null;
    const localController=pc.readPointer().add(0x788).readPointer();
    return new NativeFunction(localController,'uint8',['pointer'])(pc)?m:null;
   }
   const vaultError=(phase,error)=>report('native_field_loot_error',{phase,reason:String(error)});
   function vaultStage(phase,attempt,fields={}){
    report('native_field_vault_stage',{phase,...(attempt?{field_tid:attempt.fieldTid,minigame_tid:attempt.minigameTid,difficulty:attempt.difficulty}:{}),...fields});
   }

   // One native activation starts the minigame and then invokes its Type 1
   // condition. Both operations must belong to the same field actor and owner.
   attach(0x40541d0,{onEnter(a){try{
    scope(activation,this,null);
    const field=a[0],pc=a[1];if(!isA(field,fieldClass())||field.add(0x108).readU8()!==3)return;
    const fieldTid=field.add(0x458).readS32();if(!vaults.has(fieldTid))return;
    const m=localMember(pc);if(!m||!worldOf(field).equals(m.world)){vaultStage('activation_owner_missing');return;}
    this.vaultActivation={field,fieldTid,pc,m,attempt:null};activation.set(this.threadId,this.vaultActivation);
   }catch(error){vaultError('vault_activate',error);}},onLeave(){
    closeScope(this);
    const f=this.vaultActivation;if(!f)return;
    if(!f.attempt){vaultStage('minigame_not_captured');return;}
    activeVault=f.attempt;
    const hasPayment=Number.isInteger(f.attempt.paymentId);
    vaultStage('minigame_started',f.attempt,{has_payment:hasPayment,...(hasPayment?{request_id:f.attempt.paymentId}:{})});
   }});
   attach(0x403c2dd,function(){try{
    const f=activation.get(this.threadId),c=this.context;if(!f)return;
    const behavior=c.r14,actor=c.r15;
    if(!f.field.add(0x478).readPointer().equals(behavior)||!resolve(weakAt(behavior.add(0x28)))?.equals(f.field)||
       !resolve(weakAt(behavior.add(0x30)))?.equals(f.pc)||!isA(actor,minigameClass())||
       !actor.add(0xf8).readPointer().equals(f.pc)||actor.add(0x108).readU8()!==3||!worldOf(actor).equals(f.m.world))return;
    const minigameTid=actor.add(0x258).readS32(),difficulty=actor.add(0x25c).readS32();
    if(minigameTid<=0||difficulty<=0)return;
    activeVault=null;
    f.attempt={actor:weak(actor),field:weak(f.field),fieldTid:f.fieldTid,world:weak(f.m.world),pc:weak(f.pc),m:f.m,minigameTid,difficulty,paymentId:null};
   }catch(error){vaultError('vault_start',error);}});
   attach(0x4056a10,{onEnter(a){try{
    scope(payment,this,null);
    const f=activation.get(this.threadId),condition=a[0];
    if(!f?.attempt||!this.returnAddress.equals(b.add(0x4054309))||!condition.readPointer().equals(b.add(0xa207cb8))||
       condition.add(0x18).readS32()!==1||!resolve(weakAt(condition.add(8)))?.equals(f.field))return;
    payment.set(this.threadId,f.attempt);
   }catch(error){vaultError('vault_payment',error);}},onLeave(){closeScope(this);}});
   attach(0x4eb6b04,function(){try{
    const f=payment.get(this.threadId),c=this.context;if(!f||c.rsp.add(0x20).readU16()!==111)return;
    const id=c.rax.toUInt32();
    f.paymentId=f.paymentId===null&&id<=0x7fffffff?id:false;
   }catch(error){vaultError('vault_payment_header',error);}});

   // The success handler dispatches ServerDropItems before the original
   // result delegate destroys the minigame actor. Take its already-calculated
   // position and bounds, and keep the native weak source identity.
   attach(0x409b9d0,{onEnter(a){try{
    scope(completion,this,null);
    const f=activeVault,actor=a[0],result=a[1];
    if(!f||!resolve(f.actor)?.equals(actor))return;
    activeVault=null;
    if(result.isNull())return;
    const outcome=result.add(8).readU8(),matches=result.readS32()===f.minigameTid&&result.add(4).readS32()===f.difficulty;
    const hasPayment=Number.isInteger(f.paymentId);
    vaultStage('minigame_result',f,{result:outcome,matching_result:matches,has_payment:hasPayment});
    if(!hasPayment||outcome!==2||!matches)return;
    this.vaultCompletion=f;completion.set(this.threadId,f);
   }catch(error){vaultError('vault_result',error);}},onLeave(){try{
    closeScope(this);
    const f=this.vaultCompletion;if(!f)return;
    const e=f.drop;if(!e){vaultStage('reward_context_not_captured',f);return;}
    const receipt=receiptFor(this.vaultCompletion.m,['vault',key(e.world),key(this.vaultCompletion.actor)]);
    if(!currentEntry(e)||pending.has('drop:'+receipt)||seenDrops.has(receipt))return;
    pending.set('drop:'+receipt,e);request('drop',receipt,e);
   }catch(error){vaultError('vault_request',error);}}});
   // The native fallback can use the owner's capsule when the minigame's
   // shape is missing. Record the exact output after the fallback has
   // reached its final write, since the early return leaves it untouched.
   attach(0x409c21e,function(){
    const f=completion.get(this.threadId),c=this.context;
    if(f&&c.rsp.add(0x58).readPointer().equals(b.add(0x409bacb)))f.capsuleBounds=c.rdi;
   });
   attach(0x409bb8d,function(){try{
    const f=completion.get(this.threadId),c=this.context;if(!f||f.drop)return;
    const actor=c.rdi,pc=c.r14,field=resolve(f.field);
    if(!resolve(f.actor)?.equals(actor)||!resolve(f.pc)?.equals(pc)||
       !actor.add(0xf8).readPointer().equals(pc)||!field||field.add(0x458).readS32()!==f.fieldTid)return;
    const m=localMember(pc);if(!m||!resolve(f.world)?.equals(m.world)||m.entry!==f.m.entry||!worldOf(actor).equals(m.world))return;
    const state=gameState(actor);if(!isA(state,stateClass()))return;
    const manager=state.add(0x3b8).readPointer();if(manager.isNull()||pc.add(0x298).readPointer().isNull())return;
    const location=c.rsp.add(0x20),bounds=c.rsp.add(0x38);
    const capsuleBounds=!!f.capsuleBounds?.equals(bounds);
    const anchor=actor.add(0x280).readPointer();
    if((!capsuleBounds&&(anchor.isNull()||!resolve(weakAt(anchor.add(0x28)))))||bounds.add(24).readU8()!==1){
     vaultStage('reward_bounds_missing',f);return;
    }
    for(let i=0;i<3;i++){
     const lo=bounds.add(i*4).readFloat(),hi=bounds.add(12+i*4).readFloat();
     if(!Number.isFinite(lo)||!Number.isFinite(hi)||hi<lo||!Number.isFinite(location.add(i*4).readFloat()))return;
    }
    const context=Memory.alloc(56),account=Memory.alloc(8),savedBounds=Memory.alloc(28);
    context.writeByteArray(new Uint8Array(56));account.writeS64(int64(m.uid));
    context.writePointer(account);context.add(8).writeS32(1);context.add(12).writeS32(1);
    context.add(16).writeS32(f.minigameTid);context.add(24).writeS64(f.actor.index);
    context.add(32).writeS32(f.actor.index);context.add(36).writeU32(f.actor.serial);
    Memory.copy(context.add(40),location,12);Memory.copy(savedBounds,bounds,28);
    f.drop={account:m.uid,room:null,entry:m.entry,action:'drop',world:f.world,pc:f.pc,manager:weak(manager),context,
     bounds:savedBounds,keep:[account],attempts:0,retry:true,
     vault:{field_tid:f.fieldTid,minigame_tid:f.minigameTid,difficulty:f.difficulty,payment_request_id:f.paymentId}};
   }catch(error){vaultError('vault_drop_context',error);}});
   // Replace only the uninitialized fallback read inside this bridge's own
   // synchronous spawn. Original and unrelated native calls keep their RAX.
   attach(0x3e2c40e,function(){
    const f=spawn.get(this.threadId),c=this.context;
    if(f&&c.rsi.equals(f.context)&&c.rdi.equals(f.manager)&&c.rax.equals(c.rsp.add(0x40)))c.rax=f.bounds;
   });
   ready=true;report('native_field_vault_bridge_ready');
   return (manager,e,array)=>{
    const thread=Process.getCurrentThreadId(),previous=spawn.get(thread);
    spawn.set(thread,{manager,context:e.context,bounds:e.bounds});
    try{spawnNative(manager,e.context,array);}
    finally{if(previous===undefined)spawn.delete(thread);else spawn.set(thread,previous);}
   };
  }catch(error){
   ready=false;
   for(const hook of hooks)try{hook.detach();}catch(_){}
   report('native_field_vault_bridge_unavailable',{reason:String(error)});
   return null;
  }
 }
 const spawnVault=installVault();
 // Capture after native activation has accepted the object and assembled
 // its account list, including the keyed vessel vaults (ObjectType 3).
 Interceptor.attach(b.add(0x3e2ad50),{onEnter(a){try{
  const manager=a[0],source=a[1],players=a[2],actor=a[3];
  if(manager.isNull()||source.isNull()||players.isNull()||actor.isNull())return;
  const tid=source.add(64).readS32();if(!boxes.has(tid)||actor.add(0x458).readS32()!==tid)return;
  const state=gameState(actor);if(!isA(state,stateClass())||!state.add(0x3b8).readPointer().equals(manager))return;
  const count=source.add(8).readS32(),accounts=source.readPointer();if(count<1||count>16||accounts.isNull())return;
  const allowed=new Set();for(let i=0;i<count;i++)allowed.add(accounts.add(i*8).readS64().toString());
  for(const m of eligible(players)){
   if(!allowed.has(m.uid)||!worldOf(actor).equals(m.world))continue;
   const w=weak(m.world),f=weak(actor),receipt=receiptFor(m,[key(w),key(f)]);
   if(seenDrops.has(receipt)||pending.has('drop:'+receipt))continue;
   const context=Memory.alloc(88),keep=[];Memory.copy(context,source,88);copyArray(context,source,0,8,16,keep);
   const e={account:m.uid,room:m.room,entry:m.entry,action:'drop',tid,world:w,pc:weak(m.pc),manager:weak(manager),context,keep,attempts:0,retry:true};
   pending.set('drop:'+receipt,e);request('drop',receipt,e);
  }
 }catch(e){report('native_field_loot_error',{phase:'trigger',reason:String(e)});}}});
 // The instant-drop dispatcher resolves the native field/mission/boss/part
 // drop rows. Observe that resolution without replacing HP, MP or ammunition.
 const monsterFrames=new Map();
 function copyArray(target,source,offset,stride,max,keep){
  const h=source.add(offset),n=h.add(8).readS32(),data=h.readPointer();
  if(n<0||n>max||(n&&data.isNull()))throw Error('Invalid monster context array');
  const out=target.add(offset);out.writePointer(zero);out.add(8).writeS32(n);out.add(12).writeS32(n);
  if(n){const memory=Memory.alloc(n*stride);Memory.copy(memory,data,n*stride);out.writePointer(memory);keep.push(memory);}
 }
 function captureMonster(manager,context,players,actor,partActor,memberUid){
    if(manager.isNull()||context.isNull()||players.isNull()||actor.isNull())return;
    const n=players.add(8).readS32(),data=players.readPointer();if(n<1||n>16||data.isNull())return;
    let pc=null,world=null;
    for(let i=0;i<n;i++){const candidate=data.add(i*8).readPointer(),m=member(candidate);if(m!==null&&m.uid===memberUid){pc=candidate;world=m.world;break;}}
    if(pc===null||!worldOf(actor).equals(world))return;
    const state=gameState(actor);if(!isA(state,stateClass())||!state.add(0x3b8).readPointer().equals(manager))return;
    const count=context.add(24).readS32(),accounts=context.add(16).readPointer();
    if(count<1||count>16||accounts.isNull())return;
    let owned=false;for(let i=0;i<count;i++)if(accounts.add(i*8).readS64().toString()===memberUid)owned=true;
    if(!owned)return;
    const w=weak(world),monster=weak(actor),part=partActor.isNull()?'whole':key(weak(partActor));
    const m=member(pc),receipt=receiptFor(m,['monster',key(w),key(monster),part]);
    if(seenDrops.has(receipt)||pending.has('drop:'+receipt))return;
    const copied=Memory.alloc(120),keep=[];Memory.copy(copied,context,120);
    copyArray(copied,context,16,8,16,keep);copyArray(copied,context,104,1,64,keep);
    const subtypes=[];for(let i=0;i<copied.add(112).readS32();i++)subtypes.push(copied.add(104).readPointer().add(i).readU8());
    const e={account:m.uid,room:m.room,entry:m.entry,source:'monster',action:'drop',world:w,pc:weak(pc),manager:weak(manager),context:copied,keep,
     attempts:0,retry:true,monster:{drop_tids:[],monster_level:copied.add(92).readS32(),category:copied.add(98).readU8(),
      spawn_tid:copied.add(100).readS32(),subtypes,monster_tid:copied.add(36).readS32(),
      kill_event:partActor.isNull()&&copied.add(32).readU8()===0,
      boss_kill:copied.add(97).readU8()!==0&&copied.add(32).readU8()===0}};
    return {receipt,e};
 }
 function captureMonsters(manager,context,players,actor,partActor){
  if(players.isNull())return [];
  return eligible(players).map(m=>captureMonster(manager,context,players,actor,partActor,m.uid)).filter(Boolean);
 }
 function submitMonster(frame){
  if(!frame||!currentEntry(frame.e)||(!frame.e.monster.kill_event&&!frame.e.monster.boss_kill&&!frame.e.monster.drop_tids.length))return;
  if(seenDrops.has(frame.receipt)||pending.has('drop:'+frame.receipt))return;
  pending.set('drop:'+frame.receipt,frame.e);request('drop',frame.receipt,frame.e);
 }
 // The dedicated boss-kill path can return before building a drop context
 // when its remote backend is absent. Observe the request itself, then use
 // the native context builder with its eligible local participant. Do not
 // depend on a server reply or on an instant consumable being selected.
 const epicClass=fn(0x33b7f50,'pointer',[]);
 const buildMonsterContext=fn(0x4482f90,'void',['pointer','pointer','pointer','pointer']);
 const freeNativeArray=fn(0x1125360,'void',['pointer']);
 Interceptor.attach(b.add(0x4230e80),{
  onEnter(a){this.boss=a[1];},onLeave(){try{
   const actor=this.boss;if(actor.isNull()||actor.add(0x108).readU8()!==3||![0,2].includes(netMode(actor))||!isA(actor,epicClass()))return;
   const reward=actor.add(0x1000).readPointer();if(reward.isNull())return;
   const refs=reward.add(0xc8).readPointer(),n=reward.add(0xd0).readS32();if(n<1||n>16||refs.isNull())return;
   const seen=new Set();
   for(let i=0;i<n;i++){
    const ref=refs.add(i*8),pc=resolve({index:ref.readS32(),serial:ref.add(4).readU32()});if(pc===null)continue;
    const m=member(pc);if(m===null||seen.has(m.uid)||!worldOf(actor).equals(m.world))continue;seen.add(m.uid);
    const receipt=receiptFor(m,['monster',key(weak(m.world)),key(weak(actor)),'whole']);
    if(seenDrops.has(receipt)||pending.has('drop:'+receipt))continue;
    const state=gameState(actor);if(!isA(state,stateClass()))continue;
    const manager=state.add(0x3b8).readPointer();if(manager.isNull())continue;
    const accountData=Memory.alloc(8),accounts=Memory.alloc(16),list=Memory.alloc(8),players=Memory.alloc(16);
    accountData.writeS64(int64(m.uid));accounts.writePointer(accountData);accounts.add(8).writeS32(1);accounts.add(12).writeS32(1);
    list.writePointer(pc);players.writePointer(list);players.add(8).writeS32(1);players.add(12).writeS32(1);
    const context=Memory.alloc(120);context.writeByteArray(new Uint8Array(120));
    try{buildMonsterContext(context,accounts,actor,zero);submitMonster(captureMonster(manager,context,players,actor,zero,m.uid));}
    finally{freeNativeArray(context.add(16));freeNativeArray(context.add(104));}
   }
  }catch(err){report('native_field_loot_error',{phase:'boss_kill_capture',reason:String(err)});}}
 });
 Interceptor.attach(b.add(0x3e2a3c0),{
  onEnter(a){this.frames=null;try{
   const frames=captureMonsters(a[0],a[1],a[2],a[3],a[4]);if(!frames.length)return;this.frames=frames;
   const stack=monsterFrames.get(this.threadId)||[];stack.push(frames);monsterFrames.set(this.threadId,stack);
  }catch(err){report('native_field_loot_error',{phase:'monster_capture',reason:String(err)});}},
  onLeave(){const frames=this.frames;if(!frames)return;
   const stack=monsterFrames.get(this.threadId)||[],index=stack.lastIndexOf(frames);if(index>=0)stack.splice(index,1);
   if(!stack.length)monsterFrames.delete(this.threadId);
   try{frames.forEach(submitMonster);}catch(err){report('native_field_loot_error',{phase:'monster_request',reason:String(err)});}
  }
 });
 Interceptor.attach(b.add(0x3d89660),{onEnter(a){try{
  const stack=monsterFrames.get(this.threadId),frames=stack?.[stack.length-1];if(!frames||a[0].isNull())return;
  const tid=a[0].add(8).readS32();for(const frame of frames)if(tid>0&&frame.e.monster.drop_tids.length<64)frame.e.monster.drop_tids.push(tid);
 }catch(err){report('native_field_loot_error',{phase:'monster_rules',reason:String(err)});}}});
 Interceptor.attach(b.add(0x3e2cf20),{
  onEnter(a){this.drop=null;try{
   const row=a[1],oid=row.add(32).readS64().toString();
   if(issued.has(oid))this.drop={oid,kind:row.add(24).readU8(),tid:row.add(28).readS32()};
  }catch(_){}},
  onLeave(result){if(this.drop&&(result.toUInt32()&255)===0)
   report('native_field_loot_error',{phase:'spawn_rejected',...this.drop,reason:'Native item class or spawn dispatch unavailable'});
  }
 });
 // Only locally issued reward actors wait for durable SQL pickup.
 // Unknown drops and the native ammo/HP path keep their original behavior.
 let obtain;
 const obtainReplacement=new NativeCallback((actor,pc)=>{
  let ours=false;
  try{
   if(!isA(actor,dropClass()))return obtain(actor,pc);
   const oid=actor.add(0x670).readS64().toString(),d=issued.get(oid);
   if(!d)return obtain(actor,pc);ours=true;
   if(!currentEntry(d))return;
   const world=local(pc);
   if(world===null||resolve(d.world)===null||!world.equals(resolve(d.world))||!pc.equals(resolve(d.pc)))return;
   if(d.applied||pending.has('pickup:'+oid))return;
   const e={account:d.account,room:d.room,entry:d.entry,action:'pickup',world:d.world,pc:d.pc,actor:weak(actor),attempts:0,retry:true};
   pending.set('pickup:'+oid,e);request('pickup',oid,e);
  }catch(e){report('native_field_loot_error',{phase:'pickup',reason:String(e)});if(!ours)return obtain(actor,pc);}
 },'void',['pointer','pointer']);
 obtain=new NativeFunction(Interceptor.replaceFast(b.add(0x3ffc990),obtainReplacement),'void',['pointer','pointer']);
 // Native non-instant pickup reaches DedicatedToGS acquisition at 144443170.
 // That backend is absent here; SQL + inventory notices already fulfilled it.
 // Suppress only this exact invocation while resuming a committed local drop.
 let backendObtain;
 const backendReplacement=new NativeCallback((component,info)=>{
  const oid=info.add(24).readS64().toString();
  if(oid===resumingOid&&issued.get(oid)?.committed)return;
  return backendObtain(component,info);
 },'void',['pointer','pointer']);
 backendObtain=new NativeFunction(Interceptor.replaceFast(b.add(0x44e51e0),backendReplacement),'void',['pointer','pointer']);
 function receive(){recv('field-loot',m=>{try{
  const p=m.payload,e=pending.get(p.action+':'+p.receipt);
  if(!e||!currentEntry(e)||p.account_uid!==e.account||e.room&&p.room!==e.room||e.applied)return;
  if(p.ok){e.response=p;e.retry=false;enqueue(e);}
  else if(!e.response){e.retry=!!p.retry;e.last=Date.now();
   schedule(e,e.last+Math.min(1000,e.retry?retryDelay(e):1000));
   report('native_field_loot_waiting',{action:p.action,reason:p.reason});}
 }catch(e){report('native_field_loot_error',{phase:'reply',reason:String(e)});}finally{receive();}});}receive();
 const tick={onLeave(){
  const now=Date.now();if(now<nextPump)return;nextPump=now+16;
  // Native calls remain indivisible. Bound both due checks and ready work;
  // retain every reward until its original owner/world guard invalidates it.
  const deadline=now+2;
  for(let checked=0;checked<64&&(checked===0||Date.now()<deadline);checked++){
   const e=take(now);if(e===null)break;const id=e.queueId;try{
   if(!currentEntry(e)){pending.delete(id);continue;}
   const world=resolve(e.world),pc=resolve(e.pc);
   if(world===null||pc===null){pending.delete(id);continue;}
   const current=member(pc);if(current===null||!current.world.equals(world)||current.uid!==e.account||current.room!==e.room){pending.delete(id);continue;}
   if(e.applied)continue;
   if(e.response){
    if(e.action==='drop'){
     // A failed/delayed experience notice must not hide the already-issued
     // physical rewards. Retry the receipt without spawning a second copy.
     if(!e.spawned){
     const manager=resolve(e.manager),pawn=pc.add(0x298).readPointer(),rows=e.response.rows;
     if(manager===null||pawn.isNull())continue;
     if(!Array.isArray(rows)||rows.length>512)throw Error('Invalid native drop response');
     const array=Memory.alloc(16),items=Memory.alloc(Math.max(1,rows.length)*56);
     array.writeByteArray(new Uint8Array(16));items.writeByteArray(new Uint8Array(Math.max(1,rows.length)*56));
     for(let i=0;i<rows.length;i++){
      const r=rows[i];if(!/^[0-9]{1,19}$/.test(r.oid)||![1,2,3,4].includes(r.kind)||
       !Number.isInteger(r.tid)||r.tid<=0||!Number.isInteger(r.count)||r.count<=0||r.count>2147483647)throw Error('Invalid native drop row');
      const p=items.add(i*56);p.add(8).writePointer(pawn);p.add(20).writeS32(r.count);
      p.add(24).writeU8(r.kind);p.add(28).writeS32(r.tid);p.add(32).writeS64(int64(r.oid));
      p.add(40).writeS64(e.context.add(e.source==='monster'?40:e.vault?24:72).readS64());p.add(48).writeU8(r.lucky?1:0);
     }
     for(const r of rows)issued.set(r.oid,{account:e.account,room:e.room,entry:e.entry,world:e.world,pc:e.pc,committed:false,applied:false});
     array.writePointer(items);array.add(8).writeS32(rows.length);array.add(12).writeS32(rows.length);
     if(e.vault)spawnVault(manager,e,array);else (e.source==='monster'?spawnMonster:spawn)(manager,e.context,array);
     e.spawned=true;
     seenDrops.set(e.response.receipt,e.world);
     e.context=null;e.keep=null;report('native_field_drop_spawn_requested',{receipt:e.response.receipt,count:rows.length});
     }
     if(e.response.experience_pending){e.response=null;e.retry=true;e.last=Date.now();}
     else{e.applied=true;pending.delete(id);}
    }else{
     const actor=resolve(e.actor),oid=e.response.receipt,d=issued.get(oid);
     if(actor===null||!d){pending.delete(id);continue;}
     if(actor.add(0x670).readS64().toString()!==oid)throw Error('Pickup actor was recycled');
     e.applied=true;d.committed=true;d.applied=true;d.actor=e.actor;resumingOid=oid;
     try{obtain(actor,pc);}finally{resumingOid=null;}
     pending.delete(id);report('native_field_pickup_applied',{oid});
    }
   }else if(e.retry&&Date.now()-e.last>=retryDelay(e))request(e.action,id.slice(e.action.length+1),e);
  }catch(err){e.retry=false;e.applied=true;e.context=null;e.keep=null;e.response=null;
   report('native_field_loot_error',{phase:'apply',reason:String(err)});}
   finally{defer(e);}}
  // History grows while the same world is alive, including repeated missions.
  // Do not scan it all on the game thread every five seconds. Preserve both
  // iterators across ticks and bound the pass to its starting entry counts:
  // concurrent additions cannot keep one cleanup pass open indefinitely.
  if(sweep===null&&now>=nextSweep)sweep={issued:issued.entries(),drops:seenDrops.entries(),
   issuedLeft:issued.size,dropsLeft:seenDrops.size,objects:true};
  if(sweep!==null){
   const cleanupDeadline=Date.now()+1,alive=new Map();
   // Revalidate weak worlds each tick; a cached live result must not survive
   // travel/object recycling between slices of the same cleanup pass.
   const live=w=>{const k=key(w);if(!alive.has(k))alive.set(k,resolve(w)!==null);return alive.get(k);};
   for(let checked=0;checked<64&&(checked===0||Date.now()<cleanupDeadline);checked++){
    // Alternate maps even when a costly read allows only one item per slice.
    const objects=sweep.issuedLeft>0&&(sweep.dropsLeft===0||sweep.objects);
    sweep.objects=!objects;
    if(!objects&&sweep.dropsLeft===0)break;
    const cursor=objects?sweep.issued:sweep.drops,left=objects?'issuedLeft':'dropsLeft';
    const next=cursor.next();if(next.done){sweep[left]=0;continue;}
    sweep[left]--;
    const [id,value]=next.value;
    if(objects){if(!live(value.world)||(value.applied&&value.actor&&resolve(value.actor)===null))issued.delete(id);}
    else if(!live(value))seenDrops.delete(id);
   }
   if(sweep.issuedLeft===0&&sweep.dropsLeft===0){sweep=null;nextSweep=Date.now()+5000;}
  }
 }};
 Interceptor.attach(b.add(0x449e690),tick);
 report('native_field_loot_bridge_ready',{box_templates:boxes.size});
 return {currentWaypointEntry:()=>waypointEntry};
})();
