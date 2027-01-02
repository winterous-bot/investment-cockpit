"""Post-close observation, no orders. Distinguish selection returns from fill estimates."""
from datetime import datetime,timedelta
from math import isfinite
from .model import pct,frac,mid
from .feed import bars,SafeAPIError,public_bars,tencent_bars,sina_bars

NOTIONAL = 100_000
PARTICIPATION = .01
SLIP = .001
ROUND_FEE = .001
# 5m bars carry end-of-interval time. 09:30 auction is explicitly excluded.
CLOCK = [(datetime(2000,1,1,h,m)+timedelta(minutes=5*i)).strftime('%H:%M')
         for h,m in ((9,30),(13,0)) for i in range(1,25)]


def normalize(raw,k,d,b):
    if not b or not raw:
        return {}
    out = {}
    cash = vol = 0
    for row in sorted(raw,key=lambda x:str(x.get('trade_time'))):
        t = str(row['trade_time'])
        if t[11:16]=='09:30':
            continue
        if t[:10].replace('-','')!=d or row['ts_code']!=k or len(out)>=48 or t[11:16]!=CLOCK[len(out)]:
            return {}
        o,h,l,c,v,a = (float(row[key]) for key in ('open','high','low','close','vol','amount'))
        if not (all(isfinite(x) and x>0 for x in (o,h,l,c,a,v)) and
                b.l-.005<=l<=min(o,c)<=max(o,c)<=h<=b.h+.005 and l-.01<=a/v<=h+.01):
            return {}
        cash+=a
        vol+=v
        out[t[11:16]]=dict(o=o,h=h,l=l,c=c,vwap=cash/vol,cash=a)
    if len(out)==48 and (abs(out['15:00']['c']-b.c)>.005 or cash>b.cash*1.02):
        return {}
    return out


class Minutes:
    def __init__(self,api):
        self.api=api
        self.cache={}
        self.sources={}
        self.stats={'full':0,'partial':0,'missing':0,'error':0,'denied':0}

    def count(self,key):
        self.stats[key]=self.stats.get(key,0)+1

    def get(self,k,d,b):
        if (k,d) not in self.cache:
            data={}
            if b:
                try:
                    data=normalize(bars(self.api,k,d),k,d,b)
                    if not data:
                        self.count('tsIncomplete')
                except SafeAPIError as exc:
                    msg=str(exc)
                    status='denied' if any(t in msg for t in ('权限','积分','访问该','试用','token','限于','开通','购买','付费','授权','只支持','仅支持','only','仅限')) else 'error'
                    import re
                    code=re.search(r'状态码 (-?[0-9]+)',msg)
                    self.count(status+(code.group(1) if code else 'Transport'))
                except (KeyError,TypeError,ValueError,OverflowError) as exc:
                    self.count('schema'+type(exc).__name__)
                if data:
                    self.sources[k,d]='TuShare'
                if len(data)<48:
                    try:
                        alt=normalize(public_bars(k,d),k,d,b)
                        if len(alt)>len(data):
                            data=alt
                            self.sources[k,d]='东方财富'
                            self.count('public5m')
                        elif not alt:
                            self.count('publicIncomplete')
                    except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError) as exc:
                        self.count('public'+type(exc).__name__)
                if len(data)<48:
                    try:
                        rows=tencent_bars(k,d)
                        alt=converted(rows,k,d,b)
                        if len(alt)==48:
                            data=alt
                            self.sources[k,d]='腾讯财经'
                            self.count('qq5m')
                        else:
                            self.count('qqUnverified' if len(rows)==48 else 'qqMissing')
                    except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError,IndexError) as exc:
                        self.count('qq'+type(exc).__name__)
                if len(data)<48:
                    try:
                        alt=bounded(sina_bars(k,d),k,d,b)
                        if len(alt)==48:
                            data=alt
                            self.sources[k,d]='新浪 · 量价区间'
                            self.count('sina5m')
                        else:
                            self.count('sinaIncomplete')
                    except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError,IndexError,RuntimeError) as exc:
                        self.count('sina'+type(exc).__name__)
            self.count('full' if len(data)==48 else ('partial' if data else 'missing'))
            self.cache[k,d]=data
        return self.cache[k,d]


def linkage(a,d,r,minutes):
    k=a['code']
    b=r[k]
    m=minutes.get(k,d,b)
    if not m:
        return {'status':'missing'}
    if a['locked'] or pct(b.o,b.prev)>=3:
        return {'status':'gap'}
    # First crossing of +3% by a completed bar, no cherry-picking the best episode.
    j=next((i for i,t in enumerate(CLOCK) if t in m and pct(m[t]['c'],b.prev)>=3),None)
    if j is None:
        return {'status':'none' if len(m)==48 else 'missing'}
    note={'at':CLOCK[j]}
    if j<3 or j%24<3 or j%24>=21:
        return dict(status='boundary',**note)
    t0,t1,t2=CLOCK[j-3],CLOCK[j],CLOCK[j+3]
    peers=[minutes.get(p['code'],d,r.get(p['code'])) for p in a['peers']]
    if any(t2 not in p for p in peers):
        return dict(status='missing',**note)
    def segment(i):
        values=[pct(p[CLOCK[i+3]]['c'],p[CLOCK[i]]['c']) for p in peers]
        return dict(median=mid(values),up=sum(x>0 for x in values),
                    cash=round(sum(p[t]['cash'] for p in peers for t in CLOCK[i+1:i+4])/1e8,3))
    return dict(status='ok',before=segment(j-3),after=segment(j),
                bounds=any(p[t2].get('bound') for p in peers),**note)


def entry(a,d,r,minutes):
    k=a['code']
    b=r[k]
    if not b.capped:
        return dict(status='unknownLimits')
    if b.sealed:
        return dict(status='lockedUp')
    if b.h==b.down:
        return dict(status='lockedDown')
    if a['locked']:
        return dict(status='signalOnly')
    data=minutes.get(k,d,b)
    if any(t not in data for t in CLOCK[:7]):
        return dict(status='missing')
    peers=[minutes.get(p['code'],d,r.get(p['code'])) for p in a['peers']]
    if len(peers)!=3 or any(t not in p for p in peers for t in CLOCK[:6]):
        return dict(status='peerMissing')
    bounds=any(p['09:35'].get('bound') for p in [data]+peers)
    # Evaluate definite and possible paths together. If the first trigger might be
    # earlier, do not select a later, easier bar with hindsight.
    pullback=possible_pullback=False
    streak=possible_streak=0
    for j,t in enumerate(CLOCK[:6]):
        x=data[t]
        pullback|=x['l']<=max(x.get('floor',x['vwap']),b.prev)
        streak=streak+1 if pullback and x['c']>=b.prev and x['c']>=x['vwap'] else 0
        confirms=sum(p[t]['c']>p[t]['vwap'] for p in peers)
        possible_pullback|=x['l']<=max(x['vwap'],b.prev)
        possible_streak=possible_streak+1 if possible_pullback and x['c']>=b.prev and x['c']>=x.get('floor',x['vwap']) else 0
        possible_count=sum(p[t]['c']>p[t].get('floor',p[t]['vwap']) for p in peers)
        if streak<2 or confirms<2:
            if possible_streak>=2 and possible_count>=2:
                return dict(status='uncertain',bounds=True,possibleAt=t)
            continue
        nt=CLOCK[j+1]
        y=data[nt]
        proof=dict(bounds=bounds,signal=t,barEnd=nt,confirmed=confirms,capacity=round(y['cash']*PARTICIPATION))
        # The first qualified event gets a single attempt. No retroactive reselection.
        price=round(y['o']*(1+SLIP),4)
        if price>=b.up or y['o']<=b.down:
            return dict(status='queue',**proof)
        if y['cash']*PARTICIPATION<NOTIONAL:
            if y.get('cashHigh',y['cash'])*PARTICIPATION>=NOTIONAL:
                return dict(status='uncertain',**proof)
            return dict(status='thin',**proof)
        low=min(v['l'] for s,v in data.items() if s>=nt) if len(data)==48 else None
        return dict(status='proxy',price=price,mark=pct(b.c,price),
                    mae=pct(low,price) if low is not None else None,**proof)
    return dict(status='noSignal',bounds=bounds)


def review(s,d,r,index,minutes,suspended):
    results={}
    for a in s['controls']+s['picks']:
        k=a['code']
        b=r.get(k)
        if not b:
            results[k]=dict(status='suspended' if k in suspended else 'noDay')
            continue
        x=entry(a,d,r,minutes)
        x['source']=getattr(minutes,'sources',{}).get((k,d))
        x.update(open=pct(b.o,b.prev),close=b.ret,high=pct(b.h,b.prev),low=pct(b.l,b.prev),
                 openClose=pct(b.c,b.o),xClose=round(b.ret-index.ret,4),xOpen=round(pct(b.o,b.prev)-pct(index.o,index.prev),4),
                 openLimit=b.capped and b.o==b.up,opened=b.capped and b.o==b.up and b.l<b.up)
        other=results.get(a['control'],{})
        if 'close' in other:
            x['relative']=round(x['close']-other['close'],4)
        results[k]=x
    return dict(day=d,benchmark=index.ret,results=results)


def settle(x,d,b):
    """First subsequent open. A locked or suspended position carries to the next session."""
    if x['status']!='proxy' or 'exit' in x or x.get('checked','')>=d:
        return
    x['checked']=d
    if b is None or not b.capped or b.o<=b.down:
        x['delayed']=x.get('delayed',0)+1
        if b:
            x['mark']=round((100+x['mark'])*b.c/b.prev-100,4)
        return
    price=max(b.down,b.o*(1-SLIP))
    x['exit']=dict(day=d,price=round(price,4),net=round((100+x['mark'])*price/b.prev-100-100*ROUND_FEE,4))


def converted(rows,k,d,b):
    # Only accept a price-times-volume mapping that matches both the full-day turnover
    # and every bar's independently observed price interval.
    if len(rows)!=48:
        return {}
    for pos in (8,7,6):
        if any(len(x)<=pos or not isinstance(x[pos],(int,float,str)) for x in rows):
            continue
        try:
            total=sum(float(x[pos]) for x in rows)
        except ValueError:
            continue
        for money in (1,10000,1000,100):
            if not b.cash*.98<=total*money<=b.cash*1.02:
                continue
            for unit in (1,100):
                dataset=[]
                for row in rows:
                    ts=str(row[0])
                    stamp=ts[:4]+'-'+ts[4:6]+'-'+ts[6:8]+' '+ts[8:10]+':'+ts[10:12]
                    dataset.append(dict(ts_code=k,trade_time=stamp,open=row[1],close=row[2],high=row[3],
                                        low=row[4],vol=float(row[5])*unit,amount=float(row[pos])*money))
                valid=normalize(dataset,k,d,b)
                if valid:
                    return valid
    return {}


def bounded(rows,k,d,b):
    """OHLCV without turnover. Store provable bounds, never manufacture a VWAP."""
    if len(rows)!=48:
        return {}
    data=[]
    for r in rows:
        data.append(dict(ts_code=k,trade_time=r['day'],open=r['open'],high=r['high'],low=r['low'],close=r['close'],
                        vol=float(r['volume']),amount=float(r['volume'])*float(r['low'])))
    m=normalize(data,k,d,b)
    if not m:
        return {}
    low=high=vol=0
    for r in sorted(data,key=lambda x:x['trade_time']):
        item=m[r['trade_time'][11:16]]
        vol+=r['vol']
        low+=r['amount']
        high+=r['vol']*float(r['high'])
        item['floor']=low/vol
        item['vwap']=high/vol
        item['cashHigh']=r['vol']*float(r['high'])
        item['bound']=True
    if not low*.98<=b.cash<=high*1.02:
        return {}
    return m
