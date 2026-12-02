// 773919/59784: the original weapon paint entry returns before opening its page
// when CustomizeWeapons has no entry for the selected weapon. Resolve only
// the catalog default, after its ordinary inventory ownership is available.
(() => {
 'use strict';
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.cosmeticExtrasVerified!==true)
  throw Error('Cosmetic helpers require verified 773919 native signatures');
 const base=Process.mainModule.base,defaults=LAUNCH.default_weapon_skins||{};
 const native=(r,t,a)=>new NativeFunction(base.add(r),t,a);
 const controllerOf=native(0x4ad1a20,'pointer',['pointer']);
 const netMode=native(0x6ebefd0,'int',['pointer']);
 const accountOf=native(0x44c0f20,'pointer',['pointer']);
 const componentOf=native(0x455cda0,'pointer',['pointer']);
 const equipmentTemplateClass=native(0x38a3120,'pointer',[]);
 const weaponSkin=native(0x4109a20,'pointer',['pointer','int']);
 const ownedSkin=native(0x41078f0,'pointer',['pointer','int']);
 const setWeaponSkin=native(0x4105d30,'void',['pointer','int','int','uint8']);
 let enabled=true,errors=0,reports=0;
 const live=p=>!p.isNull()&&!(p.add(8).readU32()&0x60000030);
 function isA(p,wanted){
  if(!live(p)||wanted.isNull())return false;
  const actual=p.add(0x10).readPointer();if(actual.isNull())return false;
  const depth=wanted.add(0x38).readS32(),count=actual.add(0x38).readS32();
  if(depth<0||depth>count||count>128)return false;
  const chain=actual.add(0x30).readPointer();
  return !chain.isNull()&&chain.add(depth*8).readPointer().equals(wanted.add(0x30));
 }
 function failure(error){
  if(errors++<3)send({event:'native_inventory_bridge_error',operation:'default_weapon_paint',description:String(error)});
  if(errors>=3)enabled=false;
 }
 function cacheFor(pc){
  if(!live(pc)||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return null;
  const service=pc.add(0x830).readPointer();if(!live(service))return null;
  const account=accountOf(service);
  if(!live(account)||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return null;
  let cache=account.add(0x318).readPointer();
  if(cache.isNull())cache=account.add(0x310).readPointer();
  return live(cache)?cache:null;
 }
 function ownedDefault(cache,weapon){
  const skins=defaults[String(weapon)];
  if(!Array.isArray(skins)||skins.length!==1||!Number.isInteger(skins[0])||skins[0]<=0)return 0;
  const skin=skins[0],owned=ownedSkin(cache,skin);
  return live(owned)&&owned.add(0x48).readS32()===skin&&owned.add(0x4c).readU8()===7&&
   owned.add(0x30).readS64().compare(int64(0))>0?skin:0;
 }
 try{
  for(const [r,hex] of [
   [0x38836b0,'48895c24104889742418574883ec20'],
   [0x4109a20,'48895c2408574883ec308bda488bf9'],
   [0x4105d30,'48895c2420895424105556574883ec40'],
   [0x41078f0,'40534883ec204c63c2b207e8'],
   [0x44dd9d0,'48895c240848896c2410488974241857']]){
   const bytes=new Uint8Array(base.add(r).readByteArray(hex.length/2));
   if(Array.from(bytes,v=>v.toString(16).padStart(2,'0')).join('')!==hex)
    throw Error('Weapon paint entry signature mismatch');
  }
  Interceptor.attach(base.add(0x38836b0),{onEnter(a){
   if(!enabled)return;
   try{
    const ui=a[0];if(!live(ui))return;
    const selected=ui.add(0xa58).readPointer();if(!live(selected))return;
    const data=selected.add(0x3c0).readPointer();if(!isA(data,equipmentTemplateClass()))return;
    const weapon=data.add(0x38).readS32(),cache=cacheFor(controllerOf(ui));if(!cache)return;
    const current=weaponSkin(cache,weapon);
    if(!current.isNull()&&current.add(4).readS32()!==0)return;
    const skin=ownedDefault(cache,weapon);if(!skin)return;
    // Use the same native cache writer as a successful weapon-skin response.
    // Existing overrides, persistence, paint charges and page logic stay native.
    setWeaponSkin(cache,weapon,skin,1);
    if(reports++<16)send({event:'native_inventory_reply_delivered',operation:'default_weapon_paint',tid:weapon});
   }catch(error){failure(error);}
  }});
  // A zero skin means the original appearance in the server selection path.
  // The native cache writer cannot resolve zero in its cosmetic data table.
  // Supply that same weapon's owned catalog default to a successful ACK so
  // its original cache update, model refresh and completion delegates agree.
  Interceptor.attach(base.add(0x44dd9d0),{onEnter(a){
   if(!enabled||a[2].toInt32()!==0||(a[3].toInt32()&255)!==1||a[4].toInt32()!==1)return;
   try{
    if(!live(a[0])||!a[0].readPointer().equals(base.add(0x9b643b0)))return;
    const component=componentOf(a[0]);if(!live(component))return;
    const pc=component.add(0x98).readPointer();
    if(!live(pc)||!pc.add(0x830).readPointer().equals(component))return;
    const cache=cacheFor(pc);if(!cache)return;
    const skin=ownedDefault(cache,a[1].toInt32());if(skin)a[2]=ptr(skin);
   }catch(error){failure(error);}
  }});
 }catch(error){enabled=false;failure(error);}
})();
