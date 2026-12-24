from dataclasses import replace
import pytest
from engine import frames,ROOT
from capture import Stability
from vision import read,recognize,cv,np

F=frames()


@pytest.mark.parametrize("key",list(F))
def test_png(key):
    r=recognize(read(ROOT/f"evidence/{key}.png"))
    assert r.state==F[key] and len(r.boxes)==24


def test_resize():
    im=read(ROOT/"evidence/B06.png")
    for w in [1920,1600,1280]:
        assert recognize(cv.resize(im,(w,w*9//16),interpolation=cv.INTER_AREA)).state==F["B06"]


def test_obstruction_and_dark():
    im=read(ROOT/"evidence/A02.png")
    im[1240:1320,135:330]=0
    assert recognize(im).state.turn==-1
    im[1010:1330,820:1100]=0
    assert not recognize(im).state.ready
    with pytest.raises(ValueError): recognize(np.zeros_like(im))


def test_gate():
    g=Stability()
    a,b=F["A02"],F["B06"]
    assert not g.feed(a) and g.feed(a)
    assert not g.feed(b) and not g.confirmed
    assert not g.feed(replace(a,turn=1))
    assert not g.feed(replace(a,scores=(None,2)))
    assert not g.feed(b) and g.feed(b)
    g.clear()
    assert not g.feed(b)

