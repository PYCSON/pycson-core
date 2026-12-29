"""No traffic. Drive the actual shared request meter with a synthetic clock."""
from unittest.mock import patch
import json,feed316 as base

class Clock:
    def __init__(self):
        self.ms=0
    def is_set(self):return False
    def wait(self,t):
        self.ms+=round(1000*t)
        return False
    def monotonic(self):return self.ms/1000

def simulate(groups,latency):
    clock=Clock()
    log=[]
    def fixture(key,params,ids,lookup):
        start=clock.ms
        clock.ms+=latency
        log.append((start,clock.ms))
        return []
    feed=base.Feed('fixture',clock)
    feed._deadline=180
    with patch.object(base,'time',clock),patch.object(base.wx,'request_once',fixture):
        feed._request('last material')
        end=clock.ms
        log.clear()
        for _ in range(groups):feed._request('before')
        feed._request('self')
        feed._request('availability')
        for _ in range(groups):feed._request('after')
    return dict(public_groups=groups,latency_ms_per_call=latency,calls=len(log),
                from_ask_end_ms=clock.ms-end,waiting_ms=clock.ms-end-len(log)*latency,
                within_time_budget=clock.ms-end<=30000)

def verify():
    results=[simulate(n,t) for n in (1,2,3,4) for t in (0,400,1000,1001)]
    for r in results:
        assert r['waiting_ms']==r['calls']*4000
    return dict(local_meter_only=True,simulated=True,results=results)
if __name__=='__main__':print(json.dumps(verify(),indent=2))
