// 773919 / 59784 target. Resume the original vessel-completion callback
// after its run/mission receipt is committed; never synthesize mission success.
(() => {
 'use strict';
 if(Process.platform!=='windows'||Process.arch!=='x64')throw Error('Unsupported vessel bridge platform');
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.vesselBridgeVerified!==true)
  throw Error('773919 vessel signatures were not verified before hooks');
 const b=Process.mainModule.base,zero=ptr(0),pending=new Map();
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
 const native=(r,type,args)=>new NativeFunction(b.add(r),type,args);
 const worldOf=native(0x6f9bf40,'pointer',['pointer']),netMode=native(0x6fb7b60,'int',['pointer']);
 const releaseArray=native(0x11474a0,'void',['pointer']);
 const finish=native(0x43fa330,'void',['pointer','pointer']);
 const report=(event,v={})=>send({event,...v});
 function actor(index,serial){
  if(index<0||index>=b.add(0xba14d14).readS32()||!serial)return null;
  const chunks=b.add(0xba14d00).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const e=chunk.add((index&65535)*24);
  if(e.add(16).readU32()!==serial||(e.add(8).readU32()&0x30200000))return null;
  const p=e.readPointer();return p.isNull()?null:p;
 }
 function shared(mission){
  if(netMode(mission)!==2||typeof LauncherMultiplayerRoom==='undefined'||!LauncherMultiplayerRoom||
     !LauncherMultiplayerRoom.authority(worldOf(mission)))return null;
  return LauncherMultiplayerRoom.status().room;
 }
 function request(e){const v={receipt:e.receipt,account_uid:LAUNCH.account_uid,remain_seconds:e.remain};
  if(e.room){v.room=e.room;v.players=e.players;}report('native_vessel_completion_requested',v);}
 function current(e){
  const owner=actor(e.index,e.serial);if(owner===null)return false;
  const mission=owner.add(0x98).readPointer();
  return !mission.isNull()&&(e.room?shared(mission)===e.room:netMode(mission)===0)&&worldOf(mission).equals(e.world);
 }
 let original;
 const replacement=new NativeCallback((self,accounts,remain,delegate)=>{
  let handled=false;
  try{
   if(delegate.isNull()||!delegate.readPointer().equals(b.add(0x43fa330))||
      !delegate.add(16).readPointer().isNull()||!delegate.add(32).readPointer().equals(b.add(0xa33f938)))return original(self,accounts,remain,delegate);
   const index=delegate.add(40).readS32(),serial=delegate.add(44).readU32(),owner=actor(index,serial);
   if(owner===null)return original(self,accounts,remain,delegate);
   const mission=owner.add(0x98).readPointer();
   if(mission.isNull())return original(self,accounts,remain,delegate);
   const room=shared(mission);if(netMode(mission)!==0&&!room)return original(self,accounts,remain,delegate);
   if(room){const backend=self.add(0x188).readPointer(),connection=backend.isNull()?zero:backend.add(0x30).readPointer();
    if(!connection.isNull()&&!connection.add(0x38).readPointer().isNull())return original(self,accounts,remain,delegate);}
   const world=worldOf(mission),n=accounts.add(8).readS32(),data=accounts.readPointer(),players=[];
   if(world.isNull()||n<1||n>(room?4:1)||data.isNull()||remain<0||remain>86400)return original(self,accounts,remain,delegate);
   for(let i=0;i<n;i++){const uid=data.add(i*8).readS64().toString();
    if(players.includes(uid)||(room?!LauncherMultiplayerRoom.owns(uid):uid!==LAUNCH.account_uid))return original(self,accounts,remain,delegate);
    players.push(uid);}
   const receipt=[LAUNCH.run_id,'vessel',index,serial,world.toString()].join(':');
   handled=true;
   // Match ownership cleanup at the tail of 144567fa0 exactly once.
   releaseArray(accounts);
   const storage=delegate.add(32),destroy=new NativeFunction(storage.readPointer().add(16).readPointer(),'void',['pointer']);destroy(storage);
   if(!pending.has(receipt)){
    const e={index,serial,world,remain,receipt,room,players,last:Date.now(),attempts:1,retry:true};pending.set(receipt,e);
    schedule(e,e.last+1000);request(e);
   }
  }catch(err){report('native_vessel_completion_error',{phase:'capture',error:String(err)});if(!handled)return original(self,accounts,remain,delegate);}
 },'void',['pointer','pointer','int','pointer']);
 original=new NativeFunction(Interceptor.replaceFast(b.add(0x46123a0),replacement),'void',['pointer','pointer','int','pointer']);
 function validResult(result){
  if(!result||!Array.isArray(result.Tids)||!result.Tids.length||result.Tids.length>16||
     result.Tids.some(v=>!v||!Number.isInteger(v.Id)||v.Id<=0||v.Id>2147483647))return false;
  const p=result.PeriodReward,int=n=>Number.isInteger(n)&&n>=0&&n<=2147483647;
  return !!p&&!!p.PoolDataTid&&int(p.PoolDataTid.Id)&&int(p.RewardedCount)&&
   Array.isArray(p.Acquires)&&p.Acquires.length<=256&&p.Acquires.every(v=>v&&v.ItemInfo&&
    Number.isInteger(v.ItemInfo.Type)&&v.ItemInfo.Type>=0&&v.ItemInfo.Type<=255&&
    int(v.ItemInfo.TemplateId)&&int(v.Count));
 }
 function receive(){recv('vessel-completion',m=>{
  try{
   const p=m.payload,e=pending.get(p.receipt);if(!e||e.applied||p.account_uid!==LAUNCH.account_uid)return;
   if(e.room&&p.room!==e.room)return;
   if(p.ok&&e.room&&(!Array.isArray(p.members)||p.members.length!==e.players.length||
      p.members.some((v,i)=>v.account_uid!==e.players[i])))throw Error('Vessel callback participant mismatch');
   if(p.ok&&!e.committed){
    const results=e.room?p.members:[{account_uid:LAUNCH.account_uid,result:p.result}];
    if(!results.every(v=>validResult(v.result)))throw Error('Invalid vessel offer');
    e.committed=true;e.results=results;enqueue(e);
   }
   else if(!p.ok&&!e.committed){e.retry=!!p.retry;e.last=Date.now();
    schedule(e,e.last+Math.min(1000,e.retry?retryDelay(e):1000));}
  }catch(err){report('native_vessel_completion_error',{phase:'response',error:String(err)});}
  finally{receive();}
 });}receive();
 function buffer(size,keep){const p=Memory.alloc(size);p.writeByteArray(new Uint8Array(size));keep.push(p);return p;}
 function array(header,data,n){header.writePointer(data);header.add(8).writeS32(n);header.add(12).writeS32(n);}
 const tick={onLeave(){
  if(!readyHead&&!scheduled.length)return;
  const now=Date.now(),deadline=now+2;
  for(let checked=0;checked<64&&(checked===0||Date.now()<deadline);checked++){
   const e=take(now);if(e===null)break;
   try{
    if(!current(e)){pending.delete(e.receipt);continue;}
    if(e.applied)continue;
    if(!e.committed){
     if(e.retry&&now-e.last>=retryDelay(e)){e.last=now;e.attempts++;request(e);}
     continue;
    }
    if(e.callbackDone)continue;
    // NativePointer fields do not keep their allocations alive. Retain every
    // nested array until the synchronous native callback has copied it.
    const keep=[],weak=buffer(12,keep),result=buffer(16,keep),rows=buffer(48*e.results.length,keep);
    weak.writeS32(e.index);weak.add(4).writeU32(e.serial);weak.add(8).writeS32(e.remain);
    e.results.forEach((member,index)=>{
    const values=member.result.Tids,period=member.result.PeriodReward;
    if(!Array.isArray(values)||!values.length||values.length>16||values.some(v=>!Number.isInteger(v.Id)||v.Id<=0))throw Error('Invalid vessel offer');
    if(period.Acquires.length>256)throw Error('Invalid vessel period reward');
    const row=rows.add(index*48),tids=buffer(4*values.length,keep);
    row.writeS64(int64(member.account_uid));row.add(8).writeS32(period.PoolDataTid.Id);row.add(12).writeS32(period.RewardedCount);
    const acq=period.Acquires.length?buffer(period.Acquires.length*12,keep):zero;
    period.Acquires.forEach((v,i)=>{const p=acq.add(i*12);p.writeU8(v.ItemInfo.Type);p.add(4).writeS32(v.ItemInfo.TemplateId);p.add(8).writeS32(v.Count);});
    array(row.add(16),acq,period.Acquires.length);
    values.forEach((v,i)=>tids.add(i*4).writeS32(v.Id));array(row.add(32),tids,values.length);
    });
    array(result,rows,e.results.length);
    // Allocation/packing failure is retryable; once native code is entered,
    // never replay a potentially partially consumed completion callback.
    e.callbackDone=true;
    try{finish(weak,result);e.applied=true;report('native_vessel_completion_applied',{receipt:e.receipt,members:e.players});}
    finally{keep.length=0;}
   }catch(err){report('native_vessel_completion_error',{phase:'callback',error:String(err)});}
   finally{
    // The callback consumes these rows once. Keep only its lifecycle/dedupe key.
    if(e.callbackDone)e.results=null;
    if(pending.get(e.receipt)===e&&!e.queued){const at=Date.now();
     schedule(e,e.retry&&!e.committed?Math.min(at+1000,e.last+retryDelay(e)):at+1000);}
   }
  }
 }};
 Interceptor.attach(b.add(0x4549260),tick);
 report('native_vessel_bridge_ready',{scope:'owned-vessel-completion-only'});
})();
