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
 function unavailable(lane){if(lane.key!==null){lane.key=null;lane.applied.clear();emit(lane,'native_character_progress_unavailable');}}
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
})();
