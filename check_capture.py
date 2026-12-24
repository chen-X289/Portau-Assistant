"""Run with a desktop. A temporary local replay window closes automatically."""
import os
import subprocess
import sys
from time import monotonic
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt, QTimer
from engine import ROOT, examples
from capture import windows, active, grab, recognize
FIRST="B05" if "--trade" in sys.argv else "A02"
SECOND="C01" if "--gap" in sys.argv else "B06"


def fixture():
    app=QApplication([])
    view=QLabel()
    view.setWindowTitle("Portau QA local replay")
    view.setFixedSize(1024,576)
    view.setScaledContents(True)
    def show(k):
        view.setPixmap(QPixmap(str(ROOT/f"evidence/{k}.png")))
    show(FIRST)
    view.show()
    view.raise_()
    view.activateWindow()
    QTimer.singleShot(2100,lambda:show(SECOND))
    QTimer.singleShot(4300,view.close)
    QTimer.singleShot(4700,app.quit)
    sys.exit(app.exec())


def test_native():
    from app import Window,init
    if "--simulate-focus" in sys.argv:
        import capture
        # Test only. Resolve the foreground exclusively to our own fixture.
        capture.foreground=lambda: next((t[0] for name,t in windows().items()
                                         if name.startswith("Portau QA local replay   [")),0)
        print("Simulated foreground, real PrintWindow")
    app=init()
    w=Window()
    s=examples()
    st=monotonic()
    proc=subprocess.Popen([sys.executable,__file__,"--fixture"]+
                          [opt for opt in ("--trade","--gap") if opt in sys.argv])
    seen=set()
    elapsed=[]
    last=0
    until=st+8
    while monotonic()<until:
        app.processEvents()
        if w.target is None:
            for name,target in windows().items():
                if name.startswith("Portau QA local replay   ["):
                    print("fixture",target,active(target))
                    w.begin_live(target)
        if w.last_request and last!=w.last_request:
            last=w.last_request
            elapsed.append(last)
        if w.state in (s[FIRST],s[SECOND]) and w.overlay.isVisible():
            key=FIRST if w.state==s[FIRST] else SECOND
            if key not in seen:
                print(key,round(monotonic()-st,3))
                seen.add(key)
                if key=="B05":
                    assert "弃左起第 2 张 10" in w.overlay.text()
                if key=="B06":
                    assert "弃左起" not in w.overlay.text()
                if key=="C01":
                    assert "第 3 张 2" in w.overlay.text() and "弃左起第 2 张 6" in w.overlay.text()
                    assert "第 4 张 9" not in w.overlay.text()
                    assert w.home.used.value()==1 and w.state.fresh==(3,)
                if key==FIRST:
                    w.pause_live()
                    assert not w.overlay.isVisible() and not w.state.ready
                    w.pause_live()
        if proc.poll() is not None and w.target and not w.state.ready:
            break
        import time
        time.sleep(.01)
    if len(elapsed)>1:
        print("starts/s",round((len(elapsed)-1)/(elapsed[-1]-elapsed[0]),2), "count",len(elapsed))
    print(w.status.text(),w.detail.text())
    assert not w.overlay.isVisible() and not w.state.ready and seen=={FIRST,SECOND}
    w.close()
    proc.wait(timeout=6)
    print("Native window / capture / stable transition / pause-resume / focus loss OK")


if __name__=="__main__":
    fixture() if "--fixture" in sys.argv else test_native()

