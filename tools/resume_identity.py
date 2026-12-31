"""Frozen producer/assembly identity for an optional authorized completion of failed shards."""
from __future__ import annotations
from pathlib import Path
import os,re
import batch_render as base
PRIOR_SOURCE="f6b9512588bed8b77c07c72e6c3dec06abd888d2"
PRIOR_RUN=53030279026
VISUAL="692db1988e19891914b0c395dcd0c1654edd373c"
FILE="course/resume-request.json"
def selection(root):
    file=root/FILE
    if not file.exists():return None
    r=base.read_json(file)
    base.require(set(r)=={"schema","prior_source","prior_run","visual_release","reuse_batches","regenerate_batches"}
            and (r["schema"],r["prior_source"],r["prior_run"],r["visual_release"])==(1,PRIOR_SOURCE,PRIOR_RUN,VISUAL),
            "unrecognized completion request")
    kept=r["reuse_batches"];new=r["regenerate_batches"]
    base.require(isinstance(kept,list) and isinstance(new,list) and new and kept
        and all(type(x) is str and re.fullmatch("0[0-6]",x) for x in kept+new)
        and sorted(set(kept))==kept and sorted(set(new))==new
        and set(kept).isdisjoint(new) and sorted(kept+new)==[f"{i:02}" for i in range(7)],
        "incomplete or overlapping source batches")
    return r
def identity(root,lid,current,runid):
    req=selection(root);group=f"{base.IDS.index(lid)//6:02}"
    base.require(type(runid) is int and runid>0,"missing current completion run number")
    if req is not None and group in req["reuse_batches"]:return req["prior_source"],req["prior_run"]
    return current,runid
def check_producer_functions(current,prior):
    """The six inherited batches may not masquerade as outputs of a new production method."""
    import ast, subprocess
    base.require(subprocess.check_output(["git","-C",str(prior),"rev-parse","HEAD"],text=True).strip()==PRIOR_SOURCE,
                 "missing exact original end-of-course producer checkout")
    fixed=["tools/voice.py","tools/draw.py","tools/route_draw.py","tools/caption_finish.py","tools/check_render.py",
        "tools/batch_render.py","tools/repair_render.py","tools/screen_spoken_v2.py","tools/replay_mandarin_phones.py",
        "course/lessons.json","course/render-request.json","course/finish-request.json","course/caption-decisions.json",
        "course/phrasing-decisions.json","course/pronunciation-decisions.json","course/phoneme-comparison.json",
        "course/source-seconds.json","course/visual-repair.json"]
    for name in fixed:
        base.require((current/name).is_file() and not (current/name).is_symlink()
                     and (current/name).read_bytes()==(prior/name).read_bytes(),"inherited production input changed: "+name)
    original_workflow=(prior/".github/workflows/finish-spoken-v2.yml").read_text(encoding="utf-8")
    corrected_workflow=(current/".github/workflows/finish-spoken-v2.yml").read_text(encoding="utf-8")
    once="tools/test_caption_inputs.py --upstream _baseline_release --lessons course/lessons.json"
    fixed_once="tools/test_caption_inputs.py --upstream _baseline_release --lessons _baseline_release/course/lessons.json"
    base.require(original_workflow.count(once)==1 and original_workflow.replace(once,fixed_once)==corrected_workflow,
                 "the only change to the old production workflow must be the strict fixture path")
    def render_block(text):return text.split("\n  render:\n",1)[1].split("\n  publish:\n",1)[0]
    resumed=(current/".github/workflows/resume-spoken-v2.yml").read_text(encoding="utf-8")
    base.require(render_block(corrected_workflow)==render_block(resumed),
                 "補跑使用了不同的製作環境或渲染/轉寫步驟")
    def without_assembly(path,omit):
        t=ast.parse(path.read_text(encoding="utf-8"))
        # Only the assembly/summarization function may change. No changes to any
        # data constant, helper, path, rendering function, Q/A function, or CLI.
        t.body=[node for node in t.body if not(isinstance(node,ast.FunctionDef) and node.name in omit)]
        return ast.dump(t,include_attributes=False)
    for name,omit in (("tools/finish_render.py",{"assemble"}),("tools/finish_asr.py",{"merge"})):
        base.require(without_assembly(current/name,omit)==without_assembly(prior/name,omit),
                     "non-assembly producer code changed: "+name)
