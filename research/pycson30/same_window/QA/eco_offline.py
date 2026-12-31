"""Exercise the paired desktop replay and local ECO clock join on artificial data only."""
import sys,json
from pathlib import Path
from datetime import datetime,timezone
from email.utils import format_datetime
sys.path.insert(0,str(Path.cwd()/'QA'))
from grouped_offline import simulate,patch,base
from test_eco_depth import sample
from eco_depth import diagnose
class Source:
    def __call__(self,stack,clock,response):
        stack.enter_context(patch.object(base.wx,'request_once',response))
    def inspect_report(self,q,raw):
        data=json.loads(raw)
        assert data['last_grouped']==q
        a=q['ask_end_ms']
        mid=q['pair4']['midpoint']
        print('relative ms',mid['begin']-a,mid['end']-a,q['bid_end_ms']-a)
        log=sample()
        for n,entry in enumerate(log['log']['entries']):
            start=a+(n%4+1)*2000+(18000 if n>=4 else 0)
            dt=datetime.fromtimestamp(start/1000,timezone.utc)
            entry['startedDateTime']=dt.isoformat()
            entry['response']['headers'][0]['value']=format_datetime(dt)
        assert q['retained']==8
        try:diagnose(log,data)
        except (KeyError,ValueError):print('later latest rejected')
        else:raise AssertionError()
        match=diagnose(log,dict(latest=q))
        assert match['matched_clock']['scan']==6
        assert match['all_four_repeat_five_links'] and match['verified_buyers']==0
        print('synthetic bracket matched only; no verified buyers')
simulate('crowded',Source())
