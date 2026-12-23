// Integer upper bounds over all guarded wear cells. Each group has one physical
// tier and StatTrak class. Compile with g++ -O3 -std=c++17 caps311.cpp -o caps311.
#include <algorithm>
#include <array>
#include <cassert>
#include <iostream>
#include <vector>
#include <string>
#include <iomanip>
using namespace std;
using L=long long;using Z=__int128_t;
constexpr L D=10000000000LL, NONE=-4000000000000000000LL;
struct Item{int id,c;L p,w;bool fresh;};
struct Cell{L lo,hi;array<L,160> gain{},shock{};array<bool,160> gate{};};
struct Pair{Z k;int i;bool operator<(Pair b)const{return k!=b.k?k>b.k:i<b.i;}};
struct Point{L value=0,w=0,ub=NONE;array<int,10> idx{};};
vector<Item>a;vector<Cell>cells;int nc;
vector<int> front[3];

void prepare(){
 // An item dominated by ten others of its own group and change class
 // cannot be necessary to maximize a linear price/wear score.
 vector<int> ids;
 for(int j=0;j<(int)a.size();++j) ids.push_back(j);
 for(int dir:{0,1,-1}){
  sort(ids.begin(),ids.end(),[&](int u,int v){
   if(a[u].p!=a[v].p)return a[u].p<a[v].p;
   if(a[u].w!=a[v].w)return dir>=0?a[u].w<a[v].w:a[u].w>a[v].w;
   return u<v;
  });
  vector<L> small[320];
  for(int j:ids){
   auto&x=a[j];auto&z=small[x.c*2+x.fresh];L w=x.w*dir;
   if(z.size()<10||w<z.back()){
    front[dir+1].push_back(j);
    z.insert(upper_bound(z.begin(),z.end(),w),w);
    if(z.size()>10)z.pop_back();
   }
  }
 }
}
// Collection-specific capacity, pooled exit, variable spend and change quotas.
int target;
struct Test {
 string tag; int cap; int entry=1039,remit=985,reduce=0,need=-1;bool pool=false;
 L best=NONE,upper=NONE;array<int,10>pick{};vector<L> cost;
 int count=0;
 Point probe(const Cell& f,L m){
  ++count;array<L,160> g{};
  for(int c=0;c<nc;++c)g[c]=L((Z(f.shock[c])*remit+984)/985);
  vector<Pair> v;v.reserve(front[1].size());
  for(int i:front[1+(m>0)-(m<0)]){
    auto &x=a[i];if((cap==0&&x.c==target)||!g[x.c]||(!pool&&!f.gate[x.c]))continue;
    v.push_back({Z(g[x.c]-cost[i])*D-Z(m)*x.w,i});
  }
  Point z; if(v.size()<10)return z;
  // Without a change quota a capped greedy pass is exact for any slope.
  if(need==-1){
   int freq[160]={},k=0,cursor=0;
   while(k<10&&cursor<int(v.size())){
    int end=min(int(v.size()),max(24,2*cursor));
    partial_sort(v.begin()+cursor,v.begin()+end,v.end());
    for(int j=cursor;j<end&&k<10;j++){
      int i=v[j].i,c=a[i].c;
      if(freq[c]<(c==target?cap:(pool?10:6))){freq[c]++;z.idx[k++]=i;}
    }
    cursor=end;
   }
   if(k!=10)return z;
  }else{
  assert(cap==0&&!pool);
  // Select the best 10 by score with an exact change quota (-1 means free).
  // If the best unconstrained set overfills a collection it is the only
  // offender. There is an optimum with exactly six in that collection:
  // exchange a non-member for a missing preferred member of the same
  // colour while its count is below six. The complement then has size four.
  auto colour=[&](int i){return need>=0 && a[i].fresh ? 1:0;};
  int need1=need<0?0:need,quota[2]={10-need1,need1};
  int k=0,used[2]={},freq[160]={},end=0,over=-1;
  while(k<10&&end<int(v.size())){
   int next=min(int(v.size()),end+24);
   partial_sort(v.begin()+end,v.begin()+next,v.end());
   for(int j=end;j<next&&k<10;++j){
    int i=v[j].i,t=colour(i);
    if(used[t]>=quota[t])continue;
    ++used[t];z.idx[k++]=i;
    if(++freq[a[i].c]>6)over=a[i].c;
   }
   end=next;
  }
  if(k!=10)return z;
  if(over!=-1){
   vector<Pair> bucket[2][2];
   for(Pair p:v)bucket[a[p.i].c==over][colour(p.i)].push_back(p);
   for(auto& group:bucket)for(auto& seq:group)
       partial_sort(seq.begin(),seq.begin()+min((int)seq.size(),6),seq.end());
   bool ok=false;Z score=0;
   for(int b=max(0,need1-4);b<=min(need1,6);++b){
    int counts[2][2]={{4-need1+b,need1-b},{6-b,b}};
    int n=0;Z val=0;array<int,10> ix{};
    for(int c=0;c<2;c++)for(int t=0;t<2;t++){
     auto& seq=bucket[c][t];
     if(counts[c][t]<0||counts[c][t]>int(seq.size()))continue;
     for(int j=0;j<counts[c][t];j++){ix[n++]=seq[j].i;val+=seq[j].k;}
    }
    if(n==10&&(!ok||val>score)){ok=true;score=val;z.idx=ix;}
   }
   if(!ok)return z;
  }
  }
  for(int i:z.idx){z.w+=a[i].w;z.value+=g[a[i].c]-cost[i];}
  z.ub=z.value+L((Z(m)*((m>0?f.hi:f.lo)-z.w)+D-1)/D);
  if(z.w>f.lo+10&&z.w+10<f.hi && z.value>best){best=z.value;pick=z.idx;}
  return z;
 }
 void run(){
  // Floor cost in billionths of a dollar. Entry is a funding multiplier
  // in parts per thousand, plus 3% procurement buffer and 14 days carry.
  for(auto &x:a)cost.push_back(L(Z(x.p)*103*entry*3657*10*(10000-reduce)/36500000));
  vector<pair<L,int>> candidates;
  for(int i=0;i<int(cells.size());++i){
   auto t=probe(cells[i],0);
   if(t.ub!=NONE)candidates.emplace_back(t.ub,i);
  }
  sort(candidates.rbegin(),candidates.rend());
  for(auto [orig,i]:candidates){
   if(orig<=best){upper=max(upper,best);break;}
   auto& f=cells[i];Point p=probe(f,0);L ub=p.ub;
   int sign=p.w>f.hi?1:(p.w<f.lo?-1:0);
   if(!sign){upper=max(upper,ub);continue;}
   L goal=sign>0?f.hi:f.lo,l=0,h=1000000000LL;Point q;
   for(int j=0;j<21;j++){
    q=probe(f,sign*h);ub=min(ub,q.ub);
    if(ub<=best||sign*(q.w-goal)<=0||j==20)break;
    l=h;h*=2;p=q;
   }
   for(int j=0;j<16&&h>l+1&&ub>best&&sign*(q.w-goal)<0&&sign*(p.w-goal)>0;j++){
    L m=L(Z(sign)*(p.value-q.value)*D/(p.w-q.w));
    if(m<=l||m>=h)m=(l+h)/2;
    auto y=probe(f,sign*m);ub=min(ub,y.ub);
    if(sign*(y.w-goal)>0){l=m;p=y;}else{h=m;q=y;}
   }
   upper=max(upper,ub);
  }
  assert(upper>=best);
  cout<<tag<<" "<<upper<<" "<<best<<" "<<count;
  if(best!=NONE)for(int i:pick)cout<<" "<<a[i].id;
  cout<<"\n";
 }
};
int main(int argc,char**argv){
 assert(argc>=2);target=stoi(argv[1]);
 ios::sync_with_stdio(false);cin.tie(nullptr);
 cin>>nc;assert(nc>0&&nc<=160);
 Item x;
 while(cin>>x.id&&x.id!=-1){
  cin>>x.c>>x.p>>x.w>>x.fresh;
  assert(x.p>0&&x.p<1000000000&&x.c>=0&&x.c<nc&&0<=x.w&&x.w<=D);
  a.push_back(x);
 }
 L lo,hi;int k;
 while(cin>>lo>>hi>>k){
  Cell f{};f.lo=lo;f.hi=hi;
  for(int j=0;j<k;j++){int c;cin>>c;assert(c>=0&&c<nc);cin>>f.gain[c]>>f.shock[c]>>f.gate[c];assert(cin);}
  cells.push_back(f);
 }
 assert(cin.eof()&&a.size()>=10&&!cells.empty());prepare();
 vector<Test> tests;
 if(argc>2){
  for(int i=2;i<argc;i++){
    int discount=stoi(argv[i]);assert(discount>=0&&discount<10000);
    tests.push_back({"d"+to_string(discount),0,1039,985,discount});
  }
 }else{
  for(int c=0;c<=6;c++){
    tests.push_back({"std"+to_string(c),c});
    tests.push_back({"low"+to_string(c),c,1000,1000});
  }
  tests.push_back({"pool0",0,1039,985,0,-1,true});
  tests.push_back({"pool10",10,1039,985,0,-1,true});
  tests.push_back({"d500",0,1039,985,500});
  tests.push_back({"d1000",0,1039,985,1000});
  if(any_of(a.begin(),a.end(),[](Item x){return x.fresh&&x.c!=target;})){
   for(int r=1;r<=4;r++)tests.push_back({"chg"+to_string(r),0,1039,985,0,r});
  }
 }
 for(auto&t:tests)t.run();return 0;
}
