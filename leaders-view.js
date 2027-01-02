'use strict';
(function(root){
 const esc=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const num=(x,n=2)=>Number.isFinite(x)?x.toFixed(n):'—';
 const pct=x=>Number.isFinite(x)?`<b class="${x>0?'positive':x<0?'negative':''}">${x>0?'+':''}${num(x)}%</b>`:'—';
 const date=x=>x.slice(0,4)+'-'+x.slice(4,6)+'-'+x.slice(6);
 const clock=x=>x==null?'—':esc(String(x).padStart(6,'0').replace(/^(\d\d)(\d\d).*/,'$1:$2'));
 const stat=arr=>'<div class="stats">'+arr.map(([l,v])=>`<div><span>${esc(l)}</span><strong>${v}</strong></div>`).join('')+'</div>';
 const table=(labels,rows)=>`<div class="hscroll"><table><thead><tr>${labels.map(a=>'<th>'+esc(a)+'</th>').join('')}</tr></thead>
   <tbody>${rows.map(row=>'<tr>'+row.map(a=>'<td>'+a+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
 function environment(s){
  const m=s.market,c=s.coverage;
  const records=Object.values(s.links);
  const view=m.modes.length?m.modes.map(esc).join('、'):'暂无稳定优势组';
  const row=(key,x)=>[esc(key),x.valid+'/'+x.n,pct(x.open),pct(x.close),pct(x.xClose)];
  const rows=Object.entries(s.samples).map(([k,v])=>row(k,v[0]));
  const prev=Object.entries(s.samples).map(([k,v])=>row(k,v[1]));
  const head=['组别','有效/总数','次开','次收','超额'];
  return `<article class="spot">
    <div class="leadRow"><h2>${esc(m.stage)} · ${s.picks.length} 只候选</h2><span class="tag">${s.controls.length} 只对照</span></div>
    ${stat([['可用日线',m.universe.toLocaleString('zh-CN')],['上涨占比',num(m.adv,1)+'%'],['昨日封板今收',pct(m.nextMedian)]])}
    <p>近 5 日有正回报且跑赢沪深300的样本组 · ${view}</p>
    <p>涨停 ${m.up}　跌停 ${m.down}　炸板 ${m.broken}　晋级 ${m.promotions}/${m.seen}</p>
    <p class="tiny">候选及对照共 ${records.length} 只 · 可比较异动前后各 15 分钟的有 ${records.filter(x=>x.status==='ok').length} 只，分钟数据待核 ${records.filter(x=>x.status==='missing').length} 只。跳空、时段边界和未达阈值不作比较。</p>
    <details class="strip"><summary>赚钱效应 · 近 5 日与此前 20 日</summary>
    <p>近 5 日 · 日度事件合并后的中位数</p>${table(head,rows)}
    <p>此前 20 日</p>${table(head,prev)}
    <p>近 5 日 · 同行业超额与风险</p>${table(['组别','次开超额','行业差','收涨率','跌≥5%','一字'],Object.entries(s.samples).map(([k,[x]])=>[esc(k),pct(x.xOpen),pct(x.xGroup),x.positive==null?'—':num(x.positive,1)+'%',x.loss,x.locked]))}
    <p class="tiny">次开、次收相对事件日收盘，各自对比沪深300。行业差按同日行业涨幅中位数计算。一字含涨跌停。样本可重叠，按当前行业和名称回看，仅描述市场环境。</p></details>
    <details><summary>数据覆盖与锁定时间</summary>
    <p>沪 ${c.daily.SH} / ${c.listed.SH}　深 ${c.daily.SZ} / ${c.listed.SZ}　北 ${c.daily.BJ} / ${c.listed.BJ}</p>
    <p>分子为当日日线数，分母为上市池。行业缺失 ${c.noGroup}，连续历史及行业等基础条件合格 ${m.examined}，流动性达标 ${m.eligible}。回看 ${c.history} 个交易日。</p>
    <p>名单生成于 ${esc(s.createdAt.slice(0,16).replace('T',' '))} 北京时间。补查只增加验证证据。</p></details></article>`;
 }
 function directions(s){
  if(!s.groups.length)return '';
  return `<article><h3>行业比较</h3>${s.groups.map((g,i)=>`<div class="strip"><div class="leadRow"><strong>${esc(g.group)}</strong><span class="tag">${!g.qualifies?'未过门槛':i===2?'竞争方向':'方向 '+(i+1)}</span></div>
  <p>${g.n} 只 · 上涨 ${num(g.adv,1)}% · ${g.board} 涨停 · ${g.trend} 突破</p>
  <p class="tiny">近 5 日活跃 ${g.nodes} 天 · 区间中位 ${pct(g.m5)} · 成交占比 ${num(g.share)}%（前 20 日 ${num(g.baseline)}%）</p></div>`).join('')}</article>`;
 }
 function response(l){
  if(l?.status==='ok'){
    const fmt=x=>`${pct(x.median)} / ${x.up} 家上涨 / ${num(x.cash,3)} 亿`;
    return `<p>首次 5 分钟收涨达到 3% 的时点为 ${esc(l.at)}。剔除自身，同组三股前后各 15 分钟的涨幅中位数、上涨数和成交额如下。</p>
     <p>之前　${fmt(l.before)}<br>之后　${fmt(l.after)}</p><p class="tiny">只说明时间关联，不能证明因果。${l.bounds?'成交额为保守下界。':''}</p>`;
  }
  return '<p>'+({gap:'开盘已达阈值或一字，无法比较此前走势。',none:'未见收涨达 3% 的完整 5 分钟线。',boundary:'触发靠近开收盘或午休，缺少连续窗口。'}[l?.status]||'分钟数据待核，暂不判断带动性。')+'</p>';
 }
 function idea(a,i,s){
  const control=s.controls.find(x=>x.code===a.control);
  const warning=a.locked?'一字 · 只观察':a.pool;
  const path=/^\d{6}\.(SH|SZ|BJ)$/.test(a.code)?a.code.split('.').reverse().join('').toLowerCase():null;
  return `<article><div class="leadRow"><h2><span class="rank">${String(i+1).padStart(2,'0')}</span>${esc(a.name)}</h2><span class="tag ${a.locked?'amber':''}">${esc(warning)}</span></div>
  <div class="leadRow"><p>${esc(a.code)} · ${esc(a.group)}</p><div><b>${num(a.close)}</b>　${pct(a.ret)}</div></div>
  ${stat([['5日超行业',pct(a.s5)],['20日超行业',pct(a.s20)],['成交额',num(a.cash,1)+'亿']])}
  <p>${esc(a.node)} · 近 5 日 ${a.boardCount} 次封板，${a.wins} 天领先行业超 1 个百分点，${a.defended} 天逆势收平或上涨。</p>
  <p>同组对照　<b>${esc(control?.name)}</b> · ${esc(control?.code)}　${pct(control?.ret)}</p>
  <details class="strip"><summary>辨识度、盘中联动与次日条件</summary>
  <p>5 日 / 20 日超沪深300　${pct(a.x5)} / ${pct(a.x20)}<br>前 20 日高点 ${num(a.previousHigh)} · 收盘距前高 ${pct(a.distance)}<br>成交额分位 ${num(a.moneyRank,1)}% · 换手 ${a.turnover==null?'—':num(a.turnover)+'%'} · 收盘在日内区间 ${num(a.position,1)}%</p>
  ${a.streak?`<p>连续 ${a.streak} 板 · 首封 ${clock(a.first)} · 末封 ${clock(a.last)} · 开板 ${esc(a.opens)} 次 · 封单占流通市值 ${a.sealPct==null?'—':num(a.sealPct)+'%'}</p>`:''}
  <p>联动参照　${a.peers.map(p=>esc(p.name)).join('、')}</p>
  ${s.links[a.code]?.source?'<p class="tiny">个股 5 分钟行情 · '+esc(s.links[a.code].source)+'</p>':''}${response(s.links[a.code])}
  <p class="amber">${a.locked?'信号日为一字涨停。保留次日涨跌观察，不作模拟买入，也不递补。':`次日 10:00 前先看回踩，再看连续两根 5 分钟线收在前收参考价（${num(a.close)} 元，除权时调整）和均价之上，且至少两只参照股强于各自均价。未确认则取消。`}</p>
  <p class="tiny">日低 ${num(a.low)} 元可用于观察强弱。公告、监管和财务风险需另核。</p></details>
  <div class="more">${path?`<a href="https://quote.eastmoney.com/${path}.html" target="_blank" rel="noopener noreferrer">行情与公告 ↗</a>`:''}<span id="link${i}"></span></div></article>`;
 }
 function list(s){
  const empty=`<article><h3>本日空名单</h3><p>${['退潮','待观察'].includes(s.market.stage)?'市场阶段触发暂停条件，等待昨日封板股反馈和市场广度改善。':'未找到同时通过行业活跃度、个股强度和流动性门槛的候选。'}</p></article>`;
  return environment(s)+(s.picks.length?s.picks.map((a,i)=>idea(a,i,s)).join(''):empty)+directions(s);
 }

 const states={uncertain:'精度不足 · 待核',suspended:'当日停牌',noDay:'日线缺失',unknownLimits:'限价待核',lockedUp:'一字涨停',lockedDown:'一字跌停',signalOnly:'信号日一字 · 仅观察',missing:'分钟数据待核',peerMissing:'同行分钟待核',noSignal:'未触发',queue:'触及限价 · 排队未知',thin:'容量不足',proxy:'满足模拟条件'};
 const unknown=x=>['uncertain','noDay','unknownLimits','missing','peerMissing'].includes(x.status);
 const median=xs=>{const a=xs.filter(Number.isFinite).sort((a,b)=>a-b);return a.length?(a[(a.length-1)>>1]+a[a.length>>1])/2:null};
 const ratio=(n,d)=>d?num(100*n/d,1)+'%':'—';
 function outcome(a,x,ctrl){
  return `<article><div class="leadRow"><h3>${esc(a.name)} <small class="tiny">${esc(a.code)}</small></h3><span class="tag ${x.status!=='proxy'?'amber':''}">${esc(states[x.status])}</span></div>
   <p>${ctrl?'对照':'候选'} · ${esc(a.group)}${a.control?' · 对照 '+esc(a.control):''}${x.opened?' · 涨停开盘后开板':x.openLimit?' · 涨停开盘':''}</p>
   ${x.close!=null?stat([['次日开盘',pct(x.open)],['次日收盘',pct(x.close)],['开盘至收盘',pct(x.openClose)],['盘中最低',pct(x.low)],['盘中最高',pct(x.high)],['超沪深300',pct(x.xClose)]])+(!ctrl?'<p>相对对照收盘表现　'+pct(x.relative)+'</p>':''):''}
   ${x.status==='uncertain'?'<p class="amber">'+(x.possibleAt?esc(x.possibleAt)+' 可能已触发，但量价上下界不能确定首次信号。':'该时段成交额上下界无法确认容量达标。')+'</p>':''}
   ${x.signal?`<p>${esc(x.signal)} 确认 · 同行 ${x.confirmed}/3 · 下一根至 ${esc(x.barEnd)} · 估算容量 ${num(x.capacity/10000,1)} 万元</p>`:''}
   ${x.status==='proxy'?`<div class="strip"><p>模拟进入 ${num(x.price,3)} 元 · 买入当日最大不利波动 ${pct(Math.min(0,x.mae??NaN))}</p>
   <p>${x.exit?`${date(x.exit.day)} 模拟退出 ${num(x.exit.price,3)} 元 · 扣费后 ${pct(x.exit.net)}`:`尚待可退出日 · 持有期浮动 ${pct(x.mark)}`}${x.delayed?' · 延迟 '+x.delayed+' 日':''}</p></div>`:''}
   <p class="tiny">${x.bounds?'量价区间保守核验 · ':''}${x.source?'5 分钟 · '+esc(x.source)+'　':''}${unknown(x)?'缺少必要证据，保留在分母，成交不可判定。':x.status==='proxy'?'按市价和容量近似，无法核对逐笔排队。':'未计模拟交易收益。'}</p></article>`;
 }
 function verify(s){
  if(!s.picks.length)return '<article><h3>本期没有候选</h3><p>本日计入扫描次数，无交易样本。</p></article>';
  if(!s.next)return `<article class="spot"><h2>等待下一交易日收盘</h2><p>已锁定 ${s.picks.length} 只候选和 ${s.controls.length} 只对照。开盘溢价、收盘超额、能否进入与次日可否退出将分别记录。</p></article>`;
  const n=s.next,r=n.results;
  return `<article class="spot"><h2>${date(n.day)} · 次日反馈</h2><p>沪深300 ${pct(n.benchmark)}　${s.picks.filter(a=>r[a.code]?.status==='proxy').length}/${s.picks.length} 只满足模拟入场。</p><p class="tiny">开盘、收盘和高低波动相对除权参考前收。模拟损益从触发后的下一根 5 分钟线起算。</p></article>`+
      s.picks.map(a=>outcome(a,r[a.code],false)).join('')+'<h2 class="section">未入选对照</h2>'+s.controls.map(a=>outcome(a,r[a.code],true)).join('');
 }
 function summarize(h,which){
  const done=h.filter(s=>s.next),all=done.flatMap(s=>s[which].map(a=>s.next.results[a.code]));
  const found=all.filter(x=>x.close!=null),trades=all.filter(x=>x.status==='proxy'),closed=trades.filter(x=>x.exit);
  const paired=found.filter(x=>x.relative!=null);
  return {n:all.length,found:found.length,ready:trades.length,exit:closed.length,
      net:median(closed.map(x=>x.exit.net)),open:median(found.map(x=>x.open)),close:median(found.map(x=>x.close)),
      beat:median(found.map(x=>x.xClose)),relative:median(paired.map(x=>x.relative)),pairs:paired.length,
      pos:ratio(found.filter(x=>x.close>0).length,found.length),win:ratio(closed.filter(x=>x.exit.net>0).length,closed.length),
      miss:all.filter(x=>unknown(x)&&x.status!=='uncertain').length,uncertain:all.filter(x=>x.status==='uncertain').length,
      unfilledGain:found.filter(x=>x.close>0&&x.status!=='proxy'&&!unknown(x)).length,
      adverse:median(trades.map(x=>Number.isFinite(x.mae)?Math.min(x.mae,0):null)),delay:trades.filter(x=>x.delayed).length,
      obs:all.filter(x=>x.status==='signalOnly').length,no:all.filter(x=>x.status==='noSignal').length,
      blocked:all.filter(x=>['suspended','lockedUp','lockedDown','queue','thin'].includes(x.status)).length};
 }
 function stats(d){
  const h=d.history,seen=h.filter(s=>s.next),p=summarize(h,'picks'),c=summarize(h,'controls');
  const comp=(key,format=esc)=>[format(p[key]),format(c[key])];
  const row=(title,k,f)=>[title,...comp(k,f)];
  return `<article class="spot"><h2>前瞻记录 · ${h.length} 个交易日</h2>
    ${stat([['已到次日',seen.length+' 期'],['未出名单',h.filter(s=>!s.picks.length).length+' 期'],['漏扫未补选',d.gaps.length+' 期']])}
    <p>候选减同组对照 · 配对收盘差中位数 ${pct(p.relative)}（${p.pairs} 对）</p>
    ${d.gaps.length?'<p class="amber">漏扫日期 '+d.gaps.map(date).join('、')+'</p>':''}
    <p class="tiny">同一方向的候选共用对照，同一股票可跨日入选。每条记录等权，样本相关，未做显著性检验。</p></article>
    <article><h3>选股结果与成交约束</h3>${table(['只次 / 中位数','候选','对照'],[
     row('到期总数','n'),row('有日线','found'),row('次开溢价','open',pct),row('次收涨幅','close',pct),row('次收超沪深300','beat',pct),
     row('次收为正占比','pos'),row('一字只观察','obs'),row('停牌 / 限价 / 容量','blocked'),row('证据缺失','miss'),row('精度不足','uncertain'),row('未触发','no'),
     row('收涨但未模拟进入¹','unfilledGain'),row('买入日不利波动','adverse',pct),
     row('可模拟进入','ready'),row('曾延迟退出','delay'),row('已模拟退出','exit'),row('模拟净收益','net',pct),row('模拟盈利占比','win')])}
     <p class="tiny">¹ 收涨但明确未触发、仅观察或受交易限制，缺证据和精度不足的不计入。次收比例按有日线样本统计。不利波动仅用模拟进入且盘中记录完整的样本。模拟收益仅含已退出样本，未成交与未退出均单列。没有样本时显示 — 。</p></article>
     <article><h3>研究规则 · V1.0</h3>
     <p>01　截取最近 47 个交易日。封板、断板和突破组按近 5 日相对前 20 日的反馈判断赚钱效应。分歧期可观察，退潮或样本不足时暂停。</p>
     <p>02　按 TuShare 行业分组，剔除风险警示、交易历史不连续等情形。要求当天成交与近 5 日成交中位数均达 1 亿元。综合强度、持续性、广度筛前两组，封板与趋势并选，每组保留一只落选对照。</p>
     <p>03　次日 09:35 至 10:00 先触及前收或累计均价，再连续两根收于两者之上或持平，三只同行至少两只强于各自均价。首次成立即检查下一根 5 分钟开盘，触限、容量不足、缺数均不认定可模拟成交。若最早一次可能的信号或容量无法核准，归入精度不足，保留待核。</p>
     <p>04　用 10 万元名义金额检验买入容量，不超过该根成交额的 1%。该笔容量只能事后核验。模拟买卖各计 10 基点滑点，往返费用 10 基点。买入后最早下个交易日开盘模拟卖出，遇停牌或跌停开盘顺延。</p>
     <p>05　分钟行情优先用 TuShare，缺失时尝试东方财富、腾讯财经或新浪。新浪仅有量价时，收复按均价上界确认，回踩按下界，容量按成交额下界。参考股仅代表同组样本。分钟线不能还原逐笔委托，卖出以开盘价近似，未验证开盘集合竞价容量。所有指标均为交易研究，未引入基本面或估值筛选。</p></article>`;
 }


 function mount(d){
  const $=id=>document.getElementById(id),h=d.history,sel=$('cohort'),buttons=Array.from(document.querySelectorAll('#leadTabs button'));
  const prev=sel.value;
  sel.innerHTML=h.slice().reverse().map(s=>`<option value="${s.asof}">${date(s.asof)}　${s.picks.length} 只</option>`).join('');
  const lastDone=h.filter(s=>s.next).at(-1);
  let mode=Number(buttons.find(b=>b.getAttribute('aria-pressed')==='true')?.dataset.mode??0);
  if(prev&&h.some(s=>s.asof===prev)&&mode!==0)sel.value=prev;
  function render(){
   const s=h.find(x=>x.asof===sel.value)||h.at(-1);
   $('dates').hidden=mode===2;
   buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(mode===i)));
   $('report').innerHTML=mode===2?stats(d):mode===1?verify(s):list(s);
   $('leadersMain').hidden=false;
   if(!mode)s.picks.forEach((a,i)=>{
    const btn=root.NorthstarWatchlistLink?.addButton({...a,industry:a.group},(type,label,cl)=>{const el=document.createElement(type);el.textContent=label;el.className=cl;return el});
    if(btn)$('link'+i).appendChild(btn);
   });
  }
  buttons.forEach((b,i)=>b.onclick=()=>{
   if(mode===0&&i===1&&sel.value===h.at(-1).asof&&lastDone)sel.value=lastDone.asof;
   if(mode!==0&&i===0)sel.value=h.at(-1).asof;
   mode=i;render();
  });
  sel.onchange=render;render();
 }
 root.NorthstarLeadersView={mount,list,verify,stats,summarize};
})(typeof window==='undefined'?globalThis:window);
