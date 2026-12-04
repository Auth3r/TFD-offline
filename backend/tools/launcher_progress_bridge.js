// Deliver committed character snapshots to the matching account component.
// Every listen-host member has a separate queue; guests update their own cache.
(() => {
 'use strict';
 const image=Process.mainModule.base;
 const accountOf=new NativeFunction(image.add(0x44c0f20),'pointer',['pointer']);
 const applyCharacters=new NativeFunction(image.add(0x44bc940),'void',['pointer','pointer']);
 const netMode=new NativeFunction(image.add(0x6ebefd0),'int',['pointer']);
 const rowBuffer=Memory.alloc(48),arrayBuffer=Memory.alloc(16);
 arrayBuffer.writePointer(rowBuffer);arrayBuffer.add(8).writeS32(1);arrayBuffer.add(12).writeS32(1);
 const lanes=new Map();let currentRoom=null,nextToken=0;
 let localComponent=null;
 function objectEntry(index){
  if(index<0||index>=image.add(0xb8a1394).readS32())return null;
  const chunks=image.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();return chunk.isNull()?null:chunk.add((index&65535)*24);
 }
 function rememberLocalComponent(self,thread){
  localComponent=null;
  const index=self.add(12).readS32(),entry=objectEntry(index);
  if(entry===null||!entry.readPointer().equals(self)||(entry.add(8).readU32()&0x30200000))return;
  const serial=entry.add(16).readU32();
  // Reuse an already assigned UObject serial; this observer never allocates one.
  if(serial)localComponent={index,serial,thread};
 }
 function currentLocalComponent(thread){
  const weak=localComponent;if(!weak||weak.thread!==thread)return null;
  const entry=objectEntry(weak.index);
  if(entry===null||entry.add(16).readU32()!==weak.serial||(entry.add(8).readU32()&0x30200000))return null;
  const self=entry.readPointer();if(self.isNull()||(self.add(8).readU32()&0x30))return null;
  if(!self.readPointer().add(0x6c0).readPointer().equals(image.add(0x44bc930)))return null;
  const pc=self.add(0x98).readPointer();
  if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const account=accountOf(self);
  if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  let equipment=account.add(0x318).readPointer();if(equipment.isNull())equipment=account.add(0x310).readPointer();
  return !equipment.isNull()&&!(equipment.add(8).readU32()&0x60000000)?self:null;
 }
 function roomNow(){return typeof LauncherMultiplayerRoom!=='undefined'&&LauncherMultiplayerRoom?LauncherMultiplayerRoom.status().room:null;}
 function allowed(uid,room){return !!room&&room===roomNow()&&LauncherMultiplayerRoom.owns(uid);}
 function emit(lane,event,fields={}){
  if(lane.uid===LAUNCH.account_uid)send({event,account_uid:lane.uid,...fields});
  else if(event.endsWith('_error'))send({event:'native_multiplayer_owned_error',session:LAUNCH.multiplayer.native_session,
   room:lane.room,account_uid:lane.uid,phase:'progress'});
 }
 function laneFor(uid){
  const room=roomNow();if(room!==currentRoom){lanes.clear();currentRoom=room;}
  if(uid!==LAUNCH.account_uid&&!allowed(uid,room))return null;
  if(!lanes.has(uid)){if(lanes.size>=4)return null;lanes.set(uid,{uid,room,key:null,retryAt:0,errorAt:0,token:0,pending:new Map(),applied:new Map(),selected:null,nextPoll:0});}
  return lanes.get(uid);
 }
 function unavailable(lane){if(lane.uid===LAUNCH.account_uid)localComponent=null;if(lane.key!==null){lane.key=null;lane.applied.clear();emit(lane,'native_character_progress_unavailable');}}
 function recover(lane,error){
  // A loading-screen pointer/native-cache failure is transient. Do not disable
  // this account's experience lane for the remainder of the process. Reload
  // its committed snapshot after a bounded delay; SQL remains authoritative.
  unavailable(lane);lane.pending.clear();lane.retryAt=Date.now()+1000;
  if(Date.now()>=lane.errorAt){
   lane.errorAt=Date.now()+30000;
   emit(lane,'native_character_progress_error',{error:String(error),retry_after_ms:1000});
  }
 }
 function integer(value,low,high){return Number.isInteger(value)&&value>=low&&value<=high;}
 function request(lane){
  if(lane.uid===LAUNCH.account_uid){if(lane.selected)emit(lane,'native_character_progress_ready',lane.selected);return;}
  lane.token=++nextToken;
  send({event:'native_multiplayer_owned_query',session:LAUNCH.multiplayer.native_session,room:lane.room,
   account_uid:lane.uid,kind:'progress',sync_token:lane.token});
 }
 function receive(){recv('character-progress',message=>{
  let lane=null;
  try{
   const p=message.payload;if(!p||typeof p.account_uid!=='string')return;
   lane=laneFor(p.account_uid);if(lane===null)return;
   if(lane.uid!==LAUNCH.account_uid){
    if(p.room!==lane.room||!allowed(lane.uid,lane.room))return;
    if(p.changed){request(lane);return;}
    if(p.sync_token!==lane.token)return;
   }
   lane.nextPoll=0;
   if(!Array.isArray(p.characters)||p.characters.length>64)throw Error('Snapshot bounds mismatch');
   for(const s of p.characters){
    if(!/^[1-9][0-9]{0,18}$/.test(s.uid)||BigInt(s.uid)>9223372036854775807n||
       !/^[0-9]{1,19}$/.test(s.exp)||BigInt(s.exp)>9223372036854775807n||
       !integer(s.tid,1,2147483647)||!integer(s.level,1,40)||!integer(s.max,s.level,40)||
       !integer(s.reset,0,2147483647)||!integer(s.revision,0,Number.MAX_SAFE_INTEGER))throw Error('Invalid character snapshot');
   }
   // Validate the complete batch before accepting any character.
   for(const s of p.characters){
    const old=lane.pending.get(s.uid);if(!old||s.revision>=old.revision)lane.pending.set(s.uid,s);
   }
  }catch(e){if(lane)recover(lane,e);}
  finally{receive();}
 });}receive();
 Interceptor.attach(image.add(0x449e690),{onEnter(args){this.self=args[0];},onLeave(){
  let lane=null;
  try{
   const self=this.self,uid=LAUNCH.multiplayer?self.add(0xf0).readS64().toString():LAUNCH.account_uid;
   lane=laneFor(uid);if(lane===null||Date.now()<lane.retryAt)return;
   // Incoming committed snapshots bypass the idle poll window on the next tick.
   const now=Date.now();
   if(lane.key!==null&&lane.selected&&!lane.pending.has(lane.selected.uid)&&now<lane.nextPoll)return;
   lane.nextPoll=now+100;
   if((self.add(8).readU32()&0x30)||!self.readPointer().add(0x6c0).readPointer().equals(image.add(0x44bc930))){unavailable(lane);return;}
   const state=self.add(0x98).readPointer();if(state.isNull()){unavailable(lane);return;}
   const role=state.add(0x108).readU8(),mode=netMode(state);
   if(!((role===3&&(mode===0||mode===2))||(role===2&&mode===3&&uid===LAUNCH.account_uid))||
      (mode!==0&&!allowed(uid,lane.room))){unavailable(lane);return;}
   const account=accountOf(self);if(account.isNull()||account.add(0x28).readS64().toString()!==uid){unavailable(lane);return;}
   if(!LAUNCH.multiplayer&&uid===LAUNCH.account_uid)try{rememberLocalComponent(self,this.threadId);}
   catch(e){localComponent=null;send({event:'native_weapon_experience_observation_failed',phase:'component',error:String(e)});}
   const owned=account.add(0x2e0).readPointer();if(owned.isNull()){unavailable(lane);return;}
   const character=owned.add(0x30).readS64().toString(),tid=owned.add(0x38).readS32();
   if(character==='0'||owned.add(0x78).readS32()<1){unavailable(lane);return;}
   const key=self.toString()+':'+character;
   if(key!==lane.key){lane.key=key;lane.applied.clear();lane.selected={uid:character,tid};request(lane);}
   const s=lane.pending.get(character);if(!s)return;
   if(s.tid!==tid)throw Error('Owned character template mismatch');
   if(s.revision<(lane.applied.get(character)??-1)){lane.pending.delete(character);return;}
   // A replayed snapshot needs no second native broadcast if the owned cache
   // already has every committed field. A rebuilt cache still gets repaired.
   if(s.revision===lane.applied.get(character)&&owned.add(0x78).readS32()===s.level&&
      owned.add(0x80).readS64().toString()===s.exp&&owned.add(0xac).readS32()===s.max&&
      owned.add(0xa8).readS32()===s.reset){lane.pending.delete(character);return;}
   rowBuffer.writeByteArray(new Uint8Array(48));rowBuffer.writeS64(int64(s.uid));
   rowBuffer.add(8).writeS32(s.tid);rowBuffer.add(16).writeS64(int64(s.exp));
   rowBuffer.add(24).writeS32(s.level);rowBuffer.add(28).writeS32(s.max);rowBuffer.add(32).writeS32(s.reset);
   applyCharacters(self,arrayBuffer);
   if(owned.add(0x78).readS32()!==s.level||owned.add(0x80).readS64().toString()!==s.exp||
      owned.add(0xac).readS32()!==s.max||owned.add(0xa8).readS32()!==s.reset)throw Error('Native character refresh did not match committed snapshot');
   lane.pending.delete(character);lane.applied.set(character,s.revision);
   emit(lane,'native_character_progress_applied',{uid:character,tid,revision:s.revision,level:s.level,exp:s.exp,max:s.max,reset:s.reset});
  }catch(e){if(lane)recover(lane,e);}
 }});

 // 1102 is the committed weapon-EXP event, distinct from inventory 150.
 // DedicatedServerService can lack its recipient in standalone. Complete only
 // that missed original callback, on the same game thread and object generation.
 if(!LAUNCH.multiplayer&&typeof LauncherEntrySignatures!=='undefined'&&
    LauncherEntrySignatures.weaponExperienceVerified===true){
  const frames=new Map(),applyWeaponExperience=new NativeFunction(image.add(0x44c3300),'void',['pointer','pointer']);
  function validExperience(p){
   if(p.isNull()||p.add(8).readS64().toString()!==LAUNCH.account_uid||![0,1].includes(p.readS32()))return false;
   const n=p.add(24).readS32(),data=p.add(16).readPointer();
   // A read budget only limits this observer. An unknown batch is left to the
   // original native callback; it never rejects a reward or closes the game.
   if(n<0||n>4096||(n>0&&data.isNull()))return false;
   for(let i=0;i<n;i++){
    const row=data.add(i*56),level=row.add(40).readS32();
    if(row.readS32()<=0||level<1||level>40||row.add(8).readS64().compare(int64(0))<0||
       row.add(16).readS64().compare(int64(0))<0||row.add(48).readS64().compare(int64(0))<0)return false;
   }
   return true;
  }
  Interceptor.attach(image.add(0x44c3300),{onEnter(a){
   const stack=frames.get(this.threadId)||[];
   for(let i=stack.length-1;i>=0;i--)if(stack[i].component.equals(a[0])&&stack[i].payload.equals(a[1])){stack[i].delivered=true;break;}
  }});
  Interceptor.attach(image.add(0x4561c90),{
   onEnter(a){
    this.weaponExperience=null;
    try{
     const component=currentLocalComponent(this.threadId);
     if(component===null||!validExperience(a[1]))return;
     const frame={component,payload:a[1],delivered:false};this.weaponExperience=frame;
     const stack=frames.get(this.threadId)||[];stack.push(frame);frames.set(this.threadId,stack);
    }catch(e){send({event:'native_weapon_experience_observation_failed',phase:'capture',error:String(e)});}
   },
   onLeave(){
    const frame=this.weaponExperience;if(!frame)return;
    const stack=frames.get(this.threadId)||[];stack.splice(stack.lastIndexOf(frame),1);if(!stack.length)frames.delete(this.threadId);
    try{
     const component=currentLocalComponent(this.threadId);
     if(frame.delivered||component===null||!component.equals(frame.component)||!validExperience(frame.payload))return;
     applyWeaponExperience(component,frame.payload);
     send({event:'native_weapon_experience_callback_invoked',account_uid:LAUNCH.account_uid});
    }catch(e){send({event:'native_weapon_experience_observation_failed',phase:'delivery',error:String(e)});}
   }
  });
 }
})();

// A successful daily replacement registers its completion delegate first.
// Reuse the original type-5 quest fetch to apply the server's complete state;
// only native quest consumption may complete that delegate and refresh the UI.
(() => {
 'use strict';
 if(LAUNCH.multiplayer||typeof LauncherEntrySignatures==='undefined'||
    LauncherEntrySignatures.dailyChallengeRefreshVerified!==true)return;
 const base=Process.mainModule.base,questVtable=base.add(0x9b4d4c0),privateQuestVtable=base.add(0x9b841e0);
 const componentOf=new NativeFunction(base.add(0x455cda0),'pointer',['pointer']);
 const controllerOf=new NativeFunction(base.add(0x455cea0),'pointer',['pointer']);
 const accountOf=new NativeFunction(base.add(0x44c0f20),'pointer',['pointer']);
 const netMode=new NativeFunction(base.add(0x6ebefd0),'int',['pointer']);
 const questServiceOf=new NativeFunction(base.add(0x3d000b0),'pointer',['pointer']);
 const fetchQuests=new NativeFunction(base.add(0x4527920),'void',['pointer','pointer','uint8']);
 // Keep the element in the same retained allocation as its TArray header.
 // A native pointer in the header does not retain a separate Frida allocation.
 const types=Memory.alloc(17);types.writePointer(types.add(16));types.add(16).writeU8(5);
 types.add(8).writeS32(1);types.add(12).writeS32(1);
 const requests=new Map();let beginUiRefresh=null;
 function entry(index){
  if(index<0||index>=base.add(0xb8a1394).readS32())return null;
  const chunks=base.add(0xb8a1380).readPointer();if(chunks.isNull())return null;
  const chunk=chunks.add((index>>>16)*8).readPointer();return chunk.isNull()?null:chunk.add((index&65535)*24);
 }
 function identity(self){
  const index=self.add(12).readS32(),e=entry(index);
  if(e===null||!e.readPointer().equals(self)||(e.add(8).readU32()&0x30200000))return null;
  return {index,serial:e.add(16).readU32()};
 }
 function key(weak){return weak.index+':'+weak.serial;}
 function same(self,weak){
  const current=identity(self);return current!==null&&current.index===weak.index&&current.serial===weak.serial&&weak.serial!==0;
 }
 function local(self){
  if(self.isNull()||(self.add(8).readU32()&0x30)||!self.readPointer().equals(questVtable))return false;
  const pc=controllerOf(self);if(pc.isNull()||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const component=componentOf(self);if(component.isNull())return false;
  const account=accountOf(component);return !account.isNull()&&account.add(0x28).readS64().toString()===LAUNCH.account_uid;
 }
 function report(phase,e){send({event:'native_daily_refresh_observation_failed',phase,error:String(e)});}
 Interceptor.attach(base.add(0x4493850),{
  onEnter(a){
   this.dailyRequest=null;
   try{
    if(a[1].isNull()||!local(a[0]))return;
    const tid=a[1].readS32(),weak=identity(a[0]);if(tid<=0||weak===null)return;
    this.dailyRequest={self:a[0],tid,weak};
   }catch(e){report('request',e);}
  },
  onLeave(){
   const request=this.dailyRequest;if(!request)return;
   try{
    const weak=identity(request.self);
    if(!local(request.self)||weak===null||weak.index!==request.weak.index||!weak.serial||
       (request.weak.serial&&request.weak.serial!==weak.serial))return;
    // Match each issued template independently while requests are in flight.
    for(const [oldKey,old] of requests){
     const oldEntry=entry(old.weak.index);
     if(oldEntry===null||oldEntry.add(16).readU32()!==old.weak.serial||
        (oldEntry.add(8).readU32()&0x30200000))requests.delete(oldKey);
    }
    const group=requests.get(key(weak))||{weak,byTid:new Map()};
    group.byTid.set(request.tid,{thread:this.threadId});requests.set(key(weak),group);
   }catch(e){report('request-return',e);}
  }
 });
 Interceptor.attach(base.add(0x4493c40),{
  onEnter(a){
   this.dailyRefresh=null;
   try{
    if(a[1].isNull()||!local(a[0]))return;
    const weak=identity(a[0]);if(weak===null||!weak.serial)return;
    const group=requests.get(key(weak)),before=a[1].readS32(),after=a[1].add(8).readS32();
    const request=group&&group.byTid.get(before);
    if(!request||request.thread!==this.threadId||after<=0||after===before)return;
    group.byTid.delete(before);if(!group.byTid.size)requests.delete(key(weak));
    this.dailyRefresh={self:a[0],weak,before,after};
   }catch(e){report('acknowledgement',e);}
  },
  onLeave(){
   const refresh=this.dailyRefresh;if(!refresh)return;
   try{
    if(!same(refresh.self,refresh.weak)||!local(refresh.self))return;
    const component=componentOf(refresh.self),quest=questServiceOf(component);
    if(quest.isNull()||(quest.add(8).readU32()&0x30)||!quest.readPointer().equals(privateQuestVtable))return;
    if(beginUiRefresh)beginUiRefresh(refresh,quest,this.threadId);
    fetchQuests(quest,types,0);
    send({event:'native_daily_refresh_quest_fetch_invoked',account_uid:LAUNCH.account_uid,
          before_quest_id:refresh.before,after_quest_id:refresh.after});
   }catch(e){report('refetch',e);}
  }
 });

 if(LauncherEntrySignatures.dailyChallengeUiVerified!==true)return;
 const applyQuests=new NativeFunction(base.add(0x4529430),'void',['pointer','pointer']);
 const questReady=new NativeFunction(base.add(0x452a090),'void',['pointer']);
 const resolveRow=new NativeFunction(base.add(0x3da35d0),'pointer',['pointer','pointer']);
 const playerOf=new NativeFunction(base.add(0x4ad1a20),'pointer',['pointer']);
 const completed=new NativeFunction(base.add(0x48ba2c0),'uint8',['pointer']);
 const questCompleted=new NativeFunction(base.add(0x41289b0),'uint8',['pointer','int']);
 const questUnclaimed=new NativeFunction(base.add(0x4128a60),'uint8',['pointer','int']);
 const questStarted=new NativeFunction(base.add(0x4128bd0),'uint8',['pointer','int']);
 const paramCount=new NativeFunction(base.add(0x4128c40),'int',['pointer','int','int']);
 const paramComplete=new NativeFunction(base.add(0x4128df0),'uint8',['pointer','int','int']);
 const shortcutOf=new NativeFunction(base.add(0x4ac3930),'pointer',['pointer','int']);
 const updateShortcut=new NativeFunction(base.add(0x4828d20),'void',['pointer']);
 const refreshes=new Map(),cacheFrames=new Map(),readyFrames=new Map();
 function alive(p){return !p.isNull()&&(p.add(8).readU32()&0x60000030)===0;}
 function ownedQuest(self){
  if(!alive(self)||!self.readPointer().equals(privateQuestVtable))return null;
  const pc=controllerOf(self);if(!alive(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const component=componentOf(self);if(!alive(component))return null;
  const account=accountOf(component);
  return alive(account)&&account.add(0x28).readS64().toString()===LAUNCH.account_uid?account:null;
 }
 function pending(self,thread){
  const weak=identity(self);if(weak===null||!weak.serial)return null;
  const refresh=refreshes.get(key(weak));
  if(!refresh||refresh.thread!==thread||!same(self,refresh.questWeak)||
     ownedQuest(self)===null||refresh.replacements.some(r=>!same(r.self,r.weak)||!local(r.self)||
       !componentOf(self).equals(componentOf(r.self))))return null;
  return refresh;
 }
 beginUiRefresh=(refresh,quest,thread)=>{
  const weak=identity(quest);if(weak===null||!weak.serial||ownedQuest(quest)===null)return;
  // One outstanding native refetch per live service; retire invalid generations.
  for(const [oldKey,old] of refreshes)if(!same(old.quest,old.questWeak))refreshes.delete(oldKey);
  const previous=pending(quest,thread),replacements=previous?previous.replacements:[];
  replacements.push(refresh);
  refreshes.set(key(weak),{quest,questWeak:weak,thread,replacements,applied:false});
 };
 function selection(payload,refresh){
  if(payload.isNull()||payload.add(8).readS32()!==1)return null;
  const types=payload.readPointer();if(types.isNull()||types.readU8()!==5)return null;
  const daily=payload.add(0x30).readS32(),count=payload.add(0x38).readU8();
  const rows=payload.add(0x40).readPointer(),n=payload.add(0x48).readS32();
  // Bounds are an observation budget, never a rejection of native quest data.
  if(daily<=0||n<=0||n>4096||rows.isNull())return null;
  const ids=[];for(let i=0;i<n;i++)ids.push(rows.add(i*0x20+4).readS32());
  if(ids.some(tid=>tid<=0)||new Set(ids).size!==n||
     refresh.replacements.some(r=>!ids.includes(r.after)||ids.includes(r.before)))return null;
  const infos=payload.add(0x20).readPointer(),qn=payload.add(0x28).readS32(),quests=new Map();
  if(qn<0||qn>8192||(qn&&infos.isNull()))return null;
  for(let i=0;i<qn;i++){
   const q=infos.add(i*0x28),tid=q.readS32();if(!ids.includes(tid))continue;
   const state=q.add(0x18).readS32(),params=q.add(8).readPointer(),pn=q.add(0x10).readS32();
   if(quests.has(tid)||![0,1,2].includes(state)||pn<0||pn>4096||(pn&&params.isNull()))return null;
   const values=[];for(let j=0;j<pn;j++){
    const p=params.add(j*8),count=p.readS32(),complete=p.add(4).readU8();
    if(count<0||complete>1)return null;values.push({count,complete});
   }
   quests.set(tid,{state,params:values});
  }
  if(quests.size!==ids.length)return null;
  return {daily,count,ids,quests,before:refresh.replacements.map(r=>r.before)};
 }
 function cacheMatches(self,expected){
  const account=ownedQuest(self);if(account===null)return false;
  const data=account.add(0x400).readPointer();if(!alive(data))return false;
  if(data.add(0x1d8).readS32()!==expected.daily||data.add(0x1e0).readS32()!==expected.count||
     data.add(0x1f0).readS32()!==expected.ids.length)return false;
  const rows=data.add(0x1e8).readPointer();if(rows.isNull())return false;
  for(let i=0;i<expected.ids.length;i++){
   const row=resolveRow(self,rows.add(i*0x68+8));
   if(row.isNull()||row.add(8).readS32()!==expected.ids[i])return false;
  }
  for(const tid of expected.before)
   if(questStarted(data,tid)!==0||questUnclaimed(data,tid)!==0||questCompleted(data,tid)!==0)return false;
  for(const [tid,q] of expected.quests){
   const started=questStarted(data,tid)!==0,unclaimed=questUnclaimed(data,tid)!==0,complete=questCompleted(data,tid)!==0;
   if(started!==(q.state===0)||unclaimed!==(q.state===1)||complete!==(q.state===2))return false;
   // Native finished-quest caches retain IDs rather than parameter snapshots.
   // For ongoing quests, compare every committed parameter and completion bit.
   if(q.state===0)for(let i=0;i<q.params.length;i++)
    if(paramCount(data,tid,i)!==q.params[i].count||paramComplete(data,tid,i)!==q.params[i].complete)return false;
  }
  return true;
 }
 function push(frames,thread,frame){const stack=frames.get(thread)||[];stack.push(frame);frames.set(thread,stack);}
 function pop(frames,thread,frame){const stack=frames.get(thread)||[],i=stack.lastIndexOf(frame);if(i>=0)stack.splice(i,1);if(!stack.length)frames.delete(thread);}
 Interceptor.attach(base.add(0x4529430),{
  onEnter(a){
   this.dailyCache=null;
   try{
    const stack=cacheFrames.get(this.threadId)||[];
    for(let i=stack.length-1;i>=0;i--){
     const frame=stack[i];
     if(frame.self.equals(a[0])&&selection(a[1],frame.refresh)!==null){frame.delivered=true;this.dailyCache=frame;break;}
    }
   }catch(e){report('cache-observe',e);}
  },
  onLeave(){
   const frame=this.dailyCache;if(!frame)return;
   try{frame.refresh.applied=cacheMatches(frame.self,frame.expected);}
   catch(e){report('cache-readback',e);}
  }
 });
 Interceptor.attach(base.add(0x4528bc0),{
  onEnter(a){
   this.dailyCache=null;
   try{
    const refresh=pending(a[0],this.threadId);if(refresh===null)return;
    const expected=selection(a[1],refresh);if(expected===null)return;
    const frame={self:a[0],payload:a[1],refresh,expected,delivered:false};
    this.dailyCache=frame;push(cacheFrames,this.threadId,frame);
   }catch(e){report('cache-capture',e);}
  },
  onLeave(){
   const frame=this.dailyCache;if(!frame)return;
   try{
    if(pending(frame.self,this.threadId)!==frame.refresh||selection(frame.payload,frame.refresh)===null)return;
    // Standalone can omit the compressed client RPC implementation. Reuse its
    // original uncompressed input, only while the native wrapper still owns it.
    const fallback=!frame.delivered;if(fallback)applyQuests(frame.self,frame.payload);
    frame.refresh.applied=cacheMatches(frame.self,frame.expected);
    if(frame.refresh.applied)frame.refresh.expected=frame.expected;
    send({event:'native_daily_refresh_cache_observed',replacements:frame.refresh.replacements.map(r=>({before:r.before,after:r.after})),implementation_invoked:frame.delivered,
          fallback_invoked:fallback,cache_matched:frame.refresh.applied});
   }catch(e){report('cache-delivery',e);}
   finally{pop(cacheFrames,this.threadId,frame);}
  }
 });
 Interceptor.attach(base.add(0x452a090),{onEnter(a){
  const stack=readyFrames.get(this.threadId)||[];
  for(let i=stack.length-1;i>=0;i--)if(stack[i].self.equals(a[0])){stack[i].delivered=true;break;}
 }});
 Interceptor.attach(base.add(0x4529f90),{
  onEnter(a){
   this.dailyReady=null;
   try{
    const refresh=pending(a[0],this.threadId);
    if(refresh===null||!refresh.applied||!cacheMatches(a[0],refresh.expected))return;
    const frame={self:a[0],refresh,delivered:false};this.dailyReady=frame;push(readyFrames,this.threadId,frame);
   }catch(e){report('ready-capture',e);}
  },
  onLeave(){
   const frame=this.dailyReady;if(!frame)return;
   try{
    if(pending(frame.self,this.threadId)!==frame.refresh||!frame.refresh.applied||
       !cacheMatches(frame.self,frame.refresh.expected))return;
    const fallback=!frame.delivered;if(fallback)questReady(frame.self);
    refreshes.delete(key(frame.refresh.questWeak));
    send({event:'native_daily_refresh_ready_observed',replacements:frame.refresh.replacements.map(r=>({before:r.before,after:r.after})),
          implementation_invoked:frame.delivered,fallback_invoked:fallback});
   }catch(e){report('ready-delivery',e);}
   finally{pop(readyFrames,this.threadId,frame);}
  }
 });
 function completedDaily(widget){
  if(!alive(widget)||!widget.readPointer().equals(base.add(0x9cf9ab0))||identity(widget)===null)return false;
  const pc=playerOf(widget);if(!alive(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return false;
  const component=pc.add(0x830).readPointer();if(!alive(component))return false;
  const account=accountOf(component);if(!alive(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return false;
  const data=widget.add(0x3c0).readPointer();
  if(!alive(data)||!data.readPointer().equals(base.add(0x9db34e0))||identity(data)===null)return false;
  const quests=account.add(0x400).readPointer();
  if(!alive(quests)||quests.add(0x1d8).readS32()<=0||data.add(0xa0).readS32()!==quests.add(0x1d8).readS32())return false;
  const row=resolveRow(data,data.add(0x40));if(row.isNull()||row.add(8).readS32()<=0)return false;
  const tid=row.add(8).readS32();
  if(completed(data)!==0||questUnclaimed(quests,tid)!==0)return true;
  const n=row.add(0xb0).readS32();if(n<=0||n>4096||questStarted(quests,tid)===0)return false;
  for(let i=0;i<n;i++)if(paramComplete(quests,tid,i)===0)return false;
  return true;
 }
 function disableCompleted(widget){
  if(!completedDaily(widget))return false;
  const shortcut=shortcutOf(widget.add(0x718),0xdb0);
  if(alive(shortcut)&&identity(shortcut)!==null&&shortcut.add(0x8cc).readS32()===0xdb0&&shortcut.add(0x751).readU8()===0){
   shortcut.add(0x751).writeU8(1);updateShortcut(shortcut);
  }
  return true;
 }
 Interceptor.attach(base.add(0x472a770),{
  onEnter(a){this.widget=a[0];},
  onLeave(){try{disableCompleted(this.widget);}catch(e){report('completed-shortcut',e);}}
 });
 let openReshuffle;
 const guardedReshuffle=new NativeCallback((self,button)=>{
  try{if(disableCompleted(self)){send({event:'native_daily_completed_refresh_blocked'});return;}}
  catch(e){report('completed-dialog',e);}
  openReshuffle(self,button);
 },'void',['pointer','pointer']);
 openReshuffle=new NativeFunction(Interceptor.replaceFast(base.add(0x472ad50),guardedReshuffle),'void',['pointer','pointer']);
})();
