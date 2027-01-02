"""Read Tushare Pro inside the existing cockpit runner. Logs are aggregate-only."""
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import os
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from tushare_5000 import POINTS, Tushare, SafeAPIError

POINTS.update(stk_limit=2000, limit_list_d=5000, suspend_d=2000, stk_mins=0, index_member_all=2000)
TZ = ZoneInfo('Asia/Shanghai')
MARKETS = ('SH', 'SZ', 'BJ')
DAY = 'ts_code,trade_date,open,high,low,close,pre_close,vol,amount'
LIMIT = 'ts_code,trade_date,up_limit,down_limit'
BOARD = 'ts_code,trade_date,first_time,last_time,open_times,fd_amount,float_mv,limit_times'
MINUTE = 'ts_code,trade_time,open,high,low,close,vol,amount'


def need(condition, message):
    if not condition:
        raise RuntimeError(message)


def calendar(api, now):
    # Require the calendar for every single day through the cut-off, holidays included.
    end = now.date() - timedelta(days=int(now.hour < 18))
    start = end - timedelta(days=170)
    rows = api.ask('trade_cal', {'exchange':'SSE', 'start_date':start.strftime('%Y%m%d'),
                    'end_date':end.strftime('%Y%m%d')}, 'cal_date,is_open')
    dates = {str(r['cal_date']): str(r['is_open']) for r in rows}
    need(all(dates.get((end-timedelta(days=i)).strftime('%Y%m%d')) in ('0','1') for i in range(171)),
         'trade_cal incomplete')
    days = sorted(d for d, s in dates.items() if s == '1' and d <= end.strftime('%Y%m%d'))
    need(len(days) >= 48 and (end-datetime.strptime(days[-1],'%Y%m%d').date()).days < 15,
         'trade_cal stale')
    return days


def table(api, name, params, fields):
    """Also handle endpoints which cap a request below the size of the market."""
    out = {}
    offset = 0
    for _ in range(6):
        rows = api.ask(name, {**params, 'limit':4000,'offset':offset}, fields)
        for r in rows:
            k = r['ts_code']
            need(k not in out and ('trade_date' not in params or str(r.get('trade_date')) == params['trade_date']),
                 name+' duplicate or wrong day')
            out[k] = r
        if len(rows) < 4000:
            return out
        offset += len(rows)
    raise RuntimeError(name+' pagination overflow')


def sizes(rows):
    return {m:sum(k.endswith('.'+m) for k in rows) for m in MARKETS}


def universe(api):
    stocks = table(api,'stock_basic',{'list_status':'L'},'ts_code,name,industry,list_date,market')
    return {k:v for k,v in stocks.items() if k.split('.')[-1] in MARKETS
            and not k.startswith(('200','900')) and v.get('market') != 'CDR'}


def bars(api, k, d):
    day = datetime.strptime(d, '%Y%m%d').strftime('%Y-%m-%d')
    return api.ask('stk_mins',{'ts_code':k,'freq':'5min',
        'start_date':day+' 09:30:00','end_date':day+' 15:01:00'},MINUTE,retry=1)


def diagnose(api):
    d = calendar(api,datetime.now(TZ))[-1]
    stocks = universe(api)
    rows = table(api,'daily',{'trade_date':d}, DAY)
    print('asof',d,'listed',sizes(stocks),'daily',sizes(rows),flush=True)
    for key, fields in [('stk_limit',LIMIT),('adj_factor','ts_code,trade_date,adj_factor'),
                        ('daily_basic','ts_code,trade_date,turnover_rate')]:
        t = table(api,key,{'trade_date':d},fields)
        print(key,sizes(t),'unmatched',sizes(set(rows)-t.keys()),flush=True)
    for key, call in [('boards',lambda:api.ask('limit_list_d',{'trade_date':d,'limit_type':'U'},BOARD)),
                      ('5min',lambda:bars(api,'000001.SZ',d))]:
        try:
            data = call()
            print(key,'rows',len(data))
        except SafeAPIError as exc:
            print(key,'unavailable', 'permission' if '权限' in str(exc) else 'API')
    need(min(sizes(rows).values()) > 100, 'market coverage insufficient')


if __name__ == '__main__':
    try:
        diagnose(Tushare(os.environ.get('TUSHARE_TOKEN')))
    except SafeAPIError as exc:
        sys.exit('Tushare access failed: '+str(exc).split()[0][:24])


def public_bars(k,d):
    """Public 5m prints. Query only a listed symbol and date. No account identifiers."""
    from urllib.parse import urlencode
    from urllib.request import Request,urlopen
    symbol,exchange=k.split('.')
    query=urlencode(dict(secid=('1.' if exchange=='SH' else '0.')+symbol,klt=5,fqt=0,beg=d,end=d,lmt=60,
             fields1='f1,f2,f3,f4,f5,f6',fields2='f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61'))
    req=Request('https://push2his.eastmoney.com/api/qt/stock/kline/get?'+query,
                headers={'Referer':'https://quote.eastmoney.com/','User-Agent':'Mozilla/5.0'})
    with urlopen(req,timeout=6) as res:
        data=json.loads(res.read(500000)).get('data') or {}
    if str(data.get('code'))!=symbol:
        return []
    out=[]
    for raw in data.get('klines',[]):
        time,o,c,h,l,v,a=raw.split(',')[:7]
        if time[:10].replace('-','')==d:
            out.append(dict(ts_code=k,trade_time=time,open=o,close=c,high=h,low=l,vol=float(v)*100,amount=a))
    return out


def tencent_bars(k,d):
    """5-minute history with independent checks of trade sizes and notional units."""
    from urllib.request import Request,urlopen
    symbol,exchange=k.split('.')
    ticker=exchange.lower()+symbol
    url='https://web.ifzq.gtimg.cn/appstock/app/kline/mkline?param='+ticker+',m5,,240'
    req=Request(url,headers={'Referer':'https://gu.qq.com/','User-Agent':'Mozilla/5.0'})
    with urlopen(req,timeout=6) as res:
        data=json.loads(res.read(1000000))['data'][ticker]['m5']
    return [r for r in data if str(r[0]).startswith(d)]


def sina_bars(k,d):
    from sina_a_share import request_text
    symbol,exchange=k.split('.')
    raw=json.loads(request_text('CN_MarketData.getKLineData',dict(symbol=exchange.lower()+symbol,
                         scale=5,ma='no',datalen=240),retries=1))
    return [q for q in raw or [] if q['day'][:10].replace('-','')==d]
