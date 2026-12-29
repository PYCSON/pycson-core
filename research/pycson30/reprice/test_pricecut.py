"""Entirely synthetic quotes in temporary databases. Never real market data."""
from pathlib import Path
import json, sqlite3, tempfile, unittest
import pricecut as pc
from test_readpool import T, NAMES, alias, pack
from dataclasses import replace
import time


def make(db,variant='ordinary'):
    db.executescript("""PRAGMA user_version=316;
        CREATE TABLE instrument(n INTEGER PRIMARY KEY,name TEXT);
        CREATE TABLE scan(seq INTEGER PRIMARY KEY,sid,start_ms,end_ms,kind,calls,size,packed);
        CREATE TABLE health(seq INTEGER PRIMARY KEY,sid,ms,kind,reason,value);
        CREATE TABLE tape(seq INTEGER PRIMARY KEY,sid,ms,n,item,kind,mills,wear,delivery,paint,change_mills);""")
    db.executemany('INSERT INTO instrument VALUES(?,?)',enumerate(NAMES,1))
    db.executemany("INSERT INTO health VALUES(NULL,1,?,'traffic','',10)",
                   [(T+n,) for n in range(0,450001,4000)])
    for i in range(5):
        t=T+60000*i
        asks=[[1 if k<5 else 2, alias(k+1),3000,(.4 if k<5 else .16)+k*.00001,1,4,'instant']
              for k in range(10)]
        if i==0:
            asks[9][2]=9000 if variant!='no_cut' else 3000
            if variant=='two': asks[8][2]=6000
            if variant=='mixed': del asks[8]
            if variant=='conflict': asks[9][5]=33
        if i==2:
            if variant=='rebound': asks[9][2]+=1
            if variant=='cheaper': asks[9][2]-=100
            if variant=='swap': asks[9][1]=alias(99)
        if variant=='withdrawn' and i==1:
            db.execute("INSERT INTO tape VALUES(NULL,1,?,2,?,'removed',NULL,NULL,NULL,NULL,NULL)",
                       (t-5000,bytes.fromhex(alias(10))))
        if variant=='spike' and i==2:
            db.execute("INSERT INTO tape VALUES(NULL,1,?,2,?,'update',3001,NULL,'instant',1,NULL)",
                       (t-5000,bytes.fromhex(alias(10))))
        def head(second):
            a=t+(10000 if second else 3000)
            if second and variant=='frozen' and i==2:a-=60000
            pages=[[False,[a,a+100,a],20]]
            if not second: pages.append([True,[a+2000,a+2100,a+2000],0])
            rows=[]
            for j in range(4):
                for k in range(5):
                    h=j*5+k
                    user=alias(100+h)
                    price=(41000 if variant!='negative' else 26000)-1000*k
                    if variant=='weak_C' and i==2: price-=7000
                    if variant=='merge' and j==0 and k==1:user=alias(100)
                    span=None
                    if variant=='wear' and j==0 and k==1:span=[.15,.151]
                    if variant=='lost' and second and i==1 and h==19:continue
                    rows.append([j,alias(500+h),user,price,1,span,False])
            return dict(pages=pages,rows=rows,raw=[{} for _ in range(4)])
        focus=dict(head(False),basis='focus_head_pair',repeat=head(True))
        orders=[[j+3,k,p,None if variant=='legacy' else u,q] for j,k,u,p,q,span,_ in focus['rows'] if span is None]
        payload=dict(orders=orders)
        if variant!='legacy' and not (variant=='gap' and i==2):payload['wax_window']=focus
        db.execute("INSERT INTO scan VALUES(NULL,1,?,?,'asks',2,?,?)",(t,t+1000,len(asks),pack(dict(rows=asks))))
        db.execute("INSERT INTO scan VALUES(NULL,1,?,?,'bids',3,?,?)",(t+2000,t+15000,len(orders),pack(payload)))
    db.commit()


def demo(mode):
    db=sqlite3.connect(':memory:')
    try:
        make(db,mode)
        db.execute('PRAGMA query_only=ON')
        return pc.sweep(db,T,T+500000)
    finally: db.close()


def fixed(mode='ordinary'):
    return demo(mode)['first_lock_or_interruption']


class Tests(unittest.TestCase):
    def test_reprice(self):
        v=fixed()
        p=v['reprice']
        self.assertEqual((p['held'],p['cut'],p['other_new']),(9,1,0))
        self.assertTrue(p['stage_crossed'] and p['stress_crossed'] and v['stress_pressure'])
        self.assertTrue(p['all_ids_retained'])
        self.assertEqual(v['midpoint_count'],0)
        self.assertFalse(v['six_read_same_order_stress'])
        self.assertEqual([s['original'] for s in v['steps']],[10]*3)
    def test_two_and_mixed(self):
        for mode,role in [('two',(8,2,0)),('mixed',(8,1,1))]:
            x=fixed(mode)['reprice']
            self.assertEqual(tuple(x[k] for k in ('held','cut','other_new')),role)
    def test_recheck(self):
        for m in ('rebound','swap','spike'):
            v=fixed(m)
            self.assertEqual(v['status'],'original_lost')
            self.assertFalse(v['paired_BCD'])
            self.assertEqual(v['steps'][-1]['original'],9)
    def test_keep_locked_cost(self):
        v=fixed('cheaper')
        self.assertEqual(v['steps'][0]['no_app'],v['steps'][1]['no_app'])
    def test_no_promote(self):
        for m in ('negative','merge','wear','no_cut','withdrawn','conflict','legacy'):
            self.assertIsNone(fixed(m),m)
    def test_miss(self):
        for m in ('lost','gap','frozen'):
            v=fixed(m)
            self.assertTrue(v['locked'])
            self.assertFalse(v['paired_BCD'],m)
        self.assertFalse(fixed('weak_C')['stage_pressure'])
    def test_legacy_is_only_pressure(self):
        v=demo('legacy')
        self.assertEqual(v['legacy_closest_alias_only']['missing_to_20'],20)
        self.assertEqual(v['legacy_relaxed']['best4_usd'],7)
        self.assertIsNone(v['buyer327_B'])
        self.assertIsNone(v['first_lock_or_interruption'])
        self.assertEqual(v['counts']['B_with_drop'],1)
        self.assertEqual(v['anonymous_cut_only']['status'],'C_unchanged_book_unverified')
        self.assertTrue(v['anonymous_cut_only']['restore_only_cuts']['stage_impossible'])
        self.assertFalse(v['anonymous_cut_only']['B']['stage_impossible'])
    def test_bound(self):
        asks=[dict(family=i%2,mills=3000) for i in range(10)]
        def books(*ps):return [[dict(mills=p) for p in ps] for i in range(4)]
        self.assertIsNone(pc.pressure(asks,books(99999)))
        b=pc.pressure(asks,books(99999,99999,31000,30001,30000))
        self.assertFalse(b['strict_excluded'])
        b=pc.pressure(asks,books(99999,99999,31000,30001,29999))
        self.assertTrue(b['strict_excluded'])
        self.assertFalse(pc.pressure(asks,books(99999,99999,31000,29000,28999))['stage_excluded'])
    def test_redaction(self):
        s=json.dumps(demo('ordinary'))
        for v in [alias(1),alias(100),alias(501),'StatTrak','observations316']:
            self.assertNotIn(v,s)
    def test_required_source(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        make(db)
        pin,clock,*_=pc.wx.get(db,1,4)
        orig,_=pc.ten.material(db,pin,clock['cut'])
        pool=[replace(r,stable=False,source='cut') if r.key==alias(10) else r for r in orig]
        pool.append(replace(pool[-1],key='sub',cost=500,source='tape',stable=False))
        req=lambda b:pc.ten.Finder(pool).minimum(5,*pc.wx.BASE,time.perf_counter()+1,require_new=True,require_cut=b)
        self.assertNotIn('cut',{r.source for r in req(False)})
        self.assertIn('cut',{r.source for r in req(True)})


if __name__=='__main__': unittest.main()
