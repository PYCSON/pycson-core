"""Require positive observation of B's original listings after the second book."""
import focusmid
from verify import check


def verify(report,closing,keys,chosen,extra):
    pair=report['pair4']
    if 'bounds' not in pair:return dict(status='no_double_read')
    if pair.get('midpoint',{}).get('status')!='visible':return dict(status='mid_unproven')
    if closing is None:return dict(status='no_budget_or_missing')
    anchor=report['ask_start_ms']
    last=pair['bounds'][-1]
    begin,end=closing['begin'],closing['end']
    check(all(type(x) is int for x in (begin,end,closing['anchor'])))
    if not (closing['anchor']==anchor and last<begin<=end<=report['bid_end_ms']<=anchor+30000):
        return dict(status='clock_or_anchor')
    result=focusmid.review_states(closing,keys,chosen,extra)
    result.update(after_second_ms=begin-last,span_ms=end-anchor,continuous_presence_proven=False)
    return result


def gate(report,closing,keys,chosen,extra):
    pair=report['pair4']
    proof=verify(report,closing,keys,chosen,extra)
    pair['closing']=proof
    if proof['status']=='visible':
        # The same eight or ten must also be present at midpoint. The diagnostic
        # pair has its own midpoint, calculated at its first-read mean.
        mid=report.get('b_depth',{}).get('midpoint',pair['midpoint'])
        if (mid['status']=='visible' and mid['base']['held']==8
            and mid['supplements']['held']==len(extra)
            and (len(extra)==2 or pair['status']!='original_twice')):
            proof['bracketed_items']=8+len(extra)
            return
        proof['status']='mid_unproven'
    # Keep first-read counts and reasons, never promote a missing closing read.
    for row,eligible in ((pair,'original_twice'),(pair.get('flow4',{}),'four_moving'),
                         (report['wear_screen'],'ten_screen')):
        row.pop('pressure_only',None)
        if row.get('status')==eligible:
            row['before_close']=eligible
            row['status']='close_'+proof['status']
    gap=report.get('b_depth',{})
    for field in ('second','unchanged_top5','missing_again'):gap.pop(field,None)
