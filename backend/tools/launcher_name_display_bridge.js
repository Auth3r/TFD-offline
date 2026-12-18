// 773919/59784: account and Fellow display names both read option feature 166.
// Reconcile its cache with the loaded native setting at the account-loaded
// boundary, before the original UI delegates render names. This addresses a
// possible cache mismatch; static saves do not establish that it occurred.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.cosmeticExtrasVerified!==true)
  throw Error('Cosmetic helpers require verified 773919 native signatures');
 const base=Process.mainModule.base;
 const native=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const accountOf=native(0x45769c0,'pointer',['pointer']);
 const settingsClass=native(0x356fc60,'pointer',[]);
 const hideNameClass=native(0x36d76e0,'pointer',[]);
 const optionOf=native(0x4d40eb0,'pointer',['int']);
 const parseBool=native(0x518aae0,'uint8',['pointer']);
 // LoadSettings on this build uses this exact config -> option operation.
 const syncOption=native(0x3c6d840,'void',['pointer','pointer']);
 // HideUserName's virtual +2f0 broadcasts its existing bool delegate. Unlike
 // the native settings writer it neither changes GameUserSettings nor saves the configuration.
 const notifyHideName=native(0x36d75f0,'void',['pointer']);
 let enabled=true,busy=false,errors=0,reports=0;
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function isA(p,wanted){
  if(!live(p)||wanted.isNull())return false;
  const actual=p.add(0x10).readPointer();if(actual.isNull())return false;
  const depth=wanted.add(0x38).readS32(),count=actual.add(0x38).readS32();
  if(depth<0||depth>count||count>128)return false;
  const chain=actual.add(0x30).readPointer();
  return !chain.isNull()&&chain.add(depth*8).readPointer().equals(wanted.add(0x30));
 }
 function cachedHideName(option){
  const value=option.add(0x28),count=value.add(8).readS32(),capacity=value.add(12).readS32();
  if(count===0)return null;
  const text=value.readPointer();
  if(count<1||count>64||capacity<count||text.isNull()||text.add((count-1)*2).readU16()!==0)
   throw Error('Unexpected hide-name option string layout');
  return count===1?null:parseBool(text)!==0;
 }
 function failure(error){
  if(errors++<3)send({event:'native_name_display_bridge_error',description:String(error)});
  if(errors>=3)enabled=false;
 }
 function reconcile(component){
  if(!live(component))return;
  const account=accountOf(component);
  if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return;
  // Use the already-loaded settings instance. Do not create one, reload ini,
  // reset defaults, or write bHideUserName; true remains a privacy choice.
  const engine=base.add(0xbf2f710).readPointer();if(!live(engine))return;
  const settings=engine.add(0x2a0).readPointer();if(!isA(settings,settingsClass()))return;
  const option=optionOf(166);if(!isA(option,hideNameClass())||option.add(0x38).readS32()!==166)return;
  const vt=option.readPointer();
  if(!vt.add(0x2c8).readPointer().equals(base.add(0x4640d80))||
     !vt.add(0x2d0).readPointer().equals(base.add(0x17c42e0))||
     !vt.add(0x2f0).readPointer().equals(base.add(0x36d75f0)))return;
  const configured=settings.add(0x56f).readU8()!==0,cached=cachedHideName(option);
  if(cached===configured)return;
  syncOption(settings,option);
  if(cachedHideName(option)!==configured)throw Error('Native hide-name cache synchronization did not match settings');
  notifyHideName(option);
  if(reports++<8)send({event:'native_name_display_cache_synced',hide_user_name:configured});
 }
 try{
  for(const [r,hex] of [
   [0x455bf10,'4889542410555657488bec4883ec5048'],
   [0x45769c0,'48895c2408574883ec20448b812c0200'],
   [0x356fc60,'4c8bdc4883ec78488b05b26c8c084885'],
   [0x36d76e0,'4c8bdc4883ec78488b0522b676084885'],
   [0x4d40eb0,'48895c2408574883ec208bf9e86f6d81'],
   [0x518aae0,'48896c24184889742420574883ec2048'],
   [0x3c6d840,'4885d20f84d4090000488bc455564154'],
   [0x36d75f0,'40534883ec20488b01488d5970ff90d0']]){
   // AccountLoaded is already hooked by launcher_bridge.js. Use its
   // frozen pre-hook proof for the identical entry and full signature.
   if(r===0x455bf10){
    const checked=LauncherEntrySignatures.nameDisplayAccountLoaded;
    if(!checked||checked.rva!==r||checked.signature!==hex)
     throw Error('Name display AccountLoaded pre-hook signature mismatch');
    continue;
   }
   const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)
    throw Error('Name display entry signature mismatch');
  }
  // One check per native AccountLoaded callback. No frame polling or display
  // getter hook can overwrite an unapplied privacy choice during gameplay.
  Interceptor.attach(base.add(0x455bf10),{onEnter(a){
   if(!enabled||busy)return;
   busy=true;
   try{reconcile(a[0]);}catch(error){failure(error);}finally{busy=false;}
  }});
 }catch(error){enabled=false;failure(error);}
})();
