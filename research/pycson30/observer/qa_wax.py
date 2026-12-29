"""Reproducible offline probes only. No user database. All timestamps generated."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, sqlite3, sys, zlib
import recovery_wax as recovery
import test_wax as t
import journal316 as j
def compatibility(original):
    lib=recovery.journal(original)
    with TemporaryDirectory() as d:
        root=Path(d)
        db=lib.Journal(root,True,60)
        recovery.push(db,1800000000)
        db.close()
        db=j.Journal(root,True,60)
        page,_=t.sample(t.T)
        db.batch([dict(kind='bids',ts=t.T/1000+27,data=page)])
        db.close()
        db=lib.Journal(root,True,60)
        assert db.db.execute('pragma quick_check').fetchone()==('ok',)
        assert db.db.execute('pragma user_version').fetchone()==(316,)
        assert db.before['bids']==2 and db.before['asks']==1
        recovery.push(db,1800000120)
        assert db.db.execute('select count(*) from scan').fetchone()==(5,)
        db.close()
    print('PASS old -> focus -> old writer, 5 committed scans, schema 316, quick_check OK',hashlib.sha256(original.read_bytes()).hexdigest())

def report():
    ref,old=t.sample(t.T,base=True)
    new,wire=t.sample(t.T)
    assert len(old)==len(wire)==6 and wire[0]==wire[2]
    e=new.pop('wax_window')
    assert ref==new
    b=t.trial()
    assert b['steps'][0]['depth']['missing_plain']==1 and b['steps'][0]['depth']['missing_after']==0
    assert b['steps'][0]['no_app']['stress234']==[1.120767,0.213292,-0.694182]
    assert b['steps'][0]['with_app']['stress234']==[2.549557,1.603466,0.657376]
    assert b['first']['retained']==8 and b['first']['added']==2
    out={'synthetic':True,'new_real_observations':0,'same_number_of_requests_in_fixture':True,
         'requests_each':len(wire),'self_check_position':[next(i for i,q in enumerate(old,1) if q[0]),next(i for i,q in enumerate(wire,1) if q[0])],
         'legacy_view_preserved':True,'legacy_case_sensitive_4th_product_count':len(ref['known'][t.w.NAMES[-1]]),
         'valid_lowercase_uuid_plain_4th_product_count':b['steps'][0]['depth']['plain_accounts'][-1],
         'representative':b,'negative_controls':{}}
    for m in ('legacy','nine','vanish','transient','up','down','replaced','gap','stale','missing_clock',
              'bad_wear','merge','spent','lose','new_id','special','collapse'):
        r=t.trial(m)
        item={k:r[k] for k in ('status','stage_chain','stress_chain') if k in r}
        if r.get('first'):item['retained']=r['first']['retained']
        if r.get('steps'):
            item['checked']=[a['original'] for a in r['steps']]
            item['no_app_stress_fourth']=[a['no_app']['stress234'][2] if a['no_app'] else None for a in r['steps']]
        out['negative_controls'][m]=item
    return out
if __name__=='__main__':
    if sys.argv[1:]:
        for p in sys.argv[1:]:compatibility(Path(p).resolve())
    else:print(json.dumps(report(),indent=2,ensure_ascii=False,sort_keys=True))
