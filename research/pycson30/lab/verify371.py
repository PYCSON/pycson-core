"""Fast consistency replay. No network or third-party dependencies."""
from report371 import *
import hashlib
def verify():
    for l in (LAB/'SHA256SUMS').read_text().splitlines():
        sha,n=l.split('  ',1)
        if hashlib.sha256((LAB/n).read_bytes()).hexdigest()!=sha:raise ValueError('Checksum mismatch '+n)
    for s,r in zip(STEMS,get('batches')['points']):
        assert rules(s)==r
        assert get('proof_'+s)['net_upper']<0
    assert hold()==get('batches')['hold']
    assert len(get('prior_later')['forward']['Cla_Normal'])==10
    assert get('prior_later')['prior']['Cla_Normal']['0']==get('pivot_vol0_Cla_Normal')['removed']
    assert get('full50_Cla_Normal')['upper_usd']+get('portfolio_vol50_Mil_Normal')['upper']<FULLFIX
    a,b,c=four()
    assert len(a)==4 and 0.2549<b['expected']<0.2551 and c['expected']<0
    print('Checksums OK. 5 panels, 5 stress bounds and extended basket consistent.')
    print('4-contract model: %.6f. With 0.5%% extra discount: %.6f.'%(b['expected'],c['expected']))
if __name__=='__main__':verify()
