"""Local pixel-only decoder for the Chinese Portau layout."""
from dataclasses import dataclass
from functools import lru_cache
import cv2 as cv
import numpy as np
from engine import ROOT, State, RANKS

cv.setNumThreads(2)
FILE = ROOT/"assets/vision.npz"
MY = [
    [(841,1054),(1050,1029),(1066,1304),(852,1331)],
    [(1064,1027),(1274,1018),(1281,1292),(1063,1300)],
    [(1287,1018),(1498,1027),(1496,1301),(1278,1293)],
    [(1508,1029),(1718,1054),(1705,1330),(1484,1303)]]
OPP = [[(x+dx,322),(x+dx+131,322),(x+136,458),(x,458)]
       for x,dx in [(900,16),(1110,6),(1318,-1),(1528,-10)]]
BOARD = []
for i,x in enumerate(np.linspace(219,2338,13)):
    dx=(6-i)*4
    BOARD.append([(x+dx-65,626),(x+dx+65,626),(x-dx+68,776),(x-dx-68,776)])
DEST = np.float32([(0,0),(120,0),(120,144),(0,144)])
ANCHORS = [(196,545,150,78),(1208,545,150,78),(2202,545,150,78)]
TURNS = [(163,1253,122,52),(163,432,122,52)]
SCORES = [(155,993,110,40),(155,174,110,40)]


def crop(im,b):
    x,y,w,h=b
    return im[y:y+h,x:x+w]


def read(path):
    img=cv.imdecode(np.fromfile(str(path),dtype=np.uint8),cv.IMREAD_COLOR)
    if img is None:
        raise ValueError("文件无法解码")
    return img


def rectify(im,q,dy=0):
    src=np.float32(q)
    src[:,1]+=dy
    warped=cv.warpPerspective(im,cv.getPerspectiveTransform(src,DEST),(120,144))
    ink=warped.min(axis=2)
    return np.clip((195-ink.astype(np.int16))*2,0,255).astype(np.uint8)


def my_layout(im):
    """Locate whole cards by pale column coverage, independent of their ranks.

    The normal fan is a single run. A single trade opens a gap and shifts
    BOTH groups. Infer group sizes before repositioning the four quads.
    """
    x0=480
    mask=cv.inRange(im[970:1360,x0:2040],(150,150,145),(255,255,255))
    mask=cv.morphologyEx(mask,cv.MORPH_CLOSE,np.ones((9,11),np.uint8))
    mask=cv.morphologyEx(mask,cv.MORPH_OPEN,np.ones((7,7),np.uint8))
    pale=np.count_nonzero(mask,axis=0)>60
    edges=np.flatnonzero(np.diff(np.r_[0,pale,0])).reshape(-1,2)+x0
    spans=[(int(a),int(b)) for a,b in edges if b-a>=65]
    if not 2<=len(spans)<=4:
        return MY,()
    # Calibrated horizontal limits of the four touching cards after projection.
    limits=(844,1059,1280,1502,1715)
    quads=[]
    for a,b in spans:
        first=len(quads)
        n=round((b-a)/218)
        end=first+n
        if not n or end>4 or abs((b-a)-(limits[end]-limits[first]))>32:
            return MY,()
        dx=round(((a-limits[first])+(b-limits[end]))/2)
        if abs(dx)>260:
            return MY,()
        quads.extend([[(x+dx,y) for x,y in q] for q in MY[first:end]])
    if len(quads)!=4:
        return MY,()
    # The right-hand group is locked against further discards this turn.
    # Don't infer a lock from a narrow seam or multiple ambiguous boundaries.
    fresh=()
    if len(spans)==2 and spans[1][0]-spans[0][1]>=18:
        n=round((spans[1][1]-spans[1][0])/218)
        fresh=tuple(range(4-n,4))
    return quads,fresh


def patches(im,my=MY):
    for t,quads in enumerate((my,OPP)):
        radius=56 if t==0 and my is not MY else 35
        for i,q in enumerate(quads):
            x,y=q[0]
            # Verify the white edge near the top centre, including raised cards.
            x+=100 if t==0 else 65
            y=(q[0][1]+q[1][1])//2
            stripe=im[y-radius:y+radius,x-25:x+25].min(2)
            edge=np.flatnonzero((stripe>165).mean(1)>.72)
            dy=int(edge[0])-radius if len(edge) else -90
            patch=rectify(im,q,dy)
            yield t,i,patch,dy


def digit_patches(gray,rect):
    img=crop(gray,rect)
    n,_,stats,_=cv.connectedComponentsWithStats((img>178).astype(np.uint8))
    boxes=sorted((x,y,w,h) for x,y,w,h,area in stats[1:] if area>46 and h>=18 and x<72 and x+w<=71)
    return [cv.resize(crop(img,b),(20,30)) for b in boxes]


def match(img,temp):
    return float(cv.minMaxLoc(cv.matchTemplate(img,temp,cv.TM_CCOEFF_NORMED))[1])


def sims(templates,patch):
    t=templates.reshape(len(templates),-1).astype(np.float32)
    p=patch.flatten().astype(np.float32)
    t-=t.mean(1,keepdims=True)
    p-=p.mean()
    return (t*p).sum(1)/np.sqrt((t*t).sum(1)*(p*p).sum()+1)


def read_hand(patch,db):
    # Focus on the large printed rank for numbers. Use corner and portrait for faces.
    scores={}
    p=cv.GaussianBlur(patch,(5,5),1.2)
    for name,temp in zip(db["names"],db["cards"]):
        if name in ("X","Q","J","K"):
            sim=.68*match(p,temp[10:133,9:110])+.32*match(p[:46,:33],temp[4:40,3:26])
        else:
            sim=match(p[23:79,19:101],temp[30:69,28:92])
        scores[name]=max(scores.get(name,-1),sim)
    # Different suits can have unrelated artwork. Verify the corner separately.
    for name,temp in zip(db["names"],db["cards"]):
        if name in ("K","Q","J") and scores[name]>.54:
            corner=match(p[:33,:27],temp[5:24,3:20])
            if corner>.9:
                scores[name]=max(scores[name],corner*.94)
    # Two closed, vertically stacked counters distinguish 8 from 5 and 6.
    if scores["8"]>.58:
        glyph=p[26:76,28:92]
        stats=cv.connectedComponentsWithStats((glyph<102).astype(np.uint8))[2]
        holes=[(x+w/2,y+h/2) for x,y,w,h,area in stats[1:]
               if area>28 and x>0 and y>0 and y+h<50 and x+w<64]
        if len(holes)==2 and abs(holes[0][0]-holes[1][0])<5 and 10<holes[1][1]-holes[0][1]<24:
            scores["8"]=.97
    rank=sorted(scores.items(),key=lambda x:-x[1])
    return rank


def board_val(patch,i,db):
    # Empty slots have a dark surround even when the printed number glows.
    rim=patch[9:-9,6:-6]
    light=(rim<72).mean()
    j=match(cv.GaussianBlur(patch,(5,5),1.2),db["joker"][9:135,8:112])
    if j>.76:
        return "X"
    if light>.43 and j<.62:
        return RANKS[i]
    if light<.31 and patch.std()>30:
        return None
    return "?"


def get_score(gray,b,db):
    digits=digit_patches(gray,b)
    if len(digits) not in (1,2,3):
        return None
    result=0
    for d in digits:
        vec=sims(db["digits"],d)
        idx=int(vec.argmax())
        if vec[idx]<.59:
            return None
        result=result*10+int(db["numbers"][idx])
    return result


@lru_cache(maxsize=1)
def database():
    with np.load(FILE,allow_pickle=False) as z:
        return dict(z)


def align(im,db):
    h,w=im.shape[:2]
    if h<480 or w<820:
        raise ValueError("分辨率过低，无法定位牌桌")
    scale=min(w/2560,h/1440)
    x0,y0=round((w-2560*scale)/2),round((h-1440*scale)/2)
    image=cv.resize(im[y0:y0+round(1440*scale),x0:x0+round(2560*scale)],(2560,1440))
    gray=cv.cvtColor(image,cv.COLOR_BGR2GRAY)
    hits=[]
    for (x,y,w,h),tpl in zip(ANCHORS,db["anchors"]):
        roi=gray[y-96:y+h+96,x-86:x+w+86]
        _,sim,_,(dx,dy)=cv.minMaxLoc(cv.matchTemplate(roi,tpl,cv.TM_CCOEFF_NORMED))
        if sim>.56:
            hits.append((x+w/2,x+w/2+dx-86,y+h/2+dy-96))
    if len(hits)<2:
        raise ValueError("未定位到牌桌，请检查窗口、遮挡或画面比例")
    ref,xs,ys=np.array(hits).T
    k,tx=np.polyfit(ref,xs,1)
    ty=np.median(ys)-584*k
    if not .87<k<1.13 or np.ptp(ys)>8:
        raise ValueError("牌桌未稳定")
    if abs(tx)>1 or abs(ty)>1 or abs(k-1)>.001:
        image=cv.warpAffine(image,np.float32([[k,0,tx],[0,k,ty]]),(2560,1440),flags=cv.INTER_LINEAR|cv.WARP_INVERSE_MAP)
    return image


@dataclass
class Result:
    state: State
    image: np.ndarray
    boxes: list


def recognize(im):
    db=database()
    im=align(im,db)
    gray=cv.cvtColor(im,cv.COLOR_BGR2GRAY)
    boxes=[]
    board=[]
    for i,q in enumerate(BOARD):
        val=board_val(rectify(im,q),i,db)
        board.append(val)
        boxes.append((cv.boundingRect(np.int32(q)),val or "-",val!="?"))
    hands=[[],[]]
    my,fresh=my_layout(im)
    for t,i,p,dy in patches(im,my):
        ranked=read_hand(p,db)
        c,top=ranked[0]
        tolerance=48 if t==0 and my is not MY else 18
        if abs(dy)>tolerance or top<.68 or top-ranked[1][1]<.045 or (p<75).mean()<.4:
            c="?"
        hands[t].append(str(c))
        x,y,w,h=cv.boundingRect(np.int32((my,OPP)[t][i]))
        boxes.append(((x,y+dy,w,h),str(c),c!="?"))
    scores=tuple(get_score(gray,b,db) for b in SCORES)
    for b,v in zip(SCORES,scores):
        boxes.append((b,str(v) if v is not None else "?",v is not None))
    turn=0 if all(match(crop(gray,b),tpl)>.77 for b,tpl in zip(TURNS,db["turn"])) else -1
    boxes.append((TURNS[0],"ME" if turn==0 else "?",turn==0))
    return Result(State(tuple(board),tuple(map(tuple,hands)),scores,turn,(len(fresh),0),fresh),im,boxes)

