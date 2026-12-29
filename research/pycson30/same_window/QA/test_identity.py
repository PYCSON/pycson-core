"""Offline, fixed in-memory data, actual parser and SQLite observer, no market."""
import json,io,contextlib,random,subprocess,unittest
from copy import deepcopy
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import test_window as harness
import test_pair,test_one
import identity,paired,ten,follow,bands,exposure

@lru_cache(None)
def sample(mode):
    return json.loads(subprocess.check_output(['node',str(Path(__file__).with_name('identity_source.js')),mode]))

@lru_cache(None)
def run(mode):
    with contextlib.redirect_stdout(io.StringIO()),patch.object(harness,'sample',return_value=sample(mode)):
        return harness.simulate()

def brief(mode):
    d=run(mode)
    b=d['first_decision'];plan=b.get('pressure_example',{})
    audit=d['exit_observation']['first']['first_coverage']
    f=d.get('follow',{});a=f.get('audit',{})
    return dict(initial=audit['identity'],stop=d.get('stop_reason',f.get('stop_reason')),
        mix=[plan.get('gallery'),plan.get('cs20')],support=plan.get('support_plan'),
        face_mills=plan.get('face_mills'),before=plan.get('pressure_stress_234_usd'),
        after=(plan.get('identity_pressure') or {}).get('pressure_stress_234_usd'),
        under_both_quantities=f.get('both_count_models_chain_stress'),
        combined=f.get('identity_chain_stress'),mapping=a.get('identity_mapping'),
        as_read=f.get('identity_cuts'),observed_stress=f.get('identity_observed_stress'),
        reads=[dict(label=r['label'],depth=r['current_aligned']['identity']['aligned']['depth'],
             stress=(r['current_aligned']['identity']['both']['pressure'] or {}).get('pressure_stress_234_usd'))
               for r in a.get('reads',[])],
        substitutions=[s['postcheck']['substitutions'] for s in f.get('steps',[])],
        primary=f.get('primary_samples',0),confirmed=d['confirmed_furnaces'],actual_ev=d['ev_usd'])

class Identity(unittest.TestCase):
    def test_joint_reorders_first_recipe(self):
        a=brief('control');b=brief('shared')
        self.assertEqual(a['mix'],[4,6]);self.assertEqual(b['mix'],[6,4])
        self.assertEqual(a['face_mills'],b['face_mills'])
        self.assertEqual(a['support'],b['support']);self.assertEqual(b['support'],'8+2')
        self.assertTrue(b['combined'])
        self.assertEqual(b['after'],[6.579429,6.434595,0.412731])
        self.assertEqual(b['substitutions'],[0,0])
        self.assertEqual(b['primary'],1)
        self.assertEqual(b['confirmed'],0);self.assertIsNone(b['actual_ev'])
    def test_new_sixth_is_not_a_second_buyer_for_one_shop(self):
        b=brief('typed')
        self.assertEqual(b['initial']['mapping']['shared_shop_tags'],1)
        self.assertEqual(b['initial']['depth_only']['with_shop']['depth'],[5]*4)
        self.assertEqual(b['mix'],[6,4])
    def test_conflicted_profile_never_admitted(self):
        a=brief('profile');first=a['initial']
        self.assertEqual(first['depth_only']['raw']['depth'],[5,5,6,5])
        self.assertEqual(first['depth_only']['profiles']['depth'],[5]*4)
        self.assertEqual(a['stop'],'no_common_five')
        self.assertEqual(a['mix'],[None,None])
    def test_missing_store_is_unknown(self):
        for mode in ('legacy','hidden','partial'):
            self.assertIsNone(brief(mode)['combined'])
            self.assertEqual(brief(mode)['initial']['mapping']['shared_shop_tags'],0)
    def test_stop_before_second_pass(self):
        d=run('thinFirst')
        self.assertEqual(d['stop_reason'],'first_identity_depth')
        self.assertEqual(d['paired_windows'],0)
        self.assertIn('五组',paired.present(d))
    def test_stop_at_the_first_failure(self):
        for n,mode in enumerate(('thinB','thinC','thinD')):
            d=brief(mode)
            self.assertEqual(d['stop'],'BCD'[n]+'_identity_depth')
            self.assertEqual(d['substitutions'],[0]*n)
            self.assertEqual(d['reads'][-1]['depth'],[5,5,4,5])
            self.assertIsNone(d['reads'][-1]['stress'])
            self.assertFalse(d['combined'])
    def test_future_never_changes_B_selection(self):
        d=brief('late')
        self.assertEqual(d['mix'],[4,6])
        self.assertEqual(d['initial']['mapping']['shared_shop_tags'],0)
        self.assertEqual(d['mapping']['shared_shop_tags'],1)
        self.assertEqual(d['stop'],'D_observed')
        self.assertEqual([z['through'] for z in d['as_read']],['B1','B2','C','D'])
        self.assertEqual([z['stress'] for z in d['as_read']],[True,True,False,False])
        self.assertFalse(d['observed_stress'])
        self.assertEqual(d['reads'][-1]['stress'][-1],-1.373698)
        self.assertEqual(d['substitutions'],[0,0])
        self.assertIsNone(d['combined']) # change of shop for the same raw user
    def test_cross_product_not_cross_product_deletion(self):
        d=brief('cross')
        self.assertEqual(d['initial']['mapping']['shared_shop_tags'],1)
        self.assertEqual(d['initial']['depth_only']['with_shop']['depth'],[5,5,6,5])
        self.assertTrue(d['combined'])
    def test_no_identifiers(self):
        for mode in ('shared','profile','thinFirst','late'):
            text=json.dumps(run(mode))
            self.assertNotIn('fake_',text);self.assertNotIn('privateStore',text)
            for sweep in sample(mode):
                for page in sweep['record']['pages']:
                    for r,m in paired.by_order(page):
                        for x in (r['user'],r['oid'],m['profile'],m.get('shop')):
                            if x:self.assertNotIn(x,text)
    def test_reject_forged_shop(self):
        for x in ('wrong',123,[],{}):
            body=deepcopy(sample('control')[0])
            body['record']['pages'][0]['paired'][0]['shop']=x
            with self.assertRaises(ValueError):test_pair.decode(body)
    def test_one_account_multiple_labels_and_chain(self):
        a=harness.decode();p=a['pages'][2]
        u=[r['user'] for r,m in paired.by_order(p)]
        p['paired'][0]['profile']=u[1]
        p['paired'][1]['profile']=u[2]
        p['paired'][2]['shop']=p['paired'][3]['shop']='c'*32
        # Same spelling in shop and account namespaces must not merge the last account.
        p['paired'][4]['shop']=u[2]
        graph=identity.Links([a])
        b=graph.bound(a,paired.eligible,paired.by_order)
        self.assertEqual([b[k]['depth'][2] for k in ('raw','profiles','with_shop')],[5,3,2])
    def test_wear_and_no_field_lending(self):
        a=harness.decode();p=a['pages'][0]
        p['paired'][-1]['pay']=False
        x=identity.Links([a]).bound(a,paired.eligible,paired.by_order)
        self.assertEqual(x['all_nonidentity_checks']['missing'],1)
        for i,page in enumerate(a['pages'][:2]):
            for r,m in paired.by_order(page):
                r['cond']=['wear',[.15,.25] if i==0 else [.24,.37]]
        x=identity.Links([a]).bound(a,paired.eligible,paired.by_order)
        self.assertTrue(all(v['missing']>=5 for v in x.values()))
    def test_component_vs_graph_enumeration(self):
        rng=random.Random(1987)
        for j in range(200):
            rnd=harness.decode();adj={};books=[]
            for page in rnd['pages']:
                book=[]
                for r,m in paired.by_order(page):
                    u=r['user']=str(rng.randrange(19));v=m['profile']=str(rng.randrange(24))
                    k=m['shop']=str(rng.randrange(16)) if rng.random()<.5 else None
                    for w in [v]+([] if k is None else [('shop',k)]):
                        adj.setdefault(u,set()).add(w);adj.setdefault(w,set()).add(u)
                    book.append((r,m))
                books.append(sorted(book,key=lambda x:-x[0]['fen']))
            def component(u):
                seen={u};todo=[u]
                while todo:
                    for w in adj[todo.pop()]:
                        if w not in seen:seen.add(w);todo.append(w)
                return frozenset(seen)
            reduced=identity.Links([rnd]).reduce(books)
            for book,got in zip(books,reduced):
                cs={component(r['user']) for r,m in book}
                oracle=[max(r['fen'] for r,m in book if r['user'] in c) for c in cs]
                self.assertEqual(sorted(oracle,reverse=True),[r['fen'] for r,m in got])
        print('PASS 200 generated graphs, 800 product ladders against independent connected-component traversal')

if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,real_windows_added=0,receipts=0,
          cases={k:brief(k) for k in ('control','shared','profile','legacy','thinFirst','thinB','thinC','thinD','late','cross')}),indent=2))
