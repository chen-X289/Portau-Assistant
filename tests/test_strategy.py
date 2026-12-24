from strategy import *
from engine import frames, Action, Rules, CARDS, State, RANKS
from dataclasses import replace


def brute(s,d):
    after=[apply(s,a) for a in actions(s,trades=False)] if d else []
    if not after:
        return s.scores[0]-s.scores[1]
    return (max if s.turn==0 else min)(brute(r,d-1) for r in after)


def test_exhaustive():
    for k in ["A06","A07","B05","B06"]:
        for t in [0,1]:
            s=replace(frames()[k],turn=t)
            if actions(s,trades=False):
                p=search(s)
                assert p.depth==4
                assert p.margin==brute(s,4)


def test_seed():
    s=frames()["B06"]
    a=search(s,pool=CARDS,seed=3,depth=2,limit=6000,seconds=4)
    assert a.sampled and a==search(s,pool=CARDS,seed=3,depth=2,limit=6000,seconds=4)


def test_draw_cost_and_chance():
    s=State(RANKS[:-1]+(None,),(("2",),("3",)),(2,0))
    p=search(s,pool=("K","K","4"),depth=2)
    assert p.action==Action("trade",0)
    assert abs(p.margin-(1+2*2/3))<1e-6
    assert search(s) is None
    assert search(s,Rules(all_cost=0),pool=("K",)*4,depth=1).action==Action("all")

