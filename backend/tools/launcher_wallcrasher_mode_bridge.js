// Preserve exact Standalone FURL option selection for native VoidBattle mode.
// Actual Blueprint task/Boss creation requires separate runtime evidence.
// Current join instruction and FURL layout verified statically; live check remains pending.
// Exact client SHA256 59784c80eb90f47e13e72469a293d2fc9ff3d3e5c309e1896c838060f62ac896.
// Standalone join builds FURL directly; it does not call SetClientTravel.
(() => {
 'use strict';
 if(Process.platform!=='windows'||Process.arch!=='x64')return;
 if(typeof LauncherEntrySignatures==='undefined'||LauncherEntrySignatures.wallcrasherModeBridgeVerified!==true)throw Error('Required Wallcrasher mode entry proof missing');
 const b=Process.mainModule.base;
 for(const [rva,hex] of [[0x44fc046,'488d55c0488bcee87edaffff41c68588'],[0x79b9680,'48894c24085355565741574883ec3048']]){
  const bytes=Array.from(new Uint8Array(b.add(rva).readByteArray(hex.length/2))).map(v=>v.toString(16).padStart(2,'0')).join('');if(bytes!==hex)throw Error('Wallcrasher join signature mismatch: '+rva.toString(16));
 }
 const componentOf=new NativeFunction(b.add(0x455cda0),'pointer',['pointer']),accountOf=new NativeFunction(b.add(0x44c0f20),'pointer',['pointer']),netMode=new NativeFunction(b.add(0x6ebefd0),'int',['pointer']);
 const addOption=new NativeFunction(b.add(0x79b9680),'void',['pointer','pointer']);
 const mode='/Game/Blueprints/Game/BP_VoidBattleMode.BP_VoidBattleMode_C',option=Memory.allocUtf16String('game='+mode);
 function fs(p){const n=p.add(8).readS32();if(n<0||n>16384)throw Error('Invalid FString bounds');return n?p.readPointer().readUtf16String(n-1):'';}
 function gateReport(observed){try{send({event:'native_wallcrasher_mode_gate',...observed});}catch(_){}}
 function eligible(self,url,observed){
  const deny=reason=>{observed.reason=reason;return false;};
  if(self.isNull()||!self.readPointer().equals(b.add(0x9b6fdf0)))return deny('instruction_class');
  if(self.add(0x145).readU8()!==1)return deny('instruction_inactive');
  if(self.add(0x64).readS32()!==610003010)return deny('map_mismatch');
  observed.instance_id=self.add(0x68).readS32();if(observed.instance_id!==654000001)return deny('instance_mismatch');
  observed.instance_type=self.add(0x6c).readU8();if(observed.instance_type!==1)return deny('type_mismatch');
  const component=componentOf(self);if(component.isNull())return deny('component_unavailable');
  const pc=component.add(0x98).readPointer();if(pc.isNull())return deny('player_unavailable');
  observed.standalone=netMode(pc)===0;if(!observed.standalone)return deny('not_standalone');
  const a=accountOf(component);if(a.isNull()||a.add(0x28).readS64().toString()!==LAUNCH.account_uid)return deny('owner_mismatch');
  if(!['map_1015_p','/game/bg/maps/s3_epicbossfield01/map_1015_p'].includes(fs(url.add(0x28)).toLowerCase()))return deny('map_asset_mismatch');
  const n=url.add(0x50).readS32(),p=url.add(0x48).readPointer();if(n<0||n>64||(n&&p.isNull()))return deny('invalid_options');
  const opts=new Map();for(let i=0;i<n;i++){const v=fs(p.add(i*16)),eq=v.indexOf('='),key=(eq<0?v:v.slice(0,eq)).toLowerCase();if(opts.has(key))return deny('duplicate_option');opts.set(key,eq<0?'':v.slice(eq+1));}
  observed.has_game=opts.has('game');if(observed.has_game)return deny('existing_game');
  if(!(opts.has('standalone')&&opts.get('maptemplateid')==='610003010'&&opts.get('mapsubtype')==='1'&&opts.get('mapsubdataid')==='654000001'))return deny('url_options_mismatch');
  observed.reason='eligible';return true;
 }
 Interceptor.attach(b.add(0x44fc046),function(){let observed=null;try{
  const self=this.context.rsi,url=this.context.rbp.sub(0x40);
  if(self.add(0x64).readS32()!==610003010)return;
  observed={reason:'unknown',map_template_id:610003010,instance_id:null,instance_type:null,standalone:null,has_game:null};
  const allowed=eligible(self,url,observed);gateReport(observed);if(!allowed)return;
  addOption(url,option);try{send({event:'native_field_boss_spawn_state',map_template_id:610003010,instance_id:654000001,phase:'standalone_mode_selected',description:'Selected native VoidBattle mode for Wallcrasher; spawn requires separate confirmation.'});}catch(_){}
 }catch(e){if(observed){observed.reason=observed.reason==='eligible'?'apply_error':'read_error';gateReport(observed);}send({event:'native_field_boss_error',phase:'wallcrasher_standalone_mode',error:String(e)});}});
 send({event:'native_wallcrasher_mode_bridge_ready'});
})();
