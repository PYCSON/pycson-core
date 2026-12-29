"""First-read, same-wear account coverage. All IDs and counterfactuals stay local.
Only mask zero supplies prices. Missing evidence never authorizes a quote.
"""
from itertools import pairwise
import bands, exposure as exp, countproof

FIELDS=('quantity','expiry','profile','payment','cooldown','fee')
N=1<<len(FIELDS)
def missing(r,m):
    # Called on active, visible rows with positive attributed quantity and a
    # valid wear intersection only. "cooldown" means metadata, not delivery.
    qty=(m.get('display_supported') and r['num'][1]-r['real'][1]-r['frozen'][1]==m['shown'] and m['shown']>0 and r['frozen'][1]==0
         if m.get('supply_match') else r['qty_ok'] and r['real'][1]==m['shown'])
    ok=(qty,r['time_ok'],r['link']=='linked',
        m['pay'],m['cool'],m['fee']=='nominal')
    return sum(1<<i for i,v in enumerate(ok) if not v)

def names(mask):
    return [s for i,s in enumerate(FIELDS) if mask>>i & 1]

def depths(rows,x):
    # One bit per account. OR across orders after testing each whole order,
    # so two incomplete rows of one account cannot complete one another.
    bits=[0]*N
    for a,z,mask,bit in rows:
        if a<=x<z:bits[mask]|=bit
    # Subset unions for all diagnostic omission sets, including the empty set.
    for i in range(len(FIELDS)):
        stride=1<<i
        for j in range(stride,N,2*stride):
            for k in range(j,j+stride):bits[k]|=bits[k-stride]
    return [b.bit_count() for b in bits]

def coverage(rnd,bad,eligible,by_order,at=None):
    base=bands.bounds(exp.PR);maps=bands.mapping(exp.PR);edges=set(base)
    pages=[]
    # Omit ONLY equality of the quantity field with the attributed count.
    # Identity, expiry, channel, fee and all other admissibility checks stay.
    rules=('any_display',)+countproof.RULES
    quantity_pages=[]
    best_case={}
    for page in rnd['pages']:
        accounts={};rows=[];counts=[]
        for r,m in by_order(page):
            if not eligible(r,m,bad):continue
            span=bands.intersection(r['cond'],maps[page['goods']],base)
            if not span:continue
            edges.update(span)
            i=accounts.setdefault(r['user'],len(accounts))
            mask=missing(r,m)
            rows.append((*span,mask,1<<i))
            if mask in (0,1):
                counts.append((*span,1<<i,('any_display',*sorted(countproof.fits(countproof.row_value(r,m))))))
        pages.append(rows)
        quantity_pages.append(counts)
    possible=set();best=None;witness=None;bands_five=0
    for a,z in pairwise(sorted(edges)):
        if at is not None and not a<=at<z:continue
        all_counts=[depths(p,a) for p in pages]
        aligned=[p[0] for p in all_counts]
        # A single rule for every page at one attainable wear interval for the
        # outputs. Do not combine minima from different intervals or formulas.
        hypothetical={name:[] for name in rules}
        for page in quantity_pages:
            bits=dict.fromkeys(rules,0)
            for left,right,bit,options in page:
                if left<=a<right:
                    for name in options:bits[name]|=bit
            for name,val in bits.items():hypothetical[name].append(val.bit_count())
        model=hypothetical['num_minus_both' if rnd.get('supply_mode') else 'real']
        if rnd.get('supply_mode'):
            model=[v if s.get('supply',{}).get('display_model_supported') else 0
                   for v,s in zip(model,rnd['audit']['order_screen']['pages'],strict=True)]
        if model!=aligned or hypothetical['any_display']!=[p[1] for p in all_counts]:
            raise ValueError('quantity and coverage disagree')
        for name,depth in hypothetical.items():
            short=[max(0,5-d) for d in depth]
            rank=(sum(short),max(short),a)
            if name not in best_case or rank<best_case[name][0]:
                best_case[name]=(rank,dict(x_ge=str(a),x_lt=str(z),depth=depth,missing=sum(short)))
        visible=[p[-1] for p in all_counts]
        deficit=[max(0,5-n) for n in aligned]
        # A witness of the smallest total four-product shortfall, NOT a recipe.
        score=(sum(deficit),max(deficit),-min(visible),a)
        if best is None or score<best:
            best=score
            witness=dict(x_ge=str(a),x_lt=str(z),visible=visible,aligned=aligned,shortfall=deficit)
        if min(aligned)>=5:bands_five+=1
        if min(visible)>=5:
            possible.update(k for k in range(N) if all(p[k]>=5 for p in all_counts))
    minimal=[names(k) for k in sorted(possible) if not any(k!=m and k&m==m for m in possible)]
    if witness is None:raise ValueError("outside product range")
    return dict(common_five=bool(bands_five),minimum_missing_product_slots=best[0],
        display_only_bounds={k:v[1] for k,v in best_case.items()},
        closest_depth_only=witness,visible_common_five=bool(possible),
        diagnostic_minimal_omissions=mini_or_none(minimal),verified_delivery=False)

def mini_or_none(minimal):
    # null = even visible coverage fails. Empty list = no omissions needed.
    return (minimal if minimal!=[[]] else []) if minimal else None
