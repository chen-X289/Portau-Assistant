"""Performance on local samples, excluding file reads and Qt rendering."""
import platform
from time import perf_counter
import numpy as np
from engine import examples,choices,ROOT,CARDS
from model import decide
from vision import recognize,read
from strategy import search


def measure(func,items,repeat):
    func(items[0])
    times=[]
    for i in range(repeat):
        for item in items:
            t=perf_counter()
            func(item)
            times.append((perf_counter()-t)*1000)
    print(len(times),"P50/P95/max ms",np.round(np.percentile(times,[50,95,100]),3))


if __name__=="__main__":
    print(platform.platform(),platform.python_version())
    f=examples()
    images=[read(ROOT/f"evidence/{key}.png") for key in f]
    print("Recognition + choices")
    measure(lambda im:choices(recognize(im).state),images,3)
    print("Choices")
    measure(choices,list(f.values()),30)
    print("Native decision, automatic pool")
    measure(decide,list(f.values()),8)
    end=[s for s in f.values() if s.board.count(None)<=5]
    print("Visible search")
    measure(search,end,20)
    print("Assumed full ranks, 1 each")
    measure(lambda s:search(s,pool=CARDS),end,4)

