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
 check([[18123680,"40534883ec20488b194885db74434c8b"],[18263936,"40534883ec20488b4110488b194883c1"],[19593136,"40534883ec20488bd9483bca745e448b"],[20587056,"40574883ec20488b81a0000000488bf9"],[54474752,"4c8bdc4883ec78488b055a0da4084885"],[55545840,"4c8bdc4883ec78488b0562a493084885"],[56024560,"4c8bdc4883ec78488b05428b8c084885"],[56265088,"4c8bdc4883ec78488b05ea0b89084885"],[56265264,"48895c2408574883ec20488b42204533"],[57456288,"4c8bdc4883ec78488b055a7577084885"],[58086976,"488bc44889580848897010574883ec40"],[58090320,"488bc44889580848897010574883ec50"],[58090800,"488bc44889580848897010574883ec70"],[60465760,"4c8bdc4883ec78488b0532184b084885"],[63500832,"48895c24084889742410574883ec2048"],[63596400,"4c8bdc554155498d6ba14881ece80000"],[63786736,"48895c24084889742410574883ec2048"],[64006640,"48895c2408574883ec40488bf933db48"],[64077680,"48895c2408574883ec20488db9000100"],[64082608,"40534883ec204883b96001000000488b"],[64611776,"4056574883ec4848c70100000000498b"],[64733472,"4883ec78e8c79e54fd488bc8e8bfb900"],[65007696,"4885c90f845c030000488bc453415641"],[65117056,"48896c24184889742420574883ec6048"],[65218080,"40534883ec30488bd94885c97464488b"],[65662592,"40555356574154415541564157488d6c"],[65665040,"48895c24104c894c24204c8944241848"],[65667184,"488bc4488970184889782055488d68a1"],[65669536,"48895c2408488974241048897c241855"],[65673696,"40535556574883ec68488be9498bf00f"],[66439568,"488bc44c894018488950104889480855"],[67598832,"4889742418574883ec20f6416501488b"],[67904608,"40564883ec20488bf1e80201f002f30f"],[67942160,"40534883ec20488bd9e8f2eded0280bb"],[67942704,"4c8bdc55564156498dabd8feffff4881"],[67946016,"48895c241048896c2418565741564883"],[67946384,"40534883ec2080792900488bc2488bd9"],[68693776,"48895c24088b4130498bd83b415c744c"],[68698640,"48895c2408488974241048897c241855"],[69842048,"40534883ec3041b003488d542420e8fd"],[70085856,"4c8bdc555341564157498dab18ffffff"],[70125568,"48895c24184889742420574883ec6048"],[70129288,"c6806002000001e85c2908fd4438750b"],[70129295,"e85c2908fd4438750b74e64438753f0f"],[70131448,"c6806002000000e8ec2008fd807dfb00"],[70131455,"e8ec2008fd807dfb0074e6807d2f000f"],[70222480,"48895c2408574883ec40498bd8488bf9"],[70225808,"48895c2408574883ec20c70100000000"],[70274304,"405355565741544883ec704c8da1f800"],[70299152,"4c8bdc498973205541564157498dab38"],[70302864,"48895c24084889742410574883ec2041"],[72563280,"48895c241048896c2418488974242057"],[72570576,"40534883ec20488bd9e822c9feff4885"],[72695920,"48895c24185556574154415541564157"],[72706400,"4056574881ecd8000000488b05b74f28"],[72728336,"4889542410555657488bec4883ec5048"],[72819664,"e90b000000cccccccccccccccccccccc"],[72819680,"405341564881ec88000000488bda4c8b"],[72837184,"48895c2408574883ec20488bf9e8dec7"],[72837568,"48895c2408574883ec20448b812c0200"],[72975872,"405541554881ec880000004c8bea488b"],[72986720,"405355565741564883ec40488b05b608"],[72987472,"e90b000000cccccccccccccccccccccc"],[72987488,"48894c2408555657488d6c24b94881ec"],[73057104,"40555657488d6c24f04881ec10010000"],[73162944,"40555641564881ecb00000004d8bf048"],[73167008,"4c8944241848894c2408555641554157"],[73171296,"40535657415441554883ec204d8be949"],[73173088,"48895c24084889742410574883ec2049"],[73173376,"40565741564883ec504d8bf0488bf248"],[73177408,"48895c241848896c2420565741554156"],[73177712,"48895c2410574883ec20488bda488bf9"],[73190336,"48895c2408574883ec20488bda488bf9"],[73190384,"488974242041564883ec204c8bf2488b"],[73191920,"48895c2408574883ec20488bda488bf9"],[73191968,"415441554883ec484c8bea4c8be1e88d"],[73192480,"4055574157488bec4881ec8000000048"],[73194432,"48895c2408574883ec20488bda488bf9"],[73472960,"48895c2408574883ec20488bd9e8ee36"],[74395424,"48895c2408574883ec20488b01488bd9"],[74410026,"e8f1c6ffff84c075144533c0488bd348"],[74411051,"e8f0c2ffff84c07559488b4c2468488b"],[74412123,"e8c0beffff84c0755b488b8c24b80000"],[79219856,"48895c242055565741554156488d6c24"],[79222384,"48895c2408574883ec20488bd98bfa48"],[79246432,"4056574881ec98000000488b05b784c4"],[79356496,"e97b75feffcccccccccccccccccccccc"],[79409360,"48895c2408574883ec20488b01488bd9"],[83569104,"488974242055574156488dac2430fdff"],[83578109,"ffd34885f6742ebfffffffff8bc7f00f"],[87821472,"4055565741544155415641574881ec00"],[87921904,"40534883ec203b1518ae64067d1e0fb7"],[87940752,"48896c2410488974241848897c242041"],[117083168,"4883ec288b41084c8bc1c1e804a80175"],[117196864,"48895c2408574883ec20488bd9e8ce43"],[121449936,"48895c240848896c2410488974241848"],[129103408,"48895c2408574883ec20488b5930488b"],[73070918,"488d55c0488bcee87edaffff41c68588"],[128703840,"48894c24085355565741574883ec3048"],[27836688,"488b42204533c04885c0410f95c04c03"],[73048720,"40554881eca0000000488be9e81f7906"],[58041792,"48895c24084889742410574883ec4033"],[73049680,"48895c2408574883ec20488bda488bf9"],[54702864,"488b42204533c04885c0410f95c04c03"],[73051728,"40554881eca0000000488be9e85f6d06"],[58043344,"48895c24084889742410574883ec4033"],[73052752,"48895c2420574883ec60488b05c70623"],[73051648,"40574883ec20488bf9e8b26d0600488b"],[68494304,"48895c24084889742410574883ec2048"],[73519568,"4c8bdc41564881ecb0000000488b8188"],[71324400,"e93b6bfdffcccccccccccccccccccccc"],[71155248,"448b51044c8bda4c8bc94585d20f84a5"],[71151632,"48895c24105556574154415541564157"],[71154576,"4885c90f848702000048894c24085541"],[64469008,"488d0559e92d0548894210488d4218f2"],[18250848,"488d4108c3cccccccccccccccccccccc"],[18250864,"488b0133d248ff6018cccccccccccccc"],[18252784,"40534883ec20488d05531def07488bd9"],[57994384,"488bc4534883ec5048897010488bda48"],[72981760,"48895c24084889742410574883ec2041"],[57995184,"48895c2420574883ec50488974246033"],[72980336,"48896c24104889742418574883ec2049"],[58229600,"488bc44889580848897010574883ec50"],[73435088,"488954241048894c24085341554883ec"],[70057632,"48895c24104889742418574883ec7048"],[70062272,"48895c2420574883ec20488b018bda48"],[70056384,"48895c24104889742418574883ec2048"],[129101584,"83b908020000007e54488b8100020000"],[82938857,"e8d26d3bff488bcb8b10e8c8833bff48"],[71298512,"48895c24084889742410574883ec2048"],[73433984,"48895c2408574883ec20488bda488bf9"],[73434080,"405541544881ec980000004c8be2488b"],[58229968,"48895c24104889742418574883ec2048"],[68882224,"8b41304c8bd1440fb60a3b415c743b48"],[70062016,"48895c2408574883ec20488b018bda48"],[70062480,"ff9018030000488bcee822582a008998"],[82938840,"807b6800751a41b001488d542430488b"],[82904315,"e8c00a3cff498d8f600700008bd3488b"],[76522043,"e8806d9dff488bd6488bcf488b5c2438"],[76525709,"e82e5f9dff488d4c2440e804db84fc48"],[83012969,"e852623aff498b4500498bcd488b15fc"],[70733872,"4883ec28448b49044c8bd24c8bc14585"],[70888144,"e95ba5fdffcccccccccccccccccccccc"],[73506912,"4c8bdc554156498dab58ffffff4881ec"],[57964816,"48895c24084889742410574883ec400f"],[57965056,"48895c24084889742410574883ec400f"],[57965296,"488bc44889580848897010574883ec40"],[57965664,"48895c24084889742410574883ec400f"],[57966016,"48895c2408488974241048897c241855"],[57967136,"48895c24084889742410574883ec4033"],[57967488,"488bc44889580848897010574883ec50"],[58169632,"48895c24104889742418574883ec2033"],[58172816,"48895c24084889742410574883ec4033"],[58173456,"48895c2408488974241048897c241855"],[72909984,"48895c241048896c2418574156415748"],[72910480,"48895c240848896c2410488974241857"],[72910560,"48895c2410488974241848897c242041"],[72928624,"48895c2408574883ec20488bd9e83e4e"],[72957680,"48895c2418565741574883ec40450fb6"],[72957952,"48895c240848896c2410488974241857"],[72960304,"48895c241848897c242041564883ec30"],[72960592,"48895c2418564883ec30488bf2e85ed1"],[72960784,"48895c24185556574154415541564157"],[72964192,"48894c2408555356574156488d6c24c9"],[72965008,"48894c2408555356574156488d6c24c9"],[72967664,"405553564157488d6c24c14881ecf800"],[72968416,"48896c2420564883ec30488beae8ceb2"],[73307248,"48895c2408574883ec20488bfa488bd9"],[73313680,"48895c2408574883ec20488bfa488bd9"],[73333872,"48895c241048896c2418488974242057"],[73334400,"48895c24084889742410574883ec3048"],[73334848,"48894c240855564156488d6c24b94881"],[73337232,"48895c24084889742410574883ec2048"],[73337344,"405341574883ec38488bda4c8bf9e8ad"],[85945392,"48895c241848897c242055488bec4883"],[128335104,"48895c24084889742410574883ec2048"],[71662704,"80b978020000000f95c004028802488b"],[67736112,"40574883ec2080b96004000003488bf9"],[71495952,"40534883ec20488b99500100004885db"],[70615040,"48895c24084889742410574883ec2048"],[18262496,"4c8bdc4883ec78488b05e27fd30a4885"],[18371296,"4c8bdc4883ec78488b05d2efd80a4885"],[18262448,"4885d2741d486342384c8d42303b4138"],[87964496,"40555356574154415541564157488dac"],[69035808,"4053574881ecb8000000488b05f75160"],[117182064,"4055565741544157488dac24a0feffff"],[117196032,"440fb64160410fb6c0c0e8073ac27413"],[117196080,"4c8bdc564881ec00010000488b05e673"],[119795280,"48895c2418555657415641574881ec00"],[119795920,"48895c2418555657415641574881ec00"],[119232448,"48895c2408574883ec30488b010f57c0"],[117174320,"4883ec28488b05f553f5044885c0751a"],[71484304,"405541564157488d6c24b94881ecd000"],[71491024,"405557488d6c24b14881ecf800000048"],[70835600,"48895c2408574883ec20488b02488bf9"],[55159968,"66c742010000488bc2c60203c3cccccc"],[71473872,"40534883ec20488bd9e8d248b802488b"],[81757536,"40555741544156488d6c24e84881ec18"],[68644096,"48895c2408574883ec30488bb9180300"],[68641936,"48895c241848897c242041564883ec30"],[68739504,"8b81b00400004c8bd9440fb6d23b81dc"],[24879808,"448b49044585c974448b0185c0783e3b"],[68643440,"8b81980200004c8bc93b81c402000074"],[81758961,"e80ae237ff84c00f84980000004883c3"],[68644130,"e869f7ffffb203488bcf488bd8e87c74"],[68644143,"e87c740100394308488d4c24200f9cc3"],[24920800,"488d4128c3cccccccccccccccccccccc"],[56032352,"4c8bdc4883ec78488b05b26c8c084885"],[57505264,"40534883ec20488b01488d5970ff90d0"],[57505504,"4c8bdc4883ec78488b0522b676084885"],[57974352,"48895c2418555657415641574883ec40"],[59649392,"48895c24104889742418574883ec2033"],[59788256,"4c8bdc4883ec78488b05eaf354084885"],[63363136,"4885d20f84d4090000488bc455564154"],[68690256,"48895c2420895424105556574883ec40"],[68697360,"40534883ec204c63c2b207e8f0f1ffff"],[68705856,"48895c2408574883ec308bda488bf9e8"],[72945120,"48895c240848896c2410488974241857"],[72952064,"48894c24085357415441554883ec3845"],[73665920,"4883c128e9f7acb2fccccccccccccccc"],[81006256,"48895c2408574883ec208bf9e86f6d81"],[85502688,"48896c24184889742420574883ec2048"],[72952048,"0fb644242888442428e902000000cccc"],[57518832,"40534883ec20488b194885db743ee87d"],[63919935,"488b1dca9f23084883bba00200000075"],[19947504,"448b0d4da7af0a4585c9744a488b053d"],[19941312,"40534883ec20488bd9e8221800004885"],[19901568,"48895c24088b81d800000033db4c8bd9"],[19901904,"48895c240848896c2410488974241857"],[19180644,"48895c2468488974247048897c2450e8"],[19165396,"48895c2468488974247048897c2450e8"],[54269328,"4c8bdc4883ec78488b056a31a8084885"],[85943264,"48895c2408574883ec30488bd9488954"],[19593568,"4055565741564883ec2844894108418b"],[19593264,"48895c240848896c2410488974241857"],[19595008,"48895c24084889742410574883ec3048"],[19595536,"48895c240848896c2410488974241857"],[19586640,"48895c24084889742410574883ec2048"],[74377760,"4053555741564883ec5880b9e8010000"],[74384576,"48894c240855564155488d6c24b94881"],[73518160,"4c8bdc5541564881ec88000000488b81"],[73516992,"4c8bdc5541564881ec88000000488b81"],[74387280,"40534883ec20488b8198000000488bd9"],[68892080,"4c8bc980fa010f859c0000008b818000"],[69034240,"488bc44889581048897018574883ec70"],[68900464,"48895c24105556574154415541564157"],[68903254,"498b06498bceff90880100004885c00f"],[68905355,"33c0488945f848894500488945084889"],[68905404,"4c8d45f8488d542430488bc8ffd3488d"],[21482208,"40534883ec40488b0133d24c897c2420"],[56634352,"4c8bdc4883ec78488b05ea9183084885"],[56643248,"4c8bdc4883ec78488b05627583084885"],[56664256,"4c8bdc4883ec78488b05aa2583084885"],[56720176,"4c8bdc4883ec78488b05da4c82084885"],[56870288,"4c8bdc4883ec78488b05d21980084885"],[61351696,"4c8bdc4883ec78488b057a183e084885"],[61351872,"4c8bdc4883ec78488b05fa173e084885"],[61987056,"4883c1b0e927030000cccccccccccccc"],[61989632,"4056574883ec4880b9b2010000010fb6"],[62132544,"488bc44c8948204c8940184889501048"],[62145392,"488bc44c8948204c8940184889501048"],[62150896,"48895c24084488442418488954241055"],[71223533,"418b8638070000488d4c24484881c6f8"],[71292736,"4883ec2880b96404000000740b8b8160"],[71428285,"488d059cf06d0548898798030000488d"],[71430384,"8b81b8040000c3cccccccccccccccccc"],[71646513,"8982500800008b8f200a0000ffc04983"],[71761456,"48895c2420555657488dac24b0fcffff"],[71767808,"40555356574154415541564157488bec"],[71769712,"48895c2408574883ec20488bfa4c8bc1"],[74842432,"488bc441554883ec4080b98402000002"],[76483568,"48895c24205556574881ecd000000048"],[76484080,"48895c2418488974242055574156488d"],[76485344,"48895c2418574881ecc0000000488b05"],[76485760,"40555357488d6c24b94881ecf0000000"],[113388624,"40564883ec20448b894c020000488bf1"],[128416912,"4885d20f84a70200005553488d6c24b1"],[77007056,"4885d20f849d04000055564155488bec"],[77008256,"4885d20f84990400005541564157488d"],[76881520,"48895c2418488974242055574156488d"],[68872624,"48895c24184c894c2420555657415441"],[68873869,"e88e40540084c00f859d000000488b06"],[77007329,"e8cadf83ff8b5dd8eb0c8bdf48897dd0"],[77008448,"e88b8a4aff4885c00f84a903000033c0"],[76881707,"e8b07a4cff4885c07434488b8e780700"]]);
 check([[0x49512e0,'4055535641564157488bec4883ec704c'],[0x49513a5,'e836864cff4c8bf84885c074294863f7']]);
 check([[0x497e810,'405553564156488d6c24c14881ec8800'],[0x497e915,'e8c6b049ff4c8bf84885c074294863f7']]);
 check([[82670672,"48896c2418574883ec20488ba9c00300"],[82671072,"48896c2410488974241848897c242041"],[68653392,"48895c24084889742410574883ec308b"],[76548656,"40574883ec204883b95807000000488b"]]);
 check([[73493344,"40534883ec40488b8188010000488bda"],[72846576,"405641564883ec684c8bf2488bf1e8bd"],[72846560,"e90b000000cccccccccccccccccccccc"]]);
 check([[72631024,"405541544881ec980000004c8be2488b"],[72632032,"48895c242041564883ec304c8bf2488b"],[73248976,"40535641574881ecd0000000410fb6d8"],[64436800,"48895c24084889742410574883ec2048"],[73473216,"48895c2408574883ec20488bd9e8ee35"]]);
 check([[77066352,"48895c2418488974242055574156488d"],[77066539,"e8b0a849ff4885c07434488b8e780700"]]);
 check([[79417760,"48895c24184889742420574883ec2048"]]);
 check([[73255904,"488954241048894c2408555356415548"],[73259072,"488d91d000000048634a08488b0248c1"],[65113200,"48895c241848896c2420574883ec2048"],[77150480,"48895c2410574883ec20488bd94885c9"],[79323152,"40534883ec20488b018bdaff50104885"],[73253744,"4055535641564157488dac24e0feffff"],[73258816,"48895c2408574883ec20488bf9e86e7b"],[75407008,"40555357488bec4881ec80000000488b"],[75408512,"48895c2410574881ec80000000488b05"],[68837184,"48895c2408574883ec308bda488bf9e8"],[68837008,"40574883ec20488d7978448bc285d27f"],[68837552,"8b81e00000004c8bd13b810c01000074"],[68837664,"48895c24084889742410574883ec308b"],[68838096,"48895c2408574883ec208b81e0000000"]]);
 check([[56710240,"4c8bdc4883ec78488b057a7482084885"],[56922832,"4c8bdc4883ec78488b05d24e7f084885"],[56821728,"4c8bdc4883ec78488b0532cb80084885"],[71880320,"4885d20f84c901000056574883ec3848"],[71880384,"4839380f84f10000004883c008483bc2"],[71880585,"8b86900100008987b804000048636b08"],[71880634,"488bd6488d8f68040000e81755cdfc48"],[71411564,"c783b8040000ffffffff4088b3d80400"],[71418636,"448b8eb80400004c8d0506b6c30441ff"],[71672646,"488bb1000a00004885f60f84ab000000"],[71833578,"488b9998000000488bf94885db0f84a8"]]);
 check([[74379360,"40534883ec60488b05bbc80e074833c4"]]);
 check([[57998720,"4c8bdc534883ec4033c049896b084989"],[72978752,"44884c2420448844241848894c240855"],[77682976,"4c8944241848894c2408535556574154"],[77685616,"4885c90f841503000048895424105641"],[67640368,"48895c24084889742410574883ec2048"]]);
 check([[79771056,"4885d20f846f03000048895c24185648"],[60629504,"4c8bdc4883ec78488b056ab248084885"],[57538048,"4c8bdc4883ec78488b05cadb76084885"],[63771840,"40534883ec20e8f52ccdff488bd84883"],[84431728,"4c8bdc498953104d8943184d894b2053"],[82294128,"48895c240848896c2410488974241857"]]);
 const expectedDelegateSlots=[20388672,18250848,18250864,18252784];
 for(let i=0;i<expectedDelegateSlots.length;i++)
  if(!image.add(0x91be4b8+i*8).readPointer().equals(image.add(expectedDelegateSlots[i])))
   throw Error('Native title delegate vtable mismatch at slot '+i);
 const boundaryClassSlots=[54508336,18123920,87922480,26331504];
 for(let i=0;i<boundaryClassSlots.length;i++)
  if(!image.add(0x985c460+i*8).readPointer().equals(image.add(boundaryClassSlots[i])))
   throw Error('Native boundary class vtable mismatch at slot '+i);
 const matchingClassSlots=[[161336944,0,55930736],[161336944,8,18123920],[161336944,16,87922480],[161336944,24,26331504],[161336944,32,18227424],[161336944,40,117082992],[161336944,48,87945296],[161336944,56,18123920],[161398232,0,55961472],[161398232,8,18123920],[161398232,16,87922480],[161398232,24,26331504],[161398232,32,18227424],[161398232,40,87945264],[161398232,48,87945296],[161398232,56,18123920],[161641264,0,56160192],[161641264,8,18123920],[161641264,16,87922480],[161641264,24,26331504],[161641264,32,18227424],[161641264,40,87945264],[161641264,48,87945296],[161641264,56,18123920],[164249272,0,58047120],[164249272,8,18123920],[164249272,16,87922480],[164249272,24,26331504],[164249272,32,18227424],[164249272,40,87945264],[164249272,48,87945296],[164249272,56,18123920],[164278320,0,58096032],[164278320,8,18123920],[164278320,16,87922480],[164278320,24,26331504],[164278320,32,18227424],[164278320,40,87945264],[164278320,48,87945296],[164278320,56,18123920],[164278320,936,73191920],[164278320,952,73190336],[164288880,0,58079536],[164288880,8,18123920],[164288880,16,87922480],[164288880,24,26331504],[164288880,32,18227424],[164288880,40,87945264],[164288880,48,87945296],[164288880,56,18123920]];
 for(const [table,offset,target] of matchingClassSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native matching class vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const fieldBossSchedulerSlots=[55712144,18123920,87922480,26331504];
 for(let i=0;i<fieldBossSchedulerSlots.length;i++)
  if(!image.add(0x999dab0+i*8).readPointer().equals(image.add(fieldBossSchedulerSlots[i])))
   throw Error('Native field-boss scheduler vtable mismatch at slot '+i);
 const activityServiceSlots=[[164252544,0,58042480],[164252544,8,18123920],[164252544,16,87922480],[164252544,24,26331504],[164252544,32,18227424],[164252544,40,87945264],[164252544,48,87945296],[164252544,56,18123920],[164246040,0,58044176],[164246040,8,18123920],[164246040,16,87922480],[164246040,24,26331504],[164246040,32,18227424],[164246040,40,87945264],[164246040,48,87945296],[164246040,56,18123920]];
 for(const [table,offset,target] of activityServiceSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native activity service vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const endgameVtableSlots=[[171240048,0,64469008],[171240048,8,18250848],[171240048,16,18250864],[171240048,24,18252784],[164220456,0,57999504],[164220456,8,18123920],[164220456,16,87922480],[164220456,24,26331504],[164220456,32,18227424],[164220456,40,87945264],[164220456,48,87945296],[164220456,56,18123920],[164391896,0,58230640],[164391896,8,18123920],[164391896,16,87922480],[164391896,24,26331504],[164391896,32,18227424],[164391896,40,87945264],[164391896,48,87945296],[164391896,56,18123920]];
 for(const [table,offset,target] of endgameVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native endgame vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const erosionReloginSlots=[[164391896,616,87821472],[164391896,800,73434080]];
 for(const [table,offset,target] of erosionReloginSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native erosion relogin vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const threeChainVtableSlots=[[152822968,0,20388672],[152822968,8,18250848],[152822968,16,18250864],[152822968,24,18252784],[164179064,0,57990288],[164179064,616,87821472],[164197360,0,57954528],[164197360,616,87821472],[164335696,0,58178064],[164335696,616,87821472],[162726128,0,56806224],[162726128,8,18123920],[162726128,16,87922480],[162726128,24,26331504],[162726128,32,18227424],[162726128,40,117082992],[162726128,48,87945296],[162726128,56,18123920],[162726128,64,18293072],[162726128,72,38680048],[162726128,80,18123920],[162726128,88,18123920],[162786312,0,56841664],[162786312,8,18123920],[162786312,16,87922480],[162786312,24,26331504],[162786312,32,18227424],[162786312,40,117082992],[162786312,48,87945296],[162786312,56,18123920],[162786312,64,18293072],[162786312,72,38680048],[162786312,80,18123920],[162786312,88,18123920],[162065032,0,56405216],[162065032,8,18123920],[162065032,16,87922480],[162065032,24,26331504],[162065032,32,18227424],[162065032,40,117082992],[162065032,48,87945296],[162065032,56,18123920],[162065032,64,18293072],[162065032,72,38680048],[162065032,80,18123920],[162065032,88,18123920],[162726128,1976,71540864],[162726128,2032,71637360],[162726128,2080,71489632],[162726128,2216,71483568],[162786312,1976,71481984],[162786312,2032,71481936],[162786312,2080,71489632],[162786312,2216,71483568],[162065032,1296,70700800]];
 for(const [table,offset,target] of threeChainVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native mission/inventory/fortress vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const remainingOfflineSlots=[[164179064,0,57990288],[164179064,616,87821472],[164179064,952,72952048],[163622488,712,73665920],[163622488,720,24920800],[163622488,752,57505264],[152760736,0,19903568],[152760736,8,18123920],[152760736,16,87922480],[152760736,24,26331504],[152760736,768,19901568],[152759936,0,19904016],[152759936,8,18123920],[152759936,16,87922480],[152759936,24,26331504],[152759936,768,19901904],[164678176,0,58432720],[164678176,8,18123920],[164678176,16,87922480],[164678176,24,26331504],[164678176,392,20587056],[153038888,0,21464096],[153038888,8,18123920],[153038888,16,87922480],[153038888,24,21474304],[153038888,32,18227424],[153038888,40,87945264],[153038888,48,87945296],[153038888,56,18123920],[153038888,64,18293072],[153038888,72,119623728],[153038888,80,18123920],[153038888,88,18123920],[153038888,1104,119761296],[162519392,16,71430384],[170135008,0,61354960],[170135008,392,113388624],[170135008,1360,76485760]];
 for(const [table,offset,target] of remainingOfflineSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native remaining offline vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const vaultExitVtableSlots=[[170505352,1360,82664048],[167091168,0,60011168]];
 for(const [table,offset,target] of vaultExitVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native vault exit vtable mismatch');
 const weaponExperienceVtableSlots=[[164126016,1576,72846560]];
 for(const [table,offset,target] of weaponExperienceVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native weapon experience vtable mismatch');
 const dailyChallengeVtableSlots=[[164086432,760,72631024],[164086432,752,72631984],[164308816,1016,73248976]];
 for(const [table,offset,target] of dailyChallengeVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge vtable mismatch');
 const dailyChallengeUiVtableSlots=[[165884768,0,59282688],[165884768,392,113388624],[165884768,616,87821472],[166658992,0,59716864],[166658992,392,87435216],[166658992,616,87821472],[164308816,0,58140768],[164308816,392,87435216],[164308816,616,87821472],[164308816,992,73259072]];
 for(const [table,offset,target] of dailyChallengeUiVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge UI vtable mismatch');
 // Preserve this exact pre-hook proof for the later name-display listener.
 const nameDisplayAccountLoaded=Object.freeze({rva:0x455bf10,signature:'4889542410555657488bec4883ec5048'});
 check([[nameDisplayAccountLoaded.rva,nameDisplayAccountLoaded.signature]]);
 let worldObserverError=null;
 try{check([[60471408,"48895c24104889742418574883ec2033"],[60471872,"48895c24104889742418574883ec2033"],[64272208,"40534883ec40488b59284885db744048"],[64303648,"8b41383b41647446448b41784c8d5168"],[72822288,"40535741574881ec80000000440fb6fa"],[72842688,"48895c24084889742410574883ec4048"],[72842832,"40555356574154415541564157488d6c"],[73057104,"40555657488d6c24f04881ec10010000"],[73064576,"4c8bdc555641554156498dabf8feffff"],[82805360,"488bc448895818555657415441554156"]]);}catch(error){worldObserverError=String(error);}
 send({event:'native_entry_signatures_ready',scope:'786341-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras',required_code_entries:341,
  remaining_offline_code_entries:71,remaining_offline_vtable_slots:remainingOfflineSlots.length,
  cosmetic_shop_code_entries:8,
  shop_slot_code_entries:9,three_chain_code_entries:56,three_chain_vtable_slots:threeChainVtableSlots.length,
  erosion_relogin_code_entries:12,erosion_relogin_vtable_slots:erosionReloginSlots.length,
  endgame_code_entries:20,endgame_vtable_slots:endgameVtableSlots.length,
  activity_query_code_entries:10,activity_service_vtable_slots:activityServiceSlots.length,
  delegate_slots:expectedDelegateSlots.length,boundary_class_slots:boundaryClassSlots.length,world_observer_available:worldObserverError===null});
 return Object.freeze({worldObserverError,nameDisplayAccountLoaded,outpostCachedMarkerVerified:true,vaultInitialResultVerified:true,etaScheduleBootstrapVerified:true,outpostExplosionMarkerVerified:true,weaponFPreviewPurchaseVerified:true,vaultAdditionalVerified:true,dailyChallengeUiVerified:true,paintPreviewLookupVerified:true,weaponPaintPreviewLookupVerified:true,vaultExitVerified:true,weaponExperienceVerified:true,dailyChallengeRefreshVerified:true,cosmeticShopLookupVerified:true,cosmeticExtrasVerified:true,scheduledExtrasVerified:true,recommendationPreviewVerified:true,characterExtrasVerified:true,shopSlotPurchaseVerified:true,missionBridgeVerified:true,inventoryBridgeVerified:true,fortressBridgeVerified:true,instanceBridgeVerified:true,sessionBridgeVerified:true,activityQueriesVerified:true,vesselBridgeVerified:true,erosionBridgeVerified:true,fieldDifficultyBridgeVerified:true,erosionBootstrapVerified:true,erosionDifficultyIsolationVerified:true,fieldLootBridgeVerified:true,fieldBossBridgeVerified:true,shopVisibilityVerified:true,wallcrasherModeBridgeVerified:true});
})();
'use strict';
// Exact-build process-local bridge. Never supplies a character or edits game files.
const base = Process.mainModule.base;
const born = Date.now();
let requested = false;
let launcherAuthentication = false;
function report(event, fields = {}) { send({event, ...fields}); }
Interceptor.attach(base.add(0x3d0a9f0), {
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
const originalLogin = new NativeFunction(base.add(0x4556960), 'void', ['pointer', 'pointer']);
const isLocalLogin = new NativeFunction(base.add(0x3e32620), 'bool', ['pointer']);
const worldOf = new NativeFunction(base.add(0x13a2230), 'pointer', ['pointer']);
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
Interceptor.replace(base.add(0x4556960), loginGuard);
const login = new NativeFunction(base.add(0x4556960), 'void', ['pointer', 'pointer']);
// The native login widget binds the account-loaded delegate in 144aa6ad0.
// Logging in before that widget exists loses the needs-creation transition.
// Reuse the launcher's authenticated account after the native login widget has
// bound its account-loaded delegates. Loading an account must not enter a map.
const lobbyClass = new NativeFunction(base.add(0x39aa260), 'pointer', []);
const widgetOwner = new NativeFunction(base.add(0x4bbb0d0), 'pointer', ['pointer']);
const showLogin = new NativeFunction(base.add(0x4b8cc90), 'void', ['pointer', 'pointer']);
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
  const count = base.add(0xba24314).readS32();
  const chunks = base.add(0xba24300).readPointer();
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
Interceptor.attach(base.add(0x4b8d670), {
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
Interceptor.attach(base.add(0x455bf10), {
  onEnter(a) { this.accountComponent=a[0]; this.count = a[1].add(0x70).readS32(); },
  onLeave() {
    report('native_account_loaded', {character_count: this.count, creation_required: this.count === 0});
    if(typeof LauncherPeriodRewards!=='undefined')LauncherPeriodRewards.onAccountLoaded(this.accountComponent);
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
 titleListener=Interceptor.attach(base.add(0x4554070), {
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
Interceptor.attach(base.add(0x3ca6770), {
  onEnter() { report('native_server_version_failure'); }
});
