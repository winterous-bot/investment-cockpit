import {readFileSync,writeFileSync} from 'node:fs';
import {createHash,createCipheriv,createDecipheriv,randomBytes} from 'node:crypto';
import contract from '../radar-driver-contract.js';
const sha=x=>createHash('sha256').update(x).digest('hex');
const REPO='winterous-bot/investment-research-private',API='https://api.github.com/repos/'+REPO;
const requestPath='research/radar/daily/request.json';
const token=process.env.RADAR_RESEARCH_REPO_TOKEN;let key=process.env.RADAR_KEY;
function need(x,m){if(!x)throw Error(m)}
function open(q,aad){need(q.version===1&&/^\d{8}$/.test(q.asof)&&typeof q.ciphertext==='string'&&q.ciphertext.length<=10000000,'cipher format');const b=Buffer.from(q.ciphertext,'base64'),iv=Buffer.from(q.iv,'base64');need(iv.length===12&&b.length>=16,'cipher shape');const d=createDecipheriv('aes-256-gcm',Buffer.from(key,'hex'),iv);d.setAAD(Buffer.from(aad+q.asof));d.setAuthTag(b.subarray(-16));return Buffer.concat([d.update(b.subarray(0,-16)),d.final()]).toString('utf8')}
function seal(p){const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',Buffer.from(key,'hex'),iv);c.setAAD(Buffer.from('northstar-radar-drivers-v1:'+p.marketDay));const b=Buffer.concat([c.update(JSON.stringify(p),'utf8'),c.final(),c.getAuthTag()]);return {version:1,asof:p.marketDay,iv:iv.toString('base64'),ciphertext:b.toString('base64')}}
async function call(path,method='GET',body){const r=await fetch(API+path,{method,headers:{Authorization:'Bearer '+token,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(20000)});if(r.status===404)return null;need(r.ok,'private exchange HTTP '+r.status);return r.json()}
async function get(path){const r=await call('/contents/'+path+'?ref=main');if(!r)return null;need(r.type==='file'&&r.encoding==='base64'&&r.size<=900000,'private exchange format');return {sha:r.sha,value:JSON.parse(Buffer.from(r.content,'base64').toString('utf8'))}}
async function put(path,value,old){const r=await call('/contents/'+path,'PUT',{message:'radar: authenticated research request',branch:'main',content:Buffer.from(JSON.stringify(value,null,2)+'\n').toString('base64'),...(old?{sha:old.sha}:{})});need(r?.commit?.sha,'private write not confirmed')}
async function run(){
 if(!token){console.log('Driver exchange not configured; no request or publication.');return}
 need(/^[a-fA-F0-9]{64}$/.test(key||''),'radar key configuration');
 const meta=await call('');need(meta?.private===true&&meta.full_name===REPO,'private repository gate');
 const raw=readFileSync('data/industry_radar.enc.json','utf8'),q=JSON.parse(raw);
 const health=JSON.parse(readFileSync('data/research-update-status.json','utf8'));
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()).replaceAll('-','');
 need(q.asof<=today,'future snapshot');
 if(health.target!==q.asof||health.modules?.radar?.asof!==q.asof||health.modules?.radar?.state!=='ready'){console.log('Radar not authenticated ready by coordinator; preserve prior driver result.');return}
 const html=open(q,'northstar-radar-v1:');const m=html.match(/<script type="application\/json" id="data">([\s\S]*?)<\/script>/);need(m,'snapshot content');const data=JSON.parse(m[1]);need(data.asof===q.asof,'snapshot date');
 const req={schema:2,scope:contract.SCOPE,marketDay:q.asof,snapshotHash:sha(Buffer.from(q.ciphertext,'base64')),cohort:contract.cohort(data)};
 const old=await get(requestPath);
 if(old&&old.value.marketDay>req.marketDay)throw Error('request rollback');
 if(!old||old.value.snapshotHash!==req.snapshotHash||old.value.scope!==req.scope){await put(requestPath,req,old);const check=await get(requestPath);need(JSON.stringify(check?.value)===JSON.stringify(req),'private request readback');console.log('Private research request verified. Candidate count: '+req.cohort.length)}
 else need(JSON.stringify(old.value)===JSON.stringify(req),'request identity conflict');
 const result=await get('research/radar/daily/result-'+req.marketDay+'-visible.json');
 if(!result||result.value.snapshotHash!==req.snapshotHash){console.log('Awaiting matching AI research.');return}
 const p=contract.validate(result.value,req);need(p.reviewDay<=today,'future review');
 // Never replace an already complete packet with partial or an older review for the same snapshot.
 let prior=null;try{prior=JSON.parse(readFileSync('data/radar_drivers.enc.json','utf8'))}catch{}
 if(prior){need(prior.asof<=q.asof,'driver rollback');if(prior.asof===q.asof){const oldp=JSON.parse(open(prior,'northstar-radar-drivers-v1:'));if(oldp.snapshotHash===p.snapshotHash&&oldp.scope===p.scope){const count=x=>x.items.filter(z=>z.status!=='unresearched').length;if(count(oldp)>count(p)||JSON.stringify(oldp)===JSON.stringify(p)){console.log('Preserve prior equal or more complete driver research.');return}}}}
 writeFileSync(process.env.RUNNER_TEMP+'/radar_drivers.enc.json',JSON.stringify(seal(p)));
 console.log('Validated encrypted research: '+p.items.filter(x=>x.status!=='unresearched').length+'/'+p.items.length+'; no market API requests.');
}
if(process.argv[2]==='--test'){
 const assert=(await import('node:assert/strict')).default;
 key=randomBytes(32).toString('hex');
 const p={marketDay:'20261127',items:[],snapshotHash:'a'.repeat(64)},q=seal(p);
 assert.deepEqual(JSON.parse(open(q,'northstar-radar-drivers-v1:')),p);
 assert.throws(()=>open(q,'northstar-radar-v1:'));
 assert.throws(()=>open({...q,asof:'20261128'},'northstar-radar-drivers-v1:'));
 const b=Buffer.from(q.ciphertext,'base64');b[0]^=1;assert.throws(()=>open({...q,ciphertext:b.toString('base64')},'northstar-radar-drivers-v1:'));
 const webkey=await crypto.subtle.importKey('raw',Buffer.from(key,'hex'),'AES-GCM',false,['decrypt']);
 const raw=await crypto.subtle.decrypt({name:'AES-GCM',iv:Buffer.from(q.iv,'base64'),additionalData:Buffer.from('northstar-radar-drivers-v1:'+q.asof),tagLength:128},webkey,Buffer.from(q.ciphertext,'base64'));
 assert.deepEqual(JSON.parse(new TextDecoder().decode(raw)),p);
 console.log('Driver encryption: round trip, WebCrypto, date/domain binding and tamper rejection passed');
}else run().catch(()=>{console.error('Driver exchange failed; no plaintext or secret logged. Check private token permissions, audit date and schema.');process.exitCode=1});
