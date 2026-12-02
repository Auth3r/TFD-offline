'use strict';
// Exercise the real installation gate with bytes read from the reviewed PE.
// This sparse-memory fixture never executes native code or starts the game.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..'),file=process.argv[2]||path.join(root,'backend/tools/launcher_bridge.js');
const source=fs.readFileSync(file,'utf8'),end=source.indexOf('})();');
assert(end>0,'entry gate missing');
const gate=source.slice(0,end+5),fixture=JSON.parse(fs.readFileSync(path.join(__dirname,'native-entry-773919-fixture.json'),'utf8'));
assert.equal(fixture.code_entries.length,287);
assert.equal(fixture.vtable_slots.length,187);
const previewEntries=[[0x487a640,'4055535641564157488bec4883ec704c'],[0x487a705,'e8369c52ff4c8bf84885c074294863f7']];
assert.deepEqual(fixture.code_entries.slice(285).map(r=>[r.rva,r.prefix16]),previewEntries);
assert.equal(new Set(fixture.code_entries.map(r=>r.rva)).size,287,'duplicate required entry');
function assertCheckLayout(text){
 const calls=[...text.matchAll(/^[ \t]*check\((\[\[.*?\]\])\);/gm)];
 assert.equal(calls.length,2,'expected original check and separate preview check');
 const original=JSON.parse(calls[0][1]);
 assert.deepEqual(original,fixture.code_entries.slice(0,285).map(r=>[r.rva,r.prefix16]),'original 285 order changed');
 const preview=JSON.parse(JSON.stringify(vm.runInNewContext(calls[1][1],{})));
 assert.deepEqual(preview,previewEntries,'preview checked entries missing, changed or misplaced');
 assert.equal(text.slice(calls[0].index+calls[0][0].length,calls[1].index).trim(),'','preview check must immediately follow original checks');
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
for(const name of ['missionBridgeVerified','inventoryBridgeVerified','fortressBridgeVerified','shopSlotPurchaseVerified','cosmeticShopLookupVerified','paintPreviewLookupVerified','cosmeticExtrasVerified','scheduledExtrasVerified','recommendationPreviewVerified','characterExtrasVerified'])assert.equal(good.flags[name],true);
assert.equal(good.flags.worldObserverError,null);
assert.equal(good.events[0].required_code_entries,287);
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
for(const replacement of ['', 'paintPreviewLookupVerified:false,']){
 const variant=gate.replace('paintPreviewLookupVerified:true,',replacement);
 assert.notEqual(variant,gate);assert.notEqual(run(undefined,undefined,undefined,variant).flags.paintPreviewLookupVerified,true);cases++;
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
