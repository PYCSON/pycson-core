// Integer upper bounds over all guarded wear cells. Each group has one physical
// tier and StatTrak class. Compile with g++ -O3 -std=c++17 sweep39.cpp -o sweep39.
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
bool banned[160]={};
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
struct Test{
 string tag;int cap,need;bool stress,gate;int discount;
 L best=NONE,upper=NONE;array<int,10>pick{};vector<L> cost;
 int count=0;
 Point probe(const Cell& f,L m){
  ++count;const auto& g=stress?f.shock:f.gain;
  vector<Pair> v;v.reserve(front[1].size());
  for(int i:front[1+(m>0)-(m<0)]){
   auto &x=a[i];if((tag.rfind("other",0)==0&&banned[x.c])||!g[x.c]||(gate&&!f.gate[x.c]))continue;
   v.push_back({Z(g[x.c]-cost[i])*D-Z(m)*x.w,i});
  }
  Point z; if(v.size()<10)return z;
  // Under a single collection cap, greedy is exact. For a quota of
  // three changed inputs we instead cap the number of unchanged slots.
  int k=0,old=0;int used[160]={};int end=0;
  while(k<10&&end<int(v.size())){
   int next=min(end+24,(int)v.size());
   partial_sort(v.begin()+end,v.begin()+next,v.end());
   for(int j=end;j<next && k<10;++j){
    int i=v[j].i;const auto& x=a[i];
    if(used[x.c]>=cap || (need==3&&!x.fresh&&old==7))continue;
    z.idx[k++]=i;used[x.c]++;old+=!x.fresh;
   }
   end=next;
  }
  if(k<10)return z;
  if(need==1 && old==10){
   // Contract one changed item into the partition matroid. Replace
   // the worst in its full collection or the global worst otherwise.
   int pos=-1,in=-1;Z maxinc=0;
   for(Pair p:v)if(a[p.i].fresh){
    int c=a[p.i].c,j=9;
    if(used[c]>=cap)while(j>=0&&a[z.idx[j]].c!=c)--j;
    assert(j>=0);int i=z.idx[j];
    Z inc=p.k-(Z(g[a[i].c]-cost[i])*D-Z(m)*a[i].w);
    if(pos==-1||inc>maxinc){pos=j;in=p.i;maxinc=inc;}
   }
   if(pos<0)return z;
   z.idx[pos]=in;
  }
  for(int i:z.idx){z.w+=a[i].w;z.value+=g[a[i].c]-cost[i];}
  z.ub=z.value+L((Z(m)*((m>0?f.hi:f.lo)-z.w)+D-1)/D);
  if(z.w>f.lo+10&&z.w+10<f.hi && z.value>best){best=z.value;pick=z.idx;}
  return z;
 }
 void run(){
  assert(need!=3||cap==10);
  // floor(1.07017*(1+0.05*14/365) * p_mills * 1e6 * (1 - discount/10000))
  for(auto &x:a)cost.push_back(tag=="roll"?x.p*1030000LL:L(Z(x.p)*107017*3657*10*(10000-((tag.rfind("fresh",0)==0&&!x.fresh)?0:discount))/(Z(3650)*10000)));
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
 for(int i=1;i<argc;i++){int c=stoi(argv[i]);if(c==-1)continue;assert(c>=0&&c<160);banned[c]=true;}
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
 if(argc==1+1&&string(argv[1])=="-1"){
  Test t{"roll",6,0,true,true,0};t.run();return 0;
 }
 vector<Test> trials={{"plain",10,0,false,false,0},{"mix",6,0,false,false,0},{"cash",6,0,true,true,0},
 {"cut5",6,0,true,true,500},{"cut10",6,0,true,true,1000},{"cut15",6,0,true,true,1500},{"unit",6,0,true,false,0}};
 if(any_of(a.begin(),a.end(),[](Item x){return x.fresh;})){
  trials.push_back({"oneNew",6,1,true,true,0});trials.push_back({"threeNew",10,3,true,true,0});
 }
 if(argc>1){
  for(int pct : {7,8,9})trials.push_back({"cut"+to_string(pct),6,0,true,true,pct*100});
  for(int pct : {0,10,15})trials.push_back({"other"+to_string(pct),6,0,true,true,pct*100});
  if(any_of(a.begin(),a.end(),[](Item x){return x.fresh;}))
   for(int pct : {10,15,20})trials.push_back({"fresh"+to_string(pct),6,1,true,true,pct*100});
 }
 for(auto &t:trials)t.run();
}
