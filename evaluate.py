"""Run pixel inference first. Read labels only after predictions are complete."""
import hashlib
import json
from time import perf_counter
from vision import ROOT, FILE, read, recognize, cv, np
from engine import examples, State


def evaluate():
    predictions={}
    stats={}
    for path in sorted((ROOT/"evidence").glob("[ABC]??.png")):
        image=read(path)
        start=perf_counter()
        try:
            predictions[path.stem]=recognize(image).state
        except ValueError:
            predictions[path.stem]=State(board=("?",)*13,scores=(None,None),turn=-1)
        elapsed=round((perf_counter()-start)*1000,1)
        stats[path.stem]=(hashlib.sha256(path.read_bytes()).hexdigest(),list(image.shape[1::-1]),elapsed)
    expected=examples()
    assert set(predictions)==set(expected)
    for r in (json.loads((ROOT/"frames.json").read_text("utf-8-sig"))+
              json.loads((ROOT/"assets/after_trade.json").read_text("utf-8-sig"))):
        assert stats[r["id"]][:2]==(r["sha256"],r["size"])
    print("SHA-256 and dimensions verified:",len(expected))
    for p in (FILE,ROOT/"vision.py"):
        print(p.name,hashlib.sha256(p.read_bytes()).hexdigest())
    for group in "ABC":
        errs=np.zeros(7,int)
        for key,truth in expected.items():
            if key[0]!=group:
                continue
            pred=predictions[key]
            def fields(s):
                return (s.board,*s.hands,s.scores,(s.turn,),tuple(i in s.fresh for i in range(4)))
            diff=[[(i+1,c,v) for i,(c,v) in enumerate(zip(a,b)) if c!=v]
                  for a,b in zip(fields(truth),fields(pred))]
            print(key,stats[key][-1],"ms",diff if any(diff) else "OK")
            errs+=np.array(list(map(len,diff))+[int(any(diff))])
        print(group,"errors board my opp score turn fresh frame",errs)


if __name__=="__main__":
    evaluate()

