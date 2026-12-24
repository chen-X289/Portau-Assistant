"""Cross-check native search with explicit ordered draws and Python rules."""
from collections import Counter
from dataclasses import replace
from itertools import permutations
from statistics import mean

import pytest

from discard import TradeTracker
from engine import RANKS, Action, State, Rules, apply, choices, examples, actions
from model import decide, remaining


def exhaustive(s,pool,rules):
    # Physical cards are distinct, so repeated ranks appear with their multiplicity.
    q={}
    for a in actions(s,rules):
        n=4 if a.kind=="all" else int(a.kind=="trade" or
            (a.kind=="play" and s.board.count(None)>1 and bool(pool)))
        if n>len(pool):
            continue
        values=[]
        for indices in permutations(range(len(pool)),n):
            new=apply(s,a,tuple(pool[i] for i in indices),rules)
            left=tuple(c for i,c in enumerate(pool) if i not in indices)
            if None not in new.board:
                m=new.scores[0]-new.scores[1]
                values.append(((m>0)-(m<0),m))
            else:
                nxt=exhaustive(new,left,rules)
                values.append((min if new.turn else max)(nxt.values()))
        q[a]=tuple(map(mean,zip(*values)))
    return q


def check(s,pool,rules):
    result=decide(s,rules,pool,millis=3000)
    assert result.exact
    brute=exhaustive(s,pool,rules)
    sign=-1 if s.turn else 1
    for a,pair in result.values.items():
        assert pair==pytest.approx(tuple(x*sign for x in brute[a]))
    optimum=(min if s.turn else max)(brute.values())
    assert brute[result.move]==pytest.approx(optimum)
    return result


@pytest.mark.parametrize("turn",[0,1])
@pytest.mark.parametrize("ends",[True,False])
def test_exact_play_and_recovery(turn,ends):
    s=State((None,"X")+RANKS[2:-1]+(None,),(("2","A","X"),("2","K","X")),(2,1),turn)
    check(s,("K","A","2"),Rules(all_cost=1,trade_limit=0,recover_ends=ends))


def test_hypergeometric_redeal():
    s=State((None,)+RANKS[1:-1]+(None,),(("2","3","4","5"),("A",)),(3,2))
    r=check(s,("K","K","X","X","9","9"),Rules(all_cost=1,trade_limit=0))
    assert r.move==Action("all")


def test_weighted_swap_and_full_trade():
    s=State(RANKS[:-1]+(None,),(("2","3","4","5"),("K",)),(3,2),used=(3,4))
    r=check(s,("K","K","7","8","8"),Rules(all_cost=1))
    assert r.move.kind=="trade"
    # On a miss, both the single swap and the subsequent redeal cost a point.
    assert r.values[r.move]==pytest.approx((-.2,-1))


def test_finished_wins_and_incomplete_states():
    s=examples()["A07"]
    assert decide(s).move==Action("play",0,12)
    assert decide(replace(s,board=RANKS)) is None
    assert decide(replace(s,turn=-1)) is None
    assert decide(State()) is None
    assert decide(s,cap=1) is None


def test_consecutive_same_rank_tracking_and_reset():
    s=examples()["B05"]
    tracker=TradeTracker()
    tracker.observe(s)
    s=apply(s,Action("trade",1),("10",))
    tracker.observe(s)
    tracker.observe(s)
    assert tracker.discards==Counter({"10":1})
    assert remaining(s,tracker.discards).count("10")==1
    tracker.observe(examples()["A01"])
    assert not tracker.discards and not tracker.used


def test_visible_recovery_and_opponent_trade():
    s=State(("X",)+RANKS[1:3]+(None,)*10,(("A","4","2","3"),("K","3","2","7")),(8,8))
    t=TradeTracker()
    t.observe(s)
    s=apply(s,Action("recover",0,0))
    s=apply(s,Action("play",0,12),("4",))
    t.observe(s)
    assert not t.discards
    s=apply(s,Action("play",0,3),("5",))
    s=apply(s,Action("trade",0),("J",))
    s=apply(s,Action("play",1,6),("8",))
    after=t.observe(replace(s,used=(0,0)))
    assert t.discards==Counter({"3":1})
    assert after.used==(0,1)


def test_real_gap_no_retrade_and_determinism():
    s=examples()["C01"]
    r=decide(s,millis=3000)
    assert r==decide(s,millis=3000)
    assert r.move==Action("trade",1)
    assert r.direct==Action("play",2,1)
    assert Action("trade",3) not in r.values


def test_dead_discard_does_not_reverse_b06():
    s=examples()["B06"]
    tracker=TradeTracker()
    tracker.observe(examples()["B05"])
    tracker.observe(s)
    assert tracker.discards==Counter({"7":1})
    for discarded in ((),tracker.discards):
        result=decide(s,pool=remaining(s,discarded),millis=3000)
        assert result.move==Action("play",0,12)
        assert Action("play",3,12) in result.values


def test_selected_row_overlay_and_undo(monkeypatch):
    from app import init,Window,QInputDialog
    import sources
    from types import SimpleNamespace
    app=init()
    w=Window()
    s=examples()["A03"]
    monkeypatch.setattr(sources,"active",lambda _:True)
    monkeypatch.setattr(w,"start_task",lambda job,reply:reply(job()))
    monkeypatch.setattr(sources,"sample",lambda _:SimpleNamespace(state=s))
    w.begin_live((1,1))
    w.timer.stop()
    w.tick()
    w.last_request=0
    w.tick()
    assert w.table.currentRow()>0
    assert w.rows[w.table.currentRow()][0]==w.analysis.direct==Action("play",3,4)
    assert "第 4 张 5" in w.overlay.text()
    w.load("B05")
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a:(a[3][1],True))
    monkeypatch.setattr(w,"pick_card",lambda _:"3")
    w.trade()
    assert w.discarded==("10",)
    assert w.analysis.move==Action("play",3,2)
    w.undo()
    assert w.discarded==() and w.state==examples()["B05"]
    w.close()
