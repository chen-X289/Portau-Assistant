import sys
from dataclasses import replace
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon, QShortcut, QKeySequence, QColor
from PySide6.QtWidgets import (
    QApplication, QWidget, QFrame, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMenu, QCheckBox, QInputDialog, QMessageBox, QFileDialog,
    QFormLayout, QDialogButtonBox, QLineEdit, QSizePolicy, QScrollArea)
from engine import (ROOT, RANKS, CARDS, State, Rules, DEFAULT, examples, label, actions,
                    points, apply, choices, title, hint, Action)

CENTER = Qt.AlignmentFlag.AlignCenter


def add(layout, widget, stretch=0):
    layout.addWidget(widget, stretch)
    return widget


def text(layout, value="", name="note", stretch=0):
    w = QLabel(value)
    w.setObjectName(name)
    return add(layout, w, stretch)


def button(layout, name, fn, primary=False):
    b = QPushButton(name)
    b.clicked.connect(lambda: fn())
    b.setCursor(Qt.PointingHandCursor)
    if primary:
        b.setObjectName("primary")
    return add(layout, b)


def line(layout, gap=8):
    row = QHBoxLayout()
    row.setSpacing(gap)
    layout.addLayout(row)
    return row


def panel(layout, name="panel", stretch=0, pad=14):
    w = QFrame()
    w.setObjectName(name)
    v = QVBoxLayout(w)
    v.setContentsMargins(pad, pad, pad, pad)
    v.setSpacing(8)
    add(layout, w, stretch)
    return v


def spin(row, low, high, value=0):
    w = QSpinBox()
    w.setRange(low, high)
    w.setValue(value)
    w.setKeyboardTracking(False)
    return add(row, w)


def face(b, val, active=False):
    b.setText("?" if val=="?" else "小丑" if val=="X" else val or "空")
    b.setProperty("face", {"?":"unknown","X":"joker",None:"empty"}.get(val,"normal"))
    b.setProperty("highlight", active)
    b.style().unpolish(b)
    b.style().polish(b)


from sources import Sources
from model import decide, explain, remaining
from welcome import StartPage
from discard import advise


class Window(Sources,QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setAcceptDrops(True)
        self.setWindowTitle("波陶牌助手  ·  Portau 1.4")
        self.setMinimumWidth(790)
        self.data = examples()
        self.history = []
        self.discarded = ()
        self.rules = DEFAULT
        self.pool = ()
        self.busy = False
        self.preview = None
        self.live = None
        self.version = 0
        stack=QVBoxLayout(self)
        stack.setContentsMargins(0,0,0,0)
        self.home=add(stack,StartPage(self))
        self.review_page=add(stack,QWidget())
        main = QVBoxLayout(self.review_page)
        main.setContentsMargins(20, 14, 20, 14)
        main.setSpacing(11)
        head = line(main)
        self.to_home=button(head, "‹  首页", self.show_home)
        self.origin = text(head, "", "mint", 1)
        self.review = button(head,"识别框", self.show_image)
        button(head, "导入截图", self.import_file)
        self.monitor = button(head, "窗口采集", self.pick_window,True)
        self.freeze = self.home.freeze
        button(head, "模拟设置", self.settings)
        self.pin = QCheckBox("置顶")
        self.pin.toggled.connect(self.set_pin)
        add(head, self.pin)

        bar = line(main)
        text(bar, "示例牌局")
        self.prev = button(bar, "‹", lambda:self.step(-1))
        self.frame = add(bar, QComboBox())
        self.frame.addItems(list(self.data))
        self.frame.setMinimumWidth(94)
        self.frame.activated.connect(lambda _: self.load(self.frame.currentText()))
        self.nxt = button(bar, "›", lambda:self.step(1))
        button(bar, "手动录入", lambda:self.reset(State(), "手动输入"))
        self.undo_btn = button(bar, "撤销", self.undo)
        self.status = text(bar, "", "note", 1)
        self.status.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.turn = add(bar,QComboBox())
        self.turn.addItems(["回合待确认", "我方回合", "对方回合"])
        self.turn.activated.connect(lambda n:self.edit(replace(self.state,turn=n-1,fresh=())) if self.state.turn!=n-1 else None)

        hero = panel(main,"hero")
        top = line(hero)
        self.headline = text(top, "", "big", 1)
        self.gain = text(top,"","gain")
        self.predict = text(top, "", "section")
        self.detail = text(hero, "", "detail")
        self.detail.setWordWrap(True)
        self.basis=text(hero)

        editor = panel(main)
        hands = line(editor, 13)
        self.cards, self.scores = [], []
        for t, player in enumerate(["我方", "对方"]):
            if t:
                hands.addStretch()
            text(hands,player,"section")
            sc = spin(hands,-1,999)
            sc.setSpecialValueText("?")
            sc.setFixedWidth(84)
            sc.valueChanged.connect(lambda v,t=t:self.change_score(t,v))
            self.scores.append(sc)
            hand = []
            for i in range(4):
                b = button(hands,"?",lambda t=t,i=i:self.card_menu(t,i))
                b.setFixedSize(54,54)
                b.setProperty("card",True)
                hand.append(b)
            self.cards.append(hand)
        captions = line(editor)
        self.remaining = text(captions,"","mint")
        captions.addStretch()
        text(captions,"点击手牌或牌槽校正    ·    虚线为空位    ·    下方为放牌得分")
        slots = line(editor,7)
        self.slots = []
        self.values = []
        for i,r in enumerate(RANKS):
            col = QVBoxLayout()
            col.setSpacing(4)
            slots.addLayout(col,1)
            b = button(col,"",lambda i=i:self.card_menu(2,i))
            b.setProperty("card",True)
            b.setFixedHeight(55)
            b.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            self.slots.append(b)
            self.values.append(text(col))
            self.values[-1].setAlignment(CENTER)

        bottom = line(main,11)
        main.setStretch(main.count()-1,1)
        left = panel(bottom,stretch=3)
        h = line(left)
        self.count = text(h, "出牌比较","section",1)
        text(h,"按本步得分排序，点击一行查看结果")
        self.table = add(left,QTableWidget(0,5),1)
        tab = self.table
        tab.verticalHeader().hide()
        tab.setHorizontalHeaderLabels(["手牌","目标","得分","对方最高","可被回收"])
        tab.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tab.verticalHeader().setDefaultSectionSize(33)
        tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        tab.setSelectionMode(QAbstractItemView.SingleSelection)
        tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        tab.setShowGrid(False)
        tab.setMinimumHeight(106)
        tab.currentCellChanged.connect(lambda row,*_:self.select(row))
        right = panel(bottom,stretch=2)
        r = line(right)
        text(r,"要换牌吗？","section",1)
        text(r,"已单换 / 4")
        self.used = spin(r,0,4)
        self.used.setToolTip("当前行动方的已用单换次数，截图按可见新牌数估计下限，需手动核对")
        self.used.valueChanged.connect(self.change_used)
        scroll=add(right,QScrollArea(),1)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QWidget#analysisBody { background:#142130; }")
        body=QWidget()
        body.setObjectName("analysisBody")
        scroll.setWidget(body)
        self.analysis_scroll=scroll
        notes=QVBoxLayout(body)
        notes.setContentsMargins(0,0,4,0)
        notes.setSpacing(6)
        self.trade_line = text(notes,"","mint")
        self.trade_line.setWordWrap(True)
        self.trade_info = text(notes,"","detail")
        self.trade_info.setWordWrap(True)
        text(notes,"残局搜索","mint")
        self.deep = text(notes)
        self.deep.setWordWrap(True)
        notes.addStretch()
        opts = line(right)
        self.swap = button(opts,"单换 −1",self.trade)
        self.all_btn = button(opts,"全换",self.trade_all)
        self.run = button(opts,"模拟出牌",self.play,True)
        self.shortcuts = []
        for key,fn in [("Ctrl+Z",self.undo),("Ctrl+O",self.import_file),("PgDown",lambda:self.step(1)),("PgUp",lambda:self.step(-1))]:
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(fn)
            self.shortcuts.append(shortcut)
        self.setup_sources()
        self.state=State(turn=-1)
        self.rows=[]
        self.show_home()
        area=self.screen().availableGeometry()
        self.resize(min(960,area.width()-30),min(676,area.height()-65))

    def page(self,review):
        self.review_page.setVisible(review)
        self.home.setVisible(not review)
        if review and not self.isMaximized() and self.height()<752:
            self.resize(self.width(),min(752,self.screen().availableGeometry().height()-65))
        for key in self.shortcuts:
            key.setEnabled(review or (self.live is None and key.key()==QKeySequence("Ctrl+O")))

    def show_home(self):
        can_resume=not self.review_page.isHidden() and bool(self.origin.text()) and self.origin.text()!="读取截图…"
        self.version+=1
        self.stop_live()
        self.home.set_capture(False)
        self.home.resume.setVisible(can_resume)
        self.page(False)
        self.home.start.setFocus()

    def resume_review(self):
        self.page(True)

    def set_pin(self,flag):
        self.setWindowFlag(Qt.WindowStaysOnTopHint,flag)
        self.show()

    def step(self,d):
        names = list(self.data)
        i=self.frame.currentIndex()
        self.load(names[(i+d)%len(names) if i>=0 else (0 if d>0 else -1)])

    def load(self,k):
        self.frame.setCurrentText(k)
        self.reset(self.data[k], "示例  " + k)

    def reset(self,state,name,preview=None,discarded=()):
        self.stop_live()
        self.page(True)
        self.history.clear()
        self.discarded=discarded
        self.preview = preview
        self.origin.setText(name)
        if not name.startswith("示例"):
            self.frame.setCurrentIndex(-1)
        self.state = state
        self.render()

    def edit(self,state,removed=()):
        if self.busy or self.state==state:
            return
        if self.live is not None:
            self.origin.setText("手动校正")
        self.stop_live()
        self.history.append((self.state,self.discarded))
        self.discarded+=removed
        self.state = state
        self.render()

    def undo(self):
        if self.history:
            self.state,self.discarded=self.history.pop()
            self.render()

    def change_score(self,t,n):
        if not self.busy:
            vals=list(self.state.scores)
            vals[t]=n if n>=0 else None
            self.edit(replace(self.state,scores=tuple(vals)))

    def change_used(self,n):
        if not self.busy:
            vals=list(self.state.used)
            vals[max(0,self.state.turn)]=n
            self.edit(replace(self.state,used=tuple(vals)))

    def card_menu(self,t,i):
        b=self.slots[i] if t==2 else self.cards[t][i]
        m=QMenu(self)
        vals=(None,RANKS[i],"X","?") if t==2 else CARDS+("?",)
        mapping={m.addAction({None:"空位","X":"小丑","?":"未识别"}.get(c,c)):c for c in vals}
        selected=m.exec(b.mapToGlobal(b.rect().bottomLeft()))
        if selected in mapping:
            self.set_card(t,i,mapping[selected])
        m.deleteLater()

    def set_card(self,t,i,c):
        s=self.state
        if t==2:
            board=list(s.board)
            board[i]=c
            hands=tuple(h+("?",)*(4-len(h)) for h in s.hands) if None in board else s.hands
            self.edit(replace(s,board=tuple(board),hands=hands))
        else:
            hands=list(s.hands)
            hand=list(hands[t])
            hand[i]=c
            hands[t]=tuple(hand)
            self.edit(replace(s,hands=tuple(hands)))

    def render(self):
        self.busy=True
        self.version+=1
        s=self.state
        self.undo_btn.setEnabled(bool(self.history))
        self.review.setVisible(self.preview is not None and self.live is None)
        self.turn.setCurrentIndex(s.turn+1)
        self.used.setValue(s.used[max(0,s.turn)])
        for w,v in zip(self.scores,s.scores):
            w.setValue(-1 if v is None else v)
        locked="、".join(str(i+1) for i in s.fresh)
        self.remaining.setText(f"牌桌    {s.board.count(None)} 个空位"+
                               (f"    ·    第 {locked} 张是新牌，本回合不能再弃" if locked else ""))
        self.rows=choices(s,self.rules)
        self.count.setText(f"出牌比较   {len(self.rows)}")
        self.table.setRowCount(len(self.rows))
        self.table.horizontalHeaderItem(3).setText("我方最高" if s.turn==1 else "对方最高")
        for n,(a,g,r,takes,after) in enumerate(self.rows):
            row=[f"{a.index+1} · {label(s.hands[s.turn][a.index])}",
                 ("收 " if a.kind=="recover" else "")+RANKS[a.slot], f"+{g}",
                 f"+{r}" if after.turn!=s.turn and None in after.board else "—", " ".join(takes) or "—"]
            for j,value in enumerate(row):
                item=QTableWidgetItem(value)
                item.setTextAlignment(CENTER)
                if j==2:
                    item.setForeground(QColor("#79eec5"))
                self.table.setItem(n,j,item)
        index=self.search()
        if self.rows:
            self.table.setCurrentCell(index,0)
            self.table.scrollToItem(self.table.item(index,0))
        self.status.setText(("已修改   ·   " if self.history else "")+("按当前手牌计算" if s.ready else "请校正问号或回合"))
        opts=actions(s,self.rules)
        self.trades=[a for a in opts if a.kind=="trade"]
        self.swap.setEnabled(bool(self.trades))
        self.all_btn.setEnabled(Action("all") in opts)
        self.run.setEnabled(bool(self.rows))
        self.trade_line.setText(self.advice.line)
        self.trade_info.setText(self.advice.detail)
        self.trade_info.setVisible(bool(self.advice.detail))
        self.analysis_scroll.verticalScrollBar().setValue(0)
        self.swap.setToolTip(self.advice.line)
        self.busy=False
        self.select(index)

    def select(self,n):
        if self.busy:
            return
        s=self.state
        active=None
        self.basis.clear()
        self.gain.clear()
        self.predict.clear()
        if 0<=n<len(self.rows):
            row=self.rows[n]
            active,g,_,_,after=row
            self.headline.setText(("对方  " if s.turn else "")+title(s,active))
            self.detail.setText(hint(s,row,self.rules))
            if active.kind=="recover":
                basis="以同点数牌换回小丑，已占槽数保持不变。"
            else:
                i=active.slot
                left=next((j for j in range(i-1,-1,-1) if s.board[j]),None)
                right=next((j for j in range(i+1,13) if s.board[j]),None)
                if left is None or right is None:
                    basis="至少一侧没有已占槽，得 2 分。"
                else:
                    basis=f"最近已占槽为 {RANKS[left]} 和 {RANKS[right]}，左右各距 {i-left}、{right-i} 格，得 {g} 分。"
            self.basis.setText(basis)
            self.gain.setText(f"+{g}")
            self.predict.setText(f"预计  {after.scores[0]} ∶ {after.scores[1]}")
        elif not s.ready:
            self.headline.setText("暂停建议")
            self.detail.setText("点击问号填入手牌，再核对桌上已放的牌、双方分数和回合。填好后自动显示建议。")
        elif None not in s.board:
            self.headline.setText("牌桌已满")
            diff=s.scores[0]-s.scores[1]
            self.detail.setText(f"我方分差 {diff:+d}。" + ("平分处理待确认。" if not diff else ""))
        else:
            self.headline.setText("当前无牌可出")
            self.detail.setText(self.advice.line+"。"+self.advice.detail)
        for t,hand in enumerate(self.cards):
            for i,b in enumerate(hand):
                b.setVisible(i<len(s.hands[t]))
                if i>=len(s.hands[t]):
                    continue
                face(b,s.hands[t][i],bool(active and t==s.turn and i==active.index))
                b.setToolTip(f"左起第 {i+1} 张"+(" · 本回合新牌" if t==s.turn and i in s.fresh else ""))
        for i,(b,v) in enumerate(zip(self.slots,self.values)):
            c=s.board[i]
            face(b,c,bool(active and active.slot==i))
            b.setText(RANKS[i]+("  ✦" if c=="X" else "  ?" if c=="?" else ""))
            b.setToolTip(RANKS[i]+" 位 · "+(label(c) if c else "空位"))
            v.setText(("小丑" if c=="X" else "待核对" if c=="?" else "已放") if c else
                      f"+{points(s.board,i)}" if "?" not in s.board else "—")

    def pick_card(self,caption):
        vals=[label(c) for c in CARDS]+["未知，稍后校正"]
        v,ok=QInputDialog.getItem(self,caption,"选择实际抽到的牌，未知时暂停建议",vals,len(vals)-1,False)
        return (CARDS+("?",))[vals.index(v)] if ok else None

    def trade(self):
        items=[f"第 {a.index+1} 张   {label(self.state.hands[self.state.turn][a.index])}" for a in self.trades]
        selected=self.trades.index(self.advice.action) if self.advice.action else 0
        val,ok=QInputDialog.getItem(self,"单换 −1","选择要换出的手牌",items,selected,False)
        if ok:
            card=self.pick_card("换入手牌")
            if card:
                a=self.trades[items.index(val)]
                self.edit(apply(self.state,a,(card,),self.rules),(self.state.hands[self.state.turn][a.index],))

    def trade_all(self):
        cost,ok=QInputDialog.getInt(self,"全换并结束回合","输入假设费用，实际费用待确认",max(0,self.rules.all_cost),0,self.state.scores[self.state.turn])
        if ok:
            self.edit(apply(self.state,Action("all"),("?",)*4,replace(self.rules,all_cost=cost)),
                      self.state.hands[self.state.turn])

    def play(self):
        a=self.rows[self.table.currentRow()][0]
        draw=()
        if a.kind=="play" and self.state.board.count(None)>1:
            c=self.pick_card("模拟补牌")
            if c is None:
                return
            draw=(c,)
        new=apply(self.state,a,draw,self.rules)
        self.edit(new)

    def settings(self):
        d=QDialog(self)
        d.setWindowTitle("模拟规则")
        form=QFormLayout(d)
        end=QCheckBox("回收后结束本回合")
        end.setChecked(self.rules.recover_ends)
        form.addRow(end)
        cost=QSpinBox()
        cost.setRange(-1,99)
        cost.setSpecialValueText("未知，模拟时询问")
        cost.setValue(self.rules.all_cost)
        form.addRow("全换费用",cost)
        pool=QLineEdit(" ".join(self.pool))
        pool.setPlaceholderText("例如  A 5 5 Q K X")
        form.addRow("假设剩余牌池",pool)
        form.addRow(QLabel("用空格分隔，X 表示小丑。留空时按各点数和小丑各 4 张估算。\n"
                            "假设牌池仅供搜索，每次从输入值重新计算。\n"
                            "截图仅估计可见新牌数，已用次数需按实际校正。"))
        form.addRow(QLabel("回收得 0 分并取回小丑。单换扣 1 分，每局最多 4 次。"))
        btn=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        btn.accepted.connect(d.accept)
        btn.rejected.connect(d.reject)
        form.addRow(btn)
        while d.exec():
            items=tuple(pool.text().upper().split())
            if len(items)>100 or any(c not in CARDS for c in items):
                QMessageBox.warning(self,"牌池无效","请输入最多 100 张牌，点数为 A、2 至 10、J、Q、K 或 X。")
                continue
            self.pool=items
            self.rules=replace(self.rules,recover_ends=end.isChecked(),all_cost=cost.value())
            self.render()
            return

    def search(self):
        state,rules=self.state,self.rules
        manual=self.pool if self.live is None else ()
        self.analysis=None
        self.advice=advise(state,self.rows,rules,manual)
        if not state.ready or None not in state.board:
            self.deep.setText("待牌面确认" if not state.ready else "牌桌已满，推演结束。")
            return 0
        pool=manual or remaining(state,self.discarded)
        try:
            self.analysis=decide(state,rules,pool,rows=self.rows)
        except (OSError,AttributeError,ValueError):
            self.deep.setText("搜索组件不可用，已切回即时得分建议。")
            return 0
        if self.analysis is None:
            self.deep.setText("牌池不足或没有可推演的行动，已切回即时建议。")
            return 0
        self.advice,detail=explain(state,rules,self.rows,self.analysis,pool,bool(manual))
        self.deep.setText(detail)
        return next((i for i,row in enumerate(self.rows) if row[0]==self.analysis.direct),0)



def init():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet((ROOT/"assets/style.qss").read_text(encoding="utf-8-sig"))
    from PySide6.QtGui import QPixmap,QImage
    import cv2 as cv
    import numpy as np
    icon=cv.imdecode(np.fromfile(str(ROOT/"assets/portau.png"),np.uint8),cv.IMREAD_UNCHANGED)
    rgba=cv.cvtColor(icon,cv.COLOR_BGRA2RGBA)
    app.setWindowIcon(QIcon(QPixmap.fromImage(QImage(rgba.data,256,256,1024,QImage.Format_RGBA8888))))
    return app


def smoke(app,w,paths):
    from vision import recognize,read,database
    from pathlib import Path
    import traceback
    log=[]
    try:
        database()
        assert w.home.isVisible() and w.review_page.isHidden()
        w.home.demo.click()
        assert w.state==w.data["A02"]
        w.to_home.click()
        assert w.home.resume.isVisible()
        w.home.resume.click()
        assert w.review_page.isVisible()
        log.append("Start / example / resume OK")
        for k,s in w.data.items():
            w.load(k)
            app.processEvents()
            assert w.state==s and w.rows and w.table.rowCount()==len(w.rows)
            assert w.analysis and w.analysis.direct==w.rows[w.table.currentRow()][0]
            if k=="B05":
                assert w.advice.action==Action("trade",1) and "第 2 张 10" in w.trade_line.text()
            if k=="B06":
                assert w.advice.action is None
            if k=="C01":
                assert s.fresh==(3,) and all(a.index!=3 for a in w.trades)
            w.set_card(0,0,"?")
            assert not w.rows
            w.undo()
            assert w.state==s
            log.append(f"{k} native depth {w.analysis.depth} OK")
        w.load("A07")
        w.play()
        assert w.state.scores==(28,25) and not w.rows
        for path in paths:
            r=recognize(read(path))
            assert r.state==w.data[Path(path).stem]
            w.reset(r.state,"截图复盘",r)
            QTimer.singleShot(150,lambda:app.activeModalWidget().accept() if app.activeModalWidget() else None)
            w.show_image()
            log.append("PNG "+Path(path).stem+" OK")
        log.append("PASS")
        return 0
    except Exception:
        log.append(traceback.format_exc())
        return 1
    finally:
        Path("smoke-result.txt").write_text("\n".join(log),encoding="utf-8")
        w.close()


if __name__=="__main__":
    app=init()
    w=Window()
    w.show()
    if sys.argv[1:2]==["--smoke"]:
        sys.exit(smoke(app,w,sys.argv[2:]))
    if len(sys.argv)>1 and sys.argv[1].lower().endswith(".png"):
        w.import_path(sys.argv[1])
    sys.exit(app.exec())

