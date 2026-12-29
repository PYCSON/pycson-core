"""Read-only grade coverage for Gallery / CS20 / Revolution. No new endpoints."""
import feed316
import feed318
import fit317 as f

EXTRA=f.e.ST+'FAMAS | Commemoration (Minimal Wear)'
FOCUS=('Gallery','CS20','Revolution')
INPUTS=feed318.INPUTS
_all=(*feed318.OUTPUTS, EXTRA)
OUTPUTS=tuple(sorted(_all,key=lambda n:f.ST['outputs'][n][0] not in FOCUS))
PROFILE=dict(inputs=dict(feed318.PROFILE['inputs']),
             outputs={n:f.ST['outputs'][n] for n in OUTPUTS})

class Feed(feed316.Feed):
    __slots__=()
    def __init__(self,key,stop,notify=lambda message:None):
        super().__init__(key,stop,notify,profile=PROFILE)


def bounds():
    """Optimistic infima over sampled input grades; no availability assumed."""
    floors={}
    for name,(g,a,b) in PROFILE['inputs'].items():
        i=f.e.target.GRADES.index(name.rsplit(' (',1)[1][:-1])
        low=max(0.,(f.e.target.EDGES[i]-a)/(b-a))
        floors[g]=min(low,floors.get(g,1.))
    core=min(floors['Gallery'],floors['CS20'])
    other=min(x for g,x in floors.items() if g not in FOCUS[:2])
    # Include one Gallery ticket as required for Vaporwave.
    low={k:(floors['Gallery']+(k-1)*core+(10-k)*other)/10 for k in range(1,11)}
    def interval(n):
        _,a,b,i=f.ST['outputs'][n]
        return ((f.e.target.EDGES[i]+f.e.target.GUARD-a)/(b-a),
                (f.e.target.EDGES[i+1]-f.e.target.GUARD-a)/(b-a))
    vapor=interval(f.e.ST+'M4A1-S | Vaporwave (Minimal Wear)')
    comm=interval(EXTRA)
    gold=interval(f.e.ST+'Glock-18 | Gold Toof (Field-Tested)')
    return dict(core_floor=core,other_floor=other,min_mean=low,
                vapor=vapor,comm=comm,with_gold=(max(gold[0],vapor[0]),min(gold[1],vapor[1])))

if __name__=='__main__':
    print(bounds())
