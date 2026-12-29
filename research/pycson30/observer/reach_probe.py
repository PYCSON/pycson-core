"""Fresh synthetic captures only. Invoke with ../WaxBy for an isolated A/B."""
import subprocess,json,sys
from pathlib import Path
from unittest.mock import patch

NAMES=('off_target','on_target','drop','drop_first','crossed','duplicate',
       'disappear','partial','spelling','other_band','changed_owner','other_terms',
       'self_lookalike','no_stamp','no_material','strict','exhausted','alias_merge')
def scenario(t,case,n,second,page):
    if case=='strict':return
    r=page[-1]
    r['by']='ambiguous-110'
    a=dict(page[0],id=108,by='ambiguous-110',price=28000)
    b=dict(page[5],id=109,by='ambiguous-209',price=27000)
    if case=='off_target':a['by']=b['by']
    if case=='spelling':a['by']=r['by'].upper()
    if case=='alias_merge':a['by']=r['by']=t.uid(34).replace('-','')
    if case=='self_lookalike':a['by']=None
    if case=='other_band':a['filters']=dict(float_max=.233)
    if case=='other_terms' and second:a['allow_trade_locked']=True
    if case=='disappear' and second:a['id']=111
    if case=='changed_owner' and second:a['by']='ambiguous-311'
    if case=='no_stamp' and second:page.stamp=None
    if case=='partial':a['filled']=3 if second else 1
    if case=='exhausted' and second:a['filled']=a['amount']
    if (case=='drop' and second) or (case=='drop_first' and not second):r['price']=23000
    if case=='crossed':
        page.append(dict(r,id=123,price=39000 if second else 23000))
        if second:r['price']=23000
    if case=='duplicate':page.append(dict(r,id=123,price=39000))
    page.extend([a,b])
    page.sort(key=lambda q:-q['price'])

def run(t,p,b,case):
    with patch.object(b,'mutate',lambda t,k,n,v,page:scenario(t,case,n,v,page)):
        out=b.run(t,p,'mid_missing' if case=='no_material' else 'opaque')
    assert 'ambiguous-' not in json.dumps(out)
    return out

def compare(old):
    here=Path(__file__).resolve()
    code="""import sys,runpy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import test_wax,bridge_probe,by_probe
assert Path(by_probe.__file__).resolve().parent==Path(sys.argv[1])
runpy.run_path(sys.argv[2],run_name='__worker__')
"""
    def execute(base):
        return json.loads(subprocess.check_output([sys.executable,'-I','-B','-c',code,str(base),str(here)]))
    a,b=execute(Path(old).resolve()),execute(here.parent)
    new={}
    for case in NAMES:
        new[case]=[x.pop('reach',None) for x in b[case]['checks']]
        assert a[case]==b[case],case
    print(json.dumps(dict(synthetic_only=True,market_observations=0,cases=len(NAMES),
         legacy_and_current_common_fields=a,added_diagnostics=new),indent=2))

if __name__=='__worker__':
    import test_wax as t,bridge_probe as p,by_probe as b
    print(json.dumps({case:run(t,p,b,case) for case in NAMES}))
elif __name__=='__main__':compare(sys.argv[1])
