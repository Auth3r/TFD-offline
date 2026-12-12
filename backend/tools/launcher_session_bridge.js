// 773919/59784: local instance completion and original daily-information RPCs.
// The Standalone initializer fills the same native cache as the original reply.
// Entry qualification, authenticated allocation and reward commits stay native/SQL.
// The host verifies the exact image and the central prefix/vtable gate runs
// before any game hook. Never reread shared getter prefixes after installation.
(() => {
 'use strict';
 if(Process.platform!=='windows'||Process.arch!=='x64')throw Error('Unsupported session bridge platform');
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.sessionBridgeVerified!==true)
  throw Error('Instance session signatures are not verified');
 if(LauncherEntrySignatures.activityQueriesVerified!==true)
  throw Error('Activity session signatures are not verified');
 if(LauncherEntrySignatures.vesselBridgeVerified!==true||LauncherEntrySignatures.erosionBridgeVerified!==true)
  throw Error('Vessel/erosion session signatures are not verified');
 if(LauncherEntrySignatures.erosionBootstrapVerified!==true)
  throw Error('Erosion bootstrap signatures are not verified');
 if(typeof LauncherEventRouter==='undefined'||typeof LauncherEventRouter.register!=='function')
  throw Error('Instance session event router is unavailable');
 const base=Process.mainModule.base,active=new Map(),listeners=[];
 const componentOf=new NativeFunction(base.add(0x4606d90),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x456bbb0),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6fb7b60),'int',['pointer']);
 const vtable=base.add(0x9c9d048);
 const limitVtable=base.add(0x9c94d10),invasionVtable=base.add(0x9c943f0);
 const vesselVtable=base.add(0x9c8e270),erosionVtable=base.add(0x9cba228);
 const sessionOf=new NativeFunction(base.add(0x456ba30),'pointer',['pointer']);
 const invasionServiceOf=new NativeFunction(base.add(0x4149f50),'pointer',['pointer']);
 const requestInvasion=new NativeFunction(base.add(0x459fff0),'void',['pointer']);
 const erosionServiceOf=new NativeFunction(base.add(0x43f3e10),'pointer',['pointer']);
 const requestErosion=new NativeFunction(base.add(0x45fd550),'void',['pointer','pointer']);
 const erosionStep=new NativeFunction(base.add(0x41a8aa0),'int',['pointer','pointer']);
 const erosionDifficulties=[1,2].map(difficulty=>{const argument=Memory.alloc(1);argument.writeU8(difficulty);return {difficulty,argument};});
 let errors=0;
 function fail(phase,error,procedure){
  if(errors++<8)send({event:'native_session_bridge_error',phase,procedure,error:String(error)});
 }
 function live(p){return !p.isNull()&&!(p.add(8).readU32()&0x60000030);}
 function installTimeTrialLifecycle(){
  if(LAUNCH.multiplayer)return;
  const hooks=[],frames=new Map();let ready=false;
  const phases=[[0x4715230,'4055574883ec38488b81b8000000488b','start'],
   [0x4715420,'40534883ec20488bd9448bc2488bd348','success'],
   [0x4715920,'48896c2420564883ec20488b81b80000','fail']];
  const onRep=0x47154a0,refresh=0x4714500;
  try{
   for(const [offset,expected] of [...phases,[onRep,'48895c24184889742420574883ec4048'],
    [refresh,'40554883ec30488be9e852368a0283f8']]){
    const actual=Array.from(new Uint8Array(base.add(offset).readByteArray(16)),x=>x.toString(16).padStart(2,'0')).join('');
    if(actual!==expected)throw Error('Unexpected time trial instruction at '+base.add(offset));
   }
   const publish=new NativeFunction(base.add(onRep),'void',['pointer']);
   const refreshPoints=new NativeFunction(base.add(refresh),'void',['pointer']);
   const firstPlayer=new NativeFunction(base.add(0x7b12400),'pointer',['pointer']);
   const worldOf=new NativeFunction(base.add(0x6f9bf40),'pointer',['pointer']);
   function localWorld(control){
    if(!live(control))return null;
    const pc=control.add(0xb8).readPointer();
    if(!live(pc)||!pc.add(0xed8).readPointer().equals(control)||pc.add(0x108).readU8()!==3||
       netMode(pc)!==0||!live(pc.add(0x298).readPointer()))return null;
    const world=worldOf(pc);if(world.isNull()||!firstPlayer(world).equals(pc))return null;
    const component=pc.add(0x830).readPointer();if(!live(component))return null;
    const account=accountOf(component);
    return live(account)&&account.add(0x28).readS64().toString()===LAUNCH.account_uid?world:null;
   }
   hooks.push(Interceptor.attach(base.add(onRep),{onEnter(a){
    const frame=ready&&frames.get(this.threadId);
    if(frame&&frame.control.equals(a[0]))frame.published=true;
   }}));
   // Standalone changes the replicated fields without publishing their local
   // OnRep. Call only after the game's own lifecycle action changed the actor.
   for(const [address,,phase] of phases)hooks.push(Interceptor.attach(base.add(address),{
    onEnter(a){try{
     if(!ready||!localWorld(a[0]))return;
     this.trialFrame={control:a[0],before:a[0].add(0xc0).readPointer(),published:false};
     this.previousTrialFrame=frames.get(this.threadId);frames.set(this.threadId,this.trialFrame);
    }catch(error){fail('time_trial_capture',error);}},
    onLeave(){
     const frame=this.trialFrame;if(!frame)return;
     if(this.previousTrialFrame)frames.set(this.threadId,this.previousTrialFrame);else frames.delete(this.threadId);
     try{
      const control=frame.control,world=localWorld(control);if(!world||frame.published)return;
      const actor=control.add(0xc0).readPointer();
      if(phase==='start'){
       if(!frame.before.isNull()||!live(actor)||control.add(0xcc).readU8()!==0||
          actor.add(0x280).readPointer().isNull()||!worldOf(actor).equals(world))return;
       publish(control);
       if(control.add(0xc0).readPointer().equals(actor))refreshPoints(actor);
      }else{
       if(frame.before.isNull()||!actor.isNull())return;
       publish(control);
      }
      send({event:'native_time_trial_state_applied',phase});
     }catch(error){fail('time_trial_publish',error);}
    }
   }));
   ready=true;send({event:'native_time_trial_bridge_ready'});
  }catch(error){
   ready=false;for(const hook of hooks)try{hook.detach();}catch(_){}
   fail('time_trial_install',error);
  }
 }
 function local(self,expected){
  if(!live(self)||!self.readPointer().equals(expected))return false;
  const component=componentOf(self);if(!live(component))return false;
  const pc=component.add(0x98).readPointer();
  if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const account=accountOf(component);
  return live(account)&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function array(p,max,min=0){
  const count=p.add(8).readS32(),capacity=p.add(12).readS32();
  return count>=min&&count<=max&&capacity>=count&&(count===0||!p.readPointer().isNull());
 }
 const reason=p=>p.readS32()>=0&&p.readS32()<256;
 function erosionEntrance(p){
  if(!reason(p)||![1,2].includes(p.add(4).readU8())||p.add(8).readS32()<0||p.add(12).readS32()<0||p.add(16).readS32()<0||!array(p.add(24),128))return false;
  const data=p.add(24).readPointer(),count=p.add(32).readS32();
  for(let i=0;i<count;i++)if(data.add(i*8).readS32()<=0||data.add(i*8+4).readS32()<=0)return false;
  return true;
 }
 function invasionEntrance(p){
  if(p.readU8()>1||p.add(4).readS32()<0||p.add(8).readS32()<0||!array(p.add(16),64))return false;
  const data=p.add(16).readPointer(),count=p.add(24).readS32();
  for(let i=0;i<count;i++){
   const row=data.add(i*24);
   if(row.readS32()<0||row.add(4).readS32()<=0||!array(row.add(8),64))return false;
  }
  return true;
 }
 // Bounds are inherited callback-read budgets. A skipped callback does not
 // classify a game record as illegal, close its connection or stop its process.
 const specs=[
  {name:'void_complete',procedure:11304,entry:base.add(0x3763280),impl:0x45c1db0,
   check:p=>p.readS32()>0&&p.add(4).readU8()<=1&&array(p.add(56),4096)},
  {name:'instance_complete',procedure:11322,entry:base.add(0x37630a0),impl:0x45c23e0,
   check:p=>p.add(24).readS32()>=0&&p.add(24).readS32()<=4&&array(p.add(8),256)&&array(p.add(32),256)},
  {name:'dungeon_limit_request',procedure:1322,vtable:limitVtable,entry:base.add(0x1a8a320),impl:0x459f480,noArgs:true,check:()=>true},
  {name:'dungeon_limit',procedure:1322,vtable:limitVtable,entry:base.add(0x3757310),impl:0x459f840,
   check:p=>p.readS32()>=0&&array(p.add(8),64)},
  {name:'invasion_entrance_request',procedure:1323,vtable:invasionVtable,entry:base.add(0x3428aa0),impl:0x45a0040,noArgs:true,check:()=>true},
  {name:'invasion_entrance',procedure:1323,vtable:invasionVtable,entry:base.add(0x3757920),impl:0x45a0440,check:invasionEntrance},
  {name:'vessel_open',procedure:11326,vtable:vesselVtable,entry:base.add(0x374b9e0),impl:0x458eef0,kind:'split24int',
   check:p=>reason(p)&&array(p.add(8),4096)&&p.add(24).readS32()>0},
  {name:'vessel_offer',procedure:0,vtable:vesselVtable,entry:base.add(0x374bd00),impl:0x458e960,kind:'split16struct',
   check:p=>array(p,16,1)&&array(p.add(24),256)},
  {name:'erosion_request',procedure:1327,vtable:erosionVtable,entry:base.add(0x3785220),impl:0x45fd5b0,
   check:p=>[1,2].includes(p.readU8())},
  {name:'erosion_entrance',procedure:1327,vtable:erosionVtable,entry:base.add(0x37850b0),impl:0x45fd9a0,check:erosionEntrance}
 ];
 for(const spec of specs){
  spec.vtable=spec.vtable||vtable;
  const args=spec.noArgs?['pointer']:spec.kind==='split24int'?['pointer','pointer','int']:spec.kind==='split16struct'?['pointer','pointer','pointer']:['pointer','pointer'];
  spec.apply=new NativeFunction(base.add(spec.impl),'void',args);
 }
 const byEntry=new Map(specs.map(s=>[s.vtable.toString()+':'+s.entry.toString(),s]));
 const invasionRequests=new Map();let invasionCheckAt=0,invasionRetryAt=0,invasionErrorAt=0;
 function rememberInvasionRequest(service){
  const key=service.toString();
  if(invasionRequests.size>=32&&!invasionRequests.has(key))invasionRequests.clear();
  invasionRequests.set(key,Date.now());
 }
 const erosionStates=new Map();let erosionCheckAt=0,erosionReadRetryAt=0;
 function forgetErosion(component){
  if(component)for(const [key,state] of erosionStates)if(state.component.equals(component))erosionStates.delete(key);
 }
 function ownedErosion(component,hint){
  const unavailable=()=>{forgetErosion(component);return null;};
  if(!component||!live(component)||!component.readPointer().add(0x6c0).readPointer().equals(base.add(0x45675c0)))return unavailable();
  const pc=component.add(0x98).readPointer();
  if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return unavailable();
  const account=accountOf(component);
  // Original erosion Initialize4553410 queries in account mode0/6; its base
  // Initialize455d210 sets service+38. Invasion's separate mode4 stays unchanged.
  if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid||![0,6].includes(account.add(0x36c).readU8()))return unavailable();
  const session=sessionOf(component);if(session.isNull())return unavailable();
  const connection=session.add(0x38).readPointer(),cache=account.add(0x4a8).readPointer();
  if(connection.isNull()||cache.isNull())return unavailable();
  const service=hint||erosionServiceOf(component);
  if(!live(service)||!service.readPointer().equals(erosionVtable)||!componentOf(service).equals(component)||service.add(0x38).readU8()!==1)return unavailable();
  return {component,account,session,connection,cache,service,
   key:[component,account,session,connection,cache,service].map(p=>p.toString()).join(':')};
 }
 function erosionStateFor(owner){
  let state=erosionStates.get(owner.key);
  if(!state){
   if(erosionStates.size>=8)erosionStates.delete(erosionStates.keys().next().value);
   state={component:owner.component,entries:{1:{last:null,attempts:0,warm:false,rejected:false},2:{last:null,attempts:0,warm:false,rejected:false}}};
   erosionStates.set(owner.key,state);
  }
  return state;
 }
 function rememberErosionRequest(self,payload){
  const difficulty=payload.readU8();if(![1,2].includes(difficulty))return;
  const owner=ownedErosion(componentOf(self),self);if(!owner)return;
  erosionStateFor(owner).entries[difficulty].last=Date.now();
 }
 function rememberErosionResult(self,payload){
  const owner=ownedErosion(componentOf(self),self);if(!owner)return;
  const difficulty=payload.add(4).readU8(),entry=erosionStateFor(owner).entries[difficulty];
  entry.last=Date.now();entry.rejected=payload.readS32()!==2;
 }
 function erosionWarm(cache,difficulty,argument,nowTicks){
  // Target4133110 only reads the difficulty->Step map; absence returns-1.
  // Callback4553950 fills rotation rows (difficulty,step,tid) and expiry+e0.
  if(erosionStep(cache,argument)<1||BigInt(cache.add(0xe0).readS64().toString())<=nowTicks)return false;
  const data=cache.add(0xd0).readPointer(),count=cache.add(0xd8).readS32();
  for(let i=0;i<count;i++){
   const row=data.add(i*12);
   if(row.readU8()===difficulty&&row.add(4).readS32()>0&&row.add(8).readS32()>0)return true;
  }
  return false;
 }
 function refreshErosion(component){
  const now=Date.now();if(now<erosionCheckAt||now<erosionReadRetryAt)return;
  erosionCheckAt=now+1000;
  try{
   const owner=ownedErosion(component);if(!owner||!array(owner.cache.add(0xd0),128))return;
   const state=erosionStateFor(owner),nowTicks=BigInt(now)*10000n+621355968000000000n;
   for(const {difficulty,argument} of erosionDifficulties){
    const entry=state.entries[difficulty];
    if(erosionWarm(owner.cache,difficulty,argument,nowTicks)){
     entry.warm=true;entry.attempts=0;entry.rejected=false;continue;
    }
    if(entry.warm){entry.warm=false;entry.attempts=0;entry.last=null;}
    if(entry.rejected||entry.attempts>=3||(entry.last!==null&&now-entry.last<15000))continue;
    entry.last=now;entry.attempts++;
    requestErosion(owner.service,argument);
    send({event:'native_erosion_entrance_requested',difficulty,attempt:entry.attempts});
   }
  }catch(error){erosionReadRetryAt=now+5000;fail('erosion_refresh',error,1327);}
 }
 try{
  for(const spec of specs)listeners.push(Interceptor.attach(base.add(spec.impl),{onEnter(a){
   if(spec.name==='invasion_entrance_request')try{
    if(local(a[0],invasionVtable))rememberInvasionRequest(a[0]);
   }catch(_){}
   if(spec.name==='erosion_request')try{
    if(local(a[0],erosionVtable))rememberErosionRequest(a[0],a[1]);
   }catch(_){}
   // UHT may copy payloads to its stack. Match the innermost route/service,
   // rather than pointer identity, so native delivery is never replayed.
   const stack=active.get(this.threadId)||[];
   for(let i=stack.length-1;i>=0;i--)if(stack[i].spec===spec&&stack[i].self.equals(a[0])){
    stack[i].delivered=true;break;
   }
  }}));
  LauncherEventRouter.register(specs.map(s=>[s.vtable,s.entry]),{
   onEnter(a){
    this.sessionCall=null;
    try{
     if(a[0].isNull()||a[1].isNull())return;
     const spec=byEntry.get(a[0].readPointer().toString()+':'+a[1].add(0xd8).readPointer().toString());
     if(!spec||(!spec.noArgs&&a[2].isNull())||!local(a[0],spec.vtable)||!spec.check(a[2]))return;
     const call={spec,self:a[0],payload:a[2],delivered:false};this.sessionCall=call;
     const stack=active.get(this.threadId)||[];stack.push(call);active.set(this.threadId,stack);
    }catch(error){fail('capture',error);}
   },
   onLeave(){
    const call=this.sessionCall;if(!call)return;
    try{
     if(!call.delivered&&local(call.self,call.spec.vtable)&&call.spec.check(call.payload)){
      if(call.spec.noArgs)call.spec.apply(call.self);
      else if(call.spec.kind==='split24int')call.spec.apply(call.self,call.payload,call.payload.add(24).readS32());
      else if(call.spec.kind==='split16struct')call.spec.apply(call.self,call.payload,call.payload.add(16));
      else call.spec.apply(call.self,call.payload);
      send({event:'native_session_reply_delivered',procedure:call.spec.procedure,phase:call.spec.name});
     }
     if(call.spec.name==='erosion_entrance'&&local(call.self,erosionVtable)&&erosionEntrance(call.payload))
      rememberErosionResult(call.self,call.payload);
    }catch(error){fail('delivery',error,call.spec.procedure);}
    finally{
     const stack=active.get(this.threadId)||[],index=stack.lastIndexOf(call);
     if(index>=0)stack.splice(index,1);
     if(!stack.length)active.delete(this.threadId);
    }
   }
  });
  // Target 1444f7470 requests this only for NM_DedicatedServer (2).
  // Wait for the existing owned component/session tick in Standalone (0).
  // No quest flags, calendar, availability return values or rewards are edited.
  listeners.push(Interceptor.attach(base.add(0x4549260),{
   onEnter(a){this.invasionComponent=a[0];},
   onLeave(){
    refreshErosion(this.invasionComponent);
    const now=Date.now();if(now<invasionRetryAt||now<invasionCheckAt)return;
    invasionCheckAt=now+1000;
    try{
     const component=this.invasionComponent;
     if(!component||!live(component)||!component.readPointer().add(0x6c0).readPointer().equals(base.add(0x45675c0)))return;
     const pc=component.add(0x98).readPointer();
     if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return;
     const account=accountOf(component);
     if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid||![0,4].includes(account.add(0x36c).readU8()))return;
     const session=sessionOf(component);
     if(session.isNull()||session.add(0x38).readPointer().isNull())return;
     const cache=account.add(0x4a0).readPointer();
     if(cache.isNull()||!array(cache.add(0x38),64))return;
     const expires=BigInt(cache.add(0x30).readS64().toString());
     const nowTicks=BigInt(now)*10000n+621355968000000000n;
     if(cache.add(0x40).readS32()>0&&expires>nowTicks)return;
     const service=invasionServiceOf(component);
     if(!live(service)||!service.readPointer().equals(invasionVtable)||!service.add(0x20).readPointer().equals(component)||service.add(0x38).readU8()!==1)return;
     if(now-(invasionRequests.get(service.toString())||0)<15000)return;
     const reason=cache.add(0x40).readS32()===0?'initial':'rotation_expired';
     rememberInvasionRequest(service);
     requestInvasion(service);
     send({event:'native_invasion_entrance_requested',reason});
    }catch(error){
     invasionRetryAt=now+5000;
     if(now>=invasionErrorAt){invasionErrorAt=now+30000;fail('invasion_refresh',error,1323);}
    }
   }
  }));
 }catch(error){
  for(const listener of listeners)try{listener.detach();}catch(_){}
  throw error;
 }
 installTimeTrialLifecycle();
 send({event:'native_session_bridge_ready',scope:'instance-completion-activity-vessel-erosion',procedures:[...new Set(specs.map(s=>s.procedure))]});
})();
