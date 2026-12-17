const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert')
const script=fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]
const els={main:{},nav:{},modal:{}}
const sandbox={document:{body:{classList:{toggle(){}}},getElementById:k=>els[k],activeElement:{}},localStorage:{},scrollTo(){},setInterval(){}}
vm.runInNewContext(script.split('refresh();setInterval')[0]+
`S={admin:true,jobs:['Wacht','Bij CUPS','Controle','Gepauzeerd','Voltooid','Concept'].map((state,id)=>({state,id,name:'<img onerror=alert()>',available:true})),status:{config:'test'},remote:[],events:[]}
for(let i=0;i<6;i++){go(i);check(i,main.innerHTML)}`,{...sandbox,check(i,h){assert(h.includes('<h1'));assert(!h.includes('<img onerror'));console.log(i,h.length)}})
