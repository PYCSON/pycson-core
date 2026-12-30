"""One fresh head per disjoint title group, read on both sides of the material check."""
from fractions import Fraction
import focusbook as book
from verify import check

def split(stats,wear=None):
    # A previous page can choose the query, never contribute orders.
    public=[s['public'] for s in stats]
    if sum(public)!=100:return None
    small=[i for i,n in enumerate(public) if n<5]
    if small:return [small,[i for i in range(4) if i not in small]]
    if not wear or wear.get('conflict'):return None
    if wear['bands']:
        if 'material_gap' not in wear:return None
        closest=wear['material_gap']['closest']
    else:closest=wear['closest']
    check(len(closest)==4 and all(type(n)is int and stats[i]['accounts']<=n<=public[i]
                                for i,n in enumerate(closest)))
    need=[max(0,5-n) for n in closest]
    if not any(need):return None
    # Each title belongs to one head only. Maximize the worst nominal
    # spare slots per missing buyer, assuming prior row counts persist.
    # This scheduling heuristic implies nothing about available buyers.
    def rank(group):
        space=100-sum(public[i] for i in group)
        missing=sum(need[i] for i in group)
        return Fraction(space,missing) if missing else Fraction(101)
    choices=[]
    for mask in range(1,8):
        groups=[[i for i in range(4) if bool(mask & (1<<i))==side] for side in (True,False)]
        groups.sort(key=lambda g:(rank(g),g))
        choices.append(groups)
    return max(choices,key=lambda groups:tuple(map(rank,groups)))


def trigger(prev,groups,frame=None,names=None):
    check('first_groups' not in prev)
    stats=prev['focus4']
    raw=split(stats)
    wear=prev.get('wear4')
    expected=raw or split(stats,wear)
    check(expected and expected==[g[0] for g in groups])
    result=dict(reason='row_short' if raw else 'eligible_short',
                public=[s['public'] for s in stats],
                plain_accounts=[s['accounts'] for s in stats])
    if not raw:
        result.update(closest=wear['closest'],first_page=stats)
        if wear['bands']:
            import focusrange
            check(frame is not None and names is not None)
            gap=wear['material_gap']
            focusrange.verify(gap,wear,frame,names)
            result.update(reason='material_short',material_closest=gap['closest'],
                          gallery_bounds=gap['ranges'])
    return result


def classify(pages,excluded,accepted):
    stats=[None]*4
    seen=set()
    for group,rows in pages:
        check(all(book.OUTPUTS.index(r['name']) in group and r['id'] not in seen for r in rows))
        seen.update(r['id'] for r in rows)
        part=book.first_page(rows,excluded,accepted)
        for i in group:
            check(stats[i] is None)
            stats[i]=part[i]
    check(None not in stats)
    return stats


def audit(stats,trace):
    if trace is None:
        book.validate(stats)
        return sum(s['public'] for s in stats)==100
    check(type(trace) is list and len(trace)==2)
    book.validate(stats,limit=200)
    ids=[]
    full=False
    last=None
    for group,a,b in trace:
        check(type(group) is list and group and all(type(i)is int and 0<=i<4 for i in group))
        check(type(a)is int and type(b)is int and 0<a<=b and (last is None or last<a))
        n=sum(stats[i]['public'] for i in group)
        check(n<=100)
        full|=n==100
        ids.extend(group)
        last=b
    check(sorted(ids)==list(range(4)))
    return full
