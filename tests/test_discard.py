from dataclasses import replace
from types import SimpleNamespace
import pytest
from engine import frames,Action,apply,choices
from discard import advise,TradeTracker

F=frames()


def get(s,pool=()):
    return advise(s,choices(s),pool=pool)


def test_b05_threat():
    a=get(F["B05"])
    assert a.action==Action("trade",1) and a.decision=="first"
    assert "第 2 张 10" in a.line and "−1" in a.line
    assert "3 位" in a.detail and "净得 6" in a.detail and "净得 1" in a.detail


@pytest.mark.parametrize("key,index",[("A03",2),("A04",2),("A05",3)])
def test_optional_duplicate(key,index):
    s=F[key]
    a=get(s)
    assert a.action==Action("trade",index) and a.decision=="optional"
    assert "重复牌" in a.line and "净得 3" in a.detail
    assert a.action.index!=choices(s)[0][0].index


@pytest.mark.parametrize("key",["A01","A02","A06","A07","B06"])
def test_no_improvement_or_no_points(key):
    assert not get(F[key]).action


def test_no_play():
    s=replace(F["B05"], hands=(("10","9","7","2"),F["B05"].hands[1]))
    assert not choices(s)
    assert get(s).decision=="first"
    a=get(replace(s,used=(4,0)))
    assert "已用完" in a.line and "全换" in a.detail
    assert get(replace(s,scores=(0,0))).decision=="blocked"


def test_no_recovery_loss():
    s=replace(F["B05"],hands=(("K","4","5","10"),F["B05"].hands[1]))
    assert get(s).action==Action("trade",3)
    assert not get(replace(s,fresh=(3,))).action


def test_hypothetical_draws():
    assert get(F["A03"],("8","8","A")).decision=="first"
    assert not get(F["A03"],("8","2","2","2","2")).action


def test_tracker():
    tracker=TradeTracker()
    s=F["B05"]
    tracker.observe(s)
    for step in range(1,4):
        s=apply(s,Action("trade",1),("10",))
        raw=replace(s,used=(0,0),fresh=())
        tracked=tracker.observe(raw)
        assert tracker.observe(raw)==tracked
        assert tracked.used[0]==step and tracked.fresh==s.fresh
        a=get(tracked)
        assert a.action is None or a.action.index not in s.fresh
    assert tracker.observe(F["B06"]).fresh==()
    assert tracker.observe(F["A01"]).used[0]==0


def test_duplicate_same_draw_and_limit():
    tracker=TradeTracker()
    s=F["A03"]
    tracker.observe(s)
    tracker.used=3
    new=apply(s,Action("trade",2),("10",))
    result=tracker.observe(replace(new,used=(0,0),fresh=()))
    assert result.used==(4,0) and not get(result).action
    assert result.fresh==(3,)


def test_ui_overlay_after_trade(monkeypatch):
    from app import init,Window
    import sources
    app=init()
    w=Window()
    monkeypatch.setattr(sources,"active",lambda _:True)
    monkeypatch.setattr(w,"start_task",lambda job,reply:reply(job()))
    w.begin_live((9,9))
    w.timer.stop()
    def feed(state):
        monkeypatch.setattr(sources,"sample",lambda _:SimpleNamespace(state=state))
        w.last_request=0
        w.tick()
    s=F["B05"]
    feed(s)
    feed(s)
    assert "弃左起第 2 张 10" in w.overlay.text() and w.home.diagram.discard
    after=replace(apply(s,Action("trade",1),("3",)),used=(0,0),fresh=())
    feed(after)
    assert not w.overlay.isVisible()
    feed(after)
    assert "弃左起" not in w.overlay.text() and "第 4 张 3" in w.overlay.text()
    assert w.home.used.value()==1 and w.state.fresh==(3,)
    w.home.used.setValue(4)
    feed(after)
    feed(after)
    assert "已用完" in w.overlay.text()
    w.close()

