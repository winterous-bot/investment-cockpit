'use strict';
// Validate rendering without ever printing a symbol, plaintext or key.
const fs=require('node:fs'),assert=require('node:assert/strict');
require('../leaders-view.js');
const {list,verify,stats,summarize}=globalThis.NorthstarLeadersView;
const a={code:'000001.SZ',name:'<img>示例',group:'测试组',control:'000002.SZ',peers:[],locked:false,first:null};
const c={...a,code:'000002.SZ',name:'对照',control:null};
const s={model:'leaders-1.0',createdAt:'2026-12-30T18:35:00+08:00',asof:'20261230',
 market:{universe:5300,modes:[],stage:'分歧',adv:53,up:40,down:6,broken:17,promotions:10,seen:42,examined:5099,eligible:2000},
 picks:[a],controls:[c],links:{},coverage:{daily:{SH:2000,SZ:3000,BJ:300},listed:{SH:2010,SZ:3100,BJ:301},noGroup:3,history:47},groups:[],samples:{}};
assert(!list(s).includes('<img>'));
assert(verify(s).includes('等待'));
s.next={day:'20261231',benchmark:.15,results:{
 '000001.SZ':{status:'lockedUp',close:10,relative:8},'000002.SZ':{status:'proxy',close:2,exit:{day:'20270104',net:-1}}}};
assert(verify(s).includes('一字涨停'));
assert.equal(summarize([s],'picks').ready,0);
assert.equal(summarize([s],'picks').unfilledGain,1);
const unclear=JSON.parse(JSON.stringify(s));
Object.assign(unclear.next.results[a.code],{status:'uncertain',possibleAt:'09:45'});
assert(verify(unclear).includes('09:45 可能已触发'));
assert.equal(summarize([unclear],'picks').uncertain,1);
assert.equal(summarize([unclear],'picks').no,0);
assert.equal(summarize([unclear],'picks').unfilledGain,0);
assert.equal(summarize([s],'controls').net,-1);
assert.equal(summarize([s],'picks').relative,8);
assert(stats({history:[s],gaps:[]}).includes('前瞻记录'));
if(process.argv[2]){
 const d=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 for(const day of d.history){
  if(!list(day)||!verify(day)||day.picks.some(y=>!day.controls.some(x=>y.control===x.code)))throw Error('Daily display or comparison missing');
 }
 if(!stats(d))throw Error('Statistics unavailable');
 const active=d.history.at(-1),links=Object.values(active.links);
 console.log('Render check: sessions',d.history.length,'checked links',links.length,'unresolved',links.filter(x=>x.status==='missing').length,'full comparisons',links.filter(x=>x.status==='ok').length);
}
module.exports=s;

