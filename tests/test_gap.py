"""Swapped-card detection, real C01 and synthetic arrangements."""
from dataclasses import replace

import pytest

from capture import Stability
from discard import TradeTracker, advise
from engine import ROOT, examples, actions, choices
from gap_cases import separated
from vision import cv, read, recognize


F=examples()


@pytest.mark.parametrize("width",[2560,1920,1600,1280])
def test_c01_full_frame(width):
    im=read(ROOT/"evidence/C01.png")
    im=cv.resize(im,(width,width*9//16),interpolation=cv.INTER_AREA)
    result=recognize(im)
    assert result.state==F["C01"]
    assert result.state.hands[0]==("A","6","2","9")
    boxes=result.boxes[13:17]
    assert boxes[0][0][0]<815 and boxes[3][0][0]>1510
    assert all(ok for rect,value,ok in boxes)
    s=TradeTracker().observe(result.state)
    assert s.fresh==(3,) and s.used[0]==1
    assert [a.index for a in actions(s) if a.kind=="trade"]==[0,1,2]
    assert advise(s,choices(s)).action.index==1


@pytest.mark.parametrize("count,gap,dy,mode",[(1,36,0,"center"),(2,80,12,"right"),
                                              (3,112,24,"center"),(1,145,-12,"left")])
def test_fan_variants(count,gap,dy,mode):
    for key in ("A02","A05","B05","B06"):
        im=read(ROOT/f"evidence/{key}.png")
        actual=recognize(separated(im,count,gap,dy,mode)).state
        assert actual==replace(F[key],used=(count,0),fresh=tuple(range(4-count,4)))


def test_new_group_no_double_count():
    tracker=TradeTracker()
    old=replace(F["C01"],scores=(12,15),fresh=(),used=(0,0),
                hands=(("A","6","2","10"),F["C01"].hands[1]))
    tracker.observe(old)
    after=tracker.observe(F["C01"])
    assert after.used==(1,0) and after.fresh==(3,)
    assert tracker.observe(F["C01"])==after
    two=replace(after,hands=(("A","2","9","7"),after.hands[1]),
                scores=(10,15),fresh=(2,3),used=(2,0))
    assert tracker.observe(two)==two
    assert tracker.observe(F["B06"]).fresh==()


def test_missing_last_card_blocks_stale_advice():
    im=read(ROOT/"evidence/C01.png")
    gate=Stability()
    assert not gate.feed(F["C01"])
    assert gate.feed(F["C01"])
    im[970:1400,1510:1830]=0
    damaged=recognize(im).state
    assert not damaged.ready and not gate.feed(damaged) and gate.confirmed is None
    assert not gate.feed(F["C01"]) and gate.feed(F["C01"])


def test_new_card_can_be_played():
    s=replace(F["C01"],hands=(("A","6","2","Q"),F["C01"].hands[1]))
    assert choices(s)[0][0].index==3
    assert choices(s)[0][1]==7
    assert all(a.kind!="trade" or a.index!=3 for a in actions(s))

