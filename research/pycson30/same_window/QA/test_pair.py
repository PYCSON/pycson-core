"""Deterministic synthetic tests. No reuse of marketplace files."""
import copy,itertools,unittest,json
from unittest.mock import patch
import test_one as h
from test_one import T
import engine,paired,cue
from fractions import Fraction as F

def fixture(start,span=3900):
    d=h.sample(start,span);d['start']=T
    for i,p in enumerate(d['pages']):
        p['paired']=[dict(profile=format(501+i*10+j,'032x'),tag='a'*32,fee='unknown',
                     pay=False,cool=False,shown=1) for j in range(5)]
    q=dict(status='price_multiset',num=5,real=0,unfilled=5,unfrozen=5,ambiguous=0,unique=5,positive=5)
    return dict(record=d,rendered=[q.copy() for _ in range(4)],
        profiles=dict(count=20,exact=0,typed=0,different=20,unknown=0,keys=20,nested=20,
                       split_keys=0,shared_nested=0,consistent_across_titles=0))

def decode(data):
    return paired.decode(data,cue.Pin(3,1,T,b''),T+30000)

class Bracket(unittest.TestCase):
    def setUp(self):
        self.left=decode(fixture(T+500))
        self.right=decode(fixture(T+7100))
        self.fixed=paired.freeze(self.left)
    def outcome(self):
        return paired.evaluate(self.left,self.right,self.fixed)[2][0]
    def test_one_round_only(self):
        s=self.outcome()
        self.assertEqual(s['status'],'observed_twice_only')
        self.assertEqual(s['held'],[5]*4)
        self.assertEqual(s['after_leader'],[4]*4)
        self.assertEqual(s['fields_complete'],[0]*4)
        self.assertEqual(s['visible_after_removal_234_fen'][0],[29800,29700,29600])
        self.assertTrue(s['ceiling_mills'])
        self.assertFalse(paired.timecheck(self.left,self.right)['continuous_presence_proven'])
    def test_replay_and_outside(self):
        with self.assertRaises(ValueError):paired.timecheck(self.left,self.left)
        for tk in [T-1,T+26051]:
            with self.assertRaises(ValueError):decode(fixture(tk))
        decode(fixture(T+26050))
        with self.assertRaises(ValueError):paired.timecheck(self.left,decode(fixture(self.left['stop']+1999)))
    def test_incoherent_server_offset(self):
        for st in self.right['stamps']:st[2]+=1000
        self.assertEqual(self.outcome()['status'],'clock_conflict')
    def test_mapping_collision(self):
        p=self.right['pages']
        p[1]['paired'][2]['profile']=p[0]['paired'][3]['profile']
        self.assertEqual(self.outcome()['held'],[4,4,5,5])
    def test_no_replacement_same_user(self):
        self.right['pages'][2]['diagnostic']['rows'][1]['oid']='d'*32
        self.assertEqual(self.outcome()['held'],[5,5,4,5])
        self.assertNotIn('ceiling_mills',self.outcome())
    def test_changes(self):
        for level,field,val,why in [
           (0,'user','b'*32,'buyer_changed'),(0,'fen',99999,'price_changed'),
           (0,'cond',['wear',[0.15,0.17]],'terms_changed'),(1,'tag','b'*32,'terms_changed'),
           (1,'fee','nominal','terms_changed'),(1,'pay',True,'terms_changed'),
           (1,'cool',True,'terms_changed'),(1,'shown',0,'shown_quantity'),
           (0,'active',False,'no_longer_visible'),(0,'num',['integer',2],'quantity_changed')]:
            with self.subTest(field=field):
                x=list(paired.by_order(self.right['pages'][0]))[1][level]
                with patch.dict(x,{field:val}):
                    s=self.outcome()
                    self.assertEqual(s['drop_by_title'][0],{why:1})
                    self.assertEqual(s['after_leader'],[3,4,4,4])
    def test_same_price_tie(self):
        for sweep in (self.left,self.right):
            page=sweep['pages'][0];r=page['diagnostic']['rows'];r[-1]['fen']=r[0]['fen']
        self.fixed=paired.freeze(self.left)
        self.assertEqual(self.fixed[0][2][0][0][0]['user'],self.left['pages'][0]['diagnostic']['rows'][0]['user'])
        self.right['pages'][0]['diagnostic']['rows'][0]['oid']='f'*32
        self.assertEqual(self.outcome()['held'][0],4)
        self.assertEqual(self.outcome()['after_leader'][0],4)
    def test_condition_no_common_band(self):
        for i,p in enumerate(self.left['pages'][:2]):
            a,m=paired.bands.mapping(paired.exp.PR)[p['goods']]
            cut=float(a+m*F('.29'))
            p['diagnostic']['rows'][-1]['cond']=['wear',[0,round(cut,7)]if i==0 else[round(cut,7),1]]
        self.assertFalse(any(min(map(len,books))>=5 for _,_,books in paired.freeze(self.left)))
    def test_duplicate_account(self):
        page=self.left['pages'][0]
        page['diagnostic']['rows'][1]['user']=page['diagnostic']['rows'][0]['user']
        page['paired'][1]=page['paired'][0].copy()
        self.assertEqual(len(paired.freeze(self.left)[0][2][0]),4)
    def test_missing_dom(self):
        d=fixture(T+500);d['rendered'][0]={'status':'not_read'}
        with self.assertRaises(ValueError):decode(d)
        for row in d['record']['pages'][0]['paired']:row['shown']=None
        self.assertEqual(len(paired.freeze(decode(d))[0][2][0]),0)
    def test_exhaustive_no_sixth_rescue(self):
        # Six unique accounts per book with at most one absent at the second read.
        # Enumerate every possible 4-book removal vector, including 'none'.
        for sweep in (self.left,self.right):
            for ix,page in enumerate(sweep['pages']):
                rows=page['diagnostic']['rows'];metas=page['paired']
                rows.append(dict(rows[0],user=format(1001+ix,'032x'),oid=format(2001+ix,'032x'),fen=29000))
                metas.append(dict(metas[0],profile=format(3001+ix,'032x')))
        fixed=paired.freeze(self.left)
        variants=[]
        for p in self.right['pages']:
            variants.append([dict(p,diagnostic={'rows':[r for i,r in enumerate(p['diagnostic']['rows']) if i!=k]},
                paired=[m for i,m in enumerate(p['paired']) if i!=k]) for k in range(7)])
        naive=survived=backup=0
        for mask in itertools.product(range(7),repeat=4):
            after=dict(self.right,pages=[v[k] for v,k in zip(variants,mask)])
            naive+=all(len(p['paired'])>=5 for p in after['pages'])
            seg=paired.evaluate(self.left,after,fixed)[2][0]
            ok=seg['status']=='observed_twice_only'
            self.assertEqual(ok,all(k>=5 for k in mask))
            self.assertEqual(seg['all_original_ranks_2_to_5_present'],all(k in (0,5,6) for k in mask))
            backup+=seg['all_original_ranks_2_to_5_present']
            survived+=ok
        self.assertEqual((naive,backup,survived),(2401,81,16))
        print('SYNTHETIC masks, no frequencies: both counts >=5',naive,'retained original ranks 2-5',backup,'retained first five',survived)

class Collector(unittest.TestCase):
    frame=h.Test.frame
    traffic=h.Test.traffic
    ready=h.Test.ready
    def setUp(self):
        h.Test.setUp(self)
        with patch.object(engine,'One',paired.Pair):self.p=h.Test.activate(self)
        self.p.arm();self.t[0]=T+4800
    def test_drop_before_second(self):
        for i in range(3):
            self.writer.execute('insert into tape values(1,?,?,?,1,?,?,NULL,NULL,NULL)',(T+2500,i,bytes.fromhex(format(i,'032x')),'remove',3000))
        self.writer.commit()
        self.assertFalse(self.p.first(fixture(T+500))['again'])
        self.assertEqual(json.loads(self.p.output.read_bytes())['stop_reason'],'material_drop')
    def test_loss_during_second(self):
        self.assertTrue(self.p.first(fixture(T+500))['again'])
        self.ready()
        for i in range(3):
            self.writer.execute('insert into tape values(1,?,?,?,1,?,?,NULL,NULL,NULL)',(T+9000,i,bytes.fromhex(format(i,'032x')),'remove',3000))
        self.writer.commit()
        self.p.finish(fixture(T+7100))
        out=json.loads(self.p.output.read_bytes())
        self.assertFalse(out['material_count_possible'])
        self.assertFalse(out['joint_observed_depth'])
    def test_loss_health_during_second(self):
        self.assertTrue(self.p.first(fixture(T+500))['again'])
        self.ready()
        self.writer.execute("insert into health values(1,?,'lost',1)",(T+9000,));self.writer.commit()
        self.assertFalse(self.p.finish(fixture(T+7100))['matched'])
        self.assertEqual(json.loads(self.p.output.read_bytes())['paired_windows'],0)
    def test_time_budget(self):
        self.t[0]=T+16300
        self.assertFalse(self.p.first(fixture(T+500,15500))['again'])
        self.assertEqual(json.loads(self.p.output.read_bytes())['stop_reason'],'time_budget')
    def test_first_cannot_be_replaced(self):
        d=fixture(T+500);self.assertTrue(self.p.first(d)['again'])
        with self.assertRaises(ValueError):self.p.first(d)
    def test_no_second_if_thin(self):
        d=fixture(T+500);d['record']['pages'][0]['paired'][1]['profile']=None
        self.assertFalse(self.p.first(d)['again'])
        self.assertEqual(json.loads(self.p.output.read_bytes())['stop_reason'],'no_common_five')
