// Passive, exact-build verification of launcher sessions; no writes or calls.
(() => {
  const base=Process.mainModule.base;
  const listeners=[];let questData=null, lastQuestState='', reports=0;
  function observe(offset,callbacks){
    const guarded={};
    for(const phase of ['onEnter','onLeave'])if(callbacks[phase])guarded[phase]=function(value){
      if(reports<200)return callbacks[phase].call(this,value);
    };
    listeners.push(Interceptor.attach(base.add(offset),guarded));
  }
  const emit=(event,fields)=>{
    if(reports>=200)return;
    reports++;
    try{send({event,...fields});}
    finally{if(reports===200){for(const listener of listeners.splice(0))listener.detach();questData=null;lastQuestState='';}}
  };
  observe(0x44a5370,{
    onEnter(a){if(reports>=200)return;try{
      emit('native_initial_mastery_login',{
        level:a[1].add(0x80).readS64().toString(),
        exp:a[1].add(0x88).readS64().toString()
      });
    }catch(e){emit('initialization_observer_error',{phase:'login',error:String(e)});}}
  });
  observe(0x4eb0c00,{onEnter(a){
    if(reports>=200)return;
    try{
      if((a[2].toInt32()&65535)!==1400 ||
         !a[0].readPointer().add(0x10).readPointer().equals(base.add(0x4eaea40)))return;
      const account=a[3].add(0x38);
      emit('native_initial_mastery_world',{
        level:account.add(0x18).readS32(),exp:account.add(0x20).readS64().toString(),
        equipment_count:account.add(0x30).readS32(),
        character_count:account.add(0xb0).readS32(),
        wearing_count:account.add(0x1d0).readS32()
      });
    }catch(e){emit('initialization_observer_error',{phase:'world',error:String(e)});}
  }});
  function trackers(phase){
    if(reports>=200||questData===null)return;
    try{
      const value={main:questData.add(0x130).readS32(),sub:questData.add(0x134).readS32(),
        beginner:questData.add(0x12c).readS32(),pathGuide:questData.add(0x1f8).readS32()};
      const key=JSON.stringify(value);if(key===lastQuestState)return;lastQuestState=key;
      emit('native_initial_quest_trackers',{phase,...value});
    }catch(e){emit('initialization_observer_error',{phase,error:String(e)});}
  }
  observe(0x41264b0,{onEnter(a){this.qd=a[0];},onLeave(){questData=this.qd;trackers('loaded');}});
  observe(0x4127080,{onEnter(a){questData=a[0];}});
  observe(0x452a620,{onLeave(){trackers('started');}});
  observe(0x452acf0,{onLeave(){trackers('progress');}});
  observe(0x4528100,{onLeave(){trackers('load_complete');}});
  observe(0x452aec0,{onEnter(a){if(reports>=200)return;try{
    const p=a[1];emit('native_initial_quest_progress',{
      quest_id:p.readS32(),param_index:p.add(4).readS32(),
      complete_state:p.add(8).readS32(),count:p.add(12).readS32(),complete:!!p.add(16).readU8()
    });
  }catch(e){emit('initialization_observer_error',{phase:'progress',error:String(e)});}}});
})();

// Observe decoded full-profile ownership; bounded and read-only.
(() => {
 const base=Process.mainModule.base;let count=0,listener=null;
 // Errors consume the same bounded diagnostic budget as successful snapshots.
 // Neither group may detach the other observer on the shared RPC dispatcher.
 function report(fields){
  if(count>=8)return;
  count++;
  try{send(fields);}finally{if(count===8&&listener){listener.detach();listener=null;}}
 }
 function rows(p,stride,read){const n=p.add(8).readS32();if(n<0||n>4096)throw Error('Array bounds');
  const data=p.readPointer(),out=[];for(let i=0;i<n;i++)out.push(read(data.add(i*stride)));return out;}
 listener=Interceptor.attach(base.add(0x4eb0c00),{onEnter(a){try{
  if(count>=8)return;const proc=a[2].toInt32()&65535;
  if(proc===1400){
   const account=a[3].add(0x38),characters=rows(account.add(0xa8),40,p=>({tid:p.add(8).readS32(),level:p.add(24).readS32()}));
   const currencies=rows(account.add(0xb8),16,p=>({type:p.readU8(),count:p.add(8).readS64().toString()}));
   report({event:'native_profile_world_received',characters:characters.length,
    levels:[...new Set(characters.map(c=>c.level))],currencies});
  }else if(proc===1558){
   const items=rows(a[3].add(8),16,p=>p.readS32());
   report({event:'native_profile_cosmetics_received',items:items.length,unique:new Set(items).size,
    customize_characters:a[3].add(0x20).readS32()});
  }
 }catch(e){report({event:'native_profile_observer_error',error:String(e)});}}});
})();
