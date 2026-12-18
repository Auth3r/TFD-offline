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
 check([[18123680,"40534883ec20488b194885db74434c8b"],[18263936,"40534883ec20488b4110488b194883c1"],[19593184,"40534883ec20488bd9483bca745e448b"],[20587104,"40574883ec20488b81a0000000488bf9"],[54475728,"4c8bdc4883ec78488b058a29a4084885"],[55546816,"4c8bdc4883ec78488b0592c093084885"],[56025392,"4c8bdc4883ec78488b0502a88c084885"],[56265968,"4c8bdc4883ec78488b057a2889084885"],[56266144,"48895c2408574883ec20488b42204533"],[57457280,"4c8bdc4883ec78488b057a9177084885"],[58087968,"488bc44889580848897010574883ec40"],[58091312,"488bc44889580848897010574883ec50"],[58091792,"488bc44889580848897010574883ec70"],[60467600,"4c8bdc4883ec78488b0502314b084885"],[63502848,"48895c24084889742410574883ec2048"],[63598416,"4c8bdc554155498d6ba14881ece80000"],[63788752,"48895c24084889742410574883ec2048"],[64008656,"48895c2408574883ec40488bf933db48"],[64079696,"48895c2408574883ec20488db9000100"],[64084624,"40534883ec204883b96001000000488b"],[64613792,"4056574883ec4848c70100000000498b"],[64735488,"4883ec78e8179754fd488bc8e8bfb900"],[65009712,"4885c90f845c030000488bc453415641"],[65119072,"48896c24184889742420574883ec6048"],[65220096,"40534883ec30488bd94885c97464488b"],[65664656,"40555356574154415541564157488d6c"],[65667104,"48895c24104c894c24204c8944241848"],[65669248,"488bc4488970184889782055488d68a1"],[65671600,"48895c2408488974241048897c241855"],[65675760,"40535556574883ec68488be9498bf00f"],[66441632,"488bc44c894018488950104889480855"],[67600960,"4889742418574883ec20f6416501488b"],[67906736,"40564883ec20488bf1e8d209f002f30f"],[67944288,"40534883ec20488bd9e8c2f6ed0280bb"],[67944832,"4c8bdc55564156498dabd8feffff4881"],[67948144,"48895c241048896c2418565741564883"],[67948512,"40534883ec2080792900488bc2488bd9"],[68695952,"48895c24088b4130498bd83b415c744c"],[68700816,"48895c2408488974241048897c241855"],[69844016,"40534883ec3041b003488d542420e8fd"],[70087824,"4c8bdc555341564157498dab18ffffff"],[70127536,"48895c24184889742420574883ec6048"],[70131256,"c6806002000001e8dc2108fd4438750b"],[70131263,"e8dc2108fd4438750b74e64438753f0f"],[70133416,"c6806002000000e86c1908fd807dfb00"],[70133423,"e86c1908fd807dfb0074e6807d2f000f"],[70224448,"48895c2408574883ec40498bd8488bf9"],[70227776,"48895c2408574883ec20c70100000000"],[70276272,"405355565741544883ec704c8da1f800"],[70301120,"4c8bdc498973205541564157498dab38"],[70304832,"48895c24084889742410574883ec2041"],[72565248,"48895c241048896c2418488974242057"],[72572544,"40534883ec20488bd9e822c9feff4885"],[72697936,"48895c24185556574154415541564157"],[72708416,"4056574881ecd8000000488b05d76728"],[72730352,"4889542410555657488bec4883ec5048"],[72821680,"e90b000000cccccccccccccccccccccc"],[72821696,"405341564881ec88000000488bda4c8b"],[72839200,"48895c2408574883ec20488bf9e8dec3"],[72839584,"48895c2408574883ec20448b812c0200"],[72977952,"405541554881ec880000004c8bea488b"],[72988800,"405355565741564883ec40488b059620"],[72989552,"e90b000000cccccccccccccccccccccc"],[72989568,"48894c2408555657488d6c24b94881ec"],[73059184,"40555657488d6c24f04881ec10010000"],[73165024,"40555641564881ecb00000004d8bf048"],[73169088,"4c8944241848894c2408555641554157"],[73173376,"40535657415441554883ec204d8be949"],[73175168,"48895c24084889742410574883ec2049"],[73175456,"40565741564883ec504d8bf0488bf248"],[73179488,"48895c241848896c2420565741554156"],[73179792,"48895c2410574883ec20488bda488bf9"],[73192416,"48895c2408574883ec20488bda488bf9"],[73192464,"488974242041564883ec204c8bf2488b"],[73194000,"48895c2408574883ec20488bda488bf9"],[73194048,"415441554883ec484c8bea4c8be1e88d"],[73194560,"4055574157488bec4881ec8000000048"],[73196512,"48895c2408574883ec20488bda488bf9"],[73475040,"48895c2408574883ec20488bd9e89e32"],[74397552,"48895c2408574883ec20488b01488bd9"],[74412154,"e8f1c6ffff84c075144533c0488bd348"],[74413179,"e8f0c2ffff84c07559488b4c2468488b"],[74414251,"e8c0beffff84c0755b488b8c24b80000"],[79222032,"48895c242055565741554156488d6c24"],[79224560,"48895c2408574883ec20488bd98bfa48"],[79248608,"4056574881ec98000000488b05379cc4"],[79358672,"e97b75feffcccccccccccccccccccccc"],[79411536,"48895c2408574883ec20488b01488bd9"],[83571472,"488974242055574156488dac2430fdff"],[83580477,"ffd34885f6742ebfffffffff8bc7f00f"],[87824112,"4055565741544155415641574881ec00"],[87924544,"40534883ec203b15c8c364067d1e0fb7"],[87943392,"48896c2410488974241848897c242041"],[117087552,"4883ec288b41084c8bc1c1e804a80175"],[117201248,"48895c2408574883ec20488bd9e8ce43"],[121454464,"48895c240848896c2410488974241848"],[129109264,"48895c2408574883ec20488b5930488b"],[73072998,"488d55c0488bcee87edaffff41c68588"],[128709552,"48894c24085355565741574883ec3048"],[27836560,"488b42204533c04885c0410f95c04c03"],[73050800,"40554881eca0000000488be9e81f7906"],[58042784,"48895c24084889742410574883ec4033"],[73051760,"48895c2408574883ec20488bda488bf9"],[54703792,"488b42204533c04885c0410f95c04c03"],[73053808,"40554881eca0000000488be9e85f6d06"],[58044336,"48895c24084889742410574883ec4033"],[73054832,"48895c2420574883ec60488b05a71e23"],[73053728,"40574883ec20488bf9e8b26d0600488b"],[68496432,"48895c24084889742410574883ec2048"],[73521648,"4c8bdc41564881ecb0000000488b8188"],[71326368,"e93b6bfdffcccccccccccccccccccccc"],[71157216,"448b51044c8bda4c8bc94585d20f84a5"],[71153600,"48895c24105556574154415541564157"],[71156544,"4885c90f848702000048894c24085541"],[64471024,"488d0579f22d0548894210488d4218f2"],[18250848,"488d4108c3cccccccccccccccccccccc"],[18250864,"488b0133d248ff6018cccccccccccccc"],[18252784,"40534883ec20488d05532eef07488bd9"],[57995376,"488bc4534883ec5048897010488bda48"],[72983840,"48895c24084889742410574883ec2041"],[57996176,"48895c2420574883ec50488974246033"],[72982416,"48896c24104889742418574883ec2049"],[58230592,"488bc44889580848897010574883ec50"],[73437168,"488954241048894c24085341554883ec"],[70059600,"48895c24104889742418574883ec7048"],[70064240,"48895c2420574883ec20488b018bda48"],[70058352,"48895c24104889742418574883ec2048"],[129107440,"83b908020000007e54488b8100020000"],[82941225,"e8426c3bff488bcb8b10e838823bff48"],[71300480,"48895c24084889742410574883ec2048"],[73436064,"48895c2408574883ec20488bda488bf9"],[73436160,"405541544881ec980000004c8be2488b"],[58230960,"48895c24104889742418574883ec2048"],[68884400,"8b41304c8bd1440fb60a3b415c743b48"],[70063984,"48895c2408574883ec20488b018bda48"],[70064448,"ff9018030000488bcee852582a008998"],[82941208,"807b6800751a41b001488d542430488b"],[82906683,"e830093cff498d8f600700008bd3488b"],[76524171,"e8e06c9dff488bd6488bcf488b5c2438"],[76527837,"e88e5e9dff488d4c2440e8b4d284fc48"],[83015337,"e8c2603aff498b4500498bcd488b15bc"],[70735840,"4883ec28448b49044c8bd24c8bc14585"],[70890112,"e95ba5fdffcccccccccccccccccccccc"],[73508992,"4c8bdc554156498dab58ffffff4881ec"],[57965808,"48895c24084889742410574883ec400f"],[57966048,"48895c24084889742410574883ec400f"],[57966288,"488bc44889580848897010574883ec40"],[57966656,"48895c24084889742410574883ec400f"],[57967008,"48895c2408488974241048897c241855"],[57968128,"48895c24084889742410574883ec4033"],[57968480,"488bc44889580848897010574883ec50"],[58170624,"48895c24104889742418574883ec2033"],[58173808,"48895c24084889742410574883ec4033"],[58174448,"48895c2408488974241048897c241855"],[72912064,"48895c241048896c2418574156415748"],[72912560,"48895c240848896c2410488974241857"],[72912640,"48895c2410488974241848897c242041"],[72930704,"48895c2408574883ec20488bd9e83e4e"],[72959760,"48895c2418565741574883ec40450fb6"],[72960032,"48895c240848896c2410488974241857"],[72962384,"48895c241848897c242041564883ec30"],[72962672,"48895c2418564883ec30488bf2e85ed1"],[72962864,"48895c24185556574154415541564157"],[72966272,"48894c2408555356574156488d6c24c9"],[72967088,"48894c2408555356574156488d6c24c9"],[72969744,"405553564157488d6c24c14881ecf800"],[72970496,"48896c2420564883ec30488beae8ceb2"],[73309328,"48895c2408574883ec20488bfa488bd9"],[73315760,"48895c2408574883ec20488bfa488bd9"],[73335952,"48895c241048896c2418488974242057"],[73336480,"48895c24084889742410574883ec3048"],[73336928,"48894c240855564156488d6c24b94881"],[73339312,"48895c24084889742410574883ec2048"],[73339424,"405341574883ec38488bda4c8bf9e8ad"],[85947920,"48895c241848897c242055488bec4883"],[128340560,"48895c24084889742410574883ec2048"],[71664672,"80b978020000000f95c004028802488b"],[67738240,"40574883ec2080b96004000003488bf9"],[71497920,"40534883ec20488b99500100004885db"],[70617008,"48895c24084889742410574883ec2048"],[18262496,"4c8bdc4883ec78488b05e29fd30a4885"],[18371296,"4c8bdc4883ec78488b05d20fd90a4885"],[18262448,"4885d2741d486342384c8d42303b4138"],[87967136,"40555356574154415541564157488dac"],[69037984,"4053574881ecb8000000488b05776960"],[117186448,"4055565741544157488dac24a0feffff"],[117200416,"440fb64160410fb6c0c0e8073ac27413"],[117200464,"4c8bdc564881ec00010000488b05c682"],[119799664,"48895c2418555657415641574881ec00"],[119800304,"48895c2418555657415641574881ec00"],[119236784,"48895c2408574883ec30488b010f57c0"],[117178704,"4883ec28488b05d562f5044885c0751a"],[71486272,"405541564157488d6c24b94881ecd000"],[71492992,"405557488d6c24b14881ecf800000048"],[70837568,"48895c2408574883ec20488b02488bf9"],[55160896,"66c742010000488bc2c60203c3cccccc"],[71475840,"40534883ec20488bd9e84252b802488b"],[81759856,"40555741544156488d6c24e84881ec18"],[68646272,"48895c2408574883ec30488bb9180300"],[68644112,"48895c241848897c242041564883ec30"],[68741680,"8b81b00400004c8bd9440fb6d23b81dc"],[24879488,"448b49044585c974448b0185c0783e3b"],[68645616,"8b81980200004c8bc93b81c402000074"],[81761281,"e87ae137ff84c00f84980000004883c3"],[68646306,"e869f7ffffb203488bcf488bd8e87c74"],[68646319,"e87c740100394308488d4c24200f9cc3"],[24920480,"488d4128c3cccccccccccccccccccccc"],[56033184,"4c8bdc4883ec78488b0572898c084885"],[57506256,"40534883ec20488b01488d5970ff90d0"],[57506496,"4c8bdc4883ec78488b0542d276084885"],[57975344,"48895c2418555657415641574883ec40"],[59650624,"48895c24104889742418574883ec2033"],[59789536,"4c8bdc4883ec78488b05ea0e55084885"],[63365152,"4885d20f84d4090000488bc455564154"],[68692432,"48895c2420895424105556574883ec40"],[68699536,"40534883ec204c63c2b207e8f0f1ffff"],[68708032,"48895c2408574883ec308bda488bf9e8"],[72947200,"48895c240848896c2410488974241857"],[72954144,"48894c24085357415441554883ec3845"],[73668000,"4883c128e9d7a4b2fccccccccccccccc"],[81008576,"48895c2408574883ec208bf9e89f6781"],[85505216,"48896c24184889742420574883ec2048"],[72954128,"0fb644242888442428e902000000cccc"],[57519824,"40534883ec20488b194885db743ee8ed"],[63921951,"488b1deab723084883bba00200000075"],[19947552,"448b0d1dc7af0a4585c9744a488b050d"],[19941360,"40534883ec20488bd9e8221800004885"],[19901616,"48895c24088b81d800000033db4c8bd9"],[19901952,"48895c240848896c2410488974241857"],[19180692,"48895c2468488974247048897c2450e8"],[19165444,"48895c2468488974247048897c2450e8"],[54270256,"4c8bdc4883ec78488b05ca4da8084885"],[85945792,"48895c2408574883ec30488bd9488954"],[19593616,"4055565741564883ec2844894108418b"],[19593312,"48895c240848896c2410488974241857"],[19595056,"48895c24084889742410574883ec3048"],[19595584,"48895c240848896c2410488974241857"],[19586688,"48895c24084889742410574883ec2048"],[74379888,"4053555741564883ec5880b9e8010000"],[74386704,"48894c240855564155488d6c24b94881"],[73520240,"4c8bdc5541564881ec88000000488b81"],[73519072,"4c8bdc5541564881ec88000000488b81"],[74389408,"40534883ec20488b8198000000488bd9"],[68894256,"4c8bc980fa010f859c0000008b818000"],[69036416,"488bc44889581048897018574883ec70"],[68902640,"48895c24105556574154415541564157"],[68905430,"498b06498bceff90880100004885c00f"],[68907531,"33c0488945f848894500488945084889"],[68907580,"4c8d45f8488d542430488bc8ffd3488d"],[21482112,"40534883ec40488b0133d24c897c2420"],[56635232,"4c8bdc4883ec78488b057aae83084885"],[56644128,"4c8bdc4883ec78488b05f29183084885"],[56665136,"4c8bdc4883ec78488b053a4283084885"],[56721056,"4c8bdc4883ec78488b056a6982084885"],[56871216,"4c8bdc4883ec78488b05323680084885"],[61353648,"4c8bdc4883ec78488b05da303e084885"],[61353824,"4c8bdc4883ec78488b055a303e084885"],[61989072,"4883c1b0e927030000cccccccccccccc"],[61991648,"4056574883ec4880b9b2010000010fb6"],[62134560,"488bc44c8948204c8940184889501048"],[62147408,"488bc44c8948204c8940184889501048"],[62152912,"48895c24084488442418488954241055"],[71225501,"418b8638070000488d4c24484881c6f8"],[71294704,"4883ec2880b96404000000740b8b8160"],[71430253,"488d05ccf86d0548898798030000488d"],[71432352,"8b81b8040000c3cccccccccccccccccc"],[71648481,"8982500800008b8f200a0000ffc04983"],[71763424,"48895c2420555657488dac24b0fcffff"],[71769776,"40555356574154415541564157488bec"],[71771680,"48895c2408574883ec20488bfa4c8bc1"],[74844560,"488bc441554883ec4080b98402000002"],[76485696,"48895c24205556574881ecd000000048"],[76486208,"48895c2418488974242055574156488d"],[76487472,"48895c2418574881ecc0000000488b05"],[76487888,"40555357488d6c24b94881ecf0000000"],[113392528,"40564883ec20448b894c020000488bf1"],[128422512,"4885d20f84a70200005553488d6c24b1"],[77009184,"4885d20f849d04000055564155488bec"],[77010384,"4885d20f84990400005541564157488d"],[76883648,"48895c2418488974242055574156488d"],[68874800,"48895c24184c894c2420555657415441"],[68876045,"e85e40540084c00f859d000000488b06"],[77009457,"e8fadf83ff8b5dd8eb0c8bdf48897dd0"],[77010576,"e81b8a4aff4885c00f84a903000033c0"],[76883835,"e8407a4cff4885c07434488b8e780700"]]);
 check([[0x4951b30,'4055535641564157488bec4883ec704c'],[0x4951bf5,'e8c6854cff4c8bf84885c074294863f7']]);
 check([[0x497f060,'405553564156488d6c24c14881ec8800'],[0x497f165,'e856b049ff4c8bf84885c074294863f7']]);
 check([[82673040,"48896c2418574883ec20488ba9c00300"],[82673440,"48896c2410488974241848897c242041"],[68655568,"48895c24084889742410574883ec308b"],[76550784,"40574883ec204883b95807000000488b"]]);
 check([[73495424,"40534883ec40488b8188010000488bda"],[72848592,"405641564883ec684c8bf2488bf1e8bd"],[72848576,"e90b000000cccccccccccccccccccccc"]]);
 check([[72632992,"405541544881ec980000004c8be2488b"],[72634000,"48895c242041564883ec304c8bf2488b"],[73251056,"40535641574881ecd0000000410fb6d8"],[64438816,"48895c24084889742410574883ec2048"],[73475296,"48895c2408574883ec20488bd9e89e31"]]);
 check([[77068480,"48895c2418488974242055574156488d"],[77068667,"e840a849ff4885c07434488b8e780700"]]);
 check([[79419936,"48895c24184889742420574883ec2048"]]);
 check([[73257984,"488954241048894c2408555356415548"],[73261152,"488d91d000000048634a08488b0248c1"],[65115216,"48895c241848896c2420574883ec2048"],[77152608,"48895c2410574883ec20488bd94885c9"],[79325328,"40534883ec20488b018bdaff50104885"],[73255824,"4055535641564157488dac24e0feffff"],[73260896,"48895c2408574883ec20488bf9e81e77"],[75409136,"40555357488bec4881ec80000000488b"],[75410640,"48895c2410574881ec80000000488b05"],[68839360,"48895c2408574883ec308bda488bf9e8"],[68839184,"40574883ec20488d7978448bc285d27f"],[68839728,"8b81e00000004c8bd13b810c01000074"],[68839840,"48895c24084889742410574883ec308b"],[68840272,"48895c2408574883ec208b81e0000000"]]);
 check([[56711120,"4c8bdc4883ec78488b050a9182084885"],[56923760,"4c8bdc4883ec78488b05326b7f084885"],[56822656,"4c8bdc4883ec78488b0592e780084885"],[71882288,"4885d20f84c901000056574883ec3848"],[71882352,"4839380f84f10000004883c008483bc2"],[71882553,"8b86900100008987b804000048636b08"],[71882602,"488bd6488d8f68040000e8674dcdfc48"],[71413532,"c783b8040000ffffffff4088b3d80400"],[71420604,"448b8eb80400004c8d055ebfc30441ff"],[71674614,"488bb1000a00004885f60f84ab000000"],[71835546,"488b9998000000488bf94885db0f84a8"]]);
 check([[74381488,"40534883ec60488b056be00e074833c4"]]);
 check([[57999712,"4c8bdc534883ec4033c049896b084989"],[72980832,"44884c2420448844241848894c240855"],[77685104,"4c8944241848894c2408535556574154"],[77687744,"4885c90f841503000048895424105641"],[67642496,"48895c24084889742410574883ec2048"]]);
 check([[79773280,"4885d20f846f03000048895c24185648"],[60631456,"4c8bdc4883ec78488b05caca48084885"],[57539040,"4c8bdc4883ec78488b05eaf776084885"],[63773856,"40534883ec20e8452ccdff488bd84883"],[84434096,"4c8bdc498953104d8943184d894b2053"],[82296496,"48895c240848896c2410488974241857"]]);
 const expectedDelegateSlots=[20388720,18250848,18250864,18252784];
 for(let i=0;i<expectedDelegateSlots.length;i++)
  if(!image.add(0x91bf5b8+i*8).readPointer().equals(image.add(expectedDelegateSlots[i])))
   throw Error('Native title delegate vtable mismatch at slot '+i);
 const boundaryClassSlots=[54509312,18123920,87925120,26331328];
 for(let i=0;i<boundaryClassSlots.length;i++)
  if(!image.add(0x985d460+i*8).readPointer().equals(image.add(boundaryClassSlots[i])))
   throw Error('Native boundary class vtable mismatch at slot '+i);
 const matchingClassSlots=[[161341008,0,55931568],[161341008,8,18123920],[161341008,16,87925120],[161341008,24,26331328],[161341008,32,18227424],[161341008,40,117087376],[161341008,48,87947936],[161341008,56,18123920],[161402296,0,55962304],[161402296,8,18123920],[161402296,16,87925120],[161402296,24,26331328],[161402296,32,18227424],[161402296,40,87947904],[161402296,48,87947936],[161402296,56,18123920],[161645328,0,56161024],[161645328,8,18123920],[161645328,16,87925120],[161645328,24,26331328],[161645328,32,18227424],[161645328,40,87947904],[161645328,48,87947936],[161645328,56,18123920],[164253336,0,58048112],[164253336,8,18123920],[164253336,16,87925120],[164253336,24,26331328],[164253336,32,18227424],[164253336,40,87947904],[164253336,48,87947936],[164253336,56,18123920],[164282384,0,58097024],[164282384,8,18123920],[164282384,16,87925120],[164282384,24,26331328],[164282384,32,18227424],[164282384,40,87947904],[164282384,48,87947936],[164282384,56,18123920],[164282384,936,73194000],[164282384,952,73192416],[164292944,0,58080528],[164292944,8,18123920],[164292944,16,87925120],[164292944,24,26331328],[164292944,32,18227424],[164292944,40,87947904],[164292944,48,87947936],[164292944,56,18123920]];
 for(const [table,offset,target] of matchingClassSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native matching class vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const fieldBossSchedulerSlots=[55713120,18123920,87925120,26331328];
 for(let i=0;i<fieldBossSchedulerSlots.length;i++)
  if(!image.add(0x999ea90+i*8).readPointer().equals(image.add(fieldBossSchedulerSlots[i])))
   throw Error('Native field-boss scheduler vtable mismatch at slot '+i);
 const activityServiceSlots=[[164256608,0,58043472],[164256608,8,18123920],[164256608,16,87925120],[164256608,24,26331328],[164256608,32,18227424],[164256608,40,87947904],[164256608,48,87947936],[164256608,56,18123920],[164250104,0,58045168],[164250104,8,18123920],[164250104,16,87925120],[164250104,24,26331328],[164250104,32,18227424],[164250104,40,87947904],[164250104,48,87947936],[164250104,56,18123920]];
 for(const [table,offset,target] of activityServiceSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native activity service vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const endgameVtableSlots=[[171244160,0,64471024],[171244160,8,18250848],[171244160,16,18250864],[171244160,24,18252784],[164224520,0,58000496],[164224520,8,18123920],[164224520,16,87925120],[164224520,24,26331328],[164224520,32,18227424],[164224520,40,87947904],[164224520,48,87947936],[164224520,56,18123920],[164395960,0,58231632],[164395960,8,18123920],[164395960,16,87925120],[164395960,24,26331328],[164395960,32,18227424],[164395960,40,87947904],[164395960,48,87947936],[164395960,56,18123920]];
 for(const [table,offset,target] of endgameVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native endgame vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const erosionReloginSlots=[[164395960,616,87824112],[164395960,800,73436160]];
 for(const [table,offset,target] of erosionReloginSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native erosion relogin vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const threeChainVtableSlots=[[152827320,0,20388720],[152827320,8,18250848],[152827320,16,18250864],[152827320,24,18252784],[164183128,0,57991280],[164183128,616,87824112],[164201424,0,57955520],[164201424,616,87824112],[164339760,0,58179056],[164339760,616,87824112],[162730192,0,56807152],[162730192,8,18123920],[162730192,16,87925120],[162730192,24,26331328],[162730192,32,18227424],[162730192,40,117087376],[162730192,48,87947936],[162730192,56,18123920],[162730192,64,18293072],[162730192,72,38680720],[162730192,80,18123920],[162730192,88,18123920],[162790376,0,56842592],[162790376,8,18123920],[162790376,16,87925120],[162790376,24,26331328],[162790376,32,18227424],[162790376,40,117087376],[162790376,48,87947936],[162790376,56,18123920],[162790376,64,18293072],[162790376,72,38680720],[162790376,80,18123920],[162790376,88,18123920],[162069096,0,56406096],[162069096,8,18123920],[162069096,16,87925120],[162069096,24,26331328],[162069096,32,18227424],[162069096,40,117087376],[162069096,48,87947936],[162069096,56,18123920],[162069096,64,18293072],[162069096,72,38680720],[162069096,80,18123920],[162069096,88,18123920],[162730192,1976,71542832],[162730192,2032,71639328],[162730192,2080,71491600],[162730192,2216,71485536],[162790376,1976,71483952],[162790376,2032,71483904],[162790376,2080,71491600],[162790376,2216,71485536],[162069096,1296,70702768]];
 for(const [table,offset,target] of threeChainVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native mission/inventory/fortress vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const remainingOfflineSlots=[[164183128,0,57991280],[164183128,616,87824112],[164183128,952,72954128],[163626552,712,73668000],[163626552,720,24920480],[163626552,752,57506256],[152765088,0,19903616],[152765088,8,18123920],[152765088,16,87925120],[152765088,24,26331328],[152765088,768,19901616],[152764288,0,19904064],[152764288,8,18123920],[152764288,16,87925120],[152764288,24,26331328],[152764288,768,19901952],[164682240,0,58433760],[164682240,8,18123920],[164682240,16,87925120],[164682240,24,26331328],[164682240,392,20587104],[153043240,0,21464000],[153043240,8,18123920],[153043240,16,87925120],[153043240,24,21474208],[153043240,32,18227424],[153043240,40,87947904],[153043240,48,87947936],[153043240,56,18123920],[153043240,64,18293072],[153043240,72,119628112],[153043240,80,18123920],[153043240,88,18123920],[153043240,1104,119765680],[162523456,16,71432352],[170139120,0,61356912],[170139120,392,113392528],[170139120,1360,76487888]];
 for(const [table,offset,target] of remainingOfflineSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native remaining offline vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const vaultExitVtableSlots=[[170509464,1360,82666416],[167095248,0,60012800]];
 for(const [table,offset,target] of vaultExitVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native vault exit vtable mismatch');
 const weaponExperienceVtableSlots=[[164130080,1576,72848576]];
 for(const [table,offset,target] of weaponExperienceVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native weapon experience vtable mismatch');
 const dailyChallengeVtableSlots=[[164090496,760,72632992],[164090496,752,72633952],[164312880,1016,73251056]];
 for(const [table,offset,target] of dailyChallengeVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge vtable mismatch');
 const dailyChallengeUiVtableSlots=[[165888848,0,59283920],[165888848,392,113392528],[165888848,616,87824112],[166663072,0,59718048],[166663072,392,87437856],[166663072,616,87824112],[164312880,0,58141760],[164312880,392,87437856],[164312880,616,87824112],[164312880,992,73261152]];
 for(const [table,offset,target] of dailyChallengeUiVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge UI vtable mismatch');
 // Preserve this exact pre-hook proof for the later name-display listener.
 const nameDisplayAccountLoaded=Object.freeze({rva:0x455c6f0,signature:'4889542410555657488bec4883ec5048'});
 check([[nameDisplayAccountLoaded.rva,nameDisplayAccountLoaded.signature]]);
 let worldObserverError=null;
 try{check([[60473248,"48895c24104889742418574883ec2033"],[60473712,"48895c24104889742418574883ec2033"],[64274224,"40534883ec40488b59284885db744048"],[64305664,"8b41383b41647446448b41784c8d5168"],[72824304,"40535741574881ec80000000440fb6fa"],[72844704,"48895c24084889742410574883ec4048"],[72844848,"40555356574154415541564157488d6c"],[73059184,"40555657488d6c24f04881ec10010000"],[73066656,"4c8bdc555641554156498dabf8feffff"],[82807728,"488bc448895818555657415441554156"]]);}catch(error){worldObserverError=String(error);}
 send({event:'native_entry_signatures_ready',scope:'785335-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras',required_code_entries:341,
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
Interceptor.attach(base.add(0x3d0b1d0), {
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
const originalLogin = new NativeFunction(base.add(0x4557140), 'void', ['pointer', 'pointer']);
const isLocalLogin = new NativeFunction(base.add(0x3e32e00), 'bool', ['pointer']);
const worldOf = new NativeFunction(base.add(0x13a2260), 'pointer', ['pointer']);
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
Interceptor.replace(base.add(0x4557140), loginGuard);
const login = new NativeFunction(base.add(0x4557140), 'void', ['pointer', 'pointer']);
// The native login widget binds the account-loaded delegate in 144aa6ad0.
// Logging in before that widget exists loses the needs-creation transition.
// Reuse the launcher's authenticated account after the native login widget has
// bound its account-loaded delegates. Loading an account must not enter a map.
const lobbyClass = new NativeFunction(base.add(0x39aa990), 'pointer', []);
const widgetOwner = new NativeFunction(base.add(0x4bbb950), 'pointer', ['pointer']);
const showLogin = new NativeFunction(base.add(0x4b8d510), 'void', ['pointer', 'pointer']);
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
  const count = base.add(0xba26314).readS32();
  const chunks = base.add(0xba26300).readPointer();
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
Interceptor.attach(base.add(0x4b8def0), {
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
Interceptor.attach(base.add(0x455c6f0), {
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
 titleListener=Interceptor.attach(base.add(0x4554850), {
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
Interceptor.attach(base.add(0x3ca6f50), {
  onEnter() { report('native_server_version_failure'); }
});
