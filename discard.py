"""Legacy single-trade baseline and conservative observations from stable frames."""
from dataclasses import dataclass, replace
from collections import Counter
from typing import Optional
from engine import Action, DEFAULT, RANKS, actions, label, points


@dataclass(frozen=True)
class Advice:
    decision: str
    line: str
    detail: str = ""
    action: Optional[Action] = None

    def overlay(self,play,reply):
        if self.decision=="skip":
            return "\n".join(x for x in (play,reply,self.line) if x)
        if self.decision=="blocked":
            return "\n".join(x for x in (self.line,self.detail) if x)
        if self.decision=="first":
            return "\n".join(x for x in (self.line,self.detail,"不换可出  "+play if play else "",reply if play else "") if x)
        return "\n".join(x for x in (play,reply,self.line,self.detail) if x)


def advise(s,rows,rules=DEFAULT,pool=()):
    """Compare a single discard against the best immediate legal play, before drawing."""
    if not s.ready or None not in s.board:
        return Advice("skip","","当前无法换牌。")
    t=s.turn
    hand=s.hands[t]
    legal=actions(s,rules)
    trades=[a for a in legal if a.kind=="trade"]
    full="可全换并结束回合，费用待确认" if rules.all_cost<0 else f"可全换并结束回合，扣 {rules.all_cost} 分"
    if Action("all") not in legal:
        full="请核对全换条件"
    def skip(why):
        if not rows:
            return Advice("blocked","无牌可出  ·  "+why,full)
        return Advice("skip",why)

    if not trades:
        if s.used[t]>=rules.trade_limit:
            return skip("本局单换已用完")
        if s.scores[t]<1 and not rules.allow_debt:
            return skip("分数不足，不能单换")
        return skip("本回合新牌不能再弃")

    best=rows[0][1] if rows else 0
    targets=[(points(s.board,i),r) for i,r in enumerate(RANKS) if s.board[i] is None
             and (not pool or r in pool or "X" in pool)]
    best_draw=max((v for v,_ in targets),default=0)
    if best_draw-1<=best:
        if pool and best_draw==0:
            return skip("假设牌池中没有可直接得分的牌")
        return skip("不建议单换，扣 1 分后无法多得分")

    # Keep the entire fallback play intact. Never voluntarily trade away a joker
    # or the only card able to reclaim one. For equal duplicates keep the first.
    scores={a.index:value for a,value,*_ in rows}
    protected=rows[0][0].index if rows else -1
    ranked=[]
    for a in trades:
        i=a.index
        c=hand[i]
        if i==protected or c=="X":
            continue
        if i not in scores:
            key=(0,0,i)
        elif hand.count(c)>1:
            key=(1,scores[i],-i)
        elif s.board[RANKS.index(c)]=="X" or scores[i]>=best:
            continue
        else:
            key=(2,scores[i],i)
        ranked.append((key,a))
    if not ranked:
        return skip("不建议单换，保留当前可用牌")
    key,a=min(ranked,key=lambda x:x[0])
    i=a.index
    reason=("牌位已占","重复牌","低分牌")[key[0]]
    slots=[r for v,r in targets if v==best_draw]
    names=[r for r in slots if not pool or r in pool]
    if len(names)>3:
        aim=f"可得 {best_draw} 分的牌"
    else:
        aim="、".join(names)
    if not pool or "X" in pool:
        aim+=(" 或" if aim else "")+"小丑"
    strong=not rows or (key[0]<2 and best<=2 and best_draw>=7 and not s.fresh)
    if pool and rows:
        # For an explicit hypothetical pool weight every immediate outcome by count.
        score_by_rank={r:v for v,r in targets}
        score_by_rank["X"]=best_draw
        net=sum(max(best,score_by_rank.get(c,0))-1 for c in pool)/len(pool)
        if net<=best:
            return skip(f"按假设牌池，单换平均净得 {net:.1f} 分，未超过直接出牌")
        strong=True
    prefix="建议先单换" if strong else "可选单换"
    line=f"{prefix}  ·  弃左起第 {i+1} 张 {label(hand[i])}（{reason}，−1 分）"
    dest="、".join(slots)+" 位" if len(slots)<=3 else f"{best_draw} 分位"
    detail=f"抽到 {aim} → 放 {dest}，净得 {best_draw-1} 分"
    if rows:
        fall=label(hand[rows[0][0].index])
        detail+=f"。换后仍出 {fall}，净得 {best-1} 分"
    else:
        detail+="，否则需重看手牌"
    return Advice("first" if strong else "optional",line,detail,a)


class TradeTracker:
    """Infer consecutive own single trades only from stable, complete states.

    The re-dealt card is appended in the observed UI. If several identical
    indices fit, keep the union of all potentially fresh indices.
    """
    def __init__(self):
        self.previous=None
        self.used=0
        self.fresh=()
        self.opponent_used=0
        self.discards=Counter()

    def annotate(self,s):
        if not s.ready or s.turn!=0:
            return s
        fresh=self.fresh if s==self.previous else s.fresh
        return replace(s,used=(max(self.used,len(fresh)),max(self.opponent_used,s.used[1])),fresh=fresh)

    def track_round(self,old,s):
        # Between two of our turns the order of the two placements is unknown.
        # Count only opponent costs common to every possible legal order.
        changed=[i for i in range(13) if old.board[i]!=s.board[i]]
        if len(changed)!=2 or "X" in (old.board[i] for i in changed):
            return
        costs=[]
        for i,j in (changed,changed[::-1]):
            b=list(old.board)
            own=points(b,i)+old.scores[0]-s.scores[0]-len(s.fresh)
            b[i]=s.board[i]
            other=points(b,j)+old.scores[1]-s.scores[1]
            if 0<=own<=4 and 0<=other<=4:
                costs.append(other)
        if costs:
            self.opponent_used=min(4,self.opponent_used+min(costs))

    def observe(self,s):
        if not s.ready or s.turn!=0:
            return s
        old=self.previous
        if old==s:
            return self.annotate(s)
        if old is not None:
            if any(c and c!=new and not (c=="X" and new) for c,new in zip(old.board,s.board)):
                self.__init__()
                return self.observe(s)
            before,after=old.hands[0],s.hands[0]
            # A play or a recovery just moves a card within the visible set.
            # A net disappearance proves at least that many discards.
            def seen(state):
                return Counter(c for c in state.board+state.hands[0]+state.hands[1] if c)
            removed=seen(old)-seen(s)
            if s.board!=old.board or s.hands[1]!=old.hands[1] or s.scores[1]!=old.scores[1]:
                self.track_round(old,s)
                self.fresh=()
            elif s.scores[0]<old.scores[0]:
                cost=old.scores[0]-s.scores[0]
                if 1<=cost<=4 and len(before)==len(after)==4:
                    self.used=min(4,self.used+cost)
                    candidates=[i for i in range(4) if i not in self.fresh and
                                before[:i]+before[i+1:]==after[:-1]]
                    if cost==1 and candidates:
                        # Includes replacing a card by another of the same rank.
                        removed[before[candidates[0]]]=1
                        indices={j-int(j>i) for i in candidates for j in self.fresh}
                        self.fresh=tuple(sorted(indices|{3}))
                    else:
                        # If order is ambiguous, exclude all possible new ranks.
                        added=Counter(after)-Counter(before)
                        self.fresh=tuple(i for i,c in enumerate(after)
                                         if i>=4-cost or c in added or c in [before[j] for j in self.fresh])
            elif before!=after or old.scores[0]!=s.scores[0]:
                self.fresh=()
            self.discards.update(removed)
            for c,n in seen(s).items():
                if n+self.discards[c]>4:
                    self.discards[c]=max(0,4-n)
        # A gap gives direct evidence even if capture began after the trade.
        # It is a lower bound on match usage, not a second score deduction.
        if s.fresh:
            self.fresh=tuple(sorted(set(self.fresh).union(s.fresh)))
            self.used=max(self.used,len(s.fresh))
        self.previous=s
        return self.annotate(s)

