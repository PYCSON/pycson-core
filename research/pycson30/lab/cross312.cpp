// New pricing and availability modes. Use 3.11's integral outer bounds.
#define main previous311
#include "caps311.cpp"
#undef main
int main(int argc,char**argv){
 assert(argc>1);ios::sync_with_stdio(false);cin.tie(nullptr);
 cin>>nc>>target;assert(0<nc&&nc<=160);
 struct Raw{int i,c;L w,p,q;int rate;};
 vector<Raw> raws;Raw r{};
 while(cin>>r.i&&r.i!=-1){
   cin>>r.c>>r.w>>r.p>>r.q>>r.rate;
   assert(r.c>=0&&r.c<nc&&r.w>=0&&r.w<=D&&r.p>=0&&r.q>=0&&max(r.p,r.q)<1000000000);
   raws.push_back(r);
 }
 L lo,hi;int k;
 vector<Cell> all;bool safe[160]{};
 while(cin>>lo>>hi>>k){
   Cell f{};f.lo=lo;f.hi=hi;
   for(int j=0;j<k;j++){int c;cin>>c;assert(c>=0&&c<nc);cin>>f.shock[c]>>f.gate[c]>>safe[c];assert(cin);}
   all.push_back(f);
 }
 assert(cin.eof());
 for(int i=1;i<argc;i++){
  string mode=argv[i];char src=mode[0];
  int minScore=stoi(mode.substr(1));
  int pinned=0,oldTarget=target;
  bool hold=src=='H'||src=='P';
  a.clear();cells=all;for(auto &v:front)v.clear();
  for(auto&x:raws){
   L p=(src=='M'?0:x.p),q=(src=='W'||x.rate<minScore?0:x.q);
   if(!p&&!q)continue;
   bool must=hold&&x.rate==101;
   if(must)++pinned;
   a.push_back({x.i,x.c,(p&&q?min(p,q):max(p,q)),x.w,hold?must:!p||(q&&q<p)});
  }
  if(a.size()<10)continue;
  prepare();
  if(hold){
    // Exactly all pinned items must be present; they are the only members
    // of the required colour. The original six-item collection cap remains.
    assert(pinned>=1&&pinned<=9);
    if(src=='H')target=-1;
    else for(auto&f:cells)for(int j=0;j<nc;j++)if(!safe[j])f.shock[j]=0;
    Test save{mode+(src=='H'?"-all":"-zero"),0,1039,985,0,pinned};
    save.run();target=oldTarget;continue;
  }
  if(src=='L'){
    for(auto&f:cells)for(int j=0;j<nc;j++)if(!safe[j])f.shock[j]=0;
    Test loose{mode+"-pool",0,1039,985,0,-1,true};
    loose.run();continue;
  }
  Test unfiltered{mode+"-all",6};unfiltered.run();
  for(auto&f:cells)for(int j=0;j<nc;j++)if(!safe[j])f.shock[j]=0;
  Test base{mode+"-std",6};base.run();
  Test independent{mode+"-zero",0};independent.run();
  if(src=='B'){
   Test lean{mode+"-lean",0,1000,1000};lean.run();
   Test loose{mode+"-pool",0,1039,985,0,-1,true};loose.run();
  }
 }
 return 0;
}
