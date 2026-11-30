// Passive diagnostics for the original first-character interface.
// Never selects a hero, invokes confirmation, changes widgets, or writes a save.
(()=>{'use strict';
const base=Process.mainModule.base;
const fname=new NativeFunction(base.add(0x50ee120),'pointer',['pointer','pointer']);
const freeString=new NativeFunction(base.add(0x1125120),'void',['pointer']);
const buttons=new Map(),listeners=[],buttonListeners=[];let emitted=0;
function observe(offset,callbacks,group=listeners){
 const guarded={};
 for(const phase of ['onEnter','onLeave'])if(callbacks[phase])guarded[phase]=function(value){
  if(emitted<300)return callbacks[phase].call(this,value);
 };
 const listener=Interceptor.attach(base.add(offset),guarded);group.push(listener);return listener;
}
function stop(){
 for(const group of [listeners,buttonListeners])for(const listener of group.splice(0))listener.detach();
 buttons.clear();
}
function name(p){
 if(p.isNull())return '';
 const out=Memory.alloc(16);out.writeByteArray(new Uint8Array(16));
 fname(p.add(0x18),out);const n=out.add(8).readS32();
 const text=n>0&&n<256?out.readPointer().readUtf16String(n-1):'';
 freeString(out);return text;
}
function describe(p){
 const vt=p.readPointer(),type=p.add(0x10).readPointer();
 if(vt.compare(base)<0||vt.compare(base.add(Process.mainModule.size))>=0||type.isNull())throw Error('not UObject');
 return {name:name(p),type:name(type)};
}
function log(event,fields){
 if(emitted>=300)return;
 emitted++;
 try{send({event,...fields});}finally{if(emitted===300)stop();}
}
function snapshot(info,button){
 const s=info.add(0x768),n=s.add(8).readS32();
 return {selection:n>0&&n<256?s.readPointer().readUtf16String(n-1):'',
  hold_seconds:button.add(0x874).readFloat(),progress:button.add(0x870).readFloat(),
  disabled:button.add(0x751).readU8(),hold_delegate_count:button.add(0x800).readS32(),
  confirm_delegate_count:info.add(0x7a0).readS32()};
}
function rememberInfo(info,event){
 if(emitted>=300)return;
 const button=info.add(0x740).readPointer();if(button.isNull())return;
 buttons.set(button.toString(),{info,index:button.add(0xc).readS32(),bucket:-1,ticks:0});
 log(event,{widget:describe(info),button:describe(button),...snapshot(info,button)});
 armButtons();
}
function tracked(button){
 if(emitted>=300)return null;
 const entry=buttons.get(button.toString());
 return entry&&entry.index===button.add(0xc).readS32()?entry:null;
}
observe(0x4cb6d50,{onEnter(a){this.object=a[0];},onLeave(){
 try{rememberInfo(this.object,'creation_info_initialized');}catch(e){log('creation_trace_error',{description:String(e)});}
}});
// No button can be attributed to this observer before rememberInfo succeeds.
// Existing-character sessions therefore need no shared button listeners.
function armButtons(){
 if(buttonListeners.length||emitted>=300)return;
 try{
observe(0x4827800,{onEnter(a){
 try{const entry=tracked(a[0]);if(entry){entry.bucket=-1;entry.ticks=0;
  log('creation_button_pressed',snapshot(entry.info,a[0]));}}catch(e){}
}},buttonListeners);
observe(0x4828510,{onEnter(a){
 try{this.button=a[0];this.entry=tracked(a[0]);
  if(this.entry)this.before=a[0].add(0x870).readFloat();}catch(e){this.entry=null;}
},onLeave(){
 if(!this.entry)return;
 try{
  const state=snapshot(this.entry.info,this.button),bucket=Math.floor(state.progress*4);
  this.entry.ticks++;
  if(bucket!==this.entry.bucket||this.entry.ticks===1||state.progress<this.before){
   this.entry.bucket=bucket;
   log('creation_button_hold',{...state,previous_progress:this.before,ticks:this.entry.ticks});
  }
 }catch(e){}
}},buttonListeners);
 Interceptor.flush();
 }catch(error){for(const listener of buttonListeners.splice(0))listener.detach();Interceptor.flush();throw error;}
}
for(const [offset,label] of [[0x4cb86e0,'info_confirm'],[0x4cb8ac0,'info_cancel'],[0x4cb6d20,'parent_confirm'],[0x40acdb0,'prologue_sequence_cleanup']]){
 observe(offset,{onEnter(a){
  if(emitted>=300)return;try{log('creation_ui_step',{label,receiver:describe(a[0])});}catch(e){}
 }});
}
// Attaching this observer to an already launcher-started game is read-only.
// Current info FString is +0x768; confirmation delegate begins at +0x798.
// Normal startup captures widgets through their initialization hook above.
if(globalThis.TFD_ATTACH_CREATION_TRACE===true){
 let scanned=false;
 const scanner=observe(0x449d540,{onEnter(){
  if(scanned)return;scanned=true;
  // This diagnostic scan was already one-shot, including on a scan error.
  // Remove its tick listener instead of retaining a permanent JS early return.
  scanner.detach();const at=listeners.indexOf(scanner);if(at>=0)listeners.splice(at,1);
  try{
   const chunks=base.add(0xb89c280).readPointer(),count=base.add(0xb89c294).readS32(),types=new Map();
   if(count<0||count>2000000)throw Error('object count out of range');
   for(let i=0;i<count;i++){
    const chunk=chunks.add((i>>>16)*8).readPointer();if(chunk.isNull())continue;
    const object=chunk.add((i&0xffff)*0x18).readPointer();
    if(object.isNull()||(object.add(8).readU32()&0x30))continue;
    const type=object.add(0x10).readPointer(),key=type.toString();
    if(!types.has(key))types.set(key,name(type));
    if(types.get(key)==='UI_Prolog_CharacterInfo_C')rememberInfo(object,'creation_info_attached');
   }
  }catch(e){log('creation_trace_error',{description:String(e)});}
 }});
}
log('creation_trace_ready',{passive:true});
})();
