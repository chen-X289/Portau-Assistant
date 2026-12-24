import threading
import queue
from html import escape
from time import monotonic
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QPen, QFont
from PySide6.QtWidgets import (QFileDialog, QMessageBox, QInputDialog, QApplication,
                               QLabel, QDialog, QVBoxLayout, QHBoxLayout, QPushButton)
from vision import read, recognize, cv
from capture import Stability, windows, active, sample
from engine import State, label
from welcome import select_target
from discard import TradeTracker


class Async:
    """Deliver results only on the GUI thread. Workers never access Qt widgets."""
    def setup_async(self):
        self.messages=queue.SimpleQueue()
        self.dispatch=QTimer(self)
        self.dispatch.timeout.connect(self.deliver)
        self.dispatch.start(20)

    def start_task(self,job,reply):
        q=self.messages
        def worker():
            try:
                result=job()
            except Exception as exc:
                result=exc
            q.put((reply,result))
        threading.Thread(target=worker,daemon=True).start()

    def deliver(self):
        while not self.messages.empty():
            fn,value=self.messages.get()
            fn(value)


class Sources(Async):
    def setup_sources(self):
        self.setup_async()
        self.tracker=TradeTracker()
        self.home.used.valueChanged.connect(self.adjust_trades)
        self.target=None
        self.epoch=0
        self.gate=Stability()
        self.timer=QTimer(self)
        self.timer.setInterval(45)
        self.timer.timeout.connect(self.tick)
        self.overlay=QLabel(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|
                           Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.overlay.setAttribute(Qt.WA_ShowWithoutActivating)
        self.overlay.setStyleSheet("color:#b2ffe4;background:#0c282e;border:1px solid #56dbbb;"
                                   "border-radius:9px;font: bold 16px 'Microsoft YaHei UI';padding:12px")
        self.overlay.setWindowOpacity(.94)
        self.scan_busy=False
        self.last_request=0
        self.last_ok=0

    def stop_live(self):
        self.epoch+=1
        self.timer.stop()
        self.overlay.hide()
        self.gate.clear()
        self.live=None
        self.target=None

    def dragEnterEvent(self,event):
        urls=event.mimeData().urls()
        if len(urls)==1 and urls[0].toLocalFile().lower().endswith(".png"):
            event.acceptProposedAction()

    def dropEvent(self,event):
        self.import_path(event.mimeData().urls()[0].toLocalFile())
        event.acceptProposedAction()

    def import_file(self):
        if self.live:
            self.pause_live()
        path,_=QFileDialog.getOpenFileName(self,"导入对局截图","","PNG (*.png)")
        if path:
            self.import_path(path)

    def import_path(self,path):
        self.reset(State(turn=-1),"读取截图…")
        self.status.setText("正在识别 "+Path(path).name[:20])
        self.headline.setText("识别中")
        token=self.version
        def finish(r):
            if token!=self.version:
                return
            if isinstance(r,Exception):
                self.origin.setText("导入失败")
                self.detail.setText(str(r)[:85]+"。可重新导入或手动填写。")
                return
            self.reset(r.state,"截图复盘",r)
            self.show_image()
        self.start_task(lambda:recognize(read(path)),finish)

    def show_image(self):
        if self.preview is None:
            return
        d=QDialog(self)
        d.setWindowTitle("识别结果  ·  框内为原始识别值")
        lay=QVBoxLayout(d)
        rgb=cv.cvtColor(self.preview.image,cv.COLOR_BGR2RGB)
        pix=QPixmap.fromImage(QImage(rgb.data,2560,1440,2560*3,QImage.Format_RGB888))
        p=QPainter(pix)
        p.setFont(QFont("Segoe UI",18,QFont.Bold))
        for (x,y,w,h),val,ok in self.preview.boxes:
            color=QColor("#52f7ce" if ok else "#ffab5a")
            p.setPen(QPen(color,4))
            p.drawRect(x,y,w,h)
            p.fillRect(x-2,y-48,76,48,color)
            p.setPen(QColor("#0a2531"))
            p.drawText(x-2,y-48,76,48,Qt.AlignCenter,val)
        p.end()
        size=self.screen().availableGeometry().size()
        photo=QLabel()
        photo.setPixmap(pix.scaled(int(size.width()*.85),int(size.height()*.75),Qt.KeepAspectRatio,Qt.SmoothTransformation))
        lay.addWidget(photo)
        bottom=QHBoxLayout()
        lay.addLayout(bottom)
        bottom.addWidget(QLabel("X 为小丑，− 为空槽。橙色问号需核对。返回后可点击对应牌位、分数或回合校正。"),1)
        b=QPushButton("返回校正")
        b.clicked.connect(d.accept)
        bottom.addWidget(b)
        d.exec()
        d.deleteLater()

    def pick_window(self):
        if self.live is not None:
            self.preview=None
            self.state=State(turn=-1)
            self.rows=[]
            self.show_home()
            return
        selected=select_target(self,windows)
        if selected:
            self.begin_live(*selected)

    def begin_live(self,target,name=""):
        self.stop_live()
        self.version+=1
        self.state=State(turn=-1)
        self.rows=[]
        self.history.clear()
        self.discarded=()
        self.preview=None
        self.target=target
        self.live=True
        self.tracker=TradeTracker()
        self.home.used.setValue(0)
        self.home.set_capture(True,name)
        self.page(False)
        self.invalidate("等待所选窗口回到前台")
        self.timer.start()

    def adjust_trades(self,n):
        self.tracker.used=n
        if self.live is not None:
            self.invalidate("等待所选窗口回到前台" if self.live else "已暂停")

    def pause_live(self):
        self.epoch+=1
        self.live=not self.live
        self.invalidate("等待所选窗口回到前台" if self.live else "已暂停")
        if self.live:
            self.timer.start()
        else:
            self.timer.stop()

    def freeze_last(self):
        if self.preview is not None:
            self.reset(self.tracker.annotate(self.preview.state),"定格复盘",self.preview,
                       tuple(self.tracker.discards.elements()))
            self.show_image()

    def invalidate(self,why,clear=True):
        if clear:
            self.gate.clear()
        self.overlay.hide()
        if self.state.turn!=-1:
            self.state=State(turn=-1)
            self.render()
        self.origin.setText("窗口采集" if self.live else "已暂停")
        self.status.setText(why)
        self.home.update_capture(why)
        self.detail.setText(why+"。可定格最近一帧进行离线校正。")

    def tick(self):
        if not self.live:
            return
        if not active(self.target):
            if self.gate.previous is not None or self.scan_busy:
                self.epoch+=1
            self.invalidate("等待所选窗口回到前台")
            return
        now=monotonic()
        if self.gate.confirmed and now-self.last_ok>.5:
            self.invalidate("采集超时")
        if self.scan_busy or now-self.last_request<.12:
            return
        self.scan_busy=True
        self.last_request=now
        target,epoch=self.target,self.epoch
        def finish(r):
            self.scan_busy=False
            if self.epoch!=epoch or not self.live or not active(target):
                return
            if isinstance(r,Exception):
                self.invalidate(str(r)[:34])
                return
            self.preview=r
            self.freeze.setEnabled(True)
            if not self.gate.feed(r.state):
                self.invalidate("等待稳定的我方回合" if r.state.ready else "回合或牌面待确认",False)
                return
            self.last_ok=monotonic()
            current=self.tracker.observe(r.state)
            if self.state==current:
                return
            self.home.used.blockSignals(True)
            self.home.used.setValue(current.used[0])
            self.home.used.blockSignals(False)
            self.state=current
            self.discarded=tuple(self.tracker.discards.elements())
            self.origin.setText("窗口采集")
            self.render()
            if not active(target) or monotonic()-self.last_ok>.5:
                self.invalidate("等待稳定的我方回合")
                return
            self.status.setText("连续两帧一致")
            play="   ".join(x for x in (self.headline.text(),self.gain.text(),self.predict.text()) if x)
            advice=self.advice
            if advice.decision=="first":
                self.home.show_move(current,(advice.action,-1))
            else:
                self.home.show_move(current,self.rows[self.table.currentRow()] if self.rows else None)
            self.home.update_capture("",advice.line+"\n"+advice.detail if advice.action or not self.rows else play)
            content=advice.overlay(play if self.rows or None not in current.board else "",self.detail.text())
            if advice.action:
                content="<br>".join(f'<span style="color:#ffd18a">{escape(line)}</span>'
                                   if line==advice.line else escape(line) for line in content.splitlines())
            self.overlay.setText(content)
            self.overlay.adjustSize()
            screen=self.screen().availableGeometry()
            self.overlay.move(screen.center().x()-self.overlay.width()//2,screen.top()+12)
            self.overlay.show()
        self.start_task(lambda:sample(target),finish)

    def closeEvent(self,event):
        self.stop_live()
        self.overlay.close()
        super().closeEvent(event)

