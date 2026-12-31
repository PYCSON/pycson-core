"""Local conditional limits for one first-read basket. No ids, fees or live FX inferred."""
from fractions import Fraction as F


def evaluate(purchases, ladders):
    """One list per supplement pair, same order as the protected wear targets."""
    if len(purchases) != len(ladders):
        raise ValueError('pair count')
    best = {}
    supported = 0
    for (gallery, cents), books in zip(purchases, ladders):
        if books is None:
            continue
        if (type(gallery) is not int or gallery not in (6, 7, 8) or type(cents) is not int
                or cents <= 0 or len(books) != 4):
            raise ValueError('shape')
        if any(len(row) != 3 or not all(type(p) is int and 0 < p < 10**10 for p in row)
               or not row[0] >= row[1] >= row[2] for row in books):
            raise ValueError('ladder')
        spend = (F(cents, 100)*F('1.039') + F('.35'))*(1 + F('.05')*14/365)
        if spend <= 1:
            raise ValueError('cost outside model')
        w = [gallery, gallery, 10-gallery, 10-gallery]
        q2, q3, q4 = gross = [F(sum(n*p for n, p in zip(w, column)), 2000)
                             for column in zip(*books)]
        supported += 1
        # Intersect three inequalities BEFORE taking the maximum across pairs.
        for label, cost in [('stage', spend), ('strict', spend), ('stress', spend*F('1.01'))]:
            cap = q3/(cost-1) if label == 'stage' else min(q2/(cost+1), q3/cost, q4/cost)
            inclusive = label == 'stage' or cap < q3/cost
            key = cap, inclusive
            if label not in best or key > best[label][0]:
                best[label] = key, dict(gallery=gallery, purchase_cents=cents,
                    gross234_cny=[round(float(p), 5) for p in gross],
                    fx_approx=round(float(cap), 8), fx_ratio=[cap.numerator, cap.denominator],
                    inclusive=inclusive)
    return dict(scope='unique_repeat_codes_only_zero_exit_fees', supported_pairs=supported,
                limits={k:v for k, (_, v) in best.items()})
