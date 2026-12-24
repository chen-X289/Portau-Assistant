from dataclasses import replace
import pytest
from engine import *

F = frames()


def test_replay():
    assert list(F) == [x + f"{i:02}" for x,n in [("A",7),("B",6)] for i in range(1,n+1)]
    assert all(s.ready and choices(s) and len(s.hands[0])==len(s.hands[1])==4 for s in F.values())


def test_a01():
    assert apply(F["A01"],Action("play",0,1)).scores == (2,0)


def test_a02():
    s=apply(F["A02"], Action("play",2,6))
    assert s.board[6]=="X" and s.scores==(9,2)


def test_a03_duplicate_and_nearest():
    s=apply(F["A03"],Action("trade",1),("K",))
    assert s.hands[0]==("K","10","5","K") and s.scores==(8,6)
    assert Action("trade",3) not in actions(s)
    assert apply(s,Action("play",2,4)).scores==(12,6)


def test_a04():
    assert sorted((a.index,v) for a,v,*_ in choices(F["A04"])) == [(0,2),(1,4),(2,2),(3,4)]


def test_a06_a07():
    assert apply(F["A06"],Action("play",0,9)).scores==(26,19)
    s=apply(F["A07"],Action("play",0,12))
    assert s.scores==(28,25) and not actions(s)


def test_b02():
    s=replace(F["B02"], turn=1)
    a=Action("recover",3,8)
    result=apply(s,a)
    assert result.hands[1]==("10","7","X","X") and result.scores==(7,4)
    assert result.board[8]=="9" and result.turn==0 and result.board.count(None)==s.board.count(None)
    assert apply(s,a,("2",),Rules(recover_draw=True,recover_ends=False)).turn==1


def test_b06():
    s=F["B06"]
    rows=choices(s)
    assert {(a.index,a.slot,v) for a,v,*_ in rows}=={(0,12,2),(3,0,2),(3,11,2),(3,12,2)}
    assert rows[0][0].index==0
    after=rows[0][-1]
    assert after.scores==(18,21) and points(after.board,11)==7
    assert not actions(after,trades=False) and Action("all") in actions(after)
    assert Action("recover",1,12) in actions(apply(s,Action("play",3,12)))
    with pytest.raises(ValueError): apply(after,Action("all"),("2",)*4)
    assert apply(after,Action("all"),("2",)*4,Rules(all_cost=1)).scores==(18,20)


@pytest.mark.parametrize("fid,a",[
    ("A01",Action("trade",0)),("A01",Action("play",0,3)),("A02",Action("play",2,0)),
    ("B02",Action("play",3,8)),("A02",Action("play",-1,2)),("A01",Action("all")),
    ("A04",Action("recover",2,7)),("A02",Action("play",2,13))])
def test_invalid(fid,a):
    with pytest.raises(ValueError): apply(F[fid],a)


def test_limits_and_uncertainty():
    s=F["A03"]
    for _ in range(4):
        s=apply(s,Action("trade",0),("2",))
    assert s.used==(4,0) and not any(a.kind=="trade" for a in actions(s))
    assert not actions(replace(s,turn=-1))
    assert not choices(apply(F["A03"],Action("trade",1),("?",)))
    assert not actions(replace(s,board=("?",)+s.board[1:]))
    assert points(F["B01"].board,0)==points(F["A01"].board,12)==2

