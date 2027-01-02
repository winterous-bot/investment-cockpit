"""One close, one dated cohort. Do not reconstruct selections after a missed close."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import isfinite
from pathlib import Path
import json
import os
import sys
from .feed import TZ,DAY,BOARD,LIMIT,Tushare,SafeAPIError,bars,calendar,need,table,universe,sizes
from .model import Bar,VERSION,WINDOW,LIMIT_DAYS,scan,permitted
from .validation import Minutes,linkage,review,settle


def makebar(r,adj,cap):
    b=Bar(*(float(r[x]) for x in ('open','high','low','close','pre_close')),
          float(r.get('amount',0) or 0)*1000,float(adj),float(cap.get('up_limit') or 0),float(cap.get('down_limit') or 0))
    need(all(isfinite(v) for v in (b.l,b.h,b.prev,b.cash,b.adj)) and
         0<b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h and b.adj>0 and b.prev>0,'invalid daily quote')
    return b


def load_day(api,d,adjust=True,limits=True):
    p={'trade_date':d}
    r=table(api,'daily',p,DAY)
    by=sizes(r)
    need(by['SH']>=1950 and by['SZ']>=2450 and by['BJ']>=180,'daily market coverage inadequate')
    adj=table(api,'adj_factor',p,'ts_code,trade_date,adj_factor') if adjust else {}
    cap=table(api,'stk_limit',p,LIMIT) if limits else {}
    if adjust:
        need(not (r.keys()-adj.keys()),'missing adjustment factors')
    if limits:
        need(len(r.keys()-cap.keys())<=3,'incomplete limits')
    return {k:makebar(x,adj[k]['adj_factor'] if adjust else 1,cap.get(k,{})) for k,x in r.items()}


def benchmark(api,days):
    data=api.ask('index_daily',dict(ts_code='000300.SH',start_date=days[0],end_date=days[-1]),
                 'trade_date,open,high,low,close,pre_close')
    r={str(x['trade_date']):makebar(x,1,{}) for x in data}
    need(all(d in r for d in days),'incomplete HS300')
    return r


def metadata(api):
    meta=universe(api)
    for m in meta.values():
        m['group']=(m.get('industry') or '').strip()
    return meta


def snapshot(api,days,idx,quotes,minutes):
    d=days[-1]
    meta=metadata(api)
    def fetch(k):
        return load_day(Tushare(api.token),k,limits=k in days[-LIMIT_DAYS:])
    todo=[k for k in days if k not in quotes]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for j,(k,r) in enumerate(zip(todo,pool.map(fetch,todo)),1):
            quotes[k]=r
            if j%10==0:
                print('Daily windows checked',j,flush=True)
    cur=quotes[d]
    by,listed=sizes(cur),sizes(meta)
    print('Market coverage',d,'daily',by,'listed',listed,flush=True)
    need(all(by[m]>=listed[m]*.97 for m in listed) and len(cur.keys()-meta.keys())<=5,'universe mismatch')
    base=table(api,'daily_basic',dict(trade_date=d),'ts_code,trade_date,turnover_rate')
    need(len(cur.keys()-base.keys())<=10,'daily_basic coverage inadequate')
    board=table(api,'limit_list_d',dict(trade_date=d,limit_type='U'),BOARD)
    s=scan([quotes[k] for k in days],meta,[idx[k] for k in days],days,board,base)
    state=s['market']
    need(state['examined']>=len(cur)*.75,'insufficient industry/sample coverage')
    s['coverage']=dict(daily=by,listed=listed,noGroup=sum(not meta.get(k,{}).get('group') for k in cur),
             nonRegular=sum(not b.capped for b in cur.values()),boards=len(board),
             history=len(days),classification='TuShare stock_basic.industry')
    s['createdAt']=datetime.now(TZ).isoformat(timespec='seconds')
    s['links']={}
    return s


def freeze_allowed(api,d,now):
    """If the runner is late, block selection once the next auction could have started."""
    today=now.strftime('%Y%m%d')
    if today==d:
        return now.hour>=18
    if today<d:
        return False
    from datetime import timedelta
    start=(datetime.strptime(d,'%Y%m%d')+timedelta(days=1)).date()
    end=now.date()-timedelta(days=int((now.hour,now.minute)<(9,15)))
    if end<start:
        return True
    cal=api.ask('trade_cal',dict(exchange='SSE',start_date=start.strftime('%Y%m%d'),
                                end_date=end.strftime('%Y%m%d')),'cal_date,is_open')
    known={str(x['cal_date']):str(x['is_open']) for x in cal}
    return all(known.get((start+timedelta(days=i)).strftime('%Y%m%d'))=='0'
               for i in range((end-start).days+1))


def retry_needed(x):
    return x['status'] in ('missing','peerMissing','noDay','unknownLimits','uncertain')


def need_update(h,d):
    if not h or h[-1]['asof']<d:
        return True
    need(h[-1]['asof']==d,'calendar rollback')
    if any(x['status']=='missing' for x in h[-1]['links'].values()):
        return True
    return len(h)>=2 and any(retry_needed(x) for x in h[-2].get('next',{}).get('results',{}).values())


def verify_days(h,days,idx,get,minutes,api):
    for s in h:
        check=s.get('next')
        retry=check and check['day'] in days[-3:] and any(map(retry_needed,check['results'].values()))
        if check and all('exit' in x or x['status']!='proxy' for x in check['results'].values()) and not retry:
            continue
        if s['asof']==days[-1]:
            continue
        if not check:
            need(s['asof'] in days,'unresolved date outside calendar')
            day=days[days.index(s['asof'])+1]
        else:
            day=check['day']
        if not check or retry:
            r=get(day)
            missing=[a for a in s['picks']+s['controls'] if a['code'] not in r]
            susp=set()
            if missing:
                try:
                    susp={q['ts_code'] for q in api.ask('suspend_d',dict(trade_date=day,suspend_type='S'),'ts_code')}
                except SafeAPIError:
                    pass
            pending=s
            if check:
                pending={key:[a for a in s[key] if retry_needed(check['results'][a['code']])]
                         for key in ('controls','picks')}
            new=review(pending,day,r,idx[day],minutes,susp)
            if check:
                for k,x in check['results'].items():
                    quality={'noDay':0,'unknownLimits':1,'missing':2,'peerMissing':3,'uncertain':4}
                    if not retry_needed(x) or quality.get(new['results'][k]['status'],5)<=quality[x['status']]:
                        new['results'][k]=x
            for a in s['picks']:
                found=new['results'][a['code']]
                other=new['results'].get(a.get('control'),{})
                if 'close' in found and 'close' in other:
                    found['relative']=round(found['close']-other['close'],4)
            s['next']=check=new
        for x in check['results'].values():
            if x['status']=='proxy' and 'exit' not in x:
                need(x.get('checked',day)>=days[0],'unresolved exit beyond calendar')
        for k,x in check['results'].items():
            if x['status']!='proxy' or 'exit' in x:
                continue
            for t in days:
                if t>x.get('checked',day):
                    settle(x,t,get(t).get(k))
                    if 'exit' in x:
                        break


def execute(api,prior):
    days=calendar(api,datetime.now(TZ))
    d=days[-1]
    h=prior['history']
    if not need_update(h,d):
        print('Snapshot already frozen and up to date',d,'sessions',len(h))
        return
    new_selection=not h or h[-1]['asof']!=d
    if new_selection and not freeze_allowed(api,d,datetime.now(TZ)):
        print('Selection window expired, no retroactive picks',d)
        return
    print('Processing',d,'previous sessions',len(h),flush=True)
    quotes={}
    def get(t):
        if t not in quotes:
            quotes[t]=load_day(api,t,adjust=False)
        return quotes[t]
    minutes=Minutes(api)
    idx=benchmark(api,days)
    if new_selection:
        if h:
            need(h[-1]['asof'] in days,'gap outside calendar')
            prior['gaps'].extend(days[days.index(h[-1]['asof'])+1:-1])
        h.append(snapshot(api,days[-WINDOW:],idx,quotes,minutes))
    s=h[-1]
    # A later minute-data refresh can annotate a locked cohort, never rerank it.
    for a in s['picks']+s['controls']:
        k=a['code']
        if s['links'].get(k,{}).get('status','missing')=='missing':
            data=get(d)
            if k in data:
                s['links'][k]=linkage(a,d,data,minutes)
                s['links'][k]['source']=minutes.sources.get((k,d))
            else:
                s['links'][k]={'status':'missing'}
    verify_days(h,days,idx,get,minutes,api)
    if new_selection:
        need(freeze_allowed(api,d,datetime.now(TZ)),'selection window expired during run')
    prior['asof']=d
    print('Ledger',d,'sessions',len(h),'examined',s['market']['examined'],'liquid',s['market']['eligible'],
          'candidates',len(s['picks']),'controls',len(s['controls']),'verified sessions',sum('next' in i for i in h),
          'gaps',len(prior['gaps']),'minute checks',minutes.stats,flush=True)
    return prior


def main():
    folder=Path(os.environ['RUNNER_TEMP'])/'leaders'
    prev=folder/'prior.json'
    prior=json.loads(prev.read_text()) if prev.exists() else dict(version=VERSION,history=[],gaps=[])
    need(prior['version']==VERSION,'model change requires explicit migration')
    original=json.dumps(prior,sort_keys=True)
    res=execute(Tushare(os.environ.get('TUSHARE_TOKEN')),prior)
    if res and json.dumps(res,sort_keys=True)!=original:
        (folder/'new.json').write_text(json.dumps(res,ensure_ascii=False,separators=(',',':'),allow_nan=False))
    else:
        print('No new evidence, no publication')


if __name__=='__main__':
    try:
        main()
    except SafeAPIError as e:
        sys.exit('TuShare source unavailable: '+str(e).split()[0][:24])
