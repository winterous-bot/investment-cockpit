import {randomBytes,createCipheriv,createDecipheriv} from 'node:crypto';
import {gzipSync,gunzipSync} from 'node:zlib';
import {readFileSync,writeFileSync,existsSync,mkdirSync} from 'node:fs';
import assert from 'node:assert/strict';
const test=process.argv[2]==='test',hex=test?randomBytes(32).toString('hex'):process.env.RADAR_KEY;
if(!/^[a-f0-9]{64}$/i.test(hex||''))throw Error('Fixed personal key missing');
const key=Buffer.from(hex,'hex'),file='data/leaders.enc.json',folder=process.env.RUNNER_TEMP+'/leaders/';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
function decrypt(q,name='leaders'){
 if(q.version!==1||!/^\d{8}$/.test(q.asof)) throw Error('Invalid envelope');
 const dec=createDecipheriv('aes-256-gcm',key,Buffer.from(q.iv,'base64')),b=Buffer.from(q.ciphertext,'base64');
 dec.setAAD(Buffer.from('northstar-'+name+'-v1:'+q.asof));
 dec.setAuthTag(b.subarray(-16));
 return Buffer.concat([dec.update(b.subarray(0,-16)),dec.final()]);
}
function open(q){
 const d=JSON.parse(gunzipSync(decrypt(q)));
 if(d.version!=='leaders-1.0'||q.codec!=='gzip'||q.asof!==d.asof||d.history.at(-1)?.asof!==d.asof||
  !d.history.every((s,i)=>s.model===d.version&&(!i||s.asof>d.history[i-1].asof)&&s.picks.length<=5&&s.controls.length<=2))
  throw Error('Ledger verification failed');
 return d;
}
function seal(d){
 const iv=randomBytes(12),enc=createCipheriv('aes-256-gcm',key,iv);
 enc.setAAD(Buffer.from('northstar-leaders-v1:'+d.asof));
 const b=Buffer.concat([enc.update(gzipSync(JSON.stringify(d))),enc.final(),enc.getAuthTag()]);
 return {version:1,codec:'gzip',asof:d.asof,iv:iv.toString('base64'),ciphertext:b.toString('base64')};
}
function unchanged(prev,d){
 const fixed=({links,next,...rest})=>rest;
 if(prev.history.some((s,i)=>!d.history[i]||JSON.stringify(fixed(s))!==JSON.stringify(fixed(d.history[i]))))
   throw Error('Blocked retrospective change to cohort');
}
if(test){
 const d={version:'leaders-1.0',asof:'20261231',history:[{model:'leaders-1.0',asof:'20261231',picks:[],controls:[]}]};
 const v=seal(d);
 assert.deepEqual(open(v),d);
 assert.throws(()=>open({...v,asof:'20261130'}));
 assert.throws(()=>unchanged(d,{history:[]}));
 console.log('Ledger authenticity and freeze tests passed');
}else if(process.argv[2]==='open'){
 mkdirSync(folder,{recursive:true,mode:0o700});
 if(existsSync(file))writeFileSync(folder+'prior.json',JSON.stringify(open(read(file))),{mode:0o600});
 else decrypt(read('data/industry_radar.enc.json'),'radar');
}else if(process.argv[2]==='seal'){
 if(existsSync(folder+'new.json')){
  const d=read(folder+'new.json');
  if(existsSync(file))unchanged(open(read(file)),d);
  const q=seal(d);
  if(JSON.stringify(open(q))!==JSON.stringify(d))throw Error('Round trip failed');
  writeFileSync(file,JSON.stringify(q)+'\n');
  console.log('Verified encrypted ledger',q.asof);
 }
}else throw Error('Unknown command');
