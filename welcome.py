"""Start and capture pages. Keep editing and simulation controls in the review view."""
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QPainterPath
from PySide6.QtWidgets import (QWidget, QLabel, QFrame, QVBoxLayout, QHBoxLayout,
    QPushButton, QSizePolicy, QDialog, QListWidget, QListWidgetItem, QLineEdit, QSpinBox)

from engine import choices, RANKS, label, State


def row(parent, gap=12):
    r=QHBoxLayout()
    r.setSpacing(gap)
    parent.addLayout(r)
    return r


def caption(layout, value, style="note", wrap=False):
    widget=QLabel(value)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    layout.addWidget(widget)
    return widget


def action(layout, value, slot, style=""):
    b=QPushButton(value)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda:slot())
    layout.addWidget(b)
    return b


class MoveDiagram(QWidget):
    """Render a single real example, including hand order and target slot."""
    def __init__(self, state):
        super().__init__()
        self.set_move(state,choices(state)[0])
        self.setMinimumSize(304,166)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
    def set_move(self,state,option):
        self.state=state
        self.move,self.gain=option[:2]
        self.discard=self.move.kind=="trade"
        self.setAccessibleName(f"弃左起第 {self.move.index+1} 张，扣 1 分。" if self.discard else
                               f"左起第 {self.move.index+1} 张放到 {RANKS[self.move.slot]} 位，得 {self.gain} 分。")
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        unit=min(self.width()/374,self.height()/184)
        p.translate((self.width()-374*unit)/2,(self.height()-184*unit)/2)
        p.scale(unit,unit)
        accent="#ffd18a" if self.discard else "#70ebc7"
        def txt(x,y,w,h,value,color,size,weight=QFont.DemiBold):
            font=QFont("Microsoft YaHei UI")
            font.setPixelSize(size)
            font.setWeight(weight)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(QRectF(x,y,w,h),Qt.AlignCenter,value)
        for i,c in enumerate(self.state.hands[0]):
            highlight=i==self.move.index
            x=6+52*i
            y=36 if highlight else 49
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(accent if highlight else "#d6e5ed"))
            p.drawRoundedRect(QRectF(x,y,45,67),7,7)
            txt(x,y,45,67,label(c),"#103b39" if highlight else "#17344b",16 if c=="X" else 19)
            txt(x,119,45,20,str(i+1),accent if highlight else "#92adbf",13)
        p.setPen(QPen(QColor(accent),2.4,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        origin=29+52*self.move.index
        route=QPainterPath(QPointF(origin,29))
        route.cubicTo(origin+6,-3,245,-4,254,50)
        route.lineTo(260,76)
        route.lineTo(251,68)
        route.moveTo(260,76)
        route.lineTo(265,65)
        p.setBrush(Qt.NoBrush)
        p.drawPath(route)
        p.setPen(QPen(QColor(accent),1.7,Qt.DashLine))
        p.setBrush(QColor("#4b3926" if self.discard else "#164b47"))
        p.drawRoundedRect(QRectF(286,41,61,79),9,9)
        txt(286,41,61,79,"换" if self.discard else RANKS[self.move.slot],accent,26)
        txt(282,123,70,24,f"{self.gain:+d} 分",accent,15)
        txt(0,151,213,26,"手牌从左往右数","#a8c4d0",13,QFont.Normal)
        txt(274,151,84,26,"换牌区" if self.discard else "目标牌槽","#a8c4d0",13,QFont.Normal)
        p.end()


class Option(QPushButton):
    def __init__(self, heading, detail, fn):
        super().__init__()
        self.setObjectName("option")
        self.setAccessibleName(heading)
        self.setAccessibleDescription(detail)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        col=QVBoxLayout(self)
        col.setContentsMargins(18,16,18,16)
        col.setSpacing(7)
        head=row(col)
        caption(head,heading,"section")
        head.addStretch()
        caption(head,"›","arrow")
        caption(col,detail,"note",True)
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.clicked.connect(lambda:fn())


class StartPage(QWidget):
    def __init__(self, window):
        super().__init__()
        layout=QVBoxLayout(self)
        layout.setContentsMargins(32,20,32,22)
        layout.setSpacing(12)
        brand=row(layout)
        mark=caption(brand,"")
        mark.setPixmap(window.windowIcon().pixmap(36,36))
        caption(brand,"波陶牌助手","brand")
        brand.addStretch()
        self.resume=action(brand,"继续上次复盘",window.resume_review)
        self.resume.hide()
        self.status=caption(brand,"当前未采集")
        layout.addStretch(1)
        hero=QFrame()
        hero.setObjectName("hero")
        layout.addWidget(hero,4)
        split=QHBoxLayout(hero)
        split.setContentsMargins(30,24,26,24)
        split.setSpacing(20)
        left=QVBoxLayout()
        left.setSpacing(10)
        split.addLayout(left,10)
        left.addStretch()
        self.source=caption(left,"实时出牌提示","mint")
        self.source.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.title=caption(left,"窗口采集","welcomeTitle",True)
        self.message=caption(left,"","intro",True)
        left.addSpacing(8)
        controls=row(left)
        self.start=action(controls,"选择牌局窗口",window.pick_window,"start")
        self.pause=action(controls,"暂停采集",window.pause_live,"start")
        self.stop=action(controls,"停止采集",window.pick_window)
        controls.addStretch()
        left.addStretch()
        illustration=QFrame()
        illustration.setObjectName("illustration")
        split.addWidget(illustration,11)
        example=QVBoxLayout(illustration)
        example.setContentsMargins(12,12,12,12)
        example.setSpacing(2)
        self.sample=window.data["A02"]
        self.diagram_title=caption(example,"","mint")
        self.diagram_title.setAlignment(Qt.AlignCenter)
        self.diagram=MoveDiagram(self.sample)
        example.addWidget(self.diagram,1)
        self.instructions=QWidget()
        help_col=QVBoxLayout(self.instructions)
        help_col.setContentsMargins(12,8,12,8)
        help_col.setSpacing(5)
        for name,note in [("出哪张牌","从左往右数自己的手牌。"),
                          ("放在哪里","箭头右边的数字或字母是目标牌槽。"),
                          ("能得几分","加号后是本步得分。预计比分中，我方在左。")]:
            caption(help_col,name,"section")
            caption(help_col,note,"note",True)
        example.addWidget(self.instructions,1)
        self.diagram_note=caption(example,"","section")
        self.diagram_note.setAlignment(Qt.AlignCenter)
        layout.addSpacing(4)
        self.offline=QWidget()
        offline=QVBoxLayout(self.offline)
        offline.setContentsMargins(0,0,0,0)
        offline.setSpacing(12)
        caption(offline,"离线复盘","section")
        opts=row(offline,14)
        self.file=Option("导入截图","选择或拖入 PNG 看建议。",window.import_file)
        self.demo=Option("试试示例","用内置牌局比较不同出法。",lambda:window.load("A02"))
        self.manual=Option("手动录入","填写牌面和比分，模拟出牌。",lambda:window.reset(State(),"手动输入"))
        for item in (self.file,self.demo,self.manual):
            opts.addWidget(item,1)
        layout.addWidget(self.offline)
        self.tools=QFrame()
        self.tools.setObjectName("panel")
        toolrow=QHBoxLayout(self.tools)
        toolrow.setContentsMargins(20,18,20,18)
        notes=QVBoxLayout()
        toolrow.addLayout(notes,1)
        caption(notes,"想仔细看刚才的牌局？","section")
        self.freeze_note=caption(notes,"","note",True)
        trades=QVBoxLayout()
        toolrow.addLayout(trades)
        caption(trades,"我方已单换（可校正）","note")
        self.used=QSpinBox()
        self.used.setRange(0,4)
        self.used.setSuffix(" / 4")
        self.used.setToolTip("按画面变化估计。中途开始采集或切换牌局时，请核对本局已用次数。")
        trades.addWidget(self.used)
        self.freeze=action(toolrow,"定格复盘",window.freeze_last)
        layout.addWidget(self.tools)
        layout.addStretch(1)
        caption(layout,"只分析你选择的画面，出牌由你操作。请仅在允许的场景使用窗口采集。","note")
        self.set_capture(False)

    def set_capture(self,enabled,name=""):
        self.offline.setVisible(not enabled)
        self.tools.setVisible(enabled)
        self.start.setVisible(not enabled)
        self.stop.setVisible(enabled)
        self.pause.setVisible(enabled)
        if enabled:
            self.resume.hide()
            self.source.setText(name or "已选择窗口")
            self.source.setToolTip(name)
            self.freeze.setEnabled(False)
            self.freeze_note.setText("识别到牌桌后，可停止采集并查看最近一帧。")
            self.update_capture("等待所选窗口回到前台")
        else:
            self.show_move(self.sample,choices(self.sample)[0],True)
            self.status.setText("当前未采集")
            self.source.setText("实时出牌提示")
            self.source.setToolTip("")
            self.title.setText("窗口采集")
            self.message.setText("选好窗口后，切回牌局。轮到你时，屏幕上方会提示出哪张牌、放在哪一格。")

    def show_move(self,state=None,option=None,demo=False):
        self.instructions.setVisible(option is None)
        self.diagram.setVisible(option is not None)
        self.diagram_note.setVisible(option is not None)
        self.diagram_title.setText("提示示例" if demo else "当前建议" if option else "怎么看提示")
        if option:
            self.diagram.set_move(state,option)
            a=option[0]
            card=label(state.hands[0][a.index])
            if a.kind=="trade":
                self.diagram_title.setText("建议先单换")
                self.diagram_note.setText(f"弃左起第 {a.index+1} 张 {card}，换完再看提示")
                return
            end="，回收小丑" if a.kind=="recover" else ""
            self.diagram_note.setText(f"把左起第 {a.index+1} 张{card}放到 {RANKS[a.slot]} 位"+end)

    def update_capture(self,why,advice=""):
        paused=why=="已暂停"
        if not advice and not self.diagram.isHidden():
            self.show_move()
        self.pause.setText("恢复采集" if paused else "暂停采集")
        self.status.setText("已暂停" if paused else "正在提示" if advice else "等待画面")
        if self.freeze.isEnabled():
            self.freeze_note.setText("定格会停止采集。你可以校正最近一帧的牌面，比较不同出法。")
        if advice:
            self.title.setText("先考虑单换" if advice.startswith("建议先单换") else "已识别牌局")
            self.message.setText(advice)
        elif paused:
            self.title.setText("采集已暂停")
            self.message.setText("点击“恢复采集”，再切回所选窗口，就能继续查看提示。")
        elif why=="等待所选窗口回到前台":
            self.title.setText("请切回牌局窗口")
            self.message.setText("切回所选窗口后会自动识别。轮到你时，提示出现在屏幕上方。切到其他窗口时提示会隐藏。")
        else:
            self.title.setText("等待识别")
            self.message.setText(why+"。请保持牌桌完整可见，等待画面稳定。")


def select_target(parent,list_windows):
    d=QDialog(parent)
    d.setWindowTitle("选择采集窗口")
    d.resize(540,440)
    layout=QVBoxLayout(d)
    layout.setContentsMargins(22,20,22,20)
    layout.setSpacing(12)
    caption(layout,"选择显示牌局的窗口","section")
    bar=row(layout)
    query=QLineEdit()
    query.setPlaceholderText("搜索窗口名称")
    bar.addWidget(query,1)
    items=QListWidget()
    items.setTextElideMode(Qt.ElideMiddle)
    layout.addWidget(items,1)
    info=caption(layout,"")
    caption(layout,"只采集所选窗口在前台时的画面，不保存截图。未确认游戏允许使用辅助时，请仅离线复盘。","note",True)
    buttons=row(layout)
    buttons.addStretch()
    action(buttons,"取消",d.reject)
    accept=action(buttons,"开始采集",d.accept,"primary")
    accept.setDefault(True)
    def filter_items():
        key=query.text().strip().casefold()
        visible=0
        for i in range(items.count()):
            item=items.item(i)
            hidden=key not in item.text().casefold()
            item.setHidden(hidden)
            if not hidden:
                visible+=1
        if items.currentItem() and items.currentItem().isHidden():
            items.setCurrentRow(-1)
        info.setText("选中窗口后点击“开始采集”，再切回牌局。" if visible else "没有匹配的窗口。打开牌局后可点击刷新。")
        accept.setEnabled(items.currentRow()>=0)
    def refresh():
        items.clear()
        for raw,target in list_windows().items():
            name=raw.rsplit("   [",1)[0]
            item=QListWidgetItem(name)
            item.setData(Qt.UserRole,target)
            item.setToolTip(raw)
            items.addItem(item)
        filter_items()
    refresh_btn=action(bar,"刷新",refresh)
    refresh_btn.setAutoDefault(False)
    query.textChanged.connect(filter_items)
    items.currentRowChanged.connect(lambda n:accept.setEnabled(n>=0))
    items.itemDoubleClicked.connect(lambda _:d.accept())
    refresh()
    result=None
    if d.exec() and items.currentItem() and not items.currentItem().isHidden():
        item=items.currentItem()
        result=tuple(item.data(Qt.UserRole)),item.text()
    d.deleteLater()
    return result

