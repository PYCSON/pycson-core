"""Synthetic order rotations. Exercise the actual desktop journal and worker."""
import json,unittest
import test_cut_scope

class Rotation:
    def __init__(self,case):self.case=case

    def book(self,t,rows,n,mode):
        if mode not in ('group','group2') or not n:return
        case=self.case
        if case in ('steady','material_loss'):return
        for row in list(rows):
            oid=row['id']
            if oid%10 not in ((4,5) if case in ('stage','early_repeat') else (5,)):continue
            backup=dict(row,id=500+oid,by=t.uid(500+oid),price=25000)
            if case=='same_owner':backup['by']=row['by']
            if case=='strong':backup['price']=row['price']
            if case=='short':continue
            if n==1 or (case=='early_repeat' and n==2):
                if case=='early_repeat' and (n==1 or mode=='group'):backup['price']=row['price']
                if case=='quantity':backup.update(amount=5,filled=4)
                rows.append(backup)
            else:
                backup['price']=row['price']
                if case=='quantity':backup['filled']=4
                row.update(backup)
        if case=='short' and n==2:rows[-1].update(id=812,by=t.uid(812))
        rows.sort(key=lambda r:-r['price'])

    def stamp(self,*args):pass
    def events(self,*args):pass

    def inspect(self,rep,journal):
        self.out=dict(prefix_stress=rep.get('prefix_stress_chain'),status=rep['status'],depth=rep['six_read_depth'],live=rep['stress_chain'],
            prefix=[s['seats']['no_app']['stress234'] if s.get('seats',{}).get('no_app') else None for s in rep['steps']],
            stage=rep['same_order_stage_chain'],stress=rep['same_order_stress_chain'],
            original=[s['original'] for s in rep['steps']],recheck=rep.get('common_exit'),
            first=rep.get('first'),replaced=rep['substitutions'],executed=rep['execution_verified'])

def run(case):
    fixture=Rotation(case)
    test_cut_scope.run('rise' if case=='material_loss' else 'strict',600,desktop=True,scenario=fixture)
    return fixture.out

class Common(unittest.TestCase):
    def test_late_reserves(self):
        d=run('stage')
        self.assertTrue(d['live'] and d['prefix_stress'])
        self.assertEqual(d['depth'],[5]*4)
        self.assertEqual(d['original'],[10]*3)
        self.assertEqual(d['recheck']['b_top5_retained'],[3]*4)
        self.assertFalse(d['stage'] or d['stress'] or d['executed'] or d['replaced'])
        self.assertEqual(d['recheck']['stage_price_veto'],'B_first')
        self.assertEqual(d['recheck']['checks'][0]['stress234'][1],-10.189489)
        self.assertEqual(d['prefix'][0][1],3.42263)
        self.assertEqual(d['recheck']['checks'][-1]['stress234'][1],3.42263)

    def test_price_failure_not_depth(self):
        for mode in ('fourth','same_owner'):
            d=run(mode)
            self.assertTrue(d['live'] and d['prefix_stress'] and d['stage'])
            self.assertFalse(d['stress'])
            self.assertEqual(d['recheck']['accounts'],[5]*4)
            self.assertEqual(d['recheck']['b_top5_at_price'],[4]*4)
            self.assertEqual(d['recheck']['checks'][0]['price_misses'],['strict','stress'])

    def test_no_relock_and_positive_controls(self):
        base=run('steady')
        for mode in ('steady','strong','stage','same_owner','early_repeat'):
            d=run(mode)
            self.assertEqual(base['first'],d['first'])
            self.assertEqual(d['stress'],mode in ('steady','strong'))
            self.assertEqual(len(d['recheck']['checks']),9)
            self.assertFalse(d['recheck']['selection'])
            self.assertNotRegex(json.dumps(d),r'[0-9a-f]{32}|abcdef12-')
        self.assertEqual(run('early_repeat')['recheck']['stress_price_veto'],'C_repeat')

    def test_rejections(self):
        d=run('short')
        self.assertIsNone(d['stress'])
        self.assertEqual(d['recheck']['status'],'common_depth_short')
        for mode in ('quantity','material_loss'):
            self.assertIsNone(run(mode)['recheck'])

    def test_independent_oracle(self):
        # Literal six-way identity intersection and reference pricing.
        import random, waxscan as s, waxcommon as w
        rng=random.Random(2101)
        x=sum(s.BASE)/2
        for n in range(40):
            seats=s.Seats()
            raw=[]
            for _ in range(3):
                pair=[]
                for side in range(2):
                    rows=[]
                    for i in range(4):
                        for j in range(10):
                            if j>5 and rng.random()<.15:continue
                            rows.append([i,'%032x'%(i*10+j+1),'%032x'%(j%8+1),
                                rng.randrange(26000,52000),rng.randint(1,7),None,j>6 and rng.random()<.1])
                    rng.shuffle(rows)
                    pair.append(rows)
                    raw.append({(i,k,u,a):p for i,k,u,p,q,span,a in rows})
                seats.read(*pair,s.match(*pair),x,4,30000,False)
            keys=set.intersection(*map(set,raw))
            d=w.audit(seats,x,4,30000,[30000]*3)
            for ix,view in enumerate(raw):
                books=[]
                for i in range(4):
                    owners={k[2] for k in keys if k[0]==i}
                    books.append(sorted([(max(view[k] for k in keys if k[0]==i and k[2]==u),u,'')
                                         for u in owners],reverse=True))
                m=s.calc(books,4,30000)
                self.assertEqual(m['stress234'],d['checks'][ix+ix//2]['stress234'])
            self.assertEqual(w.audit(seats,x,4,30000,[1,30001,1])['status'],'outside_joint_30s')


def summary(case):
    d=run(case)
    c=d.pop('recheck')
    if c:
        for row in c.get('checks',[]):
            if row['view'] in ('B_first','C_repeat','D_repeat'):
                d[row['view']]=row
        c.pop('checks',None)
        d['recheck']=c
    return d


if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows=0,cases={c:summary(c) for c in
        ('steady','stage','fourth','same_owner','early_repeat','strong','short','material_loss')}),indent=2))
