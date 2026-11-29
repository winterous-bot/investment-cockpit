'use strict';
/* Shared deterministic cohort + strict review packet validation. No prices exported. */
(function(root){
 const SCOPE='visible-four-v1', MODES=['discover','strong','breadth','risk'];
 const ok=x=>typeof x==='number'&&Number.isFinite(x), date=x=>{if(typeof x!=='string'||!/^\d{8}$/.test(x))return false;const s=x.slice(0,4)+'-'+x.slice(4,6)+'-'+x.slice(6),t=new Date(s+'T00:00:00Z');return Number.isFinite(+t)&&t.toISOString().slice(0,10)===s};
 const str=(x,n)=>typeof x==='string'&&x.length>0&&x.length<=n;
 const need=(v,m)=>{if(!v)throw Error(m)};
 function cohort(d){
  need(d?.version==='industry-radar-v1.1'&&date(d.asof),'snapshot schema');
  const out=[],view=typeof module!=='undefined'&&module.exports?require('./radar-view.js'):root.NorthstarRadarView;
  need(typeof view?.groups==='function','view groups unavailable');
  for(const level of ['L1','L2']){
   const a=d.levels?.[level];need(Array.isArray(a)&&a.length>0&&a.length<=200,'level schema');
   need(new Set(a.map(x=>x.code)).size===a.length&&new Set(a.map(x=>x.name)).size===a.length&&a.every(x=>str(x.code,40)&&str(x.name,60)),'industry identity');
   const visible=new Set(MODES.flatMap(mode=>view.groups(a,mode).flatMap(g=>g.rows.map(x=>x.code))));
   for(const x of a)if(visible.has(x.code))out.push({level,code:x.code,name:x.name});
  }
  return out.sort((a,b)=>a.level.localeCompare(b.level)||a.code.localeCompare(b.code));
 }
 function safeURL(x){try{const u=new URL(x);return u.protocol==='https:'&&!u.username&&!u.password&&x.length<=2048?u.href:null}catch{return null}}
 function validate(p,req){
  need(p&&p.schema===2&&req.scope===SCOPE&&p.scope===SCOPE&&p.marketDay===req.marketDay&&/^[0-9a-f]{64}$/.test(req.snapshotHash)&&p.snapshotHash===req.snapshotHash&&date(p.reviewDay)&&p.reviewDay>=p.marketDay&&p.mode==='scheduled_review','review identity');
  need(Array.isArray(p.items)&&p.items.length===req.cohort.length,'coverage mismatch');
  const ids=new Map(req.cohort.map(x=>[x.level+':'+x.code,x.name])),seen=new Set();
  const clean=[];
  for(const x of p.items){
   const id=x.level+':'+x.code;need(ids.get(id)===x.name&&!seen.has(id),'unknown or duplicate industry');seen.add(id);
   need(['reviewed','no_evidence','unresearched'].includes(x.status)&&str(x.summary,500)&&str(x.judgment,180)&&str(x.risk,800)&&str(x.watch,800)&&Array.isArray(x.events)&&x.events.length<=8,'review fields');
   need(x.status==='reviewed'?x.events.length>0:x.events.length===0,'event state');
   const evs=x.events.map(e=>{
    need(['category','novelty','timing','evidence','fact','mechanism'].every(k=>str(e[k],k==='fact'||k==='mechanism'?800:180)),'event fields');
    need(Array.isArray(e.sources)&&e.sources.length>0&&e.sources.length<=5,'source count');
    const sources=e.sources.map(s=>{need(str(s.name,150)&&safeURL(s.url)&&typeof s.date==='string'&&/^\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?$/.test(s.date)&&date(s.date.slice(0,10).replaceAll('-',''))&&s.date.slice(0,10).replaceAll('-','')<=p.marketDay&&(!s.date.slice(11)||(/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(s.date.slice(11))&&(s.date.slice(0,10).replaceAll('-','')<p.marketDay||s.date.slice(11)<='15:00'))),'source date/link');return {name:s.name,url:safeURL(s.url),date:s.date}});
    return {category:e.category,novelty:e.novelty,timing:e.timing,evidence:e.evidence,fact:e.fact,mechanism:e.mechanism,sources};
   });
   clean.push({level:x.level,code:x.code,name:x.name,status:x.status,summary:x.summary,judgment:x.judgment,risk:x.risk,watch:x.watch,events:evs});
  }
  const completed=clean.filter(x=>x.status!=='unresearched').length;
  return {schema:2,scope:SCOPE,marketDay:p.marketDay,reviewDay:p.reviewDay,mode:p.mode,snapshotHash:p.snapshotHash,coverage:'四个模块实际展示行业 '+completed+'/'+clean.length+' 完成研究；无证据与未研究分别标记。非因果证明。',complete:completed===clean.length,items:clean};
 }
 const api={cohort,validate,safeURL,SCOPE,MODES};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.NorthstarDriverContract=api;
})(typeof window!=='undefined'?window:globalThis);
