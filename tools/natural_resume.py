#!/usr/bin/env python3
"""Read exact failed-pilot artifacts using the repository-job's read-only Actions token."""
import argparse, json, os, re, shutil, stat, tempfile, zipfile
from pathlib import Path, PurePosixPath
import batch_render as base
import stage_render_objects as objects
ORIGIN="c6f111b72feeaadd2dbbb27e27adeaa5e1bc7f85"
RUN=53202130463
BRANCH="work/natural-prosody-v2"
GROUPS={"02":base.IDS[4:6],"09":base.IDS[18:20]}
SUFFIX=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",".asr.json",".prosody.json")
rq=base.require
def prepare(root,engine,batch,out):
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"wrong exact repository or work branch")
    base.source_identity();req=base.read_json(root/"course/natural-resume-request.json")
    rq(req["origin_run"]==RUN and req["origin_source"]==ORIGIN and engine in ("qwen","kokoro") and batch in GROUPS,"invalid explicit recovery identity")
    entry=next(x for x in req["entries"] if x["engine"]==engine and x["batch"]==batch)
    token=os.environ["READ_TOKEN"]
    run=objects.api_request(token,"GET","/actions/runs/"+str(RUN))
    rq(run["head_sha"]==ORIGIN and run["head_branch"]==BRANCH and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"prior actual producer ownership differs")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(RUN)+"/jobs?per_page=100")["jobs"]
    valid=[x for x in jobs if x["id"]==entry["origin_job"] and x["name"].startswith("render ("+batch+",") and x["name"].endswith(", "+engine+")") and x["status"]=="completed" and x["conclusion"]=="failure"]
    rq(len(valid)==1,"origin exact job is not actual terminal failure")
    actual={x["name"]:x for x in objects.api_request(token,"GET","/actions/runs/"+str(RUN)+"/artifacts?per_page=100")["artifacts"]}
    out.mkdir()
    for kind in ("diagnostic","completed"):
        target=out/("raw" if kind=="diagnostic" else "complete");target.mkdir()
        expected=entry.get(kind)
        if expected is None:continue
        name="natural-"+("diagnostic" if kind=="diagnostic" else "render")+"-"+engine+"-"+batch
        v=actual[name];w=v["workflow_run"]
        rq(not v["expired"] and v["id"]==expected["id"] and v["size_in_bytes"]==expected["bytes"] and v["digest"]==expected["digest"] and w["id"]==RUN and w["head_sha"]==ORIGIN and w["head_branch"]==BRANCH and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"actual immutable artifact metadata differ")
        detail=objects.api_request(token,"GET","/actions/artifacts/"+str(v["id"]))
        rq(detail["digest"]==expected["digest"] and detail["workflow_run"]["head_sha"]==ORIGIN,"artifact identity differs")
        with tempfile.TemporaryDirectory(prefix="natural-recovery-zip-") as td:
            archive=Path(td)/"actual.zip";objects.download_archive(token,v["id"],archive,expected["bytes"],expected["digest"])
            rq(archive.stat().st_size==expected["bytes"] and "sha256:"+base.digest(archive)==expected["digest"],"actual previous ZIP bytes differ")
            with zipfile.ZipFile(archive) as z:
                members=z.infolist();rq(len(members)<200 and sum(i.file_size for i in members)<500000000,"unexpected actual prior archive size")
                seen=set()
                for m in members:
                    p=PurePosixPath(m.filename);mode=(m.external_attr>>16)&0o170000
                    rq(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in m.filename,"unsafe prior artifact path")
                    if m.is_dir():rq(len(p.parts)==1 and p.parts[0] in GROUPS[batch] and mode in (0,stat.S_IFDIR),"unexpected prior folder");continue
                    rq(mode in (0,stat.S_IFREG) and 0<m.file_size<95000000 and str(p) not in seen,"unexpected actual prior file")
                    if kind=="diagnostic":
                        rq(len(p.parts)==2 and p.parts[0] in GROUPS[batch] and re.fullmatch(r"group-[0-9]{3}\.(?:wav|json)",p.name),"unexpected raw actual paragraph path")
                    else:
                        rq((len(p.parts)==2 and p.parts[0] in GROUPS[batch] and p.name in {p.parts[0]+x for x in SUFFIX}) or (len(p.parts)==1 and p.name=="batch-"+batch+".json"),"unexpected actual completed media path")
                    dest=target.joinpath(*p.parts);dest.parent.mkdir(exist_ok=True,parents=True)
                    with z.open(m) as src,dest.open("xb") as dst:shutil.copyfileobj(src,dst)
                    rq(dest.stat().st_size==m.file_size,"previous actual file bytes differ");seen.add(str(p))
        print(json.dumps({"kind":kind,"artifact":v["id"],"bytes":v["size_in_bytes"],"digest":v["digest"],"actual_files":len(seen)}),flush=True)
    base.write_json(out/"origin.json",{"origin_run":RUN,"origin_source":ORIGIN,"actual_job":entry["origin_job"],"engine":engine,"batch":batch,"diagnostic":entry["diagnostic"],"completed":entry.get("completed")})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True);p.add_argument("--batch",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();prepare(Path(".").resolve(),a.engine,a.batch,a.out)
