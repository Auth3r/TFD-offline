// Pinned client 773919 / 59784c80. Populate ETA's ordinary native schedule and product
// cache with the same offline catalog used by session_inventory.purchases.
// Run at native requests and local schedule consumers; never scan world objects.
(()=>{'use strict';
 const base=Process.mainModule.base,cfg=LAUNCH.rotation_shop;
 if(!cfg)return;
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.scheduledExtrasVerified!==true)throw Error('Scheduled native signatures were not verified');
 const nf=(r,ret,args)=>new NativeFunction(base.add(r),ret,args);
 const worldOf=nf(0x1372150,'pointer',['pointer']);
 const playerOf=nf(0x72cd890,'pointer',['pointer','int']);
 const controllerClass=nf(0x3385c10,'pointer',[]);
 const isChildOf=nf(0x1147170,'uint8',['pointer','pointer']);
 const accountOf=nf(0x44c0f20,'pointer',['pointer']);
 const netMode=nf(0x6ebefd0,'int',['pointer']);
 const makeName=nf(0x50f0300,'pointer',['pointer','pointer','int']);
 const copyShops=nf(0x1283ec0,'void',['pointer','pointer','int','int']);
 const copySchedules=nf(0x1283d90,'void',['pointer','pointer','int','int']);
 const sizeProducts=nf(0x1284420,'void',['pointer','int','int']);
 const copyProduct=nf(0x1284630,'pointer',['pointer','pointer']);
 const destroyData=nf(0x1282410,'void',['pointer']);
 const setSchedule=nf(0x4634ff0,'void',['pointer','int','int']);
 const registerShops=nf(0x4636a90,'void',['pointer']);
 let source=null,arena=[],lastError=0,installing=false,bootstrapSamples=0;
 const bootstrapStages=new Map();
 function notify(event){try{send(event);}catch(_){}}
 function alloc(n){const p=Memory.alloc(n);p.writeByteArray(new Uint8Array(n));arena.push(p);return p;}
 function name(p,text){const s=Memory.allocUtf16String(text||'None');arena.push(s);makeName(p,s,1);}
 function str(p,text){if(!text)return;const s=Memory.allocUtf16String(text);arena.push(s);p.writePointer(s);p.add(8).writeS32(text.length+1);p.add(12).writeS32(text.length+1);}
 function array(p,values,stride,write){
  if(!values.length)return;
  const data=alloc(values.length*stride);p.writePointer(data);p.add(8).writeS32(values.length);p.add(12).writeS32(values.length);
  values.forEach((v,i)=>write(data.add(i*stride),v));
 }
 function path(p,value){
  if(!value)return;name(p,value.AssetPath.PackageName);name(p.add(8),value.AssetPath.AssetName);str(p.add(16),value.SubPathString);
 }
 function product(p,v){
  p.writeS32(v.TemplateId);p.add(4).writeU8(v.Type);
  p.add(8).writeU8(v.PriceType.Type);p.add(12).writeS32(v.PriceType.Reference.TemplateId);
  array(p.add(16),v.Items,20,(q,item)=>{q.writeU8(item.Item.Type);name(q.add(4),item.Item.Id);q.add(12).writeS32(item.Amount);q.add(16).writeS32(item.PriceAmount);});
  p.add(72).writeS32(v.Mail?v.Mail.TemplateId:0);
  path(p.add(80),v.UIData.IconPath);path(p.add(112),v.UIData.IconBigPath);path(p.add(144),v.UIData.DetailImagePath);
  name(p.add(176),v.StringId);name(p.add(184),v.BGId);path(p.add(200),v.BGMaterial);
  p.add(236).writeS32(v.SortId);p.add(264).writeS32(v.BuyableCount);
  p.add(268).writeU8(v.ResetType);p.add(269).writeU8(v.ResetDayOfWeek);p.add(272).writeS32(v.ResetHour);
  p.add(312).writeU8(1);p.add(313).writeU8(1);
 }
 function build(){
  const data=alloc(48);
  array(data,cfg.shops,48,(p,v)=>{p.writeS32(v.TemplateId);p.add(4).writeU8(v.CategoryType);name(p.add(8),v.ShopGroupCategoryId);p.add(16).writeU8(v.ShopType);array(p.add(24),v.Items,4,(q,id)=>q.writeS32(id.TemplateId));p.add(40).writeS32(v.Mail?v.Mail.TemplateId:0);});
  array(data.add(16),cfg.products,320,product);
  array(data.add(32),[cfg],40,(p,v)=>{p.writeS32(v.schedule_id);p.add(16).writeS32(7);p.add(20).writeS32(v.open_seconds);array(p.add(24),v.rotations,16,(q,ids)=>array(q,ids,4,(r,id)=>r.writeS32(id)));});
  return data;
 }
 function localComponent(context){
  if(context.isNull()||(context.add(8).readU32()&0x60000030))return ptr(0);
  // Both request and refresh owners must expose the audited component GetWorld ABI.
  if(!context.readPointer().add(0x188).readPointer().equals(base.add(0x1372150)))return ptr(0);
  const world=worldOf(context);if(world.isNull())return ptr(0);
  const pc=playerOf(world,0);if(pc.isNull()||!isChildOf(pc.add(0x10).readPointer(),controllerClass())||pc.add(0x108).readU8()!==3||netMode(pc)!==0)return ptr(0);
  const online=pc.add(0x830).readPointer();if(online.isNull())return ptr(0);
  const account=accountOf(online);if(account.isNull()||account.add(0x28).readS64().toString()!==LAUNCH.account_uid)return ptr(0);
  const state=world.add(0x158).readPointer();if(state.isNull())return ptr(0);
  const rules=state.add(0x2b8).readPointer();if(rules.isNull())return ptr(0);
  const comp=rules.add(0x3c0).readPointer();
  return !comp.isNull()&&comp.readPointer().equals(base.add(0x9bdc618))?comp:ptr(0);
 }
 function install(comp){
  // setSchedule -> 4635b10 -> IsOpen is synchronous. A nested native query
  // must read the valid published cache, never start another installation.
  if(installing)return;
  installing=true;
  try{return installData(comp);}finally{installing=false;}
 }
 function installData(comp){
  const data=comp.add(0x1b8);let cacheChanged=false;
  if(comp.add(0x1e8).readU8()===0||data.add(32).readPointer().isNull()||data.add(40).readS32()!==1||data.add(32).readPointer().readS32()!==cfg.schedule_id){
   if(!source)source=build();
   const staged=Memory.alloc(48);staged.writeByteArray(new Uint8Array(48));let moved=false,shopsReady=false,schedulesReady=false;
   try{
    copyShops(staged,source.readPointer(),cfg.shops.length,0);shopsReady=true;
    const products=staged.add(16);sizeProducts(products,cfg.products.length,0);
    if(cfg.products.length&&products.readPointer().isNull())throw Error('Native ETA product allocation is unavailable');
    // sizeProducts reserves raw capacity. Only completed copy constructors may
    // enter Num, so cleanup never visits an unconstructed product after failure.
    for(let i=0;i<cfg.products.length;i++){
     copyProduct(products.readPointer().add(i*320),source.add(16).readPointer().add(i*320));
     products.add(8).writeS32(i+1);
    }
    copySchedules(staged.add(32),source.add(32).readPointer(),1,0);schedulesReady=true;
    // All native-owned arrays are valid before the previous cache is released.
    if(comp.add(0x1e8).readU8())destroyData(data);
    comp.add(0x1e8).writeU8(0);data.writeByteArray(new Uint8Array(48));
    data.writeByteArray(staged.readByteArray(48));
    staged.writeByteArray(new Uint8Array(48));moved=true;comp.add(0x1e8).writeU8(1);cacheChanged=true;
   }finally{
    if(!moved){
     // Whole-array native copies publish Num before constructing their suffix.
     // If they did not return, do not ask the destructor to visit that suffix.
     if(!shopsReady)staged.add(8).writeS32(0);
     if(!schedulesReady)staged.add(40).writeS32(0);
     try{destroyData(staged);}catch(error){failure(error);}
    }
   }
  }
  const now=Date.now(),week=Math.max(0,Math.floor((now-cfg.anchor_ms)/cfg.week_ms)),index=week%cfg.rotations.length;
  const opened=now>=cfg.anchor_ms+week*cfg.week_ms&&now<cfg.anchor_ms+week*cfg.week_ms+cfg.open_seconds*1000;
  const startMs=cfg.anchor_ms+(week-index)*cfg.week_ms;
  const start=int64((621355968000000000n+BigInt(startMs)*10000n).toString());
  const schedule=data.add(32).readPointer();schedule.add(8).writeS64(start);
  // Use the original native empty-schedule transition outside the shared UTC window.
  const wantedId=opened?cfg.schedule_id:0,wantedIndex=opened?index:-1;
  if(comp.add(0xf8).readS32()!==wantedId||comp.add(0xfc).readS32()!==wantedIndex||opened&&comp.add(0x100).readS64().compare(start)!==0){
   setSchedule(comp,wantedId,wantedIndex);
   if(opened)registerShops(comp);
   notify({event:'eta_schedule_ready',rotation:wantedIndex,opened,opening_seconds:cfg.open_seconds});
  }
  if(cacheChanged)notify({event:'eta_catalog_ready',products:cfg.products.length,shops:cfg.shops.length});
 }
 function failure(error){const now=Date.now();if(now-lastError>30000){lastError=now;notify({event:'eta_catalog_error',error:String(error)});}}
 function bootstrapStage(phase){
  const count=bootstrapStages.get(phase)||0;if(count>=2)return;
  bootstrapStages.set(phase,count+1);notify({event:'eta_schedule_bootstrap',phase});
 }
 function bootstrapState(comp,result){
  if(bootstrapSamples>=2)return;
  try{
   const current=localComponent(comp);if(current.isNull()||!current.equals(comp))return;
   const world=worldOf(comp),mode=world.add(0x158).readPointer(),state=mode.add(0x2b8).readPointer();
   const serverTime=state.add(0x3e0).readS64().toString();bootstrapSamples++;
   notify({event:'eta_schedule_bootstrap_state',opened:(result.toInt32()&255)!==0,
    cache_ready:comp.add(0x1e8).readU8()!==0,schedule_id:comp.add(0xf8).readS32(),rotation_index:comp.add(0xfc).readS32(),
    system_utc_ms:Date.now(),server_time_ticks:serverTime,time_source:BigInt(serverTime)>0n?'native_server_time':'system_utc'});
  }catch(error){failure(error);}
 }
 // These two private-world requests normally require the absent live catalog
 // service. Preserve other contexts and use native owned copies in local play.
 for(const rva of [0x4567a20,0x4567590]){
  const address=base.add(rva),original=new NativeFunction(address,'void',['pointer']);
  Interceptor.replace(address,new NativeCallback(function(self){
   let comp=ptr(0);try{comp=localComponent(self);}catch(error){failure(error);}
   if(comp.isNull()){original(self);return;}
   try{install(comp);}catch(error){failure(error);original(self);}
  },'void',['pointer']));
 }
 // Original schedule refresh first clears the selection. Restore it after
 // that native request, including opening/closing boundaries and map reloads.
 Interceptor.attach(base.add(0x4637520),{onEnter(a){this.etaComponent=a[0];},onLeave(){try{const comp=localComponent(this.etaComponent);if(!comp.isNull())install(comp);}catch(error){failure(error);}}});
 // NPC service42 and native shop/map UI can ask IsOpen before any live-service
 // request occurs. This exact consumer only initializes its own current,
 // authenticated component. Attach preserves the original query on every path.
 if(LauncherEntrySignatures.etaScheduleBootstrapVerified===true)try{
  Interceptor.attach(base.add(0x4635630),{onEnter(a){
   if(installing)return;
   bootstrapStage('entered');
   try{
    const comp=localComponent(a[0]);
    if(comp.isNull()||!comp.equals(a[0])){bootstrapStage('unavailable');return;}
    this.etaBootstrapComponent=comp;install(comp);bootstrapStage('ready');
   }catch(error){failure(error);bootstrapStage('unavailable');}
  },onLeave(result){if(this.etaBootstrapComponent)bootstrapState(this.etaBootstrapComponent,result);}});
 }catch(error){failure(error);bootstrapStage('unavailable');}
})();
