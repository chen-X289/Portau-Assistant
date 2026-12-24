import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QListWidget, QLineEdit, QPushButton
from app import init, Window
from types import SimpleNamespace
import sources


@pytest.fixture
def ui():
    app=init()
    w=Window()
    yield app,w
    w.close()


def test_first_run_and_return(ui):
    app,w=ui
    assert w.review_page.isHidden() and not w.home.isHidden()
    assert not w.rows and not w.timer.isActive()
    assert w.home.resume.isHidden()
    w.home.demo.click()
    assert w.state==w.data["A02"] and w.home.isHidden()
    w.set_card(0,0,"?")
    w.to_home.click()
    assert not w.home.resume.isHidden()
    w.home.resume.click()
    assert not w.state.ready
    w.undo()
    assert w.state==w.data["A02"]
    w.to_home.click()
    w.home.manual.click()
    assert not w.state.ready and not w.rows and w.frame.currentIndex()==-1


def test_window_selection(ui,monkeypatch):
    app,w=ui
    monkeypatch.setattr(sources,"windows",lambda:{"Reader   [1]":(1,10),"Replay   [2]":(2,20)})
    seen=[]
    def dialog():
        d=app.activeModalWidget()
        try:
            items=d.findChild(QListWidget)
            start=next(b for b in d.findChildren(QPushButton) if b.text()=="开始采集")
            seen.append(start.isEnabled())
            items.setCurrentRow(0)
            d.findChild(QLineEdit).setText("play")
            seen.append(start.isEnabled())
            items.setCurrentRow(1)
            start.click()
        finally:
            if d.isVisible():
                d.reject()
    QTimer.singleShot(60,dialog)
    w.home.start.click()
    assert seen==[False,False] and w.target==(2,20) and w.home.source.text()=="Replay"
    assert w.home.diagram.isHidden() and not w.freeze.isEnabled()
    w.home.pause.click()
    assert not w.live and not w.timer.isActive()
    w.home.pause.click()
    assert w.live and w.timer.isActive()
    w.home.stop.click()
    assert w.live is None and w.home.tools.isHidden() and w.state.turn==-1


def test_live_transition_and_freeze(ui,monkeypatch):
    app,w=ui
    monkeypatch.setattr(sources,"active",lambda target:True)
    r=SimpleNamespace(state=w.data["B06"])
    monkeypatch.setattr(sources,"sample",lambda target:r)
    monkeypatch.setattr(w,"start_task",lambda job,reply:reply(job()))
    monkeypatch.setattr(w,"show_image",lambda:None)
    w.begin_live((1,10))
    w.tick()
    assert w.home.diagram.isHidden() and not w.state.ready
    w.last_request=0
    w.tick()
    assert w.state==r.state and w.home.diagram.state==r.state
    assert not w.home.diagram.isHidden()
    w.pause_live()
    assert w.home.diagram.isHidden() and not w.overlay.isVisible()
    w.freeze.click()
    assert w.live is None and w.state==r.state and not w.review_page.isHidden()

