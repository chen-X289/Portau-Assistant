import time
import pytest
from app import init, Window, QInputDialog
from engine import ROOT


@pytest.fixture(scope="module")
def ui():
    app=init()
    w=Window()
    yield app,w
    w.close()


def test_all_ids(ui):
    app,w=ui
    for k,s in w.data.items():
        w.load(k)
        app.processEvents()
        assert w.rows and w.state==s
        w.set_card(0,1,"?")
        assert not w.rows and not w.run.isEnabled()
        w.undo()
        assert w.state==s and w.run.isEnabled()
    w.step(1)
    assert w.state==w.data["A01"]


def test_compare_swap_undo(ui,monkeypatch):
    app,w=ui
    w.load("B06")
    w.table.selectRow(1)
    assert "回收" in w.detail.text()
    w.load("A03")
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a:(a[3][1],True))
    monkeypatch.setattr(w,"pick_card",lambda caption:"?")
    w.trade()
    assert not w.rows and w.state.scores==(8,6)
    w.set_card(0,3,"K")
    assert w.rows and w.state.fresh==(3,) and w.used.value()==1
    w.undo()
    w.undo()
    assert w.state==w.data["A03"]


def test_import_stale(ui,monkeypatch):
    app,w=ui
    monkeypatch.setattr(w,"show_image",lambda:None)
    w.import_path(ROOT/"evidence/A02.png")
    w.load("A01")
    time.sleep(.45)
    app.processEvents()
    assert w.state==w.data["A01"]
    w.import_path(ROOT/"evidence/B06.png")
    end=time.monotonic()+5
    while not w.preview and time.monotonic()<end:
        app.processEvents()
        time.sleep(.02)
    assert w.state==w.data["B06"]
    w.load("A07")
    w.play()
    assert w.state.scores==(28,25) and not w.run.isEnabled()

