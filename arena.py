"""Offline paired deals against the v1.3 live policy. Does not use game capture."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from random import Random
from time import perf_counter

from engine import CARDS, RANKS, DEFAULT, State, Action, choices, apply
from discard import TradeTracker, advise
from model import decide, remaining, NODES


def old(s, rules, rows):
    advice = advise(s,rows,rules)
    if advice.decision=="first":
        return advice.action
    return rows[0][0] if rows else Action("all")


def match(seed, seat, cap, cost=0, observe=False):
    rng = Random(seed)
    deck = list(CARDS)*4
    first = rng.choice(RANKS)
    deck.remove(first)
    rng.shuffle(deck)
    state = State(tuple(c if c==first else None for c in RANKS),
                  (tuple(deck[:4]),tuple(deck[4:8])))
    deck = deck[8:]
    rules = replace(DEFAULT,all_cost=cost)
    discarded = []
    tracker = TradeTracker()
    stats = Counter()
    while None in state.board:
        s = state
        rows = choices(s,rules)
        if s.turn==seat:
            bag = remaining(s,discarded)
            assert Counter(bag)==Counter(deck)
            if observe:
                # The live gate only accepts our turns. Mask all hidden history
                # and rotate seats so the actual tracker sees the bottom hand.
                raw = State(s.board,(s.hands[seat],s.hands[1-seat]),
                            (s.scores[seat],s.scores[1-seat]),0,fresh=s.fresh)
                observed = tracker.observe(raw)
                bag = remaining(observed,tracker.discards)
                r = decide(observed,rules,bag,cap)
            else:
                r = decide(s,rules,bag,cap,2000,rows=rows)
            if r is None:
                if len(deck)<4 and not rows:
                    return "unfinished",stats
                raise RuntimeError(s)
            a = r.move
            stats["decisions"]+=1
            stats["depth"]+=r.depth
            stats["exact"]+=r.exact
            stats["single"]+=a.kind=="trade"
        else:
            a = old(s,rules,rows)
            stats["old_single"]+=a.kind=="trade"
        if a.kind=="trade":
            discarded.append(s.hands[s.turn][a.index])
        if a.kind=="all":
            if s.scores[s.turn]<cost:
                return "unfinished",stats
            discarded.extend(s.hands[s.turn])
        n = 4 if a.kind=="all" else 0 if a.kind=="recover" or (a.kind=="play" and s.board.count(None)==1) else 1
        if len(deck)<n:
            return "unfinished",stats
        state = apply(s,a,tuple(deck[:n]),rules)
        deck = deck[n:]
    diff = state.scores[seat]-state.scores[1-seat]
    stats["margin"]+=diff
    return "win" if diff>0 else "loss" if diff<0 else "tie",stats


def run(args):
    start = perf_counter()
    stats = Counter()
    outcomes = [Counter(),Counter()]
    def pair(i):
        return [match(args.seed+i,p,args.nodes,args.cost,args.observe) for p in range(2)]
    print(vars(args))
    with ThreadPoolExecutor(args.workers) as workers:
        for i,results in enumerate(workers.map(pair,range(args.pairs))):
            for p,(result,metrics) in enumerate(results):
                outcomes[p][result]+=1
                stats.update(metrics)
            if (i+1)%50==0:
                print(i+1,outcomes,round(perf_counter()-start,2),flush=True)
    print(outcomes,stats,round(perf_counter()-start,2))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pairs",type=int,default=100)
    p.add_argument("--seed",type=int,default=71201)
    p.add_argument("--nodes",type=int,default=NODES)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--cost",type=int,default=0)
    p.add_argument("--observe",action="store_true")
    run(p.parse_args())
