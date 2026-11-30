// Resume only an original mission-success callback discarded by the absent
// backend. SQL commits first; the original callback emits normal quest events.
// Build a601a30d: 1442c7810 -> 144563ca0 -> 1442cf5f0 -> 1442c7b70.
// Original 56-byte member rows and actor timer +0x628 are unchanged.
(() => {
 'use strict';
 const image=Process.mainModule.base;
 const finish=new NativeFunction(image.add(0x42c7b70),'void',['pointer','pointer']);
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
 const worldOf=new NativeFunction(image.add(0x6ea0730),'pointer',['pointer']);
 const netMode=new NativeFunction(image.add(0x6ebc350),'int',['pointer']);
 function sharedRoom(owner){
  if(typeof LauncherMultiplayerRoom==='undefined'||!LauncherMultiplayerRoom||netMode(owner)!==2)return null;
  return LauncherMultiplayerRoom.authority(worldOf(owner))?LauncherMultiplayerRoom.status().room:null;
 }
 function actor(index,serial){
  if(!Number.isInteger(index)||index<0||index>=image.add(0xb89c294).readS32()||!serial)return null;
  const chunks=image.add(0xb89c280).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();if(chunk.isNull())return null;
  const entry=chunk.add((index&65535)*24);
  if(entry.add(16).readU32()!==serial||(entry.add(8).readU32()&0x30200000))return null;
  const value=entry.readPointer();return value.isNull()?null:value;
 }
 Interceptor.attach(image.add(0x4563ca0),{onEnter(a){try{
  const backend=a[0].add(0x188).readPointer();if(backend.isNull()||!backend.add(0x30).readPointer().isNull())return;
  const d=a[2];
  if(!d.readPointer().equals(image.add(0x42cf5f0))||!d.add(16).readPointer().isNull()||
     !d.add(32).readPointer().equals(image.add(0x90acd10)))return;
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
 const tick={onLeave(){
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
 Interceptor.attach(image.add(0x449d540),tick);
})();
