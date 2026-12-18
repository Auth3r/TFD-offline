'use strict';
// Exercise the real installation gate with bytes read from the reviewed PE.
// This sparse-memory fixture never executes native code or starts the game.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),file=process.argv[2]||path.join(root,'backend/tools/launcher_bridge.js');
const source=fs.readFileSync(file,'utf8'),end=source.indexOf('})();');
assert(end>0,'entry gate missing');
const gate=source.slice(0,end+5),fixture=JSON.parse(fs.readFileSync(path.join(__dirname,'native-entry-786341-fixture.json'),'utf8'));
assert.equal(fixture.code_entries.length,341);
assert.equal(fixture.vtable_slots.length,203);
assert.equal(fixture.original_287_code_sha256,'3fcbde214365b9e1d590f9bc8313cf44a5b3b58ad88a0c5a3322191d914ba553');
assert.equal(require('node:crypto').createHash('sha256').update(JSON.stringify(fixture.code_entries.slice(0,287).map(r=>[r.rva,r.prefix16]))).digest('hex'),fixture.original_287_code_sha256,'original ordered 287 changed');
assert.equal(fixture.original_329_code_sha256,'c802051b2099f318e9e5fa0176032191e29befff74c4a1672491d2ea9a3ba9d2');
assert.equal(require('node:crypto').createHash('sha256').update(JSON.stringify(fixture.code_entries.slice(0,329).map(r=>[r.rva,r.prefix16]))).digest('hex'),fixture.original_329_code_sha256,'original ordered 329 changed');
assert.equal(fixture.original_203_slots_sha256,'e817a6b2073e8b476e5063cd7e8319b8e7b0df3681a25a4cd2fe74e3f37e02cd');
assert.equal(require('node:crypto').createHash('sha256').update(JSON.stringify(fixture.vtable_slots)).digest('hex'),fixture.original_203_slots_sha256,'original ordered 203 slots changed');
assert.deepEqual(fixture.code_entries[329],{rva:0x46ef060,prefix16:'40534883ec60488b05bbc80e074833c4'},'ETA append after original 329 changed');
assert.equal(fixture.original_335_code_sha256,'fce790c193b610a552fb67228b4c3fdf981511688dd9e9ec13a665f33e00bddd');
assert.equal(require('node:crypto').createHash('sha256').update(JSON.stringify(fixture.code_entries.slice(0,335).map(r=>[r.rva,r.prefix16]))).digest('hex'),fixture.original_335_code_sha256,'original ordered 335 changed');
const previewEntries=[[0x49512e0,'4055535641564157488bec4883ec704c'],[0x49513a5,'e836864cff4c8bf84885c074294863f7']];
assert.deepEqual(fixture.code_entries.slice(285,287).map(r=>[r.rva,r.prefix16]),previewEntries);
assert.equal(new Set(fixture.code_entries.map(r=>r.rva)).size,341,'duplicate required entry');
function assertCheckLayout(text){
 const calls=[...text.matchAll(/^[ \t]*check\((\[\[\s*(?:0x[0-9a-fA-F]+|\d+).*?\]\])\);/gm)];
 assert.equal(calls.length,13,'expected original checks and reviewed appended groups');
 assert(text.includes('check([[nameDisplayAccountLoaded.rva,nameDisplayAccountLoaded.signature]]);'),'name display pre-hook check missing');
 const original=JSON.parse(calls[0][1]);
 assert.deepEqual(original,fixture.code_entries.slice(0,285).map(r=>[r.rva,r.prefix16]),'original 285 order changed');
 const preview=JSON.parse(JSON.stringify(vm.runInNewContext(calls[1][1],{})));
 assert.deepEqual(preview,previewEntries,'preview checked entries missing, changed or misplaced');
 assert.equal(text.slice(calls[0].index+calls[0][0].length,calls[1].index).trim(),'','preview check must immediately follow original checks');
 const sizes=[285,2,2,4,3,5,2,1,14,11,1,5,6];let at=0;
 for(let i=0;i<calls.length;i++){
  const rows=JSON.parse(JSON.stringify(vm.runInNewContext(calls[i][1],{})));
  assert.deepEqual(rows,fixture.code_entries.slice(at,at+sizes[i]).map(r=>[r.rva,r.prefix16]));at+=sizes[i];
  if(i)assert.equal(text.slice(calls[i-1].index+calls[i-1][0].length,calls[i].index).trim(),'');
 }
 const returned=text.indexOf('return Object.freeze(');
 assert(returned>calls[1].index+calls[1][0].length,'preview proof returned before checked bytes');
 return calls;
}
const checkCalls=assertCheckLayout(gate);
const base=0x140000000;
function run(badCode,badSlot,badOptional,gateText=gate){
 const codes=new Map(fixture.code_entries.map(r=>[r.rva,r.prefix16]));
 for(const r of fixture.optional_code_entries)codes.set(r.rva,r.prefix16);
 const slots=new Map(fixture.vtable_slots.map(r=>[r.vtable_rva+r.offset,r.target_rva]));
 if(badCode!==undefined)codes.set(badCode,'00'.repeat(16));
 if(badOptional!==undefined)codes.set(badOptional,'00'.repeat(16));
 if(badSlot!==undefined)slots.set(badSlot,0);
 const codeReads=[];
 class P{
  constructor(n){this.n=n;}add(n){return new P(this.n+Number(n));}equals(p){return this.n===p.n;}
  readByteArray(n){assert.equal(n,16);assert(codes.has(this.n-base),'unreviewed code read');codeReads.push(this.n-base);return Uint8Array.from(Buffer.from(codes.get(this.n-base),'hex')).buffer;}
  readPointer(){assert(slots.has(this.n-base),'unreviewed vtable read');return new P(base+slots.get(this.n-base));}
 }
 const events=[];
 const flags=vm.runInNewContext(gateText+'\nLauncherEntrySignatures;', {Process:{mainModule:{base:new P(base)}},send:e=>events.push(e)});
 return {flags,events,codeReads};
}
const good=run();
for(const name of ['missionBridgeVerified','inventoryBridgeVerified','fortressBridgeVerified','shopSlotPurchaseVerified','cosmeticShopLookupVerified','paintPreviewLookupVerified','cosmeticExtrasVerified','scheduledExtrasVerified','recommendationPreviewVerified','characterExtrasVerified','weaponPaintPreviewLookupVerified','vaultExitVerified','weaponExperienceVerified','dailyChallengeRefreshVerified','weaponFPreviewPurchaseVerified','vaultAdditionalVerified','dailyChallengeUiVerified','outpostExplosionMarkerVerified','etaScheduleBootstrapVerified','vaultInitialResultVerified','outpostCachedMarkerVerified'])assert.equal(good.flags[name],true);
assert.equal(good.flags.worldObserverError,null);
assert.equal(good.events[0].required_code_entries,341);
assert.deepEqual(good.codeReads.slice(0,285),fixture.code_entries.slice(0,285).map(row=>row.rva),'original 285 required entry order differs');
assert.deepEqual(good.codeReads.slice(285,287),previewEntries.map(row=>row[0]),'separate preview checks missing or misplaced');
let cases=1;
const previewCall=checkCalls[1][0],previewAt=checkCalls[1].index;
const noPreview=gate.slice(0,previewAt)+gate.slice(previewAt+previewCall.length);
const firstAt=checkCalls[0].index,returnAt=noPreview.indexOf('return Object.freeze(');
const layoutVariants=[
 noPreview,
 gate.slice(0,previewAt)+' if(false) '+gate.slice(previewAt),
 noPreview.slice(0,firstAt)+previewCall+'\n'+noPreview.slice(firstAt),
 noPreview.slice(0,returnAt)+noPreview.slice(returnAt).replace(/return Object\.freeze\(\{[^{}]*\}\);/,m=>m+'\n'+previewCall),
 gate.replace(previewCall,' check('+JSON.stringify(previewEntries.slice(0,1))+');'),
 gate.replace(previewCall,' check('+JSON.stringify([...previewEntries].reverse())+');'),
 gate.replace(previewCall,' check('+JSON.stringify([previewEntries[0],previewEntries[0]])+');'),
];
for(const variant of layoutVariants){assert.notEqual(variant,gate);assert.throws(()=>assertCheckLayout(variant));cases++;}
for(const call of checkCalls.slice(10)){
 for(const replacement of ['', ' if(false)'+call[0]]){
  const variant=gate.replace(call[0],replacement);
  assert.notEqual(variant,gate);assert.throws(()=>assertCheckLayout(variant));cases++;
 }
}
for(const flag of ['paintPreviewLookupVerified','etaScheduleBootstrapVerified','vaultInitialResultVerified','outpostCachedMarkerVerified']){
 for(const replacement of ['', flag+':false,']){
  const variant=gate.replace(flag+':true,',replacement);
  assert.notEqual(variant,gate);assert.notEqual(run(undefined,undefined,undefined,variant).flags[flag],true);cases++;
 }
}
for(const row of fixture.code_entries){assert.throws(()=>run(row.rva),/Native entry signature mismatch/);cases++;}
for(const row of fixture.vtable_slots){assert.throws(()=>run(undefined,row.vtable_rva+row.offset),/vtable mismatch/);cases++;}
for(const row of fixture.optional_code_entries){
 if(fixture.code_entries.some(required=>required.rva===row.rva)){
  assert.throws(()=>run(undefined,undefined,row.rva),/Native entry signature mismatch/);cases++;continue;
 }
 const optional=run(undefined,undefined,row.rva);assert.match(optional.flags.worldObserverError,/signature mismatch/);
 assert.equal(optional.flags.missionBridgeVerified,true);cases++;
}
console.log(JSON.stringify({passed:true,cases,required_code_entries:fixture.code_entries.length,vtable_slots:fixture.vtable_slots.length,fixture_target_sha256:fixture.target_sha256,native_functions_substituted:true,game_started:false}));
