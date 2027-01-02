from unittest import TestCase
from leaders.model import Bar,WINDOW,permitted,scan,select,groups_at
from leaders.validation import CLOCK,entry,normalize,review,settle,linkage
from leaders.run import verify_days,need_update
from datetime import date,timedelta
from types import SimpleNamespace


def quote(p=10.,o=10.,h=11.,l=9.,cash=2e8,up=11.,down=9.,adj=1.,prev=10.):
    return Bar(o,h,l,p,prev,cash,adj,up,down)


class Rules(TestCase):
    def setUp(self):
        self.a=dict(code='A',peers=[dict(code=k) for k in 'BCD'],locked=False,control=None)
        self.ms={t:dict(c=10.2,l=10.,o=10.1,vwap=10.05,cash=11e6) for t in CLOCK}
        self.feed=SimpleNamespace(get=lambda *args:self.ms)
        self.r={k:quote() for k in 'ABCD'}
        self.r['A']=quote(10.3)
        self.s=dict(asof='1',picks=[self.a],controls=[],links={})
        self.days=[str(date(2026,1,1)+timedelta(days=i)) for i in range(WINDOW)]
        self.rows=[dict(self.r) for _ in self.days]
        self.meta={k:dict(name=k+'甲',list_date='2020',group='同行') for k in self.r}

    def test_exclusions(self):
        self.assertTrue(all(not permitted(s) for s in ('*ST丙','SST甲','退市甲','XD*ST乙','甲退')))
        self.assertTrue(permitted('中国测试'))

    def test_corporate_action(self):
        self.rows[-1]['B']=quote(19,18,20,18,up=22,down=18,adj=.5,prev=20)
        self.assertNotIn('B',groups_at(WINDOW-1,self.rows,self.meta,self.days)[2])

    def test_full_window(self):
        result=scan(self.rows,self.meta,[quote()]*WINDOW,self.days,{},{})
        self.assertEqual(result['picks'],[])
        self.assertEqual(result['market']['stage'],'待观察')

    def test_locked_opened(self):
        self.r['A']=quote(11,11,11,11)
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'lockedUp')
        self.r['A']=quote(9,9,9,9)
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'lockedDown')
        self.r['A']=quote(10,11)
        rr=review(self.s,'2',self.r,quote(),SimpleNamespace(get=lambda *_:{}),set())['results']['A']
        self.assertEqual((rr['status'],rr['opened']),('missing',True))

    def test_no_replacement(self):
        self.assertEqual(entry(dict(self.a,locked=True),'2',self.r,self.feed)['status'],'signalOnly')
        self.assertEqual(select({},[],dict(stage='退潮')),([],[]))

    def test_no_lookahead(self):
        x=entry(self.a,'2',self.r,self.feed)
        self.assertEqual((x['signal'],x['barEnd'],x['price']),('09:40','09:45',10.1101))
        self.ms['09:45']['cash']=1e4
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'thin')
        self.ms['09:45']['o']=11
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'queue')
        del self.ms['09:45']
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'missing')

    def test_peers_required(self):
        self.feed.get=lambda k,*_:self.ms if k=='A' else {}
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'peerMissing')

    def test_normalization(self):
        raw=[dict(ts_code='A',trade_time='2026-01-01 '+t+':00',open=10,high=10,low=10,close=10,vol=1000,amount=10000) for t in CLOCK]
        self.assertEqual(len(normalize(raw,'A','20260101',quote())),48)
        self.assertFalse(normalize(raw[1:],'A','20260101',quote()))
        self.assertFalse(normalize(raw,'A','20260102',quote()))
        raw[2]['amount']=100
        self.assertFalse(normalize(raw,'A','20260101',quote()))

    def test_timing(self):
        self.ms['10:00']['c']=10.4
        x=linkage(self.a,'1',self.r,self.feed)
        self.assertEqual((x['status'],x['at']),('ok','10:00'))

    def test_pending_exit(self):
        x=entry(self.a,'2',self.r,self.feed)
        settle(x,'3',None)
        settle(x,'4',quote(9,9,9,9))
        self.assertNotIn('exit',x)
        settle(x,'5',quote())
        self.assertEqual((x['delayed'],x['exit']['day']),(2,'5'))
        self.assertLess(x['exit']['net'],0)

    def test_gap_uses_first_day(self):
        verify_days([self.s],['1','2','3','4'],{'2':quote()},lambda t:self.r,self.feed,None)
        self.assertEqual(self.s['next']['day'],'2')
        self.assertEqual(self.s['next']['results']['A']['exit']['day'],'3')
        self.assertFalse(need_update([self.s],'1'))
        self.assertRaises(RuntimeError,need_update,[self.s],'0')

    def test_absent(self):
        x=review(self.s,'2',{},quote(),self.feed,{'A'})['results']['A']
        self.assertEqual(x,dict(status='suspended'))

    def test_no_selection_after_auction(self):
        from leaders.run import freeze_allowed
        from datetime import datetime
        from leaders.feed import TZ
        days=[dict(cal_date='2027010'+str(i),is_open=int(i==4)) for i in range(1,5)]
        cal=SimpleNamespace(ask=lambda *args:days)
        def before(day,h,m):
            return freeze_allowed(cal,'20261231',datetime(2027,1,day,h,m,tzinfo=TZ))
        self.assertTrue(before(2,18,20))
        self.assertTrue(before(4,9,14))
        self.assertFalse(before(4,9,15))
        self.assertFalse(before(5,7,30))
        days.clear()
        self.assertFalse(before(4,10,15))

    def test_recover_missing_and_validate_exit(self):
        verify_days([self.s],['1','2'],{'2':quote()},lambda t:self.r,SimpleNamespace(get=lambda *_:{}),None)
        self.assertEqual(self.s['next']['results']['A']['status'],'missing')
        verify_days([self.s],['1','2','3'],{'2':quote()},lambda t:self.r,self.feed,None)
        self.assertEqual(self.s['next']['results']['A']['exit']['day'],'3')

    def test_conservative_bar_bounds(self):
        from leaders.validation import bounded,converted
        raw=[dict(day='2026-01-01 '+t,open=10,high=11,low=9,close=10,volume=1000) for t in CLOCK]
        b=quote(cash=480000)
        m=bounded(raw,'A','20260101',b)
        self.assertEqual((m['09:40']['floor'],m['09:40']['vwap'],m['09:40']['cash']),(9,11,9000))
        self.assertFalse(bounded(raw,'A','20260101',quote()))
        rows=[['20260101'+t.replace(':',''),10,10,11,9,10,10000] for t in CLOCK]
        self.assertEqual(len(converted(rows,'A','20260101',b)),48)
        self.assertFalse(converted(rows,'A','20260101',quote()))

    def test_inexact_vwap_is_neither_no_signal_nor_a_fill(self):
        self.ms['09:40'].update(vwap=10.4,floor=10.,bound=True)
        x=entry(self.a,'2',self.r,self.feed)
        self.assertEqual((x['status'],x['possibleAt']),('uncertain','09:40'))
        self.ms['09:40'].update(vwap=10.1)
        self.ms['09:45'].update(cash=9.95e6,cashHigh=10.1e6,bound=True)
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'uncertain')
        for t in CLOCK:
            self.ms[t]['c']=9.95
        self.assertEqual(entry(self.a,'2',self.r,self.feed)['status'],'noSignal')

    def test_partial_retry_preserves_control_and_recomputes_pair(self):
        self.a['control']='B'
        self.s['controls']=[dict(self.a,code='B',control=None)]
        self.s['next']=dict(day='2',results={'B':dict(status='noSignal',close=1.5),
                                                'A':dict(status='uncertain',close=3)})
        verify_days([self.s],['1','2'],{'2':quote()},lambda t:self.r,self.feed,None)
        rs=self.s['next']['results']
        self.assertEqual((rs['A']['relative'],rs['A']['status'],rs['B']['close']),(1.5,'proxy',1.5))
