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
 check([[18117792,"40534883ec20488b194885db74434c8b"],[18258048,"40534883ec20488b4110488b194883c1"],[19584912,"40534883ec20488bd9483bca745e448b"],[20578384,"40574883ec20488b81a0000000488bf9"],[54467008,"4c8bdc4883ec78488b05fa32a3084885"],[55532112,"4c8bdc4883ec78488b0502e292084885"],[56011024,"4c8bdc4883ec78488b0592c88b084885"],[56251552,"4c8bdc4883ec78488b059a4888084885"],[56251728,"48895c2408574883ec20488b42204533"],[57442896,"4c8bdc4883ec78488b05c2b076084885"],[58074000,"488bc44889580848897010574883ec40"],[58077344,"488bc44889580848897010574883ec50"],[58077824,"488bc44889580848897010574883ec70"],[60451792,"4c8bdc4883ec78488b0502554a084885"],[63486928,"48895c24084889742410574883ec2048"],[63582496,"4c8bdc554155498d6ba14881ece80000"],[63755488,"48895c24084889742410574883ec2048"],[63973744,"48895c2408574883ec40488bf933db48"],[64044784,"48895c2408574883ec20488db9000100"],[64049712,"40534883ec204883b96001000000488b"],[64578064,"4056574883ec4848c70100000000498b"],[64699760,"4883ec78e8570255fd488bc8e8bfb900"],[64973952,"4885c90f845c030000488bc453415641"],[65083312,"48896c24184889742420574883ec6048"],[65184336,"40534883ec30488bd94885c97464488b"],[65628848,"40555356574154415541564157488d6c"],[65631296,"48895c24104c894c24204c8944241848"],[65633440,"488bc4488970184889782055488d68a1"],[65635792,"48895c2408488974241048897c241855"],[65639952,"40535556574883ec68488be9498bf00f"],[66405584,"488bc44c894018488950104889480855"],[67565040,"4889742418574883ec20f6416501488b"],[67870656,"40564883ec20488bf1e8c2b8ef02f30f"],[67908208,"40534883ec20488bd9e8b2a5ed0280bb"],[67908752,"4c8bdc55564156498dabd8feffff4881"],[67912064,"48895c241048896c2418565741564883"],[67912432,"40534883ec2080792900488bc2488bd9"],[68659840,"48895c24088b4130498bd83b415c744c"],[68664704,"48895c2408488974241048897c241855"],[69798064,"40534883ec3041b003488d542420e8fd"],[70041392,"4c8bdc555341564157498dab18ffffff"],[70081104,"48895c24184889742420574883ec6048"],[70084824,"c6806002000001e8fcb408fd4438750b"],[70084831,"e8fcb408fd4438750b74e64438753f0f"],[70086984,"c6806002000000e88cac08fd807dfb00"],[70086991,"e88cac08fd807dfb0074e6807d2f000f"],[70178032,"48895c2408574883ec40498bd8488bf9"],[70181504,"48895c2408574883ec20c70100000000"],[70230000,"405355565741544883ec704c8da1f800"],[70254848,"4c8bdc498973205541564157498dab38"],[70258560,"48895c24084889742410574883ec2041"],[72518720,"48895c241048896c2418488974242057"],[72526016,"40534883ec20488bd9e822c9feff4885"],[72651360,"48895c24185556574154415541564157"],[72661840,"4056574881ecd8000000488b05c70d28"],[72683776,"4889542410555657488bec4883ec5048"],[72775104,"e90b000000cccccccccccccccccccccc"],[72775120,"405341564881ec88000000488bda4c8b"],[72792624,"48895c2408574883ec20488bf9e89e41"],[72793008,"48895c2408574883ec20448b812c0200"],[72931312,"405541554881ec880000004c8bea488b"],[72942160,"405355565741564883ec40488b05c6c6"],[72942912,"e90b000000cccccccccccccccccccccc"],[72942928,"48894c2408555657488d6c24b94881ec"],[73012544,"40555657488d6c24f04881ec10010000"],[73118384,"40555641564881ecb00000004d8bf048"],[73122448,"4c8944241848894c2408555641554157"],[73126736,"40535657415441554883ec204d8be949"],[73128528,"48895c24084889742410574883ec2049"],[73128816,"40565741564883ec504d8bf0488bf248"],[73132848,"48895c241848896c2420565741554156"],[73133152,"48895c2410574883ec20488bda488bf9"],[73145776,"48895c2408574883ec20488bda488bf9"],[73145824,"488974242041564883ec204c8bf2488b"],[73147360,"48895c2408574883ec20488bda488bf9"],[73147408,"415441554883ec484c8bea4c8be1e86d"],[73147920,"4055574157488bec4881ec8000000048"],[73149872,"48895c2408574883ec20488bda488bf9"],[73428368,"48895c2408574883ec20488bd9e87eaf"],[74349056,"48895c2408574883ec20488b01488bd9"],[74363658,"e8f1c6ffff84c075144533c0488bd348"],[74364683,"e8f0c2ffff84c07559488b4c2468488b"],[74365755,"e8c0beffff84c0755b488b8c24b80000"],[79171968,"48895c242055565741554156488d6c24"],[79174496,"48895c2408574883ec20488bd98bfa48"],[79198544,"4056574881ec98000000488b05c74fc4"],[79308608,"e97b75feffcccccccccccccccccccccc"],[79361472,"48895c2408574883ec20488b01488bd9"],[83516416,"488974242055574156488dac2430fdff"],[83525421,"ffd34885f6742ebfffffffff8bc7f00f"],[87768784,"4055565741544155415641574881ec00"],[87869216,"40534883ec203b15e88564067d1e0fb7"],[87888064,"48896c2410488974241848897c242041"],[117030720,"4883ec288b41084c8bc1c1e804a80175"],[117144416,"48895c2408574883ec20488bd9e8ce43"],[121397328,"48895c240848896c2410488974241848"],[129051424,"48895c2408574883ec20488b5930488b"],[73026358,"488d55c0488bcee87edaffff41c68588"],[128651904,"48894c24085355565741574883ec3048"],[27829024,"488b42204533c04885c0410f95c04c03"],[73004160,"40554881eca0000000488be9e8ff7806"],[58028816,"48895c24084889742410574883ec4033"],[73005120,"48895c2408574883ec20488bda488bf9"],[54692512,"488b42204533c04885c0410f95c04c03"],[73007168,"40554881eca0000000488be9e83f6d06"],[58030368,"48895c24084889742410574883ec4033"],[73008192,"48895c2420574883ec60488b05d7c422"],[73007088,"40574883ec20488bf9e8926d0600488b"],[68460368,"48895c24084889742410574883ec2048"],[73474976,"4c8bdc41564881ecb0000000488b8188"],[71279408,"e93b6bfdffcccccccccccccccccccccc"],[71110256,"448b51044c8bda4c8bc94585d20f84a5"],[71106640,"48895c24105556574154415541564157"],[71109584,"4885c90f848702000048894c24085541"],[64436112,"488d05d9982d0548894210488d4218f2"],[18244960,"488d4108c3cccccccccccccccccccccc"],[18244976,"488b0133d248ff6018cccccccccccccc"],[18246896,"40534883ec20488d055363ee07488bd9"],[57981408,"488bc4534883ec5048897010488bda48"],[72937200,"48895c24084889742410574883ec2041"],[57982208,"48895c2420574883ec50488974246033"],[72935776,"48896c24104889742418574883ec2049"],[58216624,"488bc44889580848897010574883ec50"],[73390496,"488954241048894c24085341554883ec"],[70013168,"48895c24104889742418574883ec7048"],[70017808,"48895c2420574883ec20488b018bda48"],[70011920,"48895c24104889742418574883ec2048"],[129049600,"83b908020000007e54488b8100020000"],[82886169,"e8f28d3bff488bcb8b10e8e8a33bff48"],[71253520,"48895c24084889742410574883ec2048"],[73389392,"48895c2408574883ec20488bda488bf9"],[73389488,"405541544881ec980000004c8be2488b"],[58216992,"48895c24104889742418574883ec2048"],[68848288,"8b41304c8bd1440fb60a3b415c743b48"],[70017552,"48895c2408574883ec20488b018bda48"],[70018016,"ff9018030000488bcee8c2572a008998"],[82886152,"807b6800751a41b001488d542430488b"],[82851627,"e8e02a3cff498d8f600700008bd3488b"],[76474843,"e830789dff488bd6488bcf488b5c2438"],[76478509,"e8de699dff488d4c2440e8647c85fc48"],[82960281,"e872823aff498b4500498bcd488b156c"],[70688880,"4883ec28448b49044c8bd24c8bc14585"],[70843152,"e95ba5fdffcccccccccccccccccccccc"],[73462320,"4c8bdc554156498dab58ffffff4881ec"],[57951840,"48895c24084889742410574883ec400f"],[57952080,"48895c24084889742410574883ec400f"],[57952320,"488bc44889580848897010574883ec40"],[57952688,"48895c24084889742410574883ec400f"],[57953040,"48895c2408488974241048897c241855"],[57954160,"48895c24084889742410574883ec4033"],[57954512,"488bc44889580848897010574883ec50"],[58156656,"48895c24104889742418574883ec2033"],[58159840,"48895c24084889742410574883ec4033"],[58160480,"48895c2408488974241048897c241855"],[72865424,"48895c241048896c2418574156415748"],[72865920,"48895c240848896c2410488974241857"],[72866000,"48895c2410488974241848897c242041"],[72884064,"48895c2408574883ec20488bd9e81e4e"],[72913120,"48895c2418565741574883ec40450fb6"],[72913392,"48895c240848896c2410488974241857"],[72915744,"48895c241848897c242041564883ec30"],[72916032,"48895c2418564883ec30488bf2e83ed1"],[72916224,"48895c24185556574154415541564157"],[72919632,"48894c2408555356574156488d6c24c9"],[72920448,"48894c2408555356574156488d6c24c9"],[72923104,"405553564157488d6c24c14881ecf800"],[72923856,"48896c2420564883ec30488beae8aeb2"],[73262688,"48895c2408574883ec20488bfa488bd9"],[73269120,"48895c2408574883ec20488bfa488bd9"],[73289312,"48895c241048896c2418488974242057"],[73289840,"48895c24084889742410574883ec3048"],[73290288,"48894c240855564156488d6c24b94881"],[73292672,"48895c24084889742410574883ec2048"],[73292784,"405341574883ec38488bda4c8bf9e88d"],[85892704,"48895c241848897c242055488bec4883"],[128283120,"48895c24084889742410574883ec2048"],[71617712,"80b978020000000f95c004028802488b"],[67702320,"40574883ec2080b96004000003488bf9"],[71450960,"40534883ec20488b99500100004885db"],[70570304,"48895c24084889742410574883ec2048"],[18256608,"4c8bdc4883ec78488b05129fd20a4885"],[18365408,"4c8bdc4883ec78488b050a0ed80a4885"],[18256560,"4885d2741d486342384c8d42303b4138"],[87911808,"40555356574154415541564157488dac"],[69001872,"4053574881ecb8000000488b0587e65f"],[117129616,"4055565741544157488dac24a0feffff"],[117143584,"440fb64160410fb6c0c0e8073ac27413"],[117143632,"4c8bdc564881ec00010000488b05c650"],[119742672,"48895c2418555657415641574881ec00"],[119743312,"48895c2418555657415641574881ec00"],[119179728,"48895c2408574883ec30488b010f57c0"],[117121872,"4883ec28488b05bd27f5044885c0751a"],[71439312,"405541564157488d6c24b94881ecd000"],[71446032,"405557488d6c24b14881ecf800000048"],[70790608,"48895c2408574883ec20488b02488bf9"],[55149296,"66c742010000488bc2c60203c3cccccc"],[71428880,"40534883ec20488bd9e8b22bb802488b"],[81707056,"40555741544156488d6c24e84881ec18"],[68610160,"48895c2408574883ec30488bb9180300"],[68608000,"48895c241848897c242041564883ec30"],[68705568,"8b81b00400004c8bd9440fb6d23b81dc"],[24871904,"448b49044585c974448b0185c0783e3b"],[68609504,"8b81980200004c8bc93b81c402000074"],[81708481,"e8aa2238ff84c00f84980000004883c3"],[68610194,"e869f7ffffb203488bcf488bd8e87c74"],[68610207,"e87c740100394308488d4c24200f9cc3"],[24912896,"488d4128c3cccccccccccccccccccccc"],[56018816,"4c8bdc4883ec78488b058aa98b084885"],[57491872,"40534883ec20488b01488d5970ff90d0"],[57492112,"4c8bdc4883ec78488b051af275084885"],[57961376,"48895c2418555657415641574883ec40"],[59635728,"48895c24104889742418574883ec2033"],[59774336,"4c8bdc4883ec78488b051a3154084885"],[63349232,"4885d20f84d4090000488bc455564154"],[68656320,"48895c2420895424105556574883ec40"],[68663424,"40534883ec204c63c2b207e8f0f1ffff"],[68671920,"48895c2408574883ec308bda488bf9e8"],[72900560,"48895c240848896c2410488974241857"],[72907504,"48894c24085357415441554883ec3845"],[73621328,"4883c128e92744b3fccccccccccccccc"],[80955808,"48895c2408574883ec208bf9e89ffd81"],[85449952,"48896c24184889742420574883ec2048"],[72907488,"0fb644242888442428e902000000cccc"],[57505440,"40534883ec20488b194885db743ee8fd"],[63887039,"488b1dfa2723084883bba00200000075"],[19939280,"448b0d95d0ae0a4585c9744a488b0585"],[19933088,"40534883ec20488bd9e8221800004885"],[19893344,"48895c24088b81d800000033db4c8bd9"],[19893680,"48895c240848896c2410488974241857"],[19172244,"48895c2468488974247048897c2450e8"],[19156996,"48895c2468488974247048897c2450e8"],[54261584,"4c8bdc4883ec78488b050a57a7084885"],[85890576,"48895c2408574883ec30488bd9488954"],[19585344,"4055565741564883ec2844894108418b"],[19585040,"48895c240848896c2410488974241857"],[19586784,"48895c24084889742410574883ec3048"],[19587312,"48895c240848896c2410488974241857"],[19578416,"48895c24084889742410574883ec2048"],[74331392,"4053555741564883ec5880b9e8010000"],[74338208,"48894c240855564155488d6c24b94881"],[73473568,"4c8bdc5541564881ec88000000488b81"],[73472400,"4c8bdc5541564881ec88000000488b81"],[74340912,"40534883ec20488b8198000000488bd9"],[68858144,"4c8bc980fa010f859c0000008b818000"],[69000304,"488bc44889581048897018574883ec70"],[68866528,"48895c24105556574154415541564157"],[68869318,"498b06498bceff90880100004885c00f"],[68871419,"33c0488945f848894500488945084889"],[68871468,"4c8d45f8488d542430488bc8ffd3488d"],[21473440,"40534883ec40488b0133d24c897c2420"],[56621088,"4c8bdc4883ec78488b05aacd82084885"],[56629984,"4c8bdc4883ec78488b05dab082084885"],[56650992,"4c8bdc4883ec78488b05326182084885"],[56706912,"4c8bdc4883ec78488b05da8881084885"],[56857216,"4c8bdc4883ec78488b05e2537f084885"],[61337776,"4c8bdc4883ec78488b0532573d084885"],[61337952,"4c8bdc4883ec78488b05b2563d084885"],[61973136,"4883c1b0e927030000cccccccccccccc"],[61975712,"4056574883ec4880b9b2010000010fb6"],[62118624,"488bc44c8948204c8940184889501048"],[62131472,"488bc44c8948204c8940184889501048"],[62136976,"48895c24084488442418488954241055"],[71178541,"418b8638070000488d4c24484881c6f8"],[71247744,"4883ec2880b96404000000740b8b8160"],[71383293,"488d055cb36d0548898798030000488d"],[71385392,"8b81b8040000c3cccccccccccccccccc"],[71601521,"8982500800008b8f200a0000ffc04983"],[71716464,"48895c2420555657488dac24b0fcffff"],[71722816,"40555356574154415541564157488bec"],[71724720,"48895c2408574883ec20488bfa4c8bc1"],[74796064,"488bc441554883ec4080b98402000002"],[76436480,"48895c24205556574881ecd000000048"],[76436992,"48895c2418488974242055574156488d"],[76438256,"48895c2418574881ecc0000000488b05"],[76438672,"40555357488d6c24b94881ecf0000000"],[113335744,"40564883ec20448b894c020000488bf1"],[128364976,"4885d20f84a70200005553488d6c24b1"],[76959856,"4885d20f849d04000055564155488bec"],[76961056,"4885d20f84990400005541564157488d"],[76834320,"48895c2418488974242055574156488d"],[68838688,"48895c24184c894c2420555657415441"],[68839933,"e8fe0f540084c00f859d000000488b06"],[76960129,"e89a1384ff8b5dd8eb0c8bdf48897dd0"],[76961248,"e81bbf4aff4885c00f84a903000033c0"],[76834507,"e840af4cff4885c07434488b8e780700"]]);
 check([[0x4945a80,'4055535641564157488bec4883ec704c'],[0x4945b45,'e8c6ba4cff4c8bf84885c074294863f7']]);
 check([[0x4972fb0,'405553564156488d6c24c14881ec8800'],[0x49730b5,'e856e549ff4c8bf84885c074294863f7']]);
 check([[82619888,"48896c2418574883ec20488ba9c00300"],[82620288,"48896c2410488974241848897c242041"],[68619456,"48895c24084889742410574883ec308b"],[76501456,"40574883ec204883b95807000000488b"]]);
 check([[73448752,"40534883ec40488b8188010000488bda"],[72802016,"405641564883ec684c8bf2488bf1e8bd"],[72802000,"e90b000000cccccccccccccccccccccc"]]);
 check([[72586464,"405541544881ec980000004c8be2488b"],[72587472,"48895c242041564883ec304c8bf2488b"],[73204416,"40535641574881ecd0000000410fb6d8"],[64403904,"48895c24084889742410574883ec2048"],[73428624,"48895c2408574883ec20488bd9e87eae"]]);
 check([[77019152,"48895c2418488974242055574156488d"],[77019339,"e840dd49ff4885c07434488b8e780700"]]);
 check([[79369872,"48895c24184889742420574883ec2048"]]);
 check([[73211344,"488954241048894c2408555356415548"],[73214512,"488d91d000000048634a08488b0248c1"],[65079456,"48895c241848896c2420574883ec2048"],[77103280,"48895c2410574883ec20488bd94885c9"],[79275264,"40534883ec20488b018bdaff50104885"],[73209184,"4055535641564157488dac24e0feffff"],[73214256,"48895c2408574883ec20488bf9e8def3"],[75360624,"40555357488bec4881ec80000000488b"],[75362128,"48895c2410574881ec80000000488b05"],[68803248,"48895c2408574883ec308bda488bf9e8"],[68803072,"40574883ec20488d7978448bc285d27f"],[68803616,"8b81e00000004c8bd13b810c01000074"],[68803728,"48895c24084889742410574883ec308b"],[68804160,"48895c2408574883ec208b81e0000000"]]);
 check([[56696976,"4c8bdc4883ec78488b0512b081084885"],[56909552,"4c8bdc4883ec78488b05228b7e084885"],[56808656,"4c8bdc4883ec78488b05420680084885"],[71835328,"4885d20f84c901000056574883ec3848"],[71835392,"4839380f84f10000004883c008483bc2"],[71835593,"8b86900100008987b804000048636b08"],[71835642,"488bd6488d8f68040000e8d7edcdfc48"],[71366572,"c783b8040000ffffffff4088b3d80400"],[71373644,"448b8eb80400004c8d05c694c30441ff"],[71627654,"488bb1000a00004885f60f84ab000000"],[71788586,"488b9998000000488bf94885db0f84a8"]]);
 check([[74332992,"40534883ec60488b05db8d0e074833c4"]]);
 check([[57985744,"4c8bdc534883ec4033c049896b084989"],[72934192,"44884c2420448844241848894c240855"],[77635680,"4c8944241848894c2408535556574154"],[77638320,"4885c90f841503000048895424105641"],[67606576,"48895c24084889742410574883ec2048"]]);
 check([[79723168,"4885d20f846f03000048895c24185648"],[60615520,"4c8bdc4883ec78488b05d2f047084885"],[57524656,"4c8bdc4883ec78488b05fa1776084885"],[63741648,"40534883ec20e8556ccdff488bd84883"],[84379040,"4c8bdc498953104d8943184d894b2053"],[82242656,"48895c240848896c2410488974241857"]]);
 const expectedDelegateSlots=[20379952,18244960,18244976,18246896];
 for(let i=0;i<expectedDelegateSlots.length;i++)
  if(!image.add(0x91b0ae0+i*8).readPointer().equals(image.add(expectedDelegateSlots[i])))
   throw Error('Native title delegate vtable mismatch at slot '+i);
 const boundaryClassSlots=[54500592,18118032,87869792,26323648];
 for(let i=0;i<boundaryClassSlots.length;i++)
  if(!image.add(0x984f0d0+i*8).readPointer().equals(image.add(boundaryClassSlots[i])))
   throw Error('Native boundary class vtable mismatch at slot '+i);
 const matchingClassSlots=[[161269328,0,55917200],[161269328,8,18118032],[161269328,16,87869792],[161269328,24,26323648],[161269328,32,18221536],[161269328,40,117030544],[161269328,48,87892608],[161269328,56,18118032],[161334408,0,55947936],[161334408,8,18118032],[161334408,16,87869792],[161334408,24,26323648],[161334408,32,18221536],[161334408,40,87892576],[161334408,48,87892608],[161334408,56,18118032],[161578768,0,56146656],[161578768,8,18118032],[161578768,16,87869792],[161578768,24,26323648],[161578768,32,18221536],[161578768,40,87892576],[161578768,48,87892608],[161578768,56,18118032],[164188744,0,58034144],[164188744,8,18118032],[164188744,16,87869792],[164188744,24,26323648],[164188744,32,18221536],[164188744,40,87892576],[164188744,48,87892608],[164188744,56,18118032],[164221000,0,58083056],[164221000,8,18118032],[164221000,16,87869792],[164221000,24,26323648],[164221000,32,18221536],[164221000,40,87892576],[164221000,48,87892608],[164221000,56,18118032],[164221000,936,73147360],[164221000,952,73145776],[164227864,0,58066560],[164227864,8,18118032],[164227864,16,87869792],[164227864,24,26323648],[164227864,32,18221536],[164227864,40,87892576],[164227864,48,87892608],[164227864,56,18118032]];
 for(const [table,offset,target] of matchingClassSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native matching class vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const fieldBossSchedulerSlots=[55698608,18118032,87869792,26323648];
 for(let i=0;i<fieldBossSchedulerSlots.length;i++)
  if(!image.add(0x998d420+i*8).readPointer().equals(image.add(fieldBossSchedulerSlots[i])))
   throw Error('Native field-boss scheduler vtable mismatch at slot '+i);
 const activityServiceSlots=[[164187408,0,58029504],[164187408,8,18118032],[164187408,16,87869792],[164187408,24,26323648],[164187408,32,18221536],[164187408,40,87892576],[164187408,48,87892608],[164187408,56,18118032],[164185072,0,58031200],[164185072,8,18118032],[164185072,16,87869792],[164185072,24,26323648],[164185072,32,18221536],[164185072,40,87892576],[164185072,48,87892608],[164185072,56,18118032]];
 for(const [table,offset,target] of activityServiceSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native activity service vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const endgameVtableSlots=[[171178296,0,64436112],[171178296,8,18244960],[171178296,16,18244976],[171178296,24,18246896],[164160112,0,57986528],[164160112,8,18118032],[164160112,16,87869792],[164160112,24,26323648],[164160112,32,18221536],[164160112,40,87892576],[164160112,48,87892608],[164160112,56,18118032],[164340264,0,58217664],[164340264,8,18118032],[164340264,16,87869792],[164340264,24,26323648],[164340264,32,18221536],[164340264,40,87892576],[164340264,48,87892608],[164340264,56,18118032]];
 for(const [table,offset,target] of endgameVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native endgame vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const erosionReloginSlots=[[164340264,616,87768784],[164340264,800,73389488]];
 for(const [table,offset,target] of erosionReloginSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native erosion relogin vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const threeChainVtableSlots=[[152767200,0,20379952],[152767200,8,18244960],[152767200,16,18244976],[152767200,24,18246896],[164120464,0,57977312],[164120464,616,87768784],[164135920,0,57941552],[164135920,616,87768784],[164277248,0,58165088],[164277248,616,87768784],[162656880,0,56792960],[162656880,8,18118032],[162656880,16,87869792],[162656880,24,26323648],[162656880,32,18221536],[162656880,40,117030544],[162656880,48,87892608],[162656880,56,18118032],[162656880,64,18287184],[162656880,72,38672432],[162656880,80,18118032],[162656880,88,18118032],[162726624,0,56828592],[162726624,8,18118032],[162726624,16,87869792],[162726624,24,26323648],[162726624,32,18221536],[162726624,40,117030544],[162726624,48,87892608],[162726624,56,18118032],[162726624,64,18287184],[162726624,72,38672432],[162726624,80,18118032],[162726624,88,18118032],[162010352,0,56391808],[162010352,8,18118032],[162010352,16,87869792],[162010352,24,26323648],[162010352,32,18221536],[162010352,40,117030544],[162010352,48,87892608],[162010352,56,18118032],[162010352,64,18287184],[162010352,72,38672432],[162010352,80,18118032],[162010352,88,18118032],[162656880,1976,71495872],[162656880,2032,71592368],[162656880,2080,71444640],[162656880,2216,71438576],[162726624,1976,71436992],[162726624,2032,71436944],[162726624,2080,71444640],[162726624,2216,71438576],[162010352,1296,70655808]];
 for(const [table,offset,target] of threeChainVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native mission/inventory/fortress vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const remainingOfflineSlots=[[164120464,0,57977312],[164120464,616,87768784],[164120464,952,72907488],[163539408,712,73621328],[163539408,720,24912896],[163539408,752,57491872],[152704096,0,19895344],[152704096,8,18118032],[152704096,16,87869792],[152704096,24,26323648],[152704096,768,19893344],[152704976,0,19895792],[152704976,8,18118032],[152704976,16,87869792],[152704976,24,26323648],[152704976,768,19893680],[164621024,0,58419184],[164621024,8,18118032],[164621024,16,87869792],[164621024,24,26323648],[164621024,392,20578384],[152982816,0,21455328],[152982816,8,18118032],[152982816,16,87869792],[152982816,24,21465536],[152982816,32,18221536],[152982816,40,87892576],[152982816,48,87892608],[152982816,56,18118032],[152982816,64,18287184],[152982816,72,119571008],[152982816,80,18118032],[152982816,88,18118032],[152982816,1104,119708688],[162458720,16,71385392],[170083720,0,61341040],[170083720,392,113335744],[170083720,1360,76438672]];
 for(const [table,offset,target] of remainingOfflineSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native remaining offline vtable mismatch at 0x'+table.toString(16)+'+'+offset);
 const vaultExitVtableSlots=[[170454360,1360,82613264],[167034336,0,59997248]];
 for(const [table,offset,target] of vaultExitVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native vault exit vtable mismatch');
 const weaponExperienceVtableSlots=[[164064864,1576,72802000]];
 for(const [table,offset,target] of weaponExperienceVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native weapon experience vtable mismatch');
 const dailyChallengeVtableSlots=[[164015504,760,72586464],[164015504,752,72587424],[164248424,1016,73204416]];
 for(const [table,offset,target] of dailyChallengeVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge vtable mismatch');
 const dailyChallengeUiVtableSlots=[[165822928,0,59269088],[165822928,392,113335744],[165822928,616,87768784],[166613024,0,59703152],[166613024,392,87382528],[166613024,616,87768784],[164248424,0,58127792],[164248424,392,87382528],[164248424,616,87768784],[164248424,992,73214512]];
 for(const [table,offset,target] of dailyChallengeUiVtableSlots)
  if(!image.add(table+offset).readPointer().equals(image.add(target)))
   throw Error('Native daily challenge UI vtable mismatch');
 // Preserve this exact pre-hook proof for the later name-display listener.
 const nameDisplayAccountLoaded=Object.freeze({rva:0x4551100,signature:'4889542410555657488bec4883ec5048'});
 check([[nameDisplayAccountLoaded.rva,nameDisplayAccountLoaded.signature]]);
 let worldObserverError=null;
 try{check([[60457440,"48895c24104889742418574883ec2033"],[60457904,"48895c24104889742418574883ec2033"],[64239312,"40534883ec40488b59284885db744048"],[64270752,"8b41383b41647446448b41784c8d5168"],[72777728,"40535741574881ec80000000440fb6fa"],[72798128,"48895c24084889742410574883ec4048"],[72798272,"40555356574154415541564157488d6c"],[73012544,"40555657488d6c24f04881ec10010000"],[73020016,"4c8bdc555641554156498dabf8feffff"],[82754432,"488bc448895818555657415441554156"]]);}catch(error){worldObserverError=String(error);}
 send({event:'native_entry_signatures_ready',scope:'782063-local-matching-loot-fieldboss-shop-wallmode-activities-vessel-erosion-difficulty-relogin-missions-inventory-fortress-offline-extras',required_code_entries:341,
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
Interceptor.attach(base.add(0x3d02970), {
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
const originalLogin = new NativeFunction(base.add(0x454bb50), 'void', ['pointer', 'pointer']);
const isLocalLogin = new NativeFunction(base.add(0x3e2a250), 'bool', ['pointer']);
const worldOf = new NativeFunction(base.add(0x13a0050), 'pointer', ['pointer']);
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
Interceptor.replace(base.add(0x454bb50), loginGuard);
const login = new NativeFunction(base.add(0x454bb50), 'void', ['pointer', 'pointer']);
// The native login widget binds the account-loaded delegate in 144aa6ad0.
// Logging in before that widget exists loses the needs-creation transition.
// Reuse the launcher's authenticated account after the native login widget has
// bound its account-loaded delegates. Loading an account must not enter a map.
const lobbyClass = new NativeFunction(base.add(0x39a6bd0), 'pointer', []);
const widgetOwner = new NativeFunction(base.add(0x4baf5c0), 'pointer', ['pointer']);
const showLogin = new NativeFunction(base.add(0x4b81180), 'void', ['pointer', 'pointer']);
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
  const count = base.add(0xba14d14).readS32();
  const chunks = base.add(0xba14d00).readPointer();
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
Interceptor.attach(base.add(0x4b81b60), {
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
Interceptor.attach(base.add(0x4551100), {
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
 titleListener=Interceptor.attach(base.add(0x4549260), {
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
Interceptor.attach(base.add(0x3ca3120), {
  onEnter() { report('native_server_version_failure'); }
});
