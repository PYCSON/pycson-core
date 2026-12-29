"""Offline desktop and journal contrast. Generated orders only."""
import json, unittest
import test_direct, test_cut_scope


class Route(test_direct.Direct):
    def indices(self,n):
        if self.kind=='replace_C':return super().indices(n)
        return range(10) if n else range(8 if self.kind=='two' else 9)

    def book(self,t,rows,n,mode):
        case=self.kind
        for r in rows:
            r['allow_trade_locked']=case!='none'
        high=next(r for r in rows if r['id']==31)
        last=next(r for r in rows if r['id']==35)
        if case in ('weak','strong','duplicate','worn','hidden','one_short','filled','lower'):
            high['allow_trade_locked']=False
            if case!='one_short':
                extra=dict(high,id=81,price=25000,allow_trade_locked=True)
                if case=='lower':extra['price']=34000
                if case=='strong':extra['price']=39000
                if case=='duplicate':extra['by']=last['by']
                if case=='worn':extra['filters']={'float_min':.23,'float_max':.24}
                if case=='hidden':extra['by']=None
                if case=='filled':extra['filled']=extra['amount']
                rows.append(extra)
        if case=='switch':
            # Five allowed at each endpoint, but C swaps which ticket is allowed.
            other=dict(last,id=81,by=t.uid(81),allow_trade_locked=n>=2)
            last['allow_trade_locked']=n<2
            rows.append(other)
        if case=='removed' and n==2 and mode=='group2':
            last['allow_trade_locked']=False
        if case in ('disjoint','outside','same_span'):
            for r in rows:
                if r['id']==5:
                    r.update(by=None,filters={'float_max':.27})
                if r['id']==35:
                    low=.17 if case=='same_span' else .2
                    r.update(by=None,filters={'float_min':low} if case!='outside' else {'float_min':.8})
        if case=='unknown':
            for r in rows:r['by']=None
        if case=='bad_terms':last['filters']={'paint_seeds':[1]}
        if case=='wrong_type':last['allow_trade_locked']=1
        if case=='short_C' and n==2 and mode=='group2':last['by']=None
        rows.sort(key=lambda r:-r['price'])


def run(case,delay=600):
    obj=Route(case)
    d=test_cut_scope.run('flat',delay,desktop=True,scenario=obj)
    rep=obj.report
    ordinary=rep.get('common_exit') or {}
    lock=rep.get('if_locked') or {}
    pack=lambda a:next((m['stress234'] for m in a.get('checks',[]) if m['view']=='B_first'),None)
    return dict(calls=[len(v) for v in d['calls']],original=d['orig'],substitutions=rep['substitutions'],
                cost=(rep.get('first') or {}).get('face_mills'),normal=d['six_read'],
                normal_B=pack(ordinary),normal_depth=ordinary.get('accounts'),
                locked=lock.get('chain_stress'),locked_B=pack(lock),locked_depth=lock.get('accounts'),
                locked_status=lock.get('status'),price_veto=lock.get('stress_price_veto'),
                locked_pair=[r['pair']['accounts'] for r in lock.get('rounds',[])],
                head=rep.get('last_depth',{}).get('if_locked'),execution=d['execution'],ev=rep['actual_ev_usd'])



class Conditions(unittest.TestCase):
    def test_unlocked_does_not_imply_permission(self):
        d=run('none')
        self.assertTrue(d['normal'])
        self.assertIsNone(d['locked'])
        self.assertEqual(d['locked_depth'],[0]*4)
        self.assertEqual(d['head']['unavoidable_missing'],20)
        for k in ('one_short','duplicate','filled','hidden','worn'):
            d=run(k)
            self.assertEqual(d['locked_depth'],[5,5,5,4],k)
            self.assertIsNone(d['locked_B'])
            self.assertTrue(d['normal'])
            self.assertFalse(d['execution'])

    def test_each_order_before_best_per_account(self):
        d=run('weak')
        self.assertTrue(d['normal'])
        self.assertIs(d['locked'],False)
        self.assertEqual(d['price_veto'],'B_first')
        self.assertEqual(d['locked_depth'],[5]*4)
        self.assertEqual(d['normal_B'],[4.330104,3.422630,2.515155])
        self.assertEqual(d['locked_B'],[4.057862,3.150387,-1.296238])
        self.assertEqual(d['cost'],30000)
        self.assertEqual(d['original'],[10]*3)
        self.assertEqual(d['substitutions'],0)
        self.assertIsNone(d['ev'])
        self.assertTrue(run('lower')['locked'])

    def test_two_material_mixes(self):
        for k in ('all','two'):
            d=run(k)
            self.assertTrue(d['locked'] and d['normal'])
            self.assertEqual(d['normal_B'],d['locked_B'])
            self.assertEqual(d['calls'],[6]*4)
            self.assertEqual(d['locked_pair'],[[5]*4]*3)

    def test_new_ticket_cannot_replace_original(self):
        d=run('switch')
        self.assertEqual(d['locked_pair'],[[5]*4]*3)
        self.assertEqual(d['locked_depth'],[5,5,5,4])
        self.assertIsNone(d['locked'])
        for k in ('removed','short_C','bad_terms','wrong_type','replace_C'):
            self.assertIsNone(run(k)['locked'],k)

    def test_joint_wear_upper_bound(self):
        for k in ('same_span','disjoint','outside'):
            d=run(k)
            self.assertEqual(d['head']['accounts'],[4,5,5,4])
            self.assertEqual(d['head']['missing'],2)
            self.assertEqual(d['head']['unidentified_orders'],2)
            self.assertEqual(d['head']['unavoidable_missing'],int(k!='same_span'))
            self.assertIsNone(d['locked'])
        d=run('unknown')
        self.assertEqual(d['head']['missing'],20)
        self.assertEqual(d['head']['unavoidable_missing'],0)
        self.assertFalse(d['head']['anonymous_used'] or d['normal'] or d['locked'])

    def test_incomplete_bound(self):
        import waxroute
        for info in (dict(rows=[],pages=[[False,None,30]]),
                     dict(rows=[],pages=[[False,None,100]],locked_unidentified=[])):
            self.assertIsNone(waxroute.primary(info)['unavoidable_missing'])

    def test_no_late_pressure(self):
        d=run('all',1800)
        self.assertIsNone(d['locked'])
        self.assertNotEqual(d['locked_status'],'revalued')


if __name__=='__main__':
    cases={k:run(k) for k in ('none','all','two','one_short','duplicate','strong','weak','lower',
                               'hidden','unknown','worn','filled','switch','removed','disjoint','same_span')}
    print(json.dumps(dict(synthetic=True,market_windows_added=0,cases=cases),indent=2,sort_keys=True))
