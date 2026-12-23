from batch38 import *
def four():
    m=get('portfolio_vol0_Mil_Normal')['seq']
    other=get('refitdata')['later']['st']
    assert len(other)==3 and m[0]['ids'] and abs(other[1]['ask']-m[0]['ask'])<1e-8
    assert len(set(i for k in m for i in k['ids']))==10*len(m)
    a=[other[0],m[0],m[1],other[2]]
    n=full(a,fx=.01,apr=.05);b=full(a,fx=.01,apr=.05,slip=.005)
    return a,n,b
if __name__=='__main__':
    print(four()[1:])
