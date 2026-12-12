'use strict';
// Stateful preview-selection -> native buy lookup -> cached product/confirmation.
// The Frida/native API is controlled substitution. Physical F/X and 602 remain
// game acceptance work; no fixture result claims a real purchase or payment.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert/strict');
const bridge=path.resolve(process.argv[2]||path.join(__dirname,'../backend/tools/launcher_shop_bridge.js'));
let fixtureText=fs.readFileSync(path.join(__dirname,'verify_cosmetic_lookup.js'),'utf8');
fixtureText=fixtureText.slice(0,fixtureText.indexOf('let total=0;'));
function replace(a,b){assert(fixtureText.includes(a),'fixture contract changed: '+a);fixtureText=fixtureText.replace(a,b);}
replace('function fixture(o={}){',`Object.assign(SIG,{
 0x4945a80:'4055535641564157488bec4883ec704c',0x4945b45:'e8c6ba4cff4c8bf84885c074294863f7',
 0x4972fb0:'405553564156488d6c24c14881ec8800',0x49730b5:'e856e549ff4c8bf84885c074294863f7',
 0x4973810:'48895c2418488974242055574156488d',0x49738cb:'e840dd49ff4885c07434488b8e780700',
 0x41a6b06:'488b9c24600100004881c410010000415f415e415d415c5f5e5dc3',
 0x3e11610:'48895c240844884c2420574883ec308b',0x3e11649:'e8d24e3900488b442428488b5c242085'});
function fixture(o={}){`);
replace('shopSlotPurchaseVerified:false','shopSlotPurchaseVerified:false,paintPreviewLookupVerified:!o.noPreviewGate,weaponPaintPreviewLookupVerified:!o.noWeaponGate,weaponFPreviewPurchaseVerified:!o.noFPreviewGate');
replace('rva===o.badClickSignature','rva===o.badFPreviewSignature||rva===o.badClickSignature');
replace('events=[],nativeScopes=[]','events=[],nativeScopes=[],periodics=[]');
replace('setInterval(){}','setInterval(cb){periodics.push(cb);}');
replace('return {enter,clickQueries','return {reportCounts:()=>periodics.forEach(cb=>cb()),enter,clickQueries');
const fixture=vm.runInNewContext(fixtureText+'\nfixture',{
 process:{argv:['node','fixture',bridge]},require,Buffer,console});

function trajectory(options={}){
 const f=fixture(options),P=f.ui.constructor,b=new P(0x140000000),p=n=>new P(n);
 const selected=p(0x42000),data=p(0x43000),item=p(0x44000),calls=[];
 let previewTid=0,selectedByPreview=false,confirmation=false;
 function preview(tid=283000099){
  // Same selected-widget -> data -> item-reference chain that 48a7c50 reads.
  f.put(f.ui,0x778,selected);f.put(selected,0x3c0,data);f.put(data,0x38,item);f.put(item,0x48,tid);
  f.put(f.ui,0xb58,0);f.put(f.ui,0xb5c,0);
  previewTid=tid;selectedByPreview=true;calls.push({operation:'preview_selected',tid});
 }
 function query(entry,uiReturn,queryOptions={}){
  const entrySP=p(0x900000),helperSP=entrySP.sub(entry===0x4973810?0x4d0:0x100),caller=b.add(0x48a4b75);
  const actualReturn=b.add(uiReturn+(queryOptions.wrongReturn?1:0));
  f.put(entrySP,0,caller);f.put(helperSP,0x40,actualReturn);
  f.setTrace([caller,actualReturn]);
  const outer={threadId:7,context:{rsp:entrySP},returnAddress:caller};
  const scope=f.hooks.get(b.n+entry);scope?.onEnter.call(outer,[f.ui]);
  const helper=f.hooks.get(b.n+0x41a6520),lookup={threadId:7,context:{rsp:helperSP},returnAddress:b.add(0x3e1164e)};
  helper?.onEnter.call(lookup,[f.ui,p(0x45000),p(previewTid||283000099)]);
  const predicate=f.hooks.get(b.n+0x46e7a00),state={threadId:queryOptions.otherThread?8:7,
   returnAddress:b.add(queryOptions.otherCaller?0x41a6a03:0x41a6a02),
   context:{rsp:helperSP.sub(0x150),rbp:helperSP.sub(0x48),rsi:f.product}};
  let result=1;
  predicate?.onEnter.call(state,[f.product]);
  queryOptions.between?.(f);
  predicate?.onLeave.call(state,{toInt32:()=>result,replace:value=>result=value});
  helper?.onLeave.call(lookup);scope?.onLeave.call(outer);
  calls.push({operation:'native_item_product_query',entry,tid:previewTid,result});
  return result===0;
 }
 function x(queryOptions={}){
  // 4973810 returns before query without a current selected item. A failed
  // reverse lookup never creates the b58/b5c weak product needed by RequestBuy.
  if(!selectedByPreview||!f.ui.add(0x778).readPointer().equals(selected)||
     item.add(0x48).readS32()<=0)return false;
  if(!query(0x4973810,0x49738d0,queryOptions))return false;
  f.put(f.ui,0xb58,91);f.put(f.ui,0xb5c,7);confirmation=true;
  calls.push({operation:'native_product_cached_and_confirmation_available',tid:previewTid});
  return true;
 }
 return {f,preview,x,calls,query,cached:()=>f.ui.add(0xb5c).readS32()!==0,
  confirmed:()=>confirmation,clearSelection:()=>f.put(f.ui,0x778,0),
  bareX:()=>query(0x4972fb0,0x49730ba),outfitX:()=>query(0x4945a80,0x4945b4a)};
}

let passed=0;const records=[];
function check(name,fn){try{fn();records.push({name,passed:true});passed++;}catch(error){console.error('FAILED CASE: '+name);throw error;}}
check('preview selected color then X produces the native cached product and confirmation',()=>{
 const t=trajectory();t.preview();assert.equal(t.x(),true);assert(t.cached());assert(t.confirmed());
 assert.deepEqual(t.calls.map(r=>r.operation),['preview_selected','native_item_product_query','native_product_cached_and_confirmation_available']);
 assert.equal(t.calls[1].entry,0x4973810);assert.equal(t.calls[1].tid,283000099);
});
check('preview itself cannot authorize or complete a purchase',()=>{const t=trajectory();t.preview();assert(!t.cached());assert(!t.confirmed());});
check('new native purchase counter distinguishes this route from the bare paint list',()=>{
 const t=trajectory();t.preview();assert(t.x());t.f.reportCounts();
 const row=t.f.events.find(e=>e.event==='native_shop_visibility_counts');
 assert(row);assert.equal(row.paint_lookup_entries.weapon_preview_buy,1);
 assert.equal(row.paint_lookup_entries.weapon_preview_list,0);
});
check('a second preview uses its newly selected color',()=>{const t=trajectory();t.preview(283000099);t.preview(283000001);assert(t.x());assert.equal(t.calls.at(-1).tid,283000001);});
check('new gate absent leaves preview failure native and bare X intact',()=>{const t=trajectory({noFPreviewGate:true});t.preview();assert.equal(t.x(),false);assert(!t.cached());assert(!t.confirmed());assert(t.bareX());});
for(const o of [{noWeaponGate:true},{noPreviewGate:true},{noNewGate:true}])check('old gates are still required '+JSON.stringify(o),()=>{const t=trajectory(o);t.preview();assert.equal(t.x(),false);assert(!t.cached());});
for(const site of [0x4973810,0x49738cb])check('new exact prefix rejects '+site.toString(16),()=>{const t=trajectory({badFPreviewSignature:site});t.preview();assert.equal(t.x(),false);assert(!t.cached());assert(t.f.events.some(e=>e.reason==='signature_guard'));});
for(const o of [{foreign:true},{mode:2},{mode:3},{role:2},{noPlayer:true},{deadUI:true},{deadProduct:true},
 {wrongShop:true},{unknownProduct:true},{recharge:true},{expired:true},{future:true},{readError:true},{otherAccountPointer:true}])
 check('preview purchase retains native guard '+JSON.stringify(o),()=>{const t=trajectory(o);t.preview();assert.equal(t.x(),false);assert(!t.cached());assert(!t.confirmed());});
for(const o of [{wrongReturn:true},{otherThread:true},{otherCaller:true}])check('preview query proof '+JSON.stringify(o),()=>{const t=trajectory();t.preview();assert.equal(t.x(o),false);assert(!t.cached());});
check('account change before return refuses cached purchase',()=>{const t=trajectory();t.preview();assert.equal(t.x({between:f=>f.put(f.account,0x28,2)}),false);assert(!t.cached());});
check('product change before return refuses cached purchase',()=>{const t=trajectory();t.preview();assert.equal(t.x({between:f=>f.put(f.row,8,9999)}),false);assert(!t.cached());});
check('leaving preview selection does not manufacture a request',()=>{const t=trajectory();t.preview();t.clearSelection();assert.equal(t.x(),false);assert.equal(t.calls.length,1);});
check('bare weapon X remains independent of preview',()=>{const t=trajectory();assert(t.bareX());assert(!t.cached());});
check('outfit preview-list purchase remains independent',()=>{const t=trajectory();assert(t.outfitX());assert(!t.cached());});
console.log(JSON.stringify({passed,failed:0,checks:records,native_api:'controlled substitutes',
 physical_F_X_dispatch_verified:false,native_confirmation_verified:false,real_602_sent:false,game_started:false}));
