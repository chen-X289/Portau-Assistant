"""Build templates exclusively from A01-A07 and installed typefaces."""
from PySide6.QtGui import QFont, QImage, QPainter, QGuiApplication
from PySide6.QtCore import Qt
from engine import frames
from vision import *


def synthetic():
    app=QGuiApplication.instance() or QGuiApplication([])
    for family in ("Microsoft YaHei UI","Segoe UI","Arial"):
        for weight in (QFont.Normal,QFont.DemiBold):
            f=QFont(family)
            f.setPixelSize(33)
            f.setWeight(weight)
            for i in range(10):
                img=QImage(60,60,QImage.Format_Grayscale8)
                img.fill(0)
                p=QPainter(img)
                p.setPen(Qt.white)
                p.setFont(f)
                p.drawText(img.rect(),Qt.AlignCenter,str(i))
                p.end()
                a=np.frombuffer(img.bits(),np.uint8).reshape(60,60)
                yield i,cv.resize(crop(a,cv.boundingRect((a>150).astype(np.uint8))),(20,30))


def train():
    cards,names,digits,numbers=[],[],[],[]
    data=frames()
    for k in range(1,8):
        key=f"A{k:02}"
        im=read(ROOT/f"evidence/{key}.png")
        gray=cv.cvtColor(im,cv.COLOR_BGR2GRAY)
        if k==1:
            anchors=np.array([crop(gray,b) for b in ANCHORS])
            turn=np.array([crop(gray,b) for b in TURNS])
        for n,b in zip(data[key].scores,SCORES):
            ds=digit_patches(gray,b)
            assert len(ds)==len(str(n)),(n,len(ds))
            digits.extend(ds)
            numbers.extend(map(int,str(n)))
        for t,i,p,dy in patches(im):
            name=data[key].hands[t][i]
            if names.count(name)<3 or name in ("K","J","Q"):
                cards.append(cv.GaussianBlur(p,(5,5),1.2))
                names.append(name)
        if k==7:
            joker=cv.GaussianBlur(rectify(im,BOARD[6-1]),(5,5),1.2)
            for i in (3,8):
                cards.append(cv.GaussianBlur(rectify(im,BOARD[i]),(5,5),1.2))
                names.append(RANKS[i])
            # Invert a 9 glyph to approximate the unseen rank 6.
            six=cards[-1].copy()
            six[30:73]=cv.flip(six[30:73],-1)
            cards.append(six)
            names.append("6")
            eight=cards[-2].copy()
            eight[28:74,25:95]=0
            for y in (41,60):
                cv.ellipse(eight,(60,y),(11,10),0,0,360,230,5,cv.LINE_AA)
            cards.append(eight)
            names.append("8")
    for n,d in synthetic():
        digits.append(d)
        numbers.append(n)
    np.savez_compressed(FILE,anchors=anchors,turn=turn,joker=joker,cards=cards,names=names,digits=digits,numbers=numbers)


if __name__=="__main__":
    train()

