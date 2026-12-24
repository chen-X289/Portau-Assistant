"""Bounded two-player search adapter. Only public observations enter the model."""
import ctypes as ct
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from engine import CARDS, RANKS, ROOT, Action, DEFAULT, actions, choices, label, points, title
from discard import Advice, advise

NODES = 360000
TIME_MS = 160
KINDS = ("play", "recover", "trade", "all")


def visible(s):
    return Counter(c for c in s.board + s.hands[0] + s.hands[1] if c in CARDS)


def remaining(s, discarded=()):
    known = visible(s) + Counter(discarded)
    return tuple(c for c in CARDS for _ in range(4-known[c]))


@lru_cache(None)
def kernel():
    lib = ct.CDLL(str(ROOT / "assets" / "solver.dll"))
    fn = lib.analyse
    fn.argtypes = [ct.POINTER(ct.c_int), ct.c_int, ct.c_int, ct.c_int, ct.POINTER(ct.c_double)]
    fn.restype = ct.c_int
    return fn


@dataclass(frozen=True)
class Result:
    move: Action
    direct: object
    depth: int
    nodes: int
    exact: bool
    samples: int
    values: dict


def decide(s, rules=DEFAULT, pool=None, cap=NODES, millis=TIME_MS, seed=17, rows=None):
    if not s.ready or None not in s.board or max(map(len,s.hands))>4 or rules.recover_draw:
        return None
    if pool is None:
        pool = remaining(s)
    counts = Counter(pool)
    if len(pool)>100 or counts.keys()-set(CARDS):
        raise ValueError("牌池无效")
    mask = sum(1<<i for i,c in enumerate(s.board) if c)
    wild = sum(1<<i for i,c in enumerate(s.board) if c=="X")
    fresh = sum(1<<i for i in set(s.fresh) if 0<=i<len(s.hands[s.turn]))
    data = [mask,wild,*s.scores,s.turn,*s.used,fresh,*map(len,s.hands)]
    for hand in s.hands:
        data.extend(CARDS.index(c) for c in hand)
        data.extend([0]*(4-len(hand)))
    data.extend(counts[c] for c in CARDS)
    data.extend([rules.trade_limit,max(0,rules.all_cost),rules.recover_points,
                 int(rules.recover_ends),int(rules.allow_debt)])
    buf = (ct.c_double*(4+5*24))()
    n = kernel()((ct.c_int*37)(*data),max(1,cap),max(1,millis),seed,buf)
    if n<=0:
        return None
    legal = actions(s,rules)
    if rows is None:
        rows = choices(s,rules)
    priority = [r[0] for r in rows]+[a for a in legal if a.kind in ("all","trade")]
    sign = 1 if s.turn==0 else -1
    values = {}
    for i in range(n):
        k,j,x,v,m = buf[4+i*5:9+i*5]
        a = Action(KINDS[int(k)],int(j),int(x))
        if a not in legal:
            raise ValueError("搜索返回了非法行动")
        values[a] = (sign*v,sign*m)
    def rank(a):
        v,m = values[a]
        return round(v,9),round(m,9),-priority.index(a)
    direct = max((a for a in values if a.kind in ("play","recover")),key=rank,default=None)
    best = max(values,key=rank)
    # A swap consumes one search ply without passing the turn. In a truncated
    # tree a small apparent advantage can just be a reply beyond the horizon.
    if not buf[2] and direct and best.kind=="trade":
        if values[best][0]-values[direct][0] < .05:
            best = direct
        else:
            # Preserve live ranks when a dead discard scores almost as well.
            playable={r[0].index for r in rows}
            dead=[a for a in values if a.kind=="trade" and a.index not in playable]
            if dead:
                alternative=max(dead,key=rank)
                if values[best][0]-values[alternative][0]<.04:
                    best=alternative
    return Result(best,direct,int(buf[0]),int(buf[1]),bool(buf[2]),int(buf[3]),values)


def explain(s, rules, rows, result, pool, manual=False):
    a = result.move
    hand = s.hands[s.turn]
    desc = "指定" if manual else "估计"
    mode = "穷举至终局" if result.exact else f"推演 {result.depth} 步"
    if a.kind=="all":
        cost = "暂按免费估算" if rules.all_cost<0 else f"扣 {rules.all_cost} 分"
        advice = Advice("blocked","建议全换并结束回合","无牌可出，全换"+cost)
        name = "全换"
    elif a.kind=="trade":
        i = a.index
        name = f"弃左起第 {i+1} 张 {label(hand[i])}"
        gains = {c:points(s.board,j) for j,c in enumerate(RANKS) if s.board[j] is None}
        gains["X"] = max(gains.values())
        base = rows[0][1] if rows else 0
        better = sum(gains.get(c,0)-1>base for c in pool)
        line = f"建议先单换  ·  {name}（−1 分）"
        detail = f"{desc}牌池中 {better}/{len(pool)} 张可提高本步净分，换后重算"
        if not better:
            detail = "为后续回合留牌，本步净分不会提高，换后重算"
        advice = Advice("first",line,detail,a)
    else:
        name = title(s,a)
        advice = advise(s,rows,rules)
        if advice.action:
            advice = Advice("skip","建议直接出牌，保留单换机会")
    deep = f"{desc}牌池 {len(pool)} 张 · {mode} · {name}"
    if rules.all_cost<0:
        deep += " · 全换按 0 分估算"
    return advice,deep

