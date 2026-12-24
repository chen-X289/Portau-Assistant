"""Synthetic regression fixtures for the hand layout, not game observations."""
from engine import ROOT,frames,replace
from vision import np,cv,read,recognize


def separated(im,count=1,gap=60,dy=0,mode="center",tilt=0):
    """Translate the left/right groups independently. Keep the same ranks."""
    edge=[0,1059,1280,1502][4-count]
    left={"center":-(gap//2),"left":-gap,"right":0}[mode]
    out=im.copy()
    out[910:1435,490:2045]=(41,29,20)
    for a,b,dx,offset in ((800,edge,left,0),(edge,1760,left+gap,dy)):
        part=im[977:1368,a:b]
        if tilt:
            rot=cv.getRotationMatrix2D(((b-a)/2,181),tilt if a==800 else -tilt,1)
            part=cv.warpAffine(part,rot,(b-a,391),borderValue=(41,29,20))
        out[977+offset:1368+offset,a+dx:b+dx]=part
    return out


def run():
    samples=frames()
    for count,gap,dy,mode in [(1,36,0,"center"),(2,80,12,"right"),(3,112,24,"center")]:
        failures=[]
        for key,expected in samples.items():
            im=read(ROOT/f"evidence/{key}.png")
            s=recognize(separated(im,count,gap,dy,mode)).state
            expected=replace(expected,used=(count,0),fresh=tuple(range(4-count,4)))
            if s!=expected:
                failures.append((key,s.hands[0]))
        print(count,gap,dy,mode,"mismatch",len(failures),failures[:3])


if __name__=="__main__":
    run()
