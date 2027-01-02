"""Isolated integration test. Never persist or append a replay to the production ledger."""
import os
from datetime import datetime
from .feed import Tushare,calendar,TZ,need
from .model import WINDOW
from .run import snapshot,benchmark,verify_days
from .validation import Minutes

def replay():
    api=Tushare(os.environ['TUSHARE_TOKEN'])
    days=calendar(api,datetime.now(TZ))[-WINDOW-2:]
    idx=benchmark(api,days)
    cache={}
    minutes=Minutes(api)
    cohort=snapshot(api,days[:-2],idx,cache,minutes)
    frozen=[a['code'] for a in cohort['picks']+cohort['controls']]
    print('Replay only',cohort['asof'],'picks',len(cohort['picks']),'controls',len(cohort['controls']),flush=True)
    from .run import load_day
    for d in days[-2:]:
        cache[d]=load_day(api,d,adjust=False)
    verify_days([cohort],days,idx,cache.get,minutes,api)
    results=cohort['next']['results']
    need(sorted(frozen)==sorted(results) and cohort['next']['day']==days[-2],'incomplete validation')
    need(all(x.get('exit',{}).get('day',days[-1])==days[-1] for x in results.values()),'settlement order')
    from collections import Counter
    print('Replay verification',days[-2],days[-1],'outcomes',dict(Counter(x['status'] for x in results.values())),
          'exits',sum('exit' in x for x in results.values()),'daily observed',sum('close' in x for x in results.values()),
          'minute checks',minutes.stats)

if __name__=='__main__':
    replay()
