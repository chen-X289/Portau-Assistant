// Portau analysis kernel. No UI, file access, or live capture in this library.
// A search owns its state cache, PRNG seed and deadline. Positive utility favours seat 0.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <unordered_map>
#include <vector>
using namespace std;
using Clock=chrono::steady_clock;
using U=uint8_t;
constexpr int X=13, DEAD=14, FULL=8191;
enum Kind {PLAY, TAKE, SWAP, ALL};
struct Move { int kind, pos, slot; };
struct Value {
    double outcome=0, margin=0;
    bool exact=true;
    void add(const Value &v, double weight){
        outcome+=v.outcome*weight; margin+=v.margin*weight; exact &= v.exact;
    }
};
static bool better(Value a, Value b, int seat){
    double sign=seat?-1:1;
    if(abs(a.outcome-b.outcome)>1e-9) return (a.outcome-b.outcome)*sign>0;
    return (a.margin-b.margin)*sign>1e-9;
}
static int gain(int occupied,int i){
    int l=occupied&((1<<i)-1), r=occupied>>(i+1);
    if(!l||!r)return 2;
    return i-(31-__builtin_clz(l))==1+__builtin_ctz(r)?7:4;
}
static int count(int mask){return __builtin_popcount(mask);}
struct State {
    int mask=0,wild=0,score[2]={},t=0,used[2]={};
    U cards[2][4]={},n[2]={},fresh=0,bag[15]={},total=0;
    // A normal card already on the board stays forever. All copies of
    // its rank now have precisely the same game value, even after a draw.
    void collapse(int rank){
        bag[DEAD]+=bag[rank]; bag[rank]=0;
        for(int p=0;p<2;++p) for(int j=0;j<n[p];++j)
            if(cards[p][j]==rank) cards[p][j]=DEAD;
    }
    void finish(){
        fresh=0; t^=1;
    }
    void draw(int player,int rank){
        --total; --bag[rank]; cards[player][n[player]++]=rank;
    }
    void remove(int i){
        for(int j=i+1;j<n[t];++j)cards[t][j-1]=cards[t][j];
        cards[t][--n[t]]=0;
        int low=(1<<i)-1;
        fresh=(fresh&low)|((fresh>>1)&~low);
    }
};
struct Key {
    // Hand order has no strategic value once the per-card lock bit is retained.
    array<int,8> fields;
    array<U,8> hand;
    array<U,15> bag;
    bool operator==(const Key &b) const {
        return fields==b.fields && hand==b.hand && bag==b.bag;
    }
};
static uint64_t mix(uint64_t h){
    h=(h^(h>>30))*0xbf58476d1ce4e5b9ULL;
    h=(h^(h>>27))*0x94d049bb133111ebULL;
    return h^(h>>31);
}
struct Hash{
    size_t operator()(const Key &k) const{
        uint64_t h=37;
        for(int a:k.fields) h=h*1000003u+unsigned(a);
        for(U a:k.hand) h=h*31+a;
        for(U a:k.bag) h=h*103+a;
        return mix(h);
    }
};
static Key make_key(const State &s,int depth){
    Key k{{s.mask,s.wild,s.t,s.score[0],s.score[1],s.used[0],s.used[1],depth},{},{}};
    for(int p=0;p<2;p++){
        for(int i=0;i<s.n[p];i++){
            int lock=(s.t==p && (s.fresh&(1<<i)))?16:0;
            k.hand[p*4+i]=1+s.cards[p][i]+lock;
        }
        sort(k.hand.begin()+p*4,k.hand.begin()+p*4+4);
    }
    copy(s.bag,s.bag+15,k.bag.begin());
    return k;
}
struct Budget{};
struct Search{
    int limit,trade_limit,all_cost,recover_points;
    bool recover_end,debt;
    uint64_t seed;
    int nodes=0, samples=0;
    Clock::time_point until;
    unordered_map<Key,Value,Hash> cache;
    void check(){
        if(++nodes>limit || ((nodes&511)==0 && Clock::now()>=until))throw Budget();
    }
    // Terminal outcomes are win/draw/loss. At cutoffs use a bounded estimate
    // of score lead, tempo, active ranks, flexible jokers and remaining trades.
    Value evaluate(const State &s){
        double lead=s.score[0]-s.score[1];
        if(s.mask==FULL)return {double((lead>0)-(lead<0)),lead,true};
        int open=13-count(s.mask);
        int best[2]={}, high=0;
        double reserve[2]={};
        for(int p=0;p<2;p++){
            int ranks=0,jokers=0,takes=0;
            for(int i=0;i<s.n[p];++i){
                int c=s.cards[p][i];
                if(c==DEAD)continue;
                if(c==X){++jokers;continue;}
                if(ranks&(1<<c))continue;
                ranks|=1<<c;
                if(s.wild&(1<<c)){++takes;continue;}
                best[p]=max(best[p],gain(s.mask,c));
            }
            if(jokers){
                if(!high) for(int x=FULL^s.mask;x;x&=x-1)
                    high=max(high,gain(s.mask,__builtin_ctz(x)));
                best[p]=max(best[p],high);
            }
            double turns=min(1.,(open-1)*.3);
            reserve[p]=turns*(.52*(count(ranks)-takes)+1.85*jokers+.54*takes+
                              .29*min(max(0,s.score[p]),max(0,trade_limit-s.used[p])));
        }
        int t=s.t;
        double sign=t?-1.:1.;
        if(open==1 && best[t] && (s.wild==0 || lead*sign+best[t]>0)){
            double result=lead+sign*best[t];
            return {double((result>0)-(result<0)),result,
                    result*sign>0 && !recover_points && !all_cost};
        }
        double v=lead+reserve[0]-reserve[1]+sign*(.83*best[t]-.48*best[t^1]);
        if(!best[t])v-=sign*.7;
        double width=1.5+2.05*sqrt(double(open));
        return {tanh(v/width),v,false};
    }
    int moves(const State &s,Move *out,bool reduced){
        int n=0,seen=0,seen_swap=0,trade=-1,trade_rank=100;
        int t=s.t;
        for(int i=0;i<s.n[t];++i){
            int c=s.cards[t][i];
            if(seen&(1<<c))continue;
            seen|=1<<c;
            if(c==DEAD)continue;
            if(c==X){
                for(int x=FULL^s.mask;x;x&=x-1)out[n++]={PLAY,i,__builtin_ctz(x)};
            }else out[n++]={s.wild&(1<<c)?TAKE:PLAY,i,c};
        }
        if(!n && s.total>=4 && (debt||s.score[t]>=all_cost))out[n++]={ALL,-1,-1};
        if(s.total && s.used[t]<trade_limit && (s.score[t]>=1||debt)){
            for(int i=0;i<s.n[t];++i){
                int c=s.cards[t][i];
                if((s.fresh&(1<<i))||(seen_swap&(1<<c)))continue;
                seen_swap|=1<<c;
                if(!reduced){out[n++]={SWAP,i,-1};continue;}
                int copies=0;
                for(int j=0;j<s.n[t];++j)copies+=s.cards[t][j]==c;
                int cost=c==DEAD?0:copies>1?1:c==X?20:
                         (s.wild&(1<<c))?5:gain(s.mask,c);
                if(cost<trade_rank){trade=i;trade_rank=cost;}
            }
            if(reduced && trade>=0 && trade_rank<7)out[n++]={SWAP,trade,-1};
        }
        return n;
    }
    // Enumerate four-card redeals as unordered multisets with hypergeometric weights.
    Value redeal(const State &s,int p,int d,int left=4,int first=0,double ways=1.){
        if(!left){
            Value v=solve(s,d);
            v.outcome*=ways;v.margin*=ways;return v;
        }
        Value v;
        int repeat=0;
        for(int c=first;c<=DEAD;c++)if(s.bag[c]){
            repeat=0;
            for(int j=0;j<s.n[p];++j)repeat+=s.cards[p][j]==c;
            State q=s;q.draw(p,c);
            double w=ways*(5-left)*s.bag[c]/(double(s.total)*(repeat+1));
            v.add(redeal(q,p,d,left-1,c,w),1.);
        }
        return v;
    }
    int pick(const State &s,int x){
        for(int i=0;i<DEAD;i++)if((x-=s.bag[i])<0)return i;
        return DEAD;
    }
    Value branch(State s,Move m,int d,bool root){
        int t=s.t;
        if(m.kind==ALL){
            s.score[t]-=all_cost;
            s.n[t]=0;s.finish();
            if(!samples || s.total<=7)return redeal(s,t,d);
            Value v;
            int k=root?48:3;
            uint64_t rnd=mix(seed+31*d+s.mask+uint64_t(s.wild)*99991);
            for(int i=0;i<k;i++){
                State q=s;
                for(int j=0;j<4;j++){
                    rnd=mix(rnd+1);
                    q.draw(t,pick(q,((rnd>>32)*q.total)>>32));
                }
                v.add(solve(q,d),1./k);
            }
            v.exact=false;
            return v;
        }
        if(m.kind==TAKE){
            s.score[t]+=recover_points;
            s.cards[t][m.pos]=X;
            s.wild&=~(1<<m.slot);
            s.collapse(m.slot);
            s.fresh&=~(1<<m.pos);
            if(recover_end)s.finish();
            return solve(s,d);
        }
        bool wild=s.cards[t][m.pos]==X;
        s.remove(m.pos);
        if(m.kind==PLAY){
            s.score[t]+=gain(s.mask,m.slot);
            s.mask|=1<<m.slot;
            if(wild)s.wild|=1<<m.slot;
            else s.collapse(m.slot);
            s.finish();
            if(s.mask==FULL||!s.total)return solve(s,d);
        }else{
            --s.score[t];++s.used[t];
            s.fresh|=1<<s.n[t];
        }
        Value v;
        // Always price every possible next draw at the root. Deeper nodes
        // use stratified draws from the remaining counts when the tree is wide.
        int unique=0;
        for(U a:s.bag)unique+=a>0;
        int k=m.kind==SWAP?max(samples,4):samples;
        if(root || !samples || unique<=k){
            for(int i=0;i<=DEAD;++i)if(s.bag[i]){
                State q=s;q.draw(t,i);
                v.add(solve(q,d),double(s.bag[i])/s.total);
            }
        }else{
            // Use matched percentiles across neighbouring pools. Modulo by
            // total would reshuffle the entire sample after a single discard.
            uint64_t rnd=seed+31*d+s.mask+uint64_t(s.wild)*99991;
            // Vary samples across independent chance branches, invariant to
            // hand order and irrelevant copies of occupied ranks.
            for(int p=0;p<2;p++)for(int i=0;i<s.n[p];i++)
                rnd+=mix(1+s.cards[p][i]+p*16);
            for(int j=0;j<k;j++){
                int x=(j*s.total+(((mix(rnd+j)>>32)*s.total)>>32))/k;
                State q=s;q.draw(t,pick(q,x));
                v.add(solve(q,d),1./k);
            }
            v.exact=false;
        }
        return v;
    }
    Value solve(const State &s,int depth){
        check();
        if(s.mask==FULL||depth==0)return evaluate(s);
        Key key=make_key(s,depth);
        auto hit=cache.find(key);
        if(hit!=cache.end())return hit->second;
        Move options[24];
        int n=moves(s,options,samples!=0);
        if(n==0){
            auto v=evaluate(s);v.exact=false;return v;
        }
        if(count(s.mask)==12 && !recover_points && !all_cost){
            // Winning now achieves the maximum result. The opponent can
            // always avoid spending points if we postpone the last play.
            for(int i=0;i<n;i++)if(options[i].kind==PLAY &&
                s.score[s.t]+gain(s.mask,options[i].slot)>s.score[s.t^1])
                return branch(s,options[i],depth-1,false);
        }
        Value best;
        bool complete=!samples;
        for(int j=0;j<n;j++){
            auto v=branch(s,options[j],depth-1,false);
            complete&=v.exact;
            if(!j||better(v,best,s.t))best=v;
        }
        best.exact=complete;
        if(cache.size()<70000)cache.emplace(key,best);
        return best;
    }
};
// Input: mask, wild, scores, turn, used, fresh mask, hand sizes, 8 cards,
// 14 remaining counts, rule parameters. Output: one record per root alternative.
extern "C" __declspec(dllexport) int analyse(const int* a,int cap,int millis,int seed,double* buf){
    State s;
    s.mask=a[0];s.wild=a[1];s.score[0]=a[2];s.score[1]=a[3];s.t=a[4];
    s.used[0]=a[5];s.used[1]=a[6];s.fresh=a[7];
    for(int p=0;p<2;p++){
        s.n[p]=a[8+p];
        if(s.n[p]>4)return -1;
        for(int i=0;i<s.n[p];i++)s.cards[p][i]=a[10+p*4+i];
    }
    for(int i=0;i<14;++i){s.bag[i]=a[18+i];s.total+=s.bag[i];}
    for(int bits=s.mask^s.wild;bits;bits&=bits-1)s.collapse(__builtin_ctz(bits));
    Search z;
    z.limit=cap;z.seed=seed;z.trade_limit=a[32];z.all_cost=a[33];
    z.recover_points=a[34];z.recover_end=a[35];z.debt=a[36];
    z.until=Clock::now()+chrono::milliseconds(millis);
    Move root[24];int n=z.moves(s,root,false);
    if(!n||s.mask==FULL)return 0;
    int completed=0;
    try{
        z.cache.reserve(min(cap/8,70000));
        // Resolve small pools exactly whenever the entire remaining tree fits.
        bool narrow=s.total<=8 || count(s.mask)>=12;
        for(int d=1;d<=32;++d){
            z.samples=(!narrow && d>=3)?(d<=3?3:2):0;
            z.cache.clear();
            array<Value,24> values;
            bool solved=true;
            for(int i=0;i<n;i++){
                values[i]=z.branch(s,root[i],d-1,true);
                solved&=values[i].exact;
            }
            for(int i=0;i<n;i++){
                double *r=buf+4+5*i;
                r[0]=root[i].kind;r[1]=root[i].pos;r[2]=root[i].slot;
                r[3]=values[i].outcome;r[4]=values[i].margin;
            }
            buf[0]=d;buf[1]=z.nodes;buf[2]=solved;buf[3]=z.samples;
            completed=n;
            if(solved)break;
            if(count(s.mask)==12 && !z.recover_points && !z.all_cost){
                bool win=false;
                for(int i=0;i<n;i++)if(root[i].kind==PLAY &&
                    values[i].outcome==(s.t?-1:1))win=true;
                if(win)break;
            }
        }
    }catch(const Budget&){}catch(...){return -1;}
    return completed;
}

