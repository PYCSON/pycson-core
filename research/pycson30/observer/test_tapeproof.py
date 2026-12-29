"""Synthetic transport. No raw market quotes or live credentials."""
import json,unittest
from unittest.mock import patch
import follow325,test_cut_scope as driver,test_reachpair,waxrefresh


class Trial(test_reachpair.Reach):
    def indices(self,n):
        if n>=2 and self.kind=='distinct':return range(12)
        if n>=2 and self.kind in ('save','edge','missing_mark'):
            return range(11)
        return super().indices(n)

    def item(self,row,n,k,count):
        if k in (10,11):
            row.update(name='StatTrak™ AUG | Death by Puppy (Field-Tested)',float=.28,price=2000)
            if self.kind in ('distinct','twins'):
                row['float']=.22001 if k==11 and self.kind=='distinct' else .22
        return super().item(row,n,k,count)

    def book(self,t,rows,n,mode):
        super().book(t,rows,n,mode)
        if self.kind=='inner':return
        for r in rows:
            if r['id']==105:r['filters']=dict(float_min=.312,float_max=.317)
            if r['id']==135:r['filters']=dict(float_min=.213,float_max=.218)

    def stamp(self,page,n,mode):
        super().stamp(page,n,mode)
        if n!=1 or mode!='group':return
        k=self.kind
        cut=page.stamp[0]-1001
        self.extra=[]
        if k in ('distinct','twins'):
            for j in (10,11):
                item=self.item({},n,j,0)
                e=dict(kind='new',name=item['name'],id=str(9000+j),ts=(cut-300+j)/1000,
                       wear=item['float'],delivery='instant',mills=2000,paint=55)
                self.extra.append(e)
                self.watch.observe(e)
        if k in ('save','late','edge','forced_save','unknown','missing_mark','irrelevant'):
            item=self.item({},n,10,0)
            stamp=cut+1 if k=='late' else cut if k=='edge' else cut-300
            e=dict(kind='new',name=item['name'],id='9010',ts=stamp/1000,
                   wear=None if k=='unknown' else .34 if k=='irrelevant' else .28,
                   delivery='instant',mills=2000,paint=55)
            self.extra.append(e)
            self.watch.observe(e)
        if k in ('missing_mark','forced_no_mark'):return
        if k=='loss':self.watch.observe(dict(kind='lost'))
        mark=dict(kind='traffic',ts=(cut+(0 if k=='early' else 800))/1000,
                  invalid=int(k=='invalid'),seen=12)
        self.watch.observe(mark)
        self.extra.append(mark)

    def events(self,events,base,n):
        super().events(events,base,n)
        if n==1:
            events[:]=[e for e in events if e['kind']!='traffic']
            events.extend(dict(kind='traffic',ts=(base+x)/1000,invalid=0,seen=12)
                          for x in range(-1000,60000,5000) if x!=9000)
            if self.kind in ('missing_mark','forced_no_mark'):
                events.append(dict(kind='traffic',ts=(base+10500)/1000,invalid=0,seen=12))
            events.extend(self.extra)


def run(case='inner',delay=600,forced=False,baseline=False):
    obj=Trial(case)
    session=follow325.Session()
    obj.watch=session.watch
    if baseline:obj.watch.prefix_at=lambda *args:None
    with patch.object(follow325,'Session',return_value=session):
        with patch.object(waxrefresh,'request',side_effect=['','tape_gap','','']) if forced else patch.object(
                waxrefresh,'request',wraps=waxrefresh.request):
            d=driver.run('flat',delay,desktop=True,scenario=obj)
    r=obj.report
    return dict(calls=d['calls'][1],ms=obj.elapsed,status=d['result'],original=d['orig'],
                tape_selected=(r.get('first') or {}).get('tape_only'),depth=r.get('six_read_depth'),
                stress=d['six_read'],execution=d['execution'],ev=r['actual_ev_usd'],
                replacements=r['substitutions'],skips=r['skips'],
                B={k:v for k,v in r.get('refresh',{}).items() if not k.startswith('raw')})


CONTROLS=('inner','pair','mixed','late','twins','irrelevant','save','edge','distinct','missing_mark')


class TapeProof(unittest.TestCase):
    def test_refresh(self):
        for case,count in zip(CONTROLS[:6],(0,0,0,0,2,1)):
            old=run(case,baseline=True)
            self.assertEqual((old['ms'],old['status']),(23600,'no_ten'))
            d=run(case)
            q=d['B']
            self.assertEqual((len(d['calls']),d['ms']),(7,28200))
            self.assertTrue(q['w0_no_fit'] and q['accepted'] and d['stress'])
            self.assertEqual(q['w0_tape'],count)
            self.assertEqual((q['w0_full_bands'],q['traffic_past_cut_ms']),(1,800))
            self.assertEqual(q['before'],[4,5,5,4])
            self.assertEqual(d['original'],[10]*3)
            self.assertEqual(d['depth'],[5]*4)
            self.assertFalse(d['execution'] or d['replacements'] or q['anonymous_used'])
            self.assertIsNone(d['ev'])

    def test_preserve_dynamic(self):
        for case,n in zip(CONTROLS[6:],(1,1,2,1)):
            d=run(case)
            self.assertEqual(d,run(case,baseline=True))
            self.assertEqual((len(d['calls']),d['ms'],d['tape_selected']),(6,23600,n))
            self.assertTrue(d['stress'])
            self.assertEqual(d['original'],[10]*3)
            self.assertFalse(d['B'])

    def test_independent_veto(self):
        for k,why in (('forced_save','refresh_possible_or_unresolved'),
                      ('forced_no_mark','refresh_uncovered_cut')):
            d=run(k,forced=True)
            self.assertEqual(d['B']['failure'],why)
            self.assertFalse(d['B']['accepted'] or d['stress'])

    def test_no_spend(self):
        for k in ('early','loss','invalid','unknown','weak','wrong_type','expensive_new','three'):
            self.assertNotIn('group3',run(k)['calls'],k)
        import ten
        with patch.object(ten.Finder,'minimum',side_effect=ten.Incomplete):
            self.assertNotIn('group3',run()['calls'])

    def test_no_reselection(self):
        for case in ('qty','drift','duplicate','self','D_swap','replace_C'):
            d=run(case)
            self.assertFalse(d['stress'] or d['replacements'])
            self.assertEqual(d['B']['accepted'],case in ('D_swap','replace_C'))
        self.assertEqual(run('D_swap')['depth'],[5,5,5,4])
        self.assertTrue(run(delay=857)['stress'])
        self.assertEqual(run(delay=858)['status'],'cut_over_30s')

    def test_order_and_overflow(self):
        w=follow325.Watch()
        mark=dict(kind='traffic',seen=1,invalid=0,ts=3)
        w.open_window()
        w.observe(mark)
        self.assertEqual(w.prefix_at(2999,3000),())
        self.assertIsNone(w.prefix_at(3000,3001))
        w.observe(dict(mark,ts=2))
        self.assertIsNone(w.prefix_at(1999,3000))
        w.open_window()
        for _ in range(1001):
            w.observe(dict(kind='new',ts=2,name='StatTrak™ AUG | Death by Puppy (Field-Tested)',
                           id='9000',wear=.2,delivery='instant',mills=1000))
        w.observe(mark)
        self.assertIsNone(w.prefix_at(2999,3000))
        w.consume()
        self.assertIsNone(w.prefix_at(2999,3000))


if __name__=='__main__':
    cases={k:run(k) for k in (*CONTROLS,'invalid','unknown','qty','drift','D_swap','replace_C')}
    for k in ('forced_save','forced_no_mark'):cases[k]=run(k,forced=True)
    print(json.dumps(dict(synthetic=True,market_windows_added=0,ms_per_request=600,
                          cases=cases,controls={k:run(k,baseline=True) for k in CONTROLS}),
                     indent=2,sort_keys=True))
