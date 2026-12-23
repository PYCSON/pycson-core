from bulk37 import *
def pair(root,k,l):
    a,b=[stream(root/(u+'.tsv'))for u in (k,l)];x=next(a,None);y=next(b,None)
    here=Counter()
    while x and y:
        if x[0]<y[0]:x=next(a,None);continue
        if y[0]<x[0]:y=next(b,None);continue
        if x[1]==y[1] and x[3:]==y[3:]:
            g=I[unpack(x[1])[0]][0]+('_ST' if x[1].startswith(PFX) else '_Normal')
            here[g]+=1
            yield (x[0],g,str(here[g]),x[1],max(x[2],y[2]),x[3],x[4],x[5])
        x=next(a,None);y=next(b,None)
def join37(root):
    a=pair(root,'A','B');b=pair(root,'C','D')
    x=next(a,None);y=next(b,None);follow={};group=defaultdict(dict);found=Counter()
    # only save price differences, missing entries, no original IDs
    while x:
        while y and y[0]<x[0]:y=next(b,None)
        g=x[1]
        if not y or y[0]!=x[0] or y[3]!=x[3] or y[5:]!=x[5:]:group[g][x[2]]=0
        else:
            found[g]+=1
            if x[4]!=y[4]:group[g][x[2]]=y[4]
        x=next(a,None)
    dump('holdout',dict(changes=group,found=found,**{k:v for k,v in get('future').items() if k!='raw'}))
    print(sum(found.values()),found)
if __name__=='__main__':
    folder=Path(sys.argv[1])
    panel(folder,'CD','future');join37(folder)
