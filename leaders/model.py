"""Frozen daily rules. All rates are percentage points, money in CNY unless noted."""
from collections import defaultdict
from dataclasses import dataclass
from statistics import median

VERSION = 'leaders-1.0'
WINDOW = 47
LIMIT_DAYS = 27
MIN_MONEY = 100_000_000


def pct(a, b):
    return round(100*(a/b-1), 4)


def mid(xs):
    a = list(xs)
    return round(median(a), 3) if a else None


def frac(a, b):
    return round(100*a/b, 2) if b else None


@dataclass(frozen=True, slots=True)
class Bar:
    o: float
    h: float
    l: float
    c: float
    prev: float
    cash: float
    adj: float = 1
    up: float = 0
    down: float = 0

    @property
    def ret(self):
        return pct(self.c,self.prev)

    @property
    def capped(self):
        return self.up > self.down > 0 and self.h <= self.up+.001 and self.l >= self.down-.001

    @property
    def board(self):
        return self.capped and self.c == self.up

    @property
    def sealed(self):
        return self.board and self.l == self.up


def permitted(name):
    s = name.upper().strip().lstrip('*')
    for prefix in ('XD','XR','DR'):
        if s.startswith(prefix):
            s = s[2:].lstrip('*')
    return bool(s) and not s.startswith(('ST','SST','S*ST','退')) and not s.endswith('退')


def groups_at(i, rows, meta, days):
    board, trend, broken = set(), set(), set()
    for k,b in rows[i].items():
        stock = meta.get(k)
        if not stock or not permitted(stock['name']) or not b.capped or not stock.get('list_date'):
            continue
        if stock['list_date'] > days[i-20] or b.cash < MIN_MONEY:
            continue
        if b.board:
            board.add(k)
        elif k in rows[i-1] and rows[i-1][k].board:
            broken.add(k)
        if all(k in rows[j] for j in range(i-20,i)):
            peak = max(rows[j][k].h*rows[j][k].adj for j in range(i-20,i))
            if b.c*b.adj > peak+1e-6:
                trend.add(k)
    return board,broken,trend


def summarize(items):
    matched = [x for x in items if x]
    n = len(matched)
    return dict(n=len(items), valid=n, missing=len(items)-n,
                open=mid(x[0] for x in matched), close=mid(x[1] for x in matched),
                xOpen=mid(x[2] for x in matched), xClose=mid(x[3] for x in matched),
                xGroup=mid(x[4] for x in matched if x[4] is not None),
                positive=frac(sum(x[1]>0 for x in matched), n),
                loss=sum(x[1]<=-5 for x in matched), locked=sum(x[5] for x in matched))


def context(rows, meta, days, index):
    recent = defaultdict(list)
    earlier = defaultdict(list)
    groupRet = {}
    names = ('封板','断板','突破')
    for j in range(len(rows)-25,len(rows)):
        r,idx = rows[j],index[j]
        peers = defaultdict(list)
        for k,b in r.items():
            if k in meta and permitted(meta[k]['name']):
                peers[meta[k]['group']].append(b.ret)
        groupRet[j] = {g:mid(v) for g,v in peers.items() if len(v)>=5}
        samples = recent if j >= len(rows)-5 else earlier
        for label, ks in zip(names,groups_at(j-1,rows,meta,days)):
            samples[label]  # keep empty denominators
            for k in ks:
                b = r.get(k)
                if not b:
                    samples[label].append(None)
                    continue
                g = groupRet[j].get(meta[k]['group'])
                samples[label].append((pct(b.o,b.prev), b.ret, pct(b.o,b.prev)-pct(idx.o,idx.prev),
                         b.ret-idx.ret, b.ret-g if g is not None else None,
                         int(b.capped and b.h==b.l and b.c in (b.up,b.down))))
    return {name:[summarize(recent[name]),summarize(earlier[name])] for name in names},groupRet


def market(rows, meta, stats):
    cur,old = rows[-1],rows[-2]
    ks = [k for k,b in cur.items() if k in meta and permitted(meta[k]['name']) and b.capped]
    adv = frac(sum(cur[k].ret>0 for k in ks),len(ks)) or 0
    up = sum(cur[k].board for k in ks)
    down = sum(cur[k].c==cur[k].down for k in ks)
    failed = sum(cur[k].h==cur[k].up and not cur[k].board for k in ks)
    last = {k for k,b in old.items() if b.board and k in meta and permitted(meta[k]['name'])}
    nxt = [cur[k].ret for k in last if k in cur]
    count = sum(k in cur and cur[k].board for k in last)
    premium = mid(nxt)
    prev = [b for k,b in old.items() if k in meta and permitted(meta[k]['name']) and b.capped]
    then = frac(sum(b.ret>0 for b in prev),len(prev)) or 0
    stage = '分歧'
    if len(nxt)<5 or not ks:
        stage = '待观察'
    elif adv<32 and (premium<0 or down>=up):
        stage = '退潮'
    elif adv>=55 and premium>0 and up>=len(last):
        stage = '修复' if then<48 else '扩散'
    elif adv>then+20 and premium>=0:
        stage = '修复'
    modes = [k for k,(a,_) in stats.items() if a['valid']>=10 and a['close']>0 and a['xClose']>0]
    modes.sort(key=lambda k:-stats[k][0]['xClose'])
    return dict(stage=stage,adv=adv,priorAdv=then,up=up,down=down,broken=failed,priorBoards=len(last),
                promotions=count,seen=len(nxt),nextMedian=premium,modes=modes)


def features(rows,meta,index,days,board_data,base,groupRet):
    i = len(days)-1
    now = rows[i]
    market5,market20 = [pct(index[i].c,index[i-n].c) for n in (5,20)]
    ranked = sorted(now,key=lambda k:now[k].cash)
    fin = {k:frac(j+1,len(now)) for j,k in enumerate(ranked)}
    data = defaultdict(list)
    for k,b in now.items():
        m = meta.get(k)
        if not m or not permitted(m['name']) or not m.get('group') or not m.get('list_date') or m['list_date']>days[i-20]:
            continue
        if not b.capped or any(k not in x for x in rows[-21:]):
            continue
        hist = [r[k] for r in rows[-21:]]
        closes = [x.c*x.adj/b.adj for x in hist]
        high = max(x.h*x.adj/b.adj for x in hist[:-1])
        r5,r20 = pct(b.c,closes[-6]),pct(b.c,closes[0])
        money5 = mid(x.cash for x in hist[-5:])
        streak = 0
        for r in reversed(rows[-LIMIT_DAYS:]):
            if k not in r or not r[k].board:
                break
            streak+=1
        # A previous locked limit is kept as evidence, never credited as a fill.
        reboard = b.board and not hist[-2].board and any(x.board for x in hist[-5:-2]) and b.c>=max(closes[-5:-1])-.0001
        relative = [groupRet[t].get(m['group']) for t in range(i-4,i+1)]
        defended = sum(g is not None and g<0 and x.ret>=0 for g,x in zip(relative,hist[-5:]))
        wins = sum(g is not None and x.ret>g+1 for g,x in zip(relative,hist[-5:]))
        flags = [x.board for x in hist[-5:]]
        bd = board_data.get(k,{}) if b.board else {}
        tradable = money5>=MIN_MONEY and b.cash>=MIN_MONEY
        flow = bd.get('float_mv')
        fd = bd.get('fd_amount')
        exposure = frac(float(fd),float(flow)) if fd is not None and flow and float(flow)>0 else None
        data[m['group']].append(dict(code=k,name=m['name'],group=m['group'],close=b.c,low=b.l,
            previousHigh=round(high,2),distance=pct(b.c,high),r5=r5,r20=r20,x5=round(r5-market5,2),
            x20=round(r20-market20,2),ret=b.ret,cash=round(b.cash/1e8,2),moneyRank=fin[k],
            money5=round(money5/1e8,2),position=frac(b.c-b.l,b.h-b.l) if b.h>b.l else (100 if b.board else 0),
            liquid=tradable,streak=streak,locked=b.sealed,reboard=reboard,defended=defended,
            wins=wins,boardCount=sum(flags),prior=sum(flags[:-1]),first=bd.get('first_time'),
            last=bd.get('last_time'),opens=bd.get('open_times'),sealPct=exposure,
            turnover=base.get(k,{}).get('turnover_rate')))
    return data


def directions(data, rows, market_state):
    groups = []
    for g,xs in data.items():
        if len(xs)<5:
            continue
        ks = [a['code'] for a in xs]
        h = rows[-21:]
        m5,m20 = mid(a['r5'] for a in xs),mid(a['r20'] for a in xs)
        ret = [mid(row[k].ret for k in ks) for row in h[-5:]]
        shares = [frac(sum(row[k].cash for k in ks),sum(b.cash for b in row.values())) for row in h]
        adv = frac(sum(a['ret']>0 for a in xs),len(xs))
        board = sum(a['streak']>0 for a in xs)
        trend = sum(a['distance']>0 for a in xs)
        prev = sum(a['prior']>0 for a in xs)
        liquid = [a for a in xs if a['liquid']]
        hot = sum(a['ret']>=5 for a in liquid)
        # Evidence at distinct sessions, not a count of duplicated headlines.
        nodes = sum(sum(row[k].board or row[k].ret>=6 for k in ks)>=2 for row in h[-5:])
        defended = sum(a['defended']>0 and a['r5']>0 for a in liquid)
        broad = adv>=max(50,market_state['adv']-12) and ret[-1]>0
        concentrated = board>=2 and hot>=2 and nodes>=2 and ret[-1]>=0
        eligible = (len(liquid)>=4 and (broad or concentrated)
                    and (board>=1 or trend>=2 or hot>=3) and (nodes>=2 or m5>1 or board>=3))
        # Ranking is ordinal; not a probability. Demand repeated participation and breadth.
        rank = (min(nodes,4)*2+min(board,5)*2+min(hot,5)+min(trend,4)+min(defended,3)
                + min(prev,3)+min(adv/20,5)+max(-4,min(5,m5)) + int(shares[-1]>median(shares[:-1])))
        groups.append(dict(group=g,n=len(xs),adv=adv,board=board,trend=trend,m5=m5,m20=m20,
                nodes=nodes,defended=defended,ret=ret[-1],share=shares[-1],baseline=mid(shares[:-1]),
                prev=prev,hot=hot,qualifies=eligible,order=round(rank,2)))
    return sorted(groups,key=lambda g:(not g['qualifies'],-g['order'],-g['share'],g['group']))


def rank_stocks(g, xs):
    for a in xs:
        a['s5'] = round(a['r5']-g['m5'],2)
        a['s20'] = round(a['r20']-g['m20'],2)
        a['pool'] = ''
        if not a['liquid']:
            continue
        if a['streak'] and (a['streak']>=2 or a['reboard'] or a['prior'] or
             (g['board']>=2 and a['wins']>=2 and a['distance']>=-3)):
            a['pool'] = '连板' if a['streak']>=2 else ('反包' if a['reboard'] else '强势封板')
        elif (a['distance']>=-2 and a['position']>=65 and a['ret']>=2 and a['wins']>=2
              and min(a['s5'],a['s20'],a['x5'],a['x20'])>0 and a['moneyRank']>=65):
            a['pool'] = '趋势突破' if a['distance']>0 else '平台附近'
        a['node'] = '分歧抗跌' if a['defended'] else ('此前封板' if a['prior'] else '当日强化')
    def order(a):
        strength = (min(a['boardCount'],3)*2 + min(a['streak'],3)*2 + a['wins'] + min(a['defended'],2)
                    + 2*int(a['reboard']) + 2*int(a['distance']>=0) + int(a['moneyRank']>=90)
                    + int(a['s5']>=5) + int(a['s20']>=5) + int(a['first'] is not None
                    and str(a['first']).zfill(6) <= '100000') + int(a['opens']==0))
        return (-strength,-a['s5'],-a['cash'],a['code'])
    return sorted([a for a in xs if a['liquid']],key=order)


def select(data, groups, state):
    active = [g for g in groups if g['qualifies']][:2]
    ranked = {g['group']:rank_stocks(g,data[g['group']]) for g in active}
    candidates = []
    # Reserve non-selected peers and do not replace locked leaders by weaker names.
    if state['stage'] not in ('退潮','待观察'):
        for rank in range(3):
            for g in active:
                lines = ranked[g['group']]
                ok = [a for a in lines if a['pool']]
                if rank<min(len(ok),len(lines)-1) and len(candidates)<5:
                    candidates.append(ok[rank])
    picked = {a['code'] for a in candidates}
    controls = []
    for g in active:
        lines = ranked[g['group']]
        chosen = [a for a in lines if a['code'] in picked]
        if not chosen:
            continue
        control = next(a for a in lines if a['code'] not in picked)
        controls.append(control)
        for a in chosen+[control]:
            a['peers'] = [dict(code=b['code'],name=b['name']) for b in lines if b!=a][:3]
            a['control'] = control['code'] if a is not control else None
    return candidates,controls


def scan(rows,meta,index,days,boards,base):
    if len(rows)!=WINDOW or len(index)!=WINDOW or len(days)!=WINDOW or sorted(set(days))!=days:
        raise ValueError('complete chronological window required')
    stats,groups = context(rows,meta,days,index)
    state = market(rows,meta,stats)
    data = features(rows,meta,index,days,boards,base,groups)
    directions_ = directions(data,rows,state)
    picks,controls = select(data,directions_,state)
    state.update(index=index[-1].ret, eligible=sum(a['liquid'] for xs in data.values() for a in xs),
                 examined=sum(len(xs) for xs in data.values()), universe=len(rows[-1]))
    return dict(asof=days[-1],model=VERSION,market=state,samples=stats,groups=directions_[:3],
                picks=picks,controls=controls)
