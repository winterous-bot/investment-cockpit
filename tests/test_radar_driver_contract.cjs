'use strict';
const assert=require('node:assert/strict'),c=require('../radar-driver-contract.js');
const row=(code,rs5,stage='普通',flags=[])=>({code,name:code,rs5,stage,flags});
const a=Array.from({length:15},(_,i)=>row('A'+i,15-i));
a[13].flags=['排名跃升'];a[14].stage='过热';
const data={version:'industry-radar-v1.1',asof:'20261127',levels:{L1:[row('B',.1)],L2:a}};
const copy=JSON.stringify(data),cohort=c.cohort(data);assert.equal(cohort.length,13);assert(cohort.some(x=>x.code==='A13'));assert(cohort.some(x=>x.code==='A14'));assert.equal(JSON.stringify(data),copy);assert(cohort.every(x=>Object.keys(x).sort().join(',')==='code,level,name'));
const req={marketDay:data.asof,snapshotHash:'a'.repeat(64),cohort};
const items=cohort.map(x=>({...x,status:'no_evidence',summary:'未找到可靠证据',judgment:'未知',risk:'未确认',watch:'继续核实',events:[]}));
const p={schema:2,marketDay:req.marketDay,reviewDay:'20261129',snapshotHash:req.snapshotHash,mode:'scheduled_review',items};
assert(c.validate(p,req).complete);items[0].status='unresearched';assert(!c.validate(p,req).complete);
assert.throws(()=>c.validate({...p,items:items.slice(1)},req));assert.throws(()=>c.validate({...p,snapshotHash:'b'.repeat(64)},req));assert.throws(()=>c.validate({...p,items:[...items.slice(1),items[1]]},req));
items[0].status='reviewed';items[0].events=[{category:'政策',novelty:'新增',timing:'同日未知',evidence:'线索',fact:'合成',mechanism:'合成',sources:[{name:'来源',date:'2026-11-28',url:'https://example.org/'}]}];
assert.throws(()=>c.validate(p,req));items[0].events[0].sources[0].date='2026-11-27';assert(c.validate(p,req).complete);items[0].events[0].sources[0].url='javascript:alert(1)';assert.throws(()=>c.validate(p,req));
console.log('Driver contract: full candidate union, minimal export, no mutation, full identity/coverage and source cutoff checks passed');

items[0].events[0].sources[0].url='https://example.org/';items[0].events[0].sources[0].date='2026-11-27 17:18';assert.throws(()=>c.validate(p,req));items[0].events[0].sources[0].date='2026-11-27 09:30';assert(c.validate(p,req).complete);
items[0].events[0].sources[0].date='2026-11-00';assert.throws(()=>c.validate(p,req));items[0].events[0].sources[0].date='2026-11-27';
globalThis.NorthstarDriverContract=c;const d=require('../radar-drivers.js');assert(d.install(p,data,req.snapshotHash));assert.equal(d.activePacket(data).schema,2);assert.equal(d.forIndustry(data,'L1',data.levels.L1[0]).code,'B');d.reset();assert.equal(d.activePacket(data).schema,1);assert.equal(d.forIndustry(data,'L1',data.levels.L1[0]),null);assert.equal(d.install(p,data,'b'.repeat(64)),false);console.log('Driver sidecar stale identity reset and intraday source cutoff passed');
