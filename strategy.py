"""Bounded adversarial search with an optional, user-specified draw pool."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import random
import time
from engine import DEFAULT, actions, apply, title, label


@dataclass(frozen=True)
class Plan:
    action: object
    margin: float
    depth: int
    nodes: int
    sampled: bool


def describe(s,a):
    if a.kind=="trade":
        return f"单换第 {a.index+1} 张 {label(s.hands[s.turn][a.index])}"
    if a.kind=="all":
        return "全换"
    return title(s,a)


def search(start,rules=DEFAULT,pool=(),depth=4,seed=17,seconds=.85,limit=5000,cancel=None):
    """Margin is always mine minus theirs. One ply is one action, including a trade.

    Empty pool freezes refills. Unknown all-trade costs are never treated as zero.
    Only completed iterative deepening levels are returned.
    """
    deadline=time.perf_counter()+seconds
    nodes=0
    sampled=False
    pool=tuple(sorted(pool))
    result=None

    def check():
        nonlocal nodes
        nodes+=1
        if nodes>limit or time.perf_counter()>deadline or (cancel and cancel()):
            raise TimeoutError

    def children(s,bag):
        seen=set()
        for a in actions(s,rules,trades=bool(bag)):
            if a.kind=="all" and (len(bag)<4 or rules.all_cost<0):
                continue
            key=(a.kind,a.slot,s.hands[s.turn][a.index],a.index in s.fresh)
            if key in seen:
                continue
            seen.add(key)
            yield a

    def outcomes(s,a,bag):
        nonlocal sampled
        draw=1 if bag else 0
        if a.kind=="recover" and not rules.recover_draw:
            draw=0
        if a.kind=="play" and s.board.count(None)==1:
            draw=0
        if a.kind=="all":
            draw=4
        if not draw:
            yield (),bag,1.
            return
        cnt=Counter(bag)
        if draw==1 and len(cnt)<=8:
            for c,n in cnt.items():
                k=bag.index(c)
                yield (c,),bag[:k]+bag[k+1:],n/len(bag)
        else:
            # Sample without replacement inside each branch. Same bag, same seed.
            sampled=True
            rng=random.Random(str((seed,bag,draw)))
            trials=8
            for _ in range(trials):
                items=list(bag)
                cards=tuple(items.pop(rng.randrange(len(items))) for _ in range(draw))
                yield cards,tuple(items),1/trials

    @lru_cache(maxsize=6000)
    def solve(s,bag,d):
        check()
        best=None
        if d and None in s.board:
            for a in children(s,bag):
                score=0.
                for draw,rest,weight in outcomes(s,a,bag):
                    child=apply(s,a,draw,rules)
                    score+=weight*solve(child,rest,d-1)[0]
                if best is None or (score>best[0] if s.turn==0 else score<best[0]):
                    best=(score,a)
        return best if best is not None else (s.scores[0]-s.scores[1],None)

    if not start.ready:
        return None
    try:
        for d in range(1,depth+1):
            v,a=solve(start,pool,d)
            if a is None:
                break
            result=Plan(a,v,d,nodes,sampled)
    except TimeoutError:
        pass
    finally:
        solve.cache_clear()
    return result


def summary(s,rules,pool,cancel=None):
    if not s.ready or None not in s.board:
        return ""
    if s.board.count(None)>5:
        return "剩余 5 个空位以内自动推演。当前仅比较即时得分与可见回击。"
    plan=search(s,rules,pool,cancel=cancel)
    if not plan:
        return "当前假设下没有可继续推演的动作。"
    assumption=("假设牌池抽样" if plan.sampled else "假设牌池加权") if pool else "不补牌、不换牌"
    return (f"推演至多 {plan.depth} 步 · {assumption}\n{describe(s,plan.action)}\n"
            f"截点我方分差 {plan.margin:+.1f}。无可模拟动作即停，不代表最终胜负。")

