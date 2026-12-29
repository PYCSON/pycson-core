"""Generated prices only. Real Feed spacing and journal. No market connection."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import follow325, feed316, scope_probe, test_wax as t, waxcut
from scope_budget import Clock


class Sim(Clock):
    def time(self):return self.ms/1000


def run(case='null',delay=200,old=False,desktop=False,scenario=None):
    clock=Sim()
    feed=follow325.Session().Feed('fixture',clock)
    history=[]
    def item(k):
        cut=k==9 or k==8 and case=='double'
        price=3000
        if cut and (n==0 or case=='twice' and n==1) and case!='flat':price+=6000 if n==0 else 3000
        if case=='expensive':price+=7000
        if case=='rise' and n==2 and cut:price+=1
        if case=='mid_rise' and len(calls)>2 and k==9:price+=1
        row=dict(name='StatTrak™ '+('UMP-45 | Neo-Noir (Well-Worn)' if k<4 else 'AUG | Death by Puppy (Field-Tested)'),
             item_id=str(9000+k),float=round((.4 if k<4 else .16)+k*.00001,6),price=price,
             delivery='instant',paint_index=55,paint_seed=29 if case!='seed' or n==0 or k!=9 else 30)
        return scenario.item(row,n,k,len(calls)) if hasattr(scenario,'item') else row
    def response(mode,rows):
        a=clock.ms
        clock.ms+=delay
        calls.append(mode)
        if hasattr(scenario,'observe'):scenario.observe(mode,n,clock.ms-base)
        r=t.c.TimedPage(rows)
        r.stamp=[a,clock.ms,a//1000*1000]
        if mode=='single2' and case=='cache':r.stamp[2]-=60000
        return r
    def bulk(k,names):
        data={}
        for i in (scenario.indices(n) if hasattr(scenario,'indices') else range(10)):
            r=item(i)
            data.setdefault(r['name'],dict(listings=[]))['listings'].append(r)
        response('bulk',[])
        return data
    def http(k,params,ids,lookup):
        if ids is not None:
            mode='mid' if 'check' in calls else 'check'
            return response(mode,[item(int(i)-9000) for i in ids])
        names=params['name']
        if not set(names)&set(t.w.NAMES):return response('other',[])
        if params.get('own'):
            mine=[r for r in scope_probe.book(t,'strict',n,'own') if r['id']==35] if case=='own' else []
            if scenario and hasattr(scenario,'own'):mine=scenario.own(t,n,mine)
            return response('own',mine)
        mode='group' if len(names)==4 else 'single'
        if mode in calls:mode+=('3' if mode+'2' in calls else '2')
        rows=scope_probe.book(t,'strict' if case in ('rise','strict','weak') or getattr(scenario,'strict_book',False) else case,n,mode)
        if case=='weak' and n==2:
            for r in rows:r['price']-=9000
        if case=='outer_loss' and mode=='group2':rows=[r for r in rows if r['id']!=1]
        if scenario:scenario.book(t,rows,n,mode)
        result=response(mode,[r for r in rows if r['name'] in names])
        if scenario:scenario.stamp(result,n,mode)
        return result
    # Synthetic CPU ticks keep the tiny fixture independent of host preemption.
    # The request meter and journal timestamps still run on the transport clock.
    import itertools, time
    ticks=itertools.count()
    with (tempfile.TemporaryDirectory() as folder, patch.object(feed316,'time',clock),
          patch.object(time,'perf_counter',lambda:next(ticks)/1_000_000),
          patch.object(feed316.speed,'mass_info',bulk), patch.object(feed316.wx,'request_once',http)):
        journal=t.j.Journal(Path(folder),True,60)
        track=None if desktop else (t.s.Track if old else t.s.DesktopTrack)(journal.sid)
        try:
            for n in range(4):
                clock.ms=base=t.T+60000*n
                calls=[]
                a=feed.asks()
                with patch.object(waxcut,'preflight',return_value=False) if old else patch.object(waxcut,'preflight',wraps=waxcut.preflight):
                    b=feed.bids()
                history.append([x for x in calls if x!='other'])
                events=[dict(kind='traffic',ts=(base+x)/1000,invalid=0,seen=1) for x in range(0,60000,5000)]
                events.extend(dict(kind=kind,ts=data['ended'],data=data) for kind,data in [('asks',a),('bids',b)])
                if case=='remove' and n==1:
                    events.append(dict(kind='removed',ts=(base+11000)/1000,name=item(9)['name'],id='9009',mills=3000,delivery='instant'))
                if scenario:scenario.events(events,base,n)
                journal.batch(sorted(events,key=lambda x:x['ts']))
                path=Path(folder)/t.j.DB
                if desktop:
                    journal.db.execute('UPDATE session SET heartbeat_ms=? WHERE sid=?',(clock.ms+13000,journal.sid))
                journal.db.commit()
                if desktop:
                    track=t.s.advance(path,track,clock.ms+13000)
                    seen=track.report['seen']
                    track=t.s.advance(path,track,clock.ms+14000)
                    assert track.report['seen']==seen
                else:
                    with t.s.cue.read(path) as db:track.accept(db,2*n+2)
            rep=json.loads(track.file.read_text(encoding='utf8')) if desktop else track.report
            assert 'abcdef12' not in json.dumps(rep)
            if scenario:scenario.inspect(rep,journal)
            return dict(calls=history,checks=rep.get('query_scope',[]),locked=bool(track.locked),
                        execution=rep['execution_verified'],result=rep['status'],cut_lock=rep.get('cut_lock'),
                        stage_chain=rep['stage_chain'],stress_chain=rep['stress_chain'],
                        six_read=rep['same_order_stress_chain'],orig=[z['original'] for z in rep['steps']])
        finally:journal.close()


class CutScope(unittest.TestCase):
    def test_gate(self):
        before=run(old=True)
        self.assertFalse(before['checks'])
        after=run()
        self.assertEqual(len(after['checks']),1)
        self.assertEqual(after['calls'][1][4:],['single','mid','single2','group2'])
        b=after['checks'][0]
        self.assertEqual(b['joint_span_ms'],29600)
        self.assertEqual(b['mid']['original_ok'],10)
        self.assertEqual(b['tape_ok'],10)
        self.assertEqual(b['status'],'singleton_fifth_observed')
        c=b['cut']['contrast']
        self.assertEqual(c['outer_same_order'],[5,5,5,4])
        self.assertEqual(c['same_order_inner_accounts'],5)
        self.assertEqual(c['added_buyers'],0)
        self.assertFalse(c['combined_response_confirmed'] or after['locked'] or after['execution'])
        self.assertTrue(c['conditional']['stress_line'])
        self.assertFalse(c['restore_only_cut']['stage'])

    def test_shared_one_shot(self):
        data=run('twice')
        self.assertEqual([v.count('mid') for v in data['calls']],[0,1,0,0])
        self.assertEqual(len(data['checks']),1)

    def test_gate_not_spent(self):
        for mode in ('flat','wrong_wear','partial','expensive','seed','four','unknown_terms','own'):
            with self.subTest(mode=mode):
                self.assertNotIn('single',run(mode)['calls'][1])
        self.assertNotIn('single',run(delay=600)['calls'][1])

    def test_deadline(self):
        self.assertEqual(run(delay=250)['checks'][0]['joint_span_ms'],30000)
        late=run(delay=251)['checks'][0]
        self.assertEqual(late['joint_span_ms'],30008)
        self.assertEqual(late['status'],'cut_over_30s')
        self.assertNotIn('cut',late)

    def test_same_order(self):
        for mode in ('alias','unchanged','owner_flip','shape_flip','quantity','price','terms',
                     'spent','replaced','mid_rise','cache','remove','outer_loss'):
            with self.subTest(mode=mode):
                d=run(mode)
                q=d['checks'][0]
                self.assertFalse(d['locked'] or d['execution'] or q['added_buyers'])
                self.assertNotIn('conditional',q.get('cut',{}).get('contrast',{}))
                if mode=='outer_loss':
                    self.assertEqual(q['cut']['contrast']['outer_same_order'][0],4)
                if mode=='remove':self.assertEqual(q['status'],'material_not_verified')

    def test_no_future_selection(self):
        def witness(mode):
            q=run(mode)['checks'][0]
            return q['face_mills'],q['mean'],q['cut']['gallery'],q['cut']['saving_mills']
        for mode in ('price','mid_rise','outer_loss','alias'):
            self.assertEqual(witness(mode),witness('null'))

    def test_direct(self):
        self.assertFalse(run('strict',old=True)['locked'])
        d=run('strict')
        self.assertTrue(d['locked'] and d['stress_chain'] and d['six_read'])
        self.assertEqual(d['orig'],[10,10,10])
        self.assertEqual(d['cut_lock']['spans_ms'],[21200]*3)
        self.assertFalse(d['cut_lock']['restore_only_cut']['stage'])
        self.assertFalse(d['execution'])
        self.assertEqual(d['checks'],[])

    def test_no_reselect(self):
        d=run('rise')
        self.assertEqual(d['result'],'original_lost')
        self.assertEqual(d['orig'],[10,9])
        self.assertIsNone(d['stress_chain'])
        weak=run('weak')
        self.assertFalse(weak['stage_chain'])
        self.assertEqual(weak['orig'],[10,10,10])

    def test_desktop_report(self):
        for mode in ('strict','null','rise'):
            self.assertEqual(run(mode,desktop=True),run(mode))

    def test_double(self):
        q=run('double')['checks'][0]['cut']
        self.assertEqual((q['held'],q['cuts'],q['saving_mills']),(8,2,12000))


def evidence():
    def summary(d):
        q=(d['checks'] or [{}])[0]
        cut=q.get('cut',{})
        return dict(B=d['calls'][1],ms=q.get('joint_span_ms'),state=q.get('status'),
                    held=cut.get('held'),cuts=cut.get('cuts'),contrast=cut.get('contrast'),
                    mid_original=q.get('mid',{}).get('original_ok'),
                    formal=d['locked'],executed=d['execution'])
    print(json.dumps(dict(synthetic=True,real_windows=0,disabled=summary(run(old=True)),
        cases={key:summary(run(key)) for key in ('null','double','alias','mid_rise','outer_loss','remove','expensive')},
        direct={case:run(case) for case in ('strict','rise','weak')},
        direct_disabled=run('strict',old=True),timing={str(n):summary(run(delay=n)) for n in (250,251,400,600)}),indent=2))


if __name__=='__main__':evidence()
