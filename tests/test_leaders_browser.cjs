const fs=require('node:fs'),crypto=require('node:crypto'),z=require('node:zlib'),assert=require('node:assert/strict');
const s=require(process.cwd()+'/tests/test_leaders.cjs');
Object.assign(s.picks[0],{name:'模拟公司',pool:'趋势突破',r5:10,s5:21,s20:12.4,x5:12,x20:10,cash:50.03,ret:10,close:12.34,node:'分歧抗跌',boardCount:0,wins:4,defended:2});
s.groups=[{group:'模拟行业',adv:65,n:22,nodes:3,board:6,trend:2,m5:4,share:2,baseline:1.3,qualifies:true}];
s.market.nextMedian=0.56;s.market.modes=['突破'];
const last={...s,asof:'20261231',next:undefined};
const d={version:'leaders-1.0',asof:last.asof,history:[s,last],gaps:[]};
const key=crypto.randomBytes(32),iv=crypto.randomBytes(12),cipher=crypto.createCipheriv('aes-256-gcm',key,iv);
cipher.setAAD(Buffer.from('northstar-leaders-v1:'+last.asof));
const body=JSON.stringify({version:1,codec:'gzip',asof:last.asof,iv:iv.toString('base64'),ciphertext:Buffer.concat([cipher.update(z.gzipSync(JSON.stringify(d))),cipher.final(),cipher.getAuthTag()]).toString('base64')});
// Exercise the real loader and all tabs in an isolated profile without any network feeds.
const {spawn}=require('node:child_process'),http=require('node:http'),os=require('node:os');
const dir=fs.mkdtempSync(os.tmpdir()+'/leadertest-');
const prelude=`<script>
localStorage.setItem('northstar-radar-fixed-key-v1','${key.toString('hex')}');
const request=window.fetch.bind(window);
window.fetch=async url=>new Response(String(url).includes('api.github.com')?'[{"sha":"${'a'.repeat(40)}"}]':${JSON.stringify(body)});
</script>`;
const harness=`<!doctype html><meta charset="utf-8"><body><script>
(async()=>{
const wait=()=>new Promise(r=>setTimeout(r,50));
for (const width of [320,375,430,800]){
 const f=document.createElement('iframe');f.style.width=width+'px';f.style.height='850px';f.src='/leaders.html';document.body.append(f);
 await new Promise(r=>f.onload=r);
 const doc=f.contentDocument, el=id=>doc.getElementById(id), tabs=doc.querySelectorAll('#leadTabs button');
 for(let i=0;i<90&&el('leadersMain').hidden;i++)await wait();
 function check(ok,reason){if(!ok)throw Error(width+'-'+reason)}
 const has=txt=>el('report').innerText.includes(txt);
 const fits=()=>doc.documentElement.scrollWidth<=f.contentWindow.innerWidth;
 check(has('模拟公司'),'decrypt');check(fits(),'listwidth');
 tabs[1].click();check(has('一字涨停'),'verification');check(fits(),'daywidth');
 el('cohort').value='20261231';el('cohort').onchange();check(has('等待'),'pending');
 tabs[2].click();check(has('模拟净收益'),'statistics');check(fits(),'statswidth');
 tabs[0].click();check(has('模拟公司'),'return');
 f.remove();
}
await fetch('/ok')
})().catch(e=>fetch('/fail?e='+encodeURIComponent(e.message)));
</script>`;
let chrome,timer,done=false;
function finish(ok,reason){
 if(done)return;done=true;clearTimeout(timer);process.exitCode=ok?0:1;
 console.log(ok?'Chrome mobile layout, encrypted load, three tabs and date switching passed at 320 / 375 / 430 / 800':reason);
 if(chrome)chrome.kill();server.close();server.closeAllConnections();
}
const server=http.createServer((req,res)=>{
 const u=new URL(req.url,'http://localhost'),file=u.pathname.slice(1);
 if(file==='ok'||file==='fail'){res.end('ok');finish(file==='ok',u.searchParams.get('e'));return}
 if(!file||file==='leaders.html'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});res.end(!file?harness:fs.readFileSync(file,'utf8').replace('<head>','<head>'+prelude));return}
 if(/^[a-z-]+\.(js|css)$/.test(file)&&fs.existsSync(file)){
  res.writeHead(200,{'Content-Type':file.endsWith('js')?'text/javascript; charset=utf-8':'text/css'});res.end(fs.readFileSync(file));return
 }
 res.writeHead(404);res.end();
});
server.listen(0,'127.0.0.1',()=>{
 timer=setTimeout(()=>finish(false,'Chrome timeout'),30000);
 chrome=spawn(process.env.CHROME_BIN||'google-chrome',['--headless','--no-sandbox','--no-first-run','--disable-background-networking','--disable-dev-shm-usage','--user-data-dir='+dir,'http://127.0.0.1:'+server.address().port+'/'],{stdio:'ignore'});
 chrome.on('error',e=>finish(false,e.message));chrome.on('exit',()=>finish(false,'Browser quit early'));
});
process.on('exit',()=>fs.rmSync(dir,{recursive:true,force:true,maxRetries:3,retryDelay:200}));
