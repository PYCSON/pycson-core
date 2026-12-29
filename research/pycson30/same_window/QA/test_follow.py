"""Synthetic adversarial sessions in isolated sqlite files. No market traffic."""
import json,unittest
from unittest.mock import patch
import test_one as old,test_pair as pair
from test_one import T
from test_ten import Signals
import follow,cue,engine

# Keep imported unittest subclasses out of discovery.
event=Signals.event
del Signals

def sample(t):
    q=pair.fixture(t+500)
    q['record']['start']=t
    return q

def rotate(d,start=0):
    for page in d['record']['pages']:
        for r,m in follow.paired.by_order(page):
            r['user']=format(int(r['user'],16)+10000+start,'032x')
            r['oid']=format(int(r['oid'],16)+10000+start,'032x')
            m['profile']=format(int(m['profile'],16)+10000+start,'032x')

class Series(unittest.TestCase):
    frame=old.Test.frame
    traffic=old.Test.traffic
    ready=old.Test.ready
    event=event
    def setUp(self):
        old.Test.setUp(self)
        with patch.object(engine,'One',follow.Series):self.p=old.Test.activate(self)
        self.p.follow=True
        self.p.arm();self.t[0]=T+4800
    def initial(self,change=None):
        self.assertTrue(self.p.first(sample(T))['again'])
        self.ready()
        q=pair.fixture(T+7100)
        if change:change(q)
        return self.p.finish(q)
    def advance(self,n,change=None,late=400):
        t=T+60000*n
        rows=old.materials()
        if change:change(rows)
        with patch.object(old,'materials',lambda:rows):self.frame(t)
        self.traffic(t-22000,t);self.writer.commit()
        self.t[0]=t+late
        return self.p.next_window()
    def observe(self,n,d=None):
        t=T+60000*n
        self.frame(t+30000,False)
        self.traffic(t+3000,t+35000)
        self.writer.execute('update session set heartbeat_ms=?',(t+35000,))
        self.writer.commit()
        self.t[0]=t+36000
        return self.p.observe(d or sample(t))
    def saved(self):
        d=json.loads(self.p.output.read_bytes())
        self.assertEqual(len(list(self.p.out.iterdir())),1)
        self.assertFalse(d['execution_verified'] or d['confirmed_furnaces'] or d['ev_usd'])
        self.assertEqual(d['paired_windows'],1)
        self.assertEqual(d['follow']['primary_samples'],1)
        self.assertFalse(d['follow']['CD_verified'])
        return d['follow']
    def test_one_chain_four_reads(self):
        self.assertTrue(self.initial()['more'])
        with patch.object(follow.ten,'decide',side_effect=AssertionError('cannot repick')):
            for n in [1,2]:
                self.assertTrue(self.advance(n)['more'])
                self.assertEqual(self.observe(n)['more'],n==1)
        a=self.saved();audit=a['audit']
        self.assertEqual(a['stop_reason'],'D_observed')
        self.assertTrue(audit['stress_line_all'])
        self.assertEqual(audit['unchanged_pairs'],[True]*3)
        self.assertEqual(audit['common_account_depth'],[5]*4)
        self.assertEqual(audit['reads'][-1]['recurring_field_complete_depth'],[0]*4)
        self.assertFalse(a['fresh_server_book_proven'])
        with self.assertRaises(ValueError):self.p.next_window()
    def test_identical_price_wholly_new_accounts(self):
        self.initial(rotate)
        self.advance(1)
        d=sample(T+60000);rotate(d,1000);self.observe(1,d)
        self.advance(2)
        d=sample(T+120000);rotate(d,2000);self.observe(2,d)
        a=self.saved()['audit']
        self.assertTrue(a['stress_line_all'])
        self.assertEqual(a['common_account_depth'],[0]*4)
        self.assertFalse(a['recurring_stress_line_all'])
        self.assertEqual(a['reads'][2]['also_previous_read'],[0]*4)
    def test_same_account_different_quote_and_order(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        for page in d['record']['pages']:
            for r,m in follow.paired.by_order(page):
                r['oid']=format(int(r['oid'],16)+4000,'032x')
                r['fen']-=1600
        self.observe(1,d);self.advance(2);self.observe(2)
        a=self.saved()['audit'];r=a['reads']
        self.assertEqual(a['common_account_depth'],[5]*4)
        self.assertLess(r[2]['pressure']['pressure_234_usd'][1],r[1]['pressure']['pressure_234_usd'][1])
        self.assertEqual(r[3]['pressure'],r[1]['pressure'])
        self.assertEqual(a['unchanged_pairs'],[True,False,False])
    def test_price_crash_c_no_d(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        for page in d['record']['pages']:
            for r,m in follow.paired.by_order(page):r['fen']-=16000
        self.assertFalse(self.observe(1,d)['more'])
        self.assertEqual(self.saved()['stop_reason'],'C_below_stage')
    def test_account_profile_split_disqualifies_prior_read(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        d['record']['pages'][0]['paired'][2]['profile']='a'*32
        self.observe(1,d)
        a=self.saved()
        self.assertEqual(a['stop_reason'],'C_depth')
        self.assertEqual(a['audit']['reads'][0]['depth'],[4,5,5,5])
    def test_skip_c_on_b_decline(self):
        def fall(q):
            for page in q['record']['pages']:
                for r,m in follow.paired.by_order(page):r['fen']-=18000
        self.assertFalse(self.initial(fall)['more'])
        self.assertEqual(self.saved()['stop_reason'],'B_below_stage')
    def test_withdraw_relist(self):
        self.initial()
        r=self.p.locked[0]
        for t,k in [(40600,'removed'),(43200,'new')]:self.event(t,r.key,k,2800,r.n)
        self.assertFalse(self.advance(1)['more'])
        self.assertEqual(self.saved()['steps'][0]['precheck']['causes'],{'withdrawn_or_relisted':1})
    def test_missing_with_11_other_lots(self):
        self.initial();i=int(self.p.locked[0].key,16)
        self.assertFalse(self.advance(1,lambda rows:rows.pop(i))['more'])
        self.assertEqual(self.saved()['stop_reason'],'C_original_missing')
    def test_wear_change(self):
        self.initial();i=int(self.p.locked[0].key,16)
        self.assertFalse(self.advance(1,lambda rows:rows[i].update(wear=rows[i]['wear']+.0001))['more'])
        self.assertEqual(self.saved()['steps'][0]['precheck']['causes'],{'wear_or_title':1})
    def test_no_downward_reprice(self):
        self.initial()
        self.advance(1,lambda rows:[r.update(mills=1200) for r in rows])
        self.observe(1)
        self.advance(2,lambda rows:[r.update(mills=1300) for r in rows])
        self.observe(2)
        a=self.saved()
        self.assertEqual(a['steps'][1]['postcheck']['locked_face_mills'],30000)
        self.assertEqual(a['audit']['reads'][2]['pressure'],a['audit']['reads'][0]['pressure'])
    def test_temporary_jump_between_scans(self):
        self.initial();self.advance(1);self.observe(1)
        r=self.p.locked[-1]
        self.event(101000,r.key,'update',3001,r.n)
        self.event(101500,r.key,'update',2000,r.n)
        self.assertFalse(self.advance(2)['more'])
        self.assertEqual(self.saved()['steps'][1]['precheck']['causes'],{'price_rose':1})
    def test_removal_mid_D(self):
        self.initial();self.advance(1);self.observe(1);self.advance(2)
        r=self.p.locked[2];self.event(122300,r.key,'removed',3000,r.n)
        self.observe(2)
        self.assertEqual(self.saved()['stop_reason'],'D_original_lost')
    def test_stale_book(self):
        self.initial();self.advance(1)
        d=sample(T);d['record']['start']=T+60000;d['record']['stop']=T+66000
        with self.assertRaises(ValueError):self.observe(1,d)
    def test_cross_window_server_clock(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        for p in d['record']['pages']:p['stamp'][2]+=1000
        self.observe(1,d)
        self.assertEqual(self.saved()['stop_reason'],'C_clock_conflict')
    def test_skipped_first_c(self):
        self.initial()
        with self.assertRaises(cue.Stop):self.advance(1,late=5050)
    def test_health_loss(self):
        self.initial()
        self.writer.execute("insert into health values(1,?,'lost',0)",(T+41253,))
        with self.assertRaises(cue.Stop):self.advance(1)
    def test_session_change(self):
        self.initial()
        self.writer.execute("insert into session values(2,?,'running',1)",(T+60000,))
        with self.assertRaises(cue.Stop):self.advance(1)
    def test_same_order_owner_swapped(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        d['record']['pages'][0]['diagnostic']['rows'][0]['user']='b'*32
        with self.assertRaises(cue.Stop):self.observe(1,d)
    def test_abort_one_report(self):
        self.initial()
        self.p.end('interrupted_or_invalid')
        self.assertEqual(self.saved()['exit_rechecks'],0)
    def test_batch_started_too_early(self):
        self.initial()
        orig=self.frame
        def slower(t):
            orig(t)
            self.writer.execute("update scan set start_ms=? where seq=5",(t-27000,))
        self.frame=slower
        self.advance(1)
        self.frame=orig
        self.observe(1)
        a=self.saved()
        self.assertEqual(a['stop_reason'],'C_span_uncertain')
        span=a['steps'][0]['batch_clock']
        self.assertEqual((span['since_scan_end_ms'],span['from_earliest_ms']),(4400,31400))
    def test_one_page_updated_not_whole_book(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        d['record']['pages'][0]['diagnostic']['rows'][1]['fen']-=30
        self.observe(1,d)
        self.advance(2);self.observe(2)
        a=self.saved()['audit']
        self.assertEqual(a['transitions'][1]['price_or_quantity_changed'],[True,False,False,False])
        self.assertEqual(a['transitions'][1]['account_or_order_changed'],[False]*4)
    def test_wear_condition_cannot_count_if_disjoint(self):
        self.initial();self.advance(1)
        d=sample(T+60000)
        p=d['record']['pages'][0];r=p['diagnostic']['rows'][-1]
        r['cond']=['wear',[.15,.1501]]
        p['stats']['conditioned']=1;p['diagnostic']['visible']=4
        self.observe(1,d)
        self.assertEqual(self.saved()['stop_reason'],'C_depth')
    def test_same_but_missing_evidence_fields(self):
        self.initial();self.advance(1);self.observe(1);self.advance(2);self.observe(2)
        report=self.saved()
        for view in report['audit']['reads']:
            self.assertEqual(view['fee_field'],[{'unknown':5}]*4)
            self.assertEqual(view['recurring_field_complete_depth'],[0]*4)
        self.assertFalse(report['audit']['actual_fees_verified'])
        self.assertFalse(report['audit']['independent_buyers_verified'])
