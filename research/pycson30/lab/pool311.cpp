// Filter by a necessary condition for participation in a strictly positive
// pooled basket. Output uses only panel-local identifiers.
#define main caps311_main
#include "caps311.cpp"
#undef main
int main(int argc,char** argv){
 assert(argc>=2);target=stoi(argv[1]);
 ios::sync_with_stdio(false);cin.tie(nullptr);
 cin>>nc;assert(nc>0&&nc<=160);
 Item x;
 while(cin>>x.id&&x.id!=-1){
  cin>>x.c>>x.p>>x.w>>x.fresh;
  assert(x.p>0&&x.p<1000000000&&x.c>=0&&x.c<nc&&0<=x.w&&x.w<=D);
  a.push_back(x);
 }
 prepare();
 Test solver{"pool0",0,1039,985,0,-1,true};
 for(auto &x:a)solver.cost.push_back(L(Z(x.p)*103*1039*3657*10/3650));
 int k,index=0;L lo,hi;
 while(cin>>lo>>hi>>k){
  Cell f{};f.lo=lo;f.hi=hi;index++;
  for(int j=0;j<k;j++){int c;cin>>c;assert(c>=0&&c<nc);cin>>f.gain[c]>>f.shock[c]>>f.gate[c];assert(cin);}
  Point p=solver.probe(f,0),win=p;L slope=0;
  if(p.ub<=0)continue;
  int sign=p.w>f.hi?1:(p.w<f.lo?-1:0);
  if(sign){
   L goal=sign>0?hi:lo,low=0,high=1000000000;Point q;
   auto push=[&](L m){
    auto y=solver.probe(f,sign*m);
    if(y.ub<win.ub){win=y;slope=sign*m;}
    return y;
   };
   for(int j=0;j<=20;j++){
    q=push(high);
    if(win.ub<=0||sign*(q.w-goal)<=0||j==20)break;
    low=high;high*=2;p=q;
   }
   for(int j=0;j<24&&high>low+1&&win.ub>0&&sign*(q.w-goal)<0&&sign*(p.w-goal)>0;j++){
    L m=L(Z(sign)*(p.value-q.value)*D/(p.w-q.w));
    if(m<=low||m>=high)m=(low+high)/2;
    auto y=push(m);
    if(sign*(y.w-goal)>0){low=m;p=y;}else{high=m;q=y;}
   }
  }
  if(win.ub<=0)continue;
  int count[160]={};Z worst[160]={};Z least=0;bool first=true;
  auto value=[&](int i){return f.shock[a[i].c]-solver.cost[i];};
  auto score=[&](int i){return Z(value(i))*D-Z(slope)*a[i].w;};
  Z sum=Z(slope)*(slope>0?hi:lo);
  for(int i:win.idx){
    auto z=score(i);int c=a[i].c;sum+=z;
    if(!count[c]||worst[c]>z)worst[c]=z;
    if(first||least>z)least=z;
    first=false;count[c]++;
  }
  cout<<index<<" "<<lo<<" "<<hi<<" "<<win.ub<<" "<<slope;
  for(int i=0;i<int(a.size());i++){
    int c=a[i].c;
    if(c==target||!f.shock[c])continue;
    // In pooled mode only the global worst member is displaced.
    if(sum+score(i)-least>0)
      cout<<" "<<a[i].id<<" "<<value(i);
  }
  cout<<"\n";
 }
}
