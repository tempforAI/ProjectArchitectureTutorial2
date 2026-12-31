import argparse,copy,json,tempfile,shutil
from pathlib import Path
import caption_finish as c
import numpy as np
args=argparse.ArgumentParser(description="Verify the four original quote splits and reject malformed upstream inputs.")
args.add_argument("--upstream",type=Path,required=True);args.add_argument("--lessons",type=Path,required=True);a=args.parse_args()
base=a.upstream/"videos";idx=json.loads((base/"index.json").read_text())
lessons=json.loads(a.lessons.read_text())
verified=[]
for lid,(number,before,after) in c.FIXES.items():
    lesson=next(l for l in lessons if l["id"]==lid);item=next(i for i in idx["items"] if i["id"]==lid)
    timing,report,inventory=c.checked_input(base/lid,lesson,item["original_seconds"],item["files"])
    fix=c.corrected(timing);diff=[i+1 for i,(a,b) in enumerate(zip(timing["lines"],fix["lines"])) if a!=b]
    assert diff==[number-1,number]
    assert fix["lines"][number-2]["caption"]==before+"”" and fix["lines"][number-1]["caption"]==after[1:]
    for a,b in zip(timing["lines"],fix["lines"]):
        assert {k:v for k,v in a.items() if k!="caption"}=={k:v for k,v in b.items() if k!="caption"}
    verified.append({"id":lid,"two_changed_cues":diff,"unchanged_timing_and_speech":True,
        "windows":c.windows(fix)})
# A mutated source, wrong lesson identity, and wrong source duration must stop before encoding.
lid="ch02-11-decision-tree";lesson=next(l for l in lessons if l["id"]==lid);item=next(i for i in idx["items"] if i["id"]==lid)
def rejects(call):
    try:call()
    except ValueError:return
    raise AssertionError("bad input accepted")
with tempfile.TemporaryDirectory(prefix="caption-negative-") as d:
    root=Path(d);bad=root/"bad";shutil.copytree(base/lid,bad)
    p=bad/(lid+".srt");p.write_text(p.read_text()+"\n",encoding="utf-8")
    rejects(lambda:c.repair(bad,root/"should-not-exist",lesson,item["original_seconds"],item["files"]))
    assert not (root/"should-not-exist").exists()
wrong=copy.deepcopy(lesson);wrong["scenes"][0]["beats"][0]["say"]+="另一句。"
rejects(lambda:c.checked_input(base/lid,wrong,item["original_seconds"],item["files"]))
rejects(lambda:c.checked_input(base/lid,lesson,item["original_seconds"]+1,item["files"]))
# Byte-level plane guard: all modifications are inside even-luma/chroma rectangle.
n=c.W*c.H;frame=np.zeros(n*3//2,dtype=np.uint8);patch=c.caption_patch("修好引号。")
painted=np.frombuffer(c.paste_patch(frame.tobytes(),patch),dtype=np.uint8)
x0,y0,x1,y1=c.RECT
for plane,ww,hh,scale in ((painted[:n],c.W,c.H,1),(painted[n:n+n//4],c.W//2,c.H//2,2),(painted[n+n//4:],c.W//2,c.H//2,2)):
    a=plane.reshape(hh,ww).copy();a[y0//scale:y1//scale,x0//scale:x1//scale]=0
    assert not np.any(a)
print(json.dumps({"actual_input_preimages":verified,"wrong_source_or_mutated_hash_rejected":3,"plane_scope_test":"pass"},ensure_ascii=False))
