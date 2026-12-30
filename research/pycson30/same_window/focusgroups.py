"""One fresh head per disjoint title group, read on both sides of the material check."""
import focusbook as book
from verify import check

def split(stats):
    # Choose the partition before the next round. Do not carry any prices.
    if sum(s['public'] for s in stats)!=100:return None
    small=[i for i,s in enumerate(stats) if s['public']<5]
    if not small:return None
    return [small,[i for i in range(4) if i not in small]]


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
