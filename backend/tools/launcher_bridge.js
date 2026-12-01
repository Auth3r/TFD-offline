// 773919 first-world-entry: check original code before any of our game hooks.
// Required identity mismatches refuse installation; optional observation only
// loses its evidence. The process image SHA is independently bound by the host.
const LauncherEntrySignatures = (() => {
 'use strict';
 const image=Process.mainModule.base;
 function check(rows){for(const [rva,expected] of rows){
  const actual=Array.from(new Uint8Array(image.add(rva).readByteArray(16)),b=>b.toString(16).padStart(2,'0')).join('');
  if(actual!==expected)throw Error('Native entry signature mismatch at 0x'+rva.toString(16));
 }}
 check([[17978208,"40534883ec20488b194885db74434c8b"],[18118464,"40534883ec20488b4110488b194883c1"],[19414288,"40534883ec20488bd9483bca745e448b"],[20390224,"40574883ec20488b81a0000000488bf9"],[54230864,"4c8bdc4883ec78488b055a818f084885"],[55255232,"4c8bdc4883ec78488b0552cf7f084885"],[55728064,"4c8bdc4883ec78488b0582cc78084885"],[55960768,"4c8bdc4883ec78488b05fa6375084885"],[55960944,"48895c2408574883ec20488b42204533"],[57111104,"4c8bdc4883ec78488b05426f64084885"],[57738112,"488bc44889580848897010574883ec40"],[57741216,"488bc44889580848897010574883ec50"],[57741696,"488bc44889580848897010574883ec70"],[60062112,"4c8bdc4883ec78488b051aef38084885"],[63073200,"48895c24084889742410574883ec2048"],[63147904,"4c8bdc554155498d6ba14881ece80000"],[63324736,"48895c24084889742410574883ec2048"],[63541520,"48895c2408574883ec40488bf933db48"],[63610976,"48895c2408574883ec20488db9000100"],[63616960,"40534883ec204883b96001000000488b"],[64146128,"4056574883ec4848c70100000000498b"],[64261968,"4883ec78e897e758fd488bc8e84fb400"],[64525920,"4885c90f845c030000488bc453415641"],[64636128,"48896c24184889742420574883ec6048"],[64734576,"40534883ec30488bd94885c97464488b"],[65184704,"40555356574154415541564157488d6c"],[65187152,"48895c24104c894c24204c8944241848"],[65189296,"488bc4488970184889782055488d68a1"],[65191648,"48895c2408488974241048897c241855"],[65195808,"40535556574883ec68488be9498bf00f"],[65942032,"488bc44c894018488950104889480855"],[67094928,"4889742418574883ec20f6416501488b"],[67403568,"40564883ec20488bf1e8c24de702f30f"],[67441456,"40534883ec20488bd9e86239e50280bb"],[67442000,"4c8bdc55564156498dabd8feffff4881"],[67445312,"48895c241048896c2418565741564883"],[67445680,"40534883ec2080792900488bc2488bd9"],[68184816,"48895c24088b4130498bd83b415c744c"],[68189680,"48895c2408488974241048897c241855"],[69187616,"40534883ec3041b003488d542420e84d"],[69406336,"4c8bdc555341564157498dab18ffffff"],[69447872,"48895c24184889742420574883ec6048"],[69451592,"c6806002000001e8cc840ffd4438750b"],[69451599,"e8cc840ffd4438750b74e64438753f0f"],[69453752,"c6806002000000e85c7c0ffd807dfb00"],[69453759,"e85c7c0ffd807dfb0074e6807d2f000f"],[69517168,"48895c2408574883ec40498bd8488bf9"],[69520640,"48895c2408574883ec20c70100000000"],[69598800,"405355565741544883ec304c8da1f800"],[69623616,"4c8bdc498973205541564157498dabc8"],[69627168,"48895c24084889742410574883ec2041"],[71839632,"48895c241048896c2418488974242057"],[71847056,"40534883ec20488bd9e87286feff4885"],[71952016,"48895c24185556574154415541564157"],[71962464,"4056574881ecd8000000488b05b7191c"],[71984320,"4889542410555657488bec4883ec5048"],[72075568,"e90b000000cccccccccccccccccccccc"],[72075584,"405341564881ec88000000488bda4c8b"],[72093088,"48895c2408574883ec20488bf9e81ede"],[72093472,"48895c2408574883ec20448b812c0200"],[72241632,"405541554881ec880000004c8bea488b"],[72252400,"405355565741564883ec40488b0526ad"],[72253152,"e90b000000cccccccccccccccccccccc"],[72253168,"48894c2408555657488d6c24b94881ec"],[72321616,"40555657488d6c24f04881ec10010000"],[72427504,"48896c2418488974242041564881eca0"],[72431920,"4c8944241848894c2408555641554157"],[72436208,"40535657415441554883ec204d8be949"],[72438000,"48895c24084889742410574883ec2049"],[72438288,"40565741564883ec504d8bf0488bf248"],[72442272,"48895c241848896c2420565741554156"],[72442576,"48895c2410574883ec20488bda488bf9"],[72455200,"48895c2408574883ec20488bda488bf9"],[72455248,"488974242041564883ec204c8bf2488b"],[72456784,"48895c2408574883ec20488bda488bf9"],[72456832,"415441554883ec484c8bea4c8be1e80d"],[72457344,"4055574157488bec4881ec8000000048"],[72459296,"48895c2408574883ec20488bda488bf9"],[72732064,"48895c2408574883ec20488bd9e8be1a"],[73635056,"48895c2408574883ec20488b01488bd9"],[73649658,"e8f1c6ffff84c075144533c0488bd348"],[73650683,"e8f0c2ffff84c07559488b4c2468488b"],[73651755,"e8c0beffff84c0755b488b8c24b80000"],[78270512,"48895c242055565741554156488d6c24"],[78273040,"48895c2408574883ec20488bd98bfa48"],[78297088,"4056574881ec98000000488b051771bb"],[78333520,"e91b95ffffcccccccccccccccccccccc"],[78453280,"48895c2408574883ec20488b01488bd9"],[82514448,"488974242055574156488dac2430fdff"],[82523453,"ffd34885f6742ebfffffffff8bc7f00f"],[86747952,"4055565741544155415641574881ec00"],[86848384,"40534883ec203b1508e05c067d1e0fb7"],[86867232,"48896c2410488974241848897c242041"],[116011952,"4883ec288b41084c8bc1c1e804a80175"],[116125648,"48895c2408574883ec20488bd9e8ce43"],[120379536,"48895c240848896c2410488974241848"],[128036640,"48895c2408574883ec20488b5930488b"],[72335430,"488d55c0488bcee87edaffff41c68588"],[127637120,"48894c24085355565741574883ec3048"],[27636112,"488b42204533c04885c0410f95c04c03"],[72313232,"40554881eca0000000488be9e8ff6306"],[57692928,"48895c24084889742410574883ec4033"],[72314192,"48895c2408574883ec20488bda488bf9"],[54450928,"488b42204533c04885c0410f95c04c03"],[72316240,"40554881eca0000000488be9e83f5806"],[57694480,"48895c24084889742410574883ec4033"],[72317264,"48895c2420574883ec60488b05c7af16"],[72316160,"40574883ec20488bf9e892580600488b"],[68034560,"48895c24084889742410574883ec2048"],[72777632,"4c8bdc41564881ecb0000000488b8188"],[70503792,"e92b0affffcccccccccccccccccccccc"],[70440864,"448b51044c8bda4c8bc94585d20f84a5"],[70437248,"48895c24105556574154415541564157"],[70440192,"4885c90f848702000048894c24085541"],[63994592,"488d0589cc240548894210488d4218f2"],[18105376,"488d4108c3cccccccccccccccccccccc"],[18105392,"488b0133d248ff6018cccccccccccccc"],[18107312,"40534883ec20488d0593fbe007488bd9"],[57648496,"488bc4534883ec5048897010488bda48"],[72247360,"48895c24084889742410574883ec2041"],[57649296,"48895c2420574883ec50488974246033"],[72245936,"48896c24104889742418574883ec2049"],[57872912,"488bc44889580848897010574883ec50"],[72694096,"488954241048894c24085341554883ec"],[69378064,"48895c24104889742418574883ec7048"],[69382736,"48895c2420574883ec20488b018bda48"],[69376880,"48895c24104889742418574883ec2048"],[128034816,"83b908020000007e54488b8100020000"],[81911465,"e8c2bc40ff488bcb8b10e888d240ff48"],[70483056,"48895c24084889742410574883ec2048"],[72692992,"48895c2408574883ec20488bda488bf9"],[72693088,"405541544881ec980000004c8be2488b"],[57873280,"48895c24104889742418574883ec2048"],[68366608,"8b41304c8bd1440fb60a3b415c743b48"],[69382464,"48895c2408574883ec20488b018bda48"],[69382944,"ff9018030000488bcee8f25b29008998"],[81911448,"807b6800751a41b001488d542430488b"],[81879531,"e8504f41ff498d8f600700008bd3488b"],[75622675,"e828c8a0ff488b742438488bd5488bcf"],[75626181,"e876baa0ff488d4c2440e88c5c90fc48"],[81982617,"e8a2bc3fff498b4500498bcd488b150c"]]);
 const expectedDelegateSlots=[20193024,18105376,18105392,18107312];
 for(let i=0;i<expectedDelegateSlots.length;i++)
  if(!image.add(0x90b0158+i*8).readPointer().equals(image.add(expectedDelegateSlots[i])))
   throw Error('Native title delegate vtable mismatch at slot '+i);
 const boundaryClassSlots=[54261520,17978448,86848960,26130912];
 for(let i=0;i<boundaryClassSlots.length;i++)
  if(!image.add(0x974b720+i*8).readPointer().equals(image.add(boundaryClassSlots[i])))
   throw Error('Native boundary class vtable mismatch at slot '+i);
 const matchingClassSlots=[[160157952,0,55636752],[160157952,8,17978448],[160157952,16,86848960],[160157952,24,26130912],[160157952,32,18081952],[160157952,40,116011776],[160157952,48,86871776],[160157952,56,17978448],[160226528,0,55667728],[160226528,8,17978448],[160226528,16,86848960],[160226528,24,26130912],[160226528,32,18081952],[160226528,40,86871744],[160226528,48,86871776],[160226528,56,17978448],[160459936,0,55861744],[160459936,8,17978448],[160459936,16,86848960],[160459936,24,26130912],[160459936,32,18081952],[160459936,40,86871744],[160459936,48,86871776],[160459936,56,17978448],[162987504,0,57698256],[162987504,8,17978448],[162987504,16,86848960],[162987504,24,26130912],[162987504,32,18081952],[162987504,40,86871744],[162987504,48,86871776],[162987504,56,17978448],[163040752,0,57746928],[163040752,8,17978448],[163040752,16,86848960],[163040752,24,26130912],[163040752,32,18081952],[163040752,40,86871744],[163040752,48,86871776],[163040752,56,17978448],[163040752,936,72456784],[163040752,952,72455200],[163043016,0,57730672],[163043016,8,17978448],[163043016,16,86848960],[163043016,24,26130912],[163043016,32,18081952],[163043016,40,86871744],[163043016,48,86871776],[163043016,56,17978448]];
 for(const [table,offset,target] of matchingClassSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native matching class vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const fieldBossSchedulerSlots=[55417088,17978448,86848960,26130912];
 for(let i=0;i<fieldBossSchedulerSlots.length;i++)
  if(!image.add(0x987d688+i*8).readPointer().equals(image.add(fieldBossSchedulerSlots[i])))
   throw Error('Native field-boss scheduler vtable mismatch at slot '+i);
 const activityServiceSlots=[[162990720,0,57693616],[162990720,8,17978448],[162990720,16,86848960],[162990720,24,26130912],[162990720,32,18081952],[162990720,40,86871744],[162990720,48,86871776],[162990720,56,17978448],[162985536,0,57695312],[162985536,8,17978448],[162985536,16,86848960],[162985536,24,26130912],[162985536,32,18081952],[162985536,40,86871744],[162985536,48,86871776],[162985536,56,17978448]];
 for(const [table,offset,target] of activityServiceSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native activity service vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const endgameVtableSlots=[[169773968,0,63994592],[169773968,8,18105376],[169773968,16,18105392],[169773968,24,18107312],[162979088,0,57653616],[162979088,8,17978448],[162979088,16,86848960],[162979088,24,26130912],[162979088,32,18081952],[162979088,40,86871744],[162979088,48,86871776],[162979088,56,17978448],[163122352,0,57873952],[163122352,8,17978448],[163122352,16,86848960],[163122352,24,26130912],[163122352,32,18081952],[163122352,40,86871744],[163122352,48,86871776],[163122352,56,17978448]];
 for(const [table,offset,target] of endgameVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native endgame vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const erosionReloginSlots=[[163122352,616,86747952],[163122352,800,72693088]];
 for(const [table,offset,target] of erosionReloginSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native erosion relogin vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 let worldObserverError=null;
 try{check([[60068592,"48895c24104889742418574883ec2033"],[60069056,"48895c24104889742418574883ec2033"],[63803104,"40534883ec40488b59284885db744048"],[63831824,"8b41383b41647446448b41784c8d5168"],[72078192,"40535741574881ec80000000440fb6fa"],[72098768,"48895c24084889742410574883ec4048"],[72098912,"40555356574154415541564157488d6c"],[72321616,"40555657488d6c24f04881ec10010000"],[72329088,"4c8bdc555641554156498dabf8feffff"],[81792768,"488bc448895818555657415441554156"]]);}catch(error){worldObserverError=String(error);}
 send({event:'native_entry_signatures_ready',scope:'773919-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin',required_code_entries:141,
  erosion_relogin_code_entries:12,erosion_relogin_vtable_slots:erosionReloginSlots.length,
  endgame_code_entries:20,endgame_vtable_slots:endgameVtableSlots.length,
  activity_query_code_entries:10,activity_service_vtable_slots:activityServiceSlots.length,
  delegate_slots:expectedDelegateSlots.length,boundary_class_slots:boundaryClassSlots.length,world_observer_available:worldObserverError===null});
 return Object.freeze({worldObserverError,instanceBridgeVerified:true,sessionBridgeVerified:true,activityQueriesVerified:true,vesselBridgeVerified:true,erosionBridgeVerified:true,fieldDifficultyBridgeVerified:true,erosionBootstrapVerified:true,erosionDifficultyIsolationVerified:true,fieldLootBridgeVerified:true,fieldBossBridgeVerified:true,shopVisibilityVerified:true,wallcrasherModeBridgeVerified:true});
})();
'use strict';
// Exact-build process-local bridge. Never supplies a character or edits game files.
const base = Process.mainModule.base;
const born = Date.now();
let requested = false;
let launcherAuthentication = false;
function report(event, fields = {}) { send({event, ...fields}); }
Interceptor.attach(base.add(0x3c99110), {
  onEnter(a) { this.object = a[0]; },
  onLeave() { this.object.add(0xe0).writeU8(0); report('local_platform_config'); }
});
const ticketText = Memory.allocUtf16String(LAUNCH.ticket);
const ticket = Memory.alloc(16);
ticket.writePointer(ticketText);
ticket.add(8).writeS32(LAUNCH.ticket.length + 1);
ticket.add(12).writeS32(LAUNCH.ticket.length + 1);
// Native login screen callbacks for the November 17 build pass the visible ID
// to this same login entry. Keep every attempt bound to this launcher's ticket;
// never treat the visible ID as a password, new account, or character name.
const originalLogin = new NativeFunction(base.add(0x44a0f60), 'void', ['pointer', 'pointer']);
const isLocalLogin = new NativeFunction(base.add(0x3dbc570), 'bool', ['pointer']);
const worldOf = new NativeFunction(base.add(0x1372150), 'pointer', ['pointer']);
let duplicateReported = false;
function guardedLogin(component) {
  // Native 14449fe87 tests the game instance's pending-login byte. A second
  // UI/auto request while it is set opens "Already request login". Observe
  // that state without clearing it or bypassing the original authentication.
  if (isLocalLogin(component)) {
    const world = worldOf(component);
    const instance = world.isNull() ? null : world.add(0x1c0).readPointer();
    if (instance && !instance.isNull() && instance.add(0x1c0).readU8() !== 0) {
      if (!duplicateReported) report('native_duplicate_login_deferred');
      duplicateReported = true;
      return;
    }
  }
  requested = true; duplicateReported = false;
  report('launcher_login_ticket_bound', {source: launcherAuthentication ? 'authenticated_launcher' : 'native_login_ui'});
  originalLogin(component, ticket);
}
const loginGuard = new NativeCallback(function(component, ignoredVisibleId) {
  try { guardedLogin(component); }
  catch(e) { report('bridge_error', {description:String(e)}); }
}, 'void', ['pointer', 'pointer']);
Interceptor.replace(base.add(0x44a0f60), loginGuard);
const login = new NativeFunction(base.add(0x44a0f60), 'void', ['pointer', 'pointer']);
// The native login widget binds the account-loaded delegate in 144aa6ad0.
// Logging in before that widget exists loses the needs-creation transition.
// Reuse the launcher's authenticated account after the native login widget has
// bound its account-loaded delegates. Loading an account must not enter a map.
const lobbyClass = new NativeFunction(base.add(0x39479a0), 'pointer', []);
const widgetOwner = new NativeFunction(base.add(0x4ad1a20), 'pointer', ['pointer']);
const showLogin = new NativeFunction(base.add(0x4aa5030), 'void', ['pointer', 'pointer']);
function authenticateLobby(widget, component) {
  if (requested || widget.add(0x738).readS32() !== 3) return false;
  // 1444a583d broadcasts the account-loaded delegate at +440. Check its
  // actual bindings: an initialization hook can miss an earlier/inlined call.
  const delegates = component.add(0x440), count = delegates.add(8).readS32();
  if (delegates.readPointer().isNull() || count < 1 || count > 64) return false;
  if (widget.add(0x720).readPointer().isNull()) return false;
  if ([0x760, 0x768, 0x770, 0x778].some(offset => !widget.add(offset).readPointer().isNull())) return false;
  launcherAuthentication = true;
  try { login(component, ticket); }
  finally { launcherAuthentication = false; }
  report('native_launcher_account_login', {manual_start_required: true});
  return true;
}
let titlePrepared = false, titleOpening = false, titleScan = 0, nextTitleScan = 0;
function prepareTitle(component) {
  if (titlePrepared || requested || Date.now() < nextTitleScan) return;
  const count = base.add(0xb8a1394).readS32();
  const chunks = base.add(0xb8a1380).readPointer();
  if (count < 1 || count > 2000000 || chunks.isNull()) return;
  const klass = lobbyClass(), depth = klass.add(0x38).readS32();
  if (depth < 0 || depth > 128) throw Error('Unexpected lobby class depth');
  const until = Math.min(titleScan + 4096, count);
  for (let index = titleScan; index < until; index++) {
    titleScan=index+1;
    if(titleScan>=count){titleScan=0;nextTitleScan=Date.now()+1000;}
    const chunk = chunks.add((index >>> 16) * 8).readPointer();
    if (chunk.isNull()) continue;
    const object = chunk.add((index & 65535) * 24).readPointer();
    if (object.isNull() || (object.add(8).readU32() & 0x60000030)) continue;
    const type = object.add(0x10).readPointer();
    if (type.isNull() || type.add(0x38).readS32() < depth) continue;
    const supers = type.add(0x30).readPointer();
    if (supers.isNull() || !supers.add(depth * 8).readPointer().equals(klass.add(0x30))) continue;
    const owner = widgetOwner(object);
    if (owner.isNull() || !owner.add(0x830).readPointer().equals(component)) continue;
    const page = object.add(0x738).readS32();
    if (page === 3) {
      if (authenticateLobby(object, component)) titlePrepared = true;
      return;
    }
    if (page >= 0) continue;
    if (page !== -1 || object.add(0x720).readPointer().isNull()) continue;
    if (Date.now() - born < 45000) return;
    // A logo, patch or platform dialog owns the UI until its native callback.
    if ([0x760, 0x768, 0x770, 0x778].some(offset => !object.add(offset).readPointer().isNull())) continue;
    if (titleOpening) return;
    titleOpening = true;
    showLogin(object, ticket);
    report('native_title_login_opened', {page: object.add(0x738).readS32(), manual_start_required: true});
    if (authenticateLobby(object, component)) titlePrepared = true;
    return;
  }
  if (titleScan >= count) { titleScan = 0; nextTitleScan = Date.now() + 1000; }
}
// 144aa36b0 is the native lobby page transition. A return to page 3 starts
// a new title visit; the previous visit's one-shot latch must not suppress it.
Interceptor.attach(base.add(0x4aa5a10), {
  onEnter(a) { this.widget=a[0]; this.previous=a[0].add(0x738).readS32(); this.page=a[1].toInt32(); },
  onLeave() {
    try {
      if (this.page!==3 || this.previous===3 || this.widget.add(0x738).readS32()!==3 ||
          (this.widget.add(8).readU32()&0x60000030)) return;
      const owner=widgetOwner(this.widget);
      if (owner.isNull() || owner.add(0x830).readPointer().isNull()) return;
      requested=false; titlePrepared=false; titleOpening=false; titleScan=0; nextTitleScan=0;
      startTitlePolling();
      report('native_title_login_rearmed', {manual_start_required:true});
    } catch(e) { report('bridge_error', {description:String(e)}); }
  }
});
Interceptor.attach(base.add(0x44a64c0), {
  onEnter(a) { this.count = a[1].add(0x70).readS32(); },
  onLeave() {
    report('native_account_loaded', {character_count: this.count, creation_required: this.count === 0});
  }
});
// Login discovery is needed only during an active title visit. Remove this
// listener after authentication so gameplay ticks never enter its JS callbacks.
// The native page transition above rearms it for a later title visit.
let titleListener=null;
function stopTitlePolling(){
  if(titleListener){titleListener.detach();titleListener=null;}
}
function startTitlePolling(){
 if(titleListener)return;
 titleListener=Interceptor.attach(base.add(0x449e690), {
  onEnter(a) { this.object = a[0]; },
  onLeave() {
    try {
      if(titlePrepared||requested){stopTitlePolling();return;}
      const obj = this.object;
      if ((obj.add(8).readU32() & 0x30) || obj.add(0x7b0).readPointer().isNull()) return;
      // Authenticate the launcher's account through the initialized native UI.
      // Every city/world request still comes from the player's Start Game click.
      prepareTitle(obj);
    } catch (e) { report('bridge_error', {description: String(e)}); }
    finally { if(titlePrepared||requested)stopTitlePolling(); }
  }
 });
}
startTitlePolling();
report('bridge_ready', {character_creation_bypassed: false, existing_character: LAUNCH.existing_character});


// a601a30d: callback renders Key_UI_System_ServerVersionFailed (+0x1008).
Interceptor.attach(base.add(0x3c38f80), {
  onEnter() { report('native_server_version_failure'); }
});
