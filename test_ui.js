const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert')
const script=fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]
const els={main:{},nav:{},modal:{showModal(){}}}
const sandbox={document:{body:{classList:{toggle(){},contains(){return false}}},getElementById:k=>els[k],activeElement:{}},localStorage:{},scrollTo(){},matchMedia:()=>({matches:false}),setInterval(){}}
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={address:"192.168.10.1",admin:true,jobs:['Wacht','Bij CUPS','Controle','Gepauzeerd','Voltooid','Niet geprint','Verstuurd','Concept'].map((state,id)=>({state,id,created:0,name:'<img onerror=alert()>',available:true})),status:{config:'test'},remote:[],events:[]}
S.archive=Array.from({length:136},(_,i)=>({source:'CUPS',state:'Voltooid',id:i+1,name:'Archief-'+(i+1)+'!',created:i+1}))
go(0);checkHistory(main.innerHTML)
go(3);checkAll(main.innerHTML)
S.printer=S.epson='Epson';S.status.printers=[{name:'Epson'},{name:'Laser'}]
S.archive[0].queue='Laser'
go(6);cards(main.innerHTML)
connectLaptop({name:'Epson',shared:true});guide(modal.innerHTML,'printers/Epson')
connectLaptop({name:'Epson',shared:true,alias:'Thuis',aliasActive:true});guide(modal.innerHTML,'printers/Epson')
addresses(clientAddress(S.status.printers[0]),clientAddress({name:'Epson',alias:'Thuis',aliasActive:true}))

S.admin=false;go(6);guestCards(main.innerHTML);S.admin=true
help(helpPrinter())
go(1);checkPicker(main.innerHTML)
queueFilter='Laser';go(2);queueFilter='Laser';go(3);checkFiltered(main.innerHTML)
queueFilter='';S.admin=false;const all=S.archive;S.archive=[{source:'CUPS',state:'Voltooid',id:157,name:'Privé',created:1,queue:'Epson'}];go(3);checkGuest(main.innerHTML);S.archive=all;S.admin=true
for(const ink of [null,{error:'Vervang cartridge: Blauw (cyaan)',ink:{'Blauw (cyaan)':0},checked:1}]){S.status.ink=ink
S.status.usb='on';S.status.stuck=true;S.events=[{ts:1,msg:'test-event'}]
checkText(eventText())
for(let i=0;i<7;i++){go(i);check(i,main.innerHTML,ink)}}`,{...sandbox,addresses(a,b){assert.equal(a.uri,'ipp://192.168.10.1:8631/printers/Epson');assert.equal(b.path,'/printers/Epson')},
guide(h,path){
 const labels=['Windows 11 en 10','macOS','Fedora','Ubuntu','Debian','Linux Mint','Arch Linux','openSUSE']
 const positions=labels.map(x=>h.indexOf('<summary>'+x))
 assert(positions.every((p,i)=>p>=0&&(!i||p>positions[i-1])))
 assert(h.includes('http://192.168.10.1:8631/printers/Epson'));assert(h.includes('ipp://192.168.10.1:8631/'+path));assert(h.includes('ipp://192.168.10.1:8631/printers/Epson'))
 const fedora=h.slice(positions[2],positions[3])
 assert(fedora.includes('Use IPP Everywhere™')&&fedora.includes('XP-340')&&fedora.includes('Save'))
 assert(fedora.includes('IPP Everywhere werkt niet?')&&fedora.includes('-m everywhere'))
 assert(fedora.includes('ipp://192.168.10.1:8631/printers/Epson'))
 assert(fedora.includes('Unable to create PPD')&&fedora.includes('ipptool -tv ipp://192.168.10.1:8631/printers/Epson'))
 assert(!fedora.includes('/classes/Thuis'))
 assert(fedora.includes("ipp://192.168.10.1:8631/printers/Epson")&&fedora.includes('Queue Name'))
 assert(h.includes('Android · standaard afdrukservice'))
 assert(h.includes('ipps://192.168.10.1:8631/printers/Epson')&&h.includes('Not encrypted'))
 assert(!h.includes('Verbindingsnaam aanpassen'))
},
cards(h){assert(h.includes('Naam wijzigen'));assert(!h.includes('Netwerknaam ·'));assert(h.includes('Apparaat verbinden'));assert(h.includes('Server → printer'))
 assert(h.includes('Printer toevoegen'))
 assert.equal((h.match(/class="diagnose"/g)||[]).length,3)
 assert.equal((h.match(/>Inkt opnieuw uitlezen</g)||[]).length,1)
 assert(!h.includes('Andere printers in CUPS'))
 assert(h.indexOf('Epson')<h.indexOf('Laser'))
},guestCards(h){assert(!h.includes('Naam wijzigen'));assert(!h.includes('Printer toevoegen'));assert(!h.includes('Verwijderen'))},
help(h){for(const k of ['USB','Netwerk','Driver','IPP-test'])assert(h.includes(k))},
checkPicker(h){assert(h.includes('value="Epson" selected'));assert(h.includes('value="Laser"'))},
checkFiltered(h){assert(h.includes('Printhistorie · 1<'));assert(h.includes('<small>CUPS #1</small>'))},
checkHistory(h){
 assert(h.includes('Printhistorie · 139'))
 assert.equal((h.match(/Archief-/g)||[]).length,5)
 assert(h.indexOf('Archief-136!')<h.indexOf('Archief-135!'))
 assert(h.includes('Alle bekijken'))
},checkAll(h){assert(h.includes('Archief-1!'))},checkGuest(h){assert(h.includes('niet ingelogd'));assert(h.includes('CUPS #157')&&h.includes('Log in om de naam te zien')&&!h.split('CUPS #157')[1].split('</tr>')[0].includes('undefined'))},checkText(t){assert(t.endsWith('\ttest-event'))},check(i,h,ink){if(i===0||i===6)assert(h.includes('Inkt opnieuw uitlezen'));assert.equal(h.includes('Vervang cartridge'),!!ink);assert.equal(h.includes('class="ink empty"'),!!ink&&(i===0||i===6));assert(h.includes('<h1'));assert(!h.includes('<img onerror'));console.log(i,h.length)}})
async function testNames(){
 const fields={modal:{showModal(){},close(){}},networkName:{value:'EPSON'},aliasName:{value:'Home'},sameName:{checked:true},printerLabel:{value:'Werkkamer'},saveNames:{isConnected:true},printerError:{},networkPreview:{}}
 const requests=[]
 const code=script.split('refresh();setInterval')[0]+
 `S={address:"192.168.10.1"};api=submit;refresh=async()=>{};toast=()=>{};editNames({name:"Epson",info:"EPSON",location:"Boven",shared:true})`
 vm.runInNewContext(code,{...sandbox,document:{...sandbox.document,getElementById:k=>fields[k]},submit:async(path,data)=>requests.push(data)})
 assert(!fields.modal.innerHTML.includes('aliasName'))
 assert(!fields.modal.innerHTML.includes('networkName'))
 assert(!fields.modal.innerHTML.includes('sameName'))
 await fields.saveNames.onclick()
 assert.equal(requests[0].label,'Werkkamer')
 assert.equal(requests[0].op,'names')
 assert.equal(Object.keys(requests[0]).length,3)
 fields.printerLabel.value=' '
 await fields.saveNames.onclick()
 assert.equal(requests.length,1)
 console.log('Naam wijzigen OK')
}
testNames().catch(err=>{console.error(err);process.exitCode=1})
els.optionAlert={}

vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={address:'192.168.2.24',admin:true,printer:'Epson',epson:'Epson',jobs:[],remote:[],events:[],archive:[],status:{printers:[{name:'Epson',state:'Gereed',shared:true}],usb:'on',ready:true,cups:true,avahi:true,device:'Gereed',space:8000,why:'Geen antwoord binnen 15 seconden',blocked:true,last:{error:'Vervang cartridge: Blauw (cyaan)',checked:1797584340,ink:{'Blauw (cyaan)':0}}}}
const p=S.status
for(const i of [0,1,6,5,4]){go(i);staleCheck(main.innerHTML)}
S.admin=false;go(1);staleCheck(main.innerHTML)
updateOptionAlert();staleCheck($('optionAlert').innerHTML)
p.printers.push({name:'Laser',state:'Gereed'})
printChoice='Laser';render();clearCheck(main.innerHTML)
p.why='';p.blocked=false;p.ink=p.last
assert.equal(printProblem('Epson').title,'Printen geblokkeerd')
p.inkReading=true;assert(printProblem('Epson').text.includes('Nieuwe meting'))
p.inkReading=false;p.ink={error:'',ink:{'Blauw (cyaan)':90}}
printChoice='Epson';render();clearCheck(main.innerHTML)
p.usb='';assert(printProblem('Epson').text.includes('USB'))
p.reason=['offline-report'];assert(printProblem('Epson').off);assert.equal(printProblem('Epson').title,'Printer staat waarschijnlijk uit')
assert(alertBox('Epson').includes('printAlert off" role="status"'))
p.reason=['media-jam-error'];assert(!printProblem('Epson').off);assert(alertBox('Epson').includes('printAlert" role="alert"'))
p.reason=[];p.cups=false;assert.equal(printProblem('Epson').title,'Printen geblokkeerd');p.cups=true
p.usb='on';p.reason=['media-jam-error'];assert(printProblem('Epson').text.includes('vastgelopen'))
p.reason=[];p.ink=null;p.last=null;p.blocked=true
assert.equal(printProblem('Epson'),null)
assert(alertBox('Epson').includes('off" role="status"')&&alertBox('Epson').includes('Inktstatus onbekend'))
assert(job({id:1,state:'Wacht',queue:'Epson',pages:1}).includes('>Wacht<'))
p.printers[0].state='Bezig';assert.equal(alertBox('Epson'),'');p.printers[0].state='Gereed'
S.remote=[{queue:'Epson',id:9,state:'Verwerken'}];assert.equal(alertBox('Epson'),'');S.remote=[]
S.jobs=[{queue:'Epson',id:9,state:'Bij CUPS'}];assert.equal(alertBox('Epson'),'');S.jobs=[]
p.stuck=true;p.printers[0].state='Bezig';assert(alertBox('Epson').includes('role="alert"')&&alertBox('Epson').includes('zit vast'))
p.stuck=false;p.blocked=false;assert.equal(alertBox('Epson'),'')`,
{...sandbox,assert,document:{...sandbox.document,getElementById:k=>k==='destination'?{value:'Epson'}:els[k]},staleCheck(h){
 assert(h.includes('role="alert"')&&h.includes('herstel niet bevestigd')&&h.includes('Blauw (cyaan)'))
 assert(!h.includes('CUPS · Gereed')&&!h.includes('>USB verbonden<'))
},clearCheck(h){assert(!h.includes('role="alert"')&&!h.includes('Blauw (cyaan)'))}})
console.log('Afdrukstatus OK')
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`const x={name:'Epson'}
const d={enabled:true,shared:true,active:true,queues:['Epson'],protocols:'dnssd',announcements:[]}
assert(broadcastView(x,d).includes('Geen lokale aankondiging gevonden'))
d.announcements=[{label:'<test>',uri:'ipp://matrix.local/printers/Epson'}]
const html=broadcastView(x,d)
assert(html.includes('Aankondiging op de server gevonden')&&!html.includes('<test>'))
assert(html.includes('avahi-browse')&&html.includes('Aankondigen uitzetten'))
assert(broadcastView(x,{...d,active:false,installed:true,announcements:null}).includes('Avahi starten'))`,{...sandbox,assert})
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={admin:true,printer:'Epson',epson:'Epson',jobs:[],archive:[],events:[],status:{printers:[{name:'Epson',alias:'Home',aliasActive:true},{name:'Laser'}],usb:'on',ready:true,cups:true,avahi:true,space:8000},remote:[{queue:'Home',id:140,state:'Verwerken',name:'Test Page'}]}
go(0);assert(main.innerHTML.includes('Test Page'))
go(2);queueFilter='Epson';go(3)
assert(main.innerHTML.includes('Nu actief · 1')&&main.innerHTML.includes('Test Page'))
assert(!main.innerHTML.includes('value="Home"'))
queueFilter='Laser';render()
assert(main.innerHTML.includes('Andere printers · 1 actief')&&!main.innerHTML.includes('Test Page'))`,{...sandbox,assert})
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={status:{printers:[]}};for(const [state,tone] of Object.entries({Geannuleerd:'cancelled',Voltooid:'done','Niet geprint':'failed',Mislukt:'failed',Controle:'paused',Verwerken:'running',Verstuurd:'sent',Wacht:'waiting'})){
 assert(jobTag(state).includes('jobState '+tone+'">'+state+'<'))
 assert(remoteRow({id:42,state}).includes('jobState '+tone))
}`,{...sandbox,assert})
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`const device={name:'Q',info:'Epson thuis',alias:'ThuisAlias',aliasActive:true,shared:true,state:'Gereed'}
S={address:'192.168.2.24',admin:true,printer:'Q',epson:'Q',jobs:[],archive:[],events:[],remote:[],status:{serverDefault:null,printers:[device],usb:'on',ready:true,cups:true,avahi:true,space:8000}}
go(6)
assert(main.innerHTML.includes('Epson thuis'))
const advanced=main.innerHTML.split('Diagnose en geavanceerde instellingen</summary>')[1].split('</details>')[0]
for(const scheme of ['ipp','ipps','http'])assert(advanced.includes(scheme+'://192.168.2.24:8631/printers/Q'))
assert(!advanced.includes('/classes/'))
assert(!advanced.includes(':631/'))
assert(advanced.includes('Delen wijzigen'))
assert(!ippSettings({...device,shared:false},()=> '').includes('://'))

assert(!main.innerHTML.includes('Netwerknaam · ThuisAlias'))
assert(main.innerHTML.includes('Ook standaard op server'))
S.status.serverDefault='Q';render()
assert(main.innerHTML.includes('★ CUPSLink en CUPS'))
assert(!main.innerHTML.includes('Ook standaard op server'))
printerForm(device,'edit')
assert(modal.innerHTML.includes('value="Epson thuis"'))
assert(typeof copyField==='function')
`,{...sandbox,assert})
async function testNetworkControls(){
 const requests=[],questions=[]
 const code=script.split('refresh();setInterval')[0]+
 `S={admin:true,printer:'Epson',epson:'Epson',jobs:[],archive:[],events:[],status:{printers:[{name:'Epson'}],usb:'on',ready:true,cups:true,space:8000,last:{checked:1,error:'Cyaan'}},remote:[{queue:'Epson',id:143,created:10,state:'Verwerken',name:'Privé'},{queue:'Epson',id:144,created:11,state:'Wacht',name:'Test Page'}]}
 api=submit;refresh=async()=>{};toast=()=>{}
 for(const p of [0,2,3]){
  go(p)
  assert(main.innerHTML.includes('Verversen'))
  assert(main.innerHTML.includes('syncQueue(143,10)'))
  assert(main.innerHTML.includes('syncQueue(144,11)'))
 }
 const example=remoteRow({...S.remote[0],device:'OPPO <test>',ip:'192.168.2.9',missingTitle:true})
 assert(example.includes('Documentnaam onbekend')&&example.includes('192.168.2.9')&&!example.includes('<test>')&&!example.includes('Namen'))
 assert(!remoteRow({...S.remote[0],source:'CUPS',state:'Geannuleerd'}).includes('Annuleren'))
 ;(async()=>{await syncQueue(143,10);await syncQueue();S.admin=false;go(2);assert(!main.innerHTML.includes('cancelNetwork'))})()`
 await vm.runInNewContext(code,{...sandbox,assert,confirm:s=>{questions.push(s);return true},submit:async(path,d)=>{requests.push(d);return {refreshed:true}}})
 assert(questions[0].includes('#143')&&questions[0].includes('volgende'))
 assert.equal(requests.length,2)
 assert.equal(requests[0].id,143)
 assert.equal(requests[0].a,'cancel-network')
 assert.equal(requests[1].a,'queue-refresh')
 console.log('Netwerkopdrachten OK')
}
testNetworkControls().catch(err=>{console.error(err);process.exitCode=1})

async function testTick(){
 const calls=[],doc={...sandbox.document,hidden:false,activeElement:{}}
 await vm.runInNewContext(script.split('refresh();setInterval')[0]+
 `S={admin:true,printer:'Epson',epson:'Epson',jobs:[{id:1,cid:9,state:'Bij CUPS',queue:'Epson',created:1,name:'a'},{id:2,state:'Concept',name:'b'},{id:3,state:'Voltooid',name:'c'}],archive:[],events:[],status:{printers:[{name:'Epson'},{name:'Laser'}],usb:'on',ready:true,cups:true,space:8000},remote:[{queue:'Epson',id:9,state:'Verwerken'},{queue:'Laser',id:10,state:'Wacht'}]}
 api=async(url,d)=>{calls.push(d?.a||url);if(d&&fail)throw Error('CUPS');return S}
 let fail=false
 ;(async()=>{
  go(0);assert(nav.innerHTML.includes('count on">2<'))
  await tick();assert.equal(calls.splice(0).join(),'state')
  go(2);queueFilter='Laser';render();assert(nav.innerHTML.includes('count on">2<'))
  await Promise.all([tick(),tick()]);assert.equal(calls.splice(0).join(),'queue-refresh,state')
  fail=true;await tick();assert.equal(calls.splice(0).join(),'queue-refresh,state')
  document.hidden=true;await tick();document.hidden=false
  document.activeElement={tagName:'SELECT'};await tick()
  assert.equal(calls.length,0)
  document.activeElement={};S.jobs=[];S.remote=[];render();assert(nav.innerHTML.includes('count">0<'))
 })()`,{...sandbox,document:doc,assert,calls,nav:els.nav})
 console.log('Automatisch verversen OK')
}
testTick().catch(err=>{console.error(err);process.exitCode=1})

vm.runInNewContext(script.split('refresh();setInterval')[0]+
`const now=Math.floor(Date.now()/1000)
S={admin:true,printer:'Epson',epson:'Epson',events:[],remote:[],status:{printers:[{name:'Epson',info:'Thuis'}],usb:'on',ready:true,cups:true,space:8000},
 jobs:[{id:4,cid:150,state:'Voltooid',queue:'Epson',created:now,name:'Bon.pdf',pages:1,detail:'Voltooid',available:true}],
 archive:[{id:149,source:'CUPS',state:'Voltooid',queue:'Epson',created:1000000000,name:'HelpOut',device:'mac<b>.home',ip:'192.168.2.10',kib:1104,detail:''},{id:148,source:'CUPS',state:'Geannuleerd',queue:'Epson',created:1000000000,name:'Oud',kib:787,detail:'Fout <x>'}]}
go(3);let h=main.innerHTML
assert.equal(h.match(/class="day"/g).length,2)
assert(h.includes('>Vandaag<')&&h.includes('zondag 9 september 2001'.replace('z','Z')))
assert(h.includes('1,1 MB')&&h.includes('787 KB')&&h.includes('1 pag.')&&h.includes('CUPSLink #4 · CUPS #150'))
assert(h.includes('mac&#60;b&#62;<')&&h.includes('<small>192.168.2.10</small>')&&h.includes('Fout &#60;x&#62;'))
assert(!h.includes('<small>Voltooid</small>')&&!h.includes('Thuis</small>')&&!h.includes('Namen'))
S.status.printers.push({name:'Laser'});render();assert(main.innerHTML.includes('CUPS #149 · Thuis'))
go(1);assert(main.innerHTML.includes("printerAction(0,'testpage')"))
S.admin=false;render();assert(!main.innerHTML.includes('testpage'))
go(3);assert(!main.innerHTML.includes('192.168.2.10'))
assert(remoteRow({id:1,state:'Verwerken',name:'Privé'}).includes('Log in om de naam te zien'))
S.admin=true;assert(remoteRow({id:1,state:'Verwerken',name:'Privé',missingTitle:true}).includes('Documentnaam onbekend'))`,{...sandbox,assert})
console.log('Historietabel OK')

async function testLogin(){
 const els2={main:{},nav:{},modal:{showModal(){},close(){}}},calls=[]
 await vm.runInNewContext(script.split('refresh();setInterval')[0]+
 `S={admin:false,printer:'Epson',epson:'Epson',jobs:[],archive:[],events:[],remote:[],status:{printers:[{name:'Epson'}],usb:'',usbSeen:1000000000,usbChecked:Math.floor(Date.now()/1000),ready:true,cups:true,space:8000}}
 ;(async()=>{
  let release;api=()=>{calls.push(1);return new Promise(r=>release=()=>r(S))}
  const running=refresh();login();els2.pw={};release();await running
  assert(main.innerHTML.includes('id="pw"'))
  await tick();assert.equal(calls.length,1);assert(main.innerHTML.includes('id="pw"'))
  delete els2.pw;go(0)
  assert(main.innerHTML.includes('Laatst verbonden 9 sep 2001')&&main.innerHTML.includes('Laatst gecontroleerd vandaag '))
  assert(alertBox('Epson').includes('Laatst verbonden 9 sep 2001'))
 })()`,{...sandbox,assert,calls,els2,document:{...sandbox.document,hidden:false,getElementById:k=>els2[k]}})
 console.log('Inloggen OK')
}
testLogin().catch(err=>{console.error(err);process.exitCode=1})
