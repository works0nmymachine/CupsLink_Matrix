const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert')
const script=fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]
const els={main:{},nav:{},modal:{}}
const sandbox={document:{body:{classList:{toggle(){},contains(){return false}}},getElementById:k=>els[k],activeElement:{}},localStorage:{},scrollTo(){},matchMedia:()=>({matches:false}),setInterval(){}}
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={address:"192.168.10.1",admin:true,jobs:['Wacht','Bij CUPS','Controle','Gepauzeerd','Voltooid','Niet geprint','Verstuurd','Concept'].map((state,id)=>({state,id,created:0,name:'<img onerror=alert()>',available:true})),status:{config:'test'},remote:[],events:[]}
S.archive=Array.from({length:136},(_,i)=>({source:'CUPS',state:'Voltooid',id:i+1,name:'Archief-'+(i+1)+'!',created:i+1}))
go(0);checkHistory(main.innerHTML)
go(3);checkAll(main.innerHTML)
S.printer=S.epson='Epson';S.status.printers=[{name:'Epson'},{name:'Laser'}]
S.archive[0].queue='Laser'
go(6);cards(main.innerHTML)
addresses(clientAddress(S.status.printers[0]),clientAddress({name:'Epson',alias:'Thuis',aliasActive:true}))

S.admin=false;go(6);guestCards(main.innerHTML);S.admin=true
help(helpPrinter())
go(1);checkPicker(main.innerHTML)
queueFilter='Laser';go(2);queueFilter='Laser';go(3);checkFiltered(main.innerHTML)
queueFilter='';S.admin=false;go(0);checkGuest(main.innerHTML);S.admin=true
for(const ink of [null,{error:'Vervang cartridge: Blauw (cyaan)',ink:{'Blauw (cyaan)':0},checked:1}]){S.status.ink=ink
S.status.usb='on';S.status.stuck=true;S.events=[{ts:1,msg:'test-event'}]
checkText(eventText())
for(let i=0;i<7;i++){go(i);check(i,main.innerHTML,ink)}}`,{...sandbox,addresses(a,b){assert.equal(a.uri,'ipp://192.168.10.1:631/printers/Epson');assert.equal(b.path,'/classes/Thuis')},
cards(h){assert(h.includes('Laptop verbinden'));assert(h.includes('Server → printer'))
 assert(h.includes('Printer toevoegen'))
 assert.equal((h.match(/class="diagnose"/g)||[]).length,2)
 assert.equal((h.match(/>Inkt opnieuw uitlezen</g)||[]).length,1)
 assert(!h.includes('Andere printers in CUPS'))
 assert(h.indexOf('Epson')<h.indexOf('Laser'))
},guestCards(h){assert(!h.includes('Printer toevoegen'));assert(!h.includes('Verwijderen'))},
help(h){for(const k of ['USB','Netwerk','Driver','IPP-test'])assert(h.includes(k))},
checkPicker(h){assert(h.includes('value="Epson" selected'));assert(h.includes('value="Laser"'))},
checkFiltered(h){assert(h.includes('Printhistorie · 1<'));assert(h.includes('Laser · CUPS #1'))},
checkHistory(h){
 assert(h.includes('Printhistorie · 139'))
 assert.equal((h.match(/Archief-/g)||[]).length,5)
 assert(h.indexOf('Archief-136!')<h.indexOf('Archief-135!'))
 assert(h.includes('Alle bekijken'))
},checkAll(h){assert(h.includes('Archief-1!'))},checkGuest(h){assert(h.includes('niet ingelogd'));assert(!h.includes('Archief-'))},checkText(t){assert(t.endsWith('\ttest-event'))},check(i,h,ink){if(i===0||i===6)assert(h.includes('Inkt opnieuw uitlezen'));assert.equal(h.includes('Vervang cartridge'),!!ink);assert.equal(h.includes('class="ink empty"'),!!ink&&(i===0||i===6));assert(h.includes('<h1'));assert(!h.includes('<img onerror'));console.log(i,h.length)}})
