#!/usr/bin/env python3
"""Read exact failed-pilot artifacts using the repository-job's read-only Actions token."""
import argparse, json, os, re, shutil, stat, tempfile, zipfile, subprocess
from pathlib import Path, PurePosixPath
import batch_render as base
import stage_render_objects as objects
ORIGIN="c6f111b72feeaadd2dbbb27e27adeaa5e1bc7f85"
RUN=53202130463
BRANCH="work/natural-prosody-v2"
GROUPS={f"{i//2:02}":base.IDS[i:i+2] for i in range(0,42,2)}
SUFFIX=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",".asr.json",".prosody.json")
rq=base.require
def supplemental(root,out,entry,token,origin_run,origin_source,engine,batch):
    """Retrieve only one explicitly proven native PCM from another exact official
    recovery job. The original failed source/raw/old error remains separately
    preserved, so old acoustic evidence still has its authentic provenance.
    """
    requested=entry.get("supplemental_paragraphs",[])
    rq(type(requested) is list and len({(r["id"],r["group"]) for r in requested})==len(requested),"duplicate supplemental paragraph")
    if not requested:return []
    dest=out/"supplemental";dest.mkdir()
    for spec in requested:
        rid=spec["run"];src=spec["source"];aid=spec["artifact"]["id"];lid=spec["id"];group=spec["group"]
        rq(engine=="qwen" and lid in GROUPS[batch] and type(group) is int and 0<=group<100 and type(rid) is int and rid>0 and rid!=origin_run and re.fullmatch("[0-9a-f]{40}",src),"invalid supplemental scope")
        rq(subprocess.run(["git","merge-base","--is-ancestor",origin_source,src]).returncode==0 and subprocess.run(["git","merge-base","--is-ancestor",src,base.source_identity()]).returncode==0,"supplemental source not on verified original recovery lineage")
        run=objects.api_request(token,"GET","/actions/runs/"+str(rid))
        rq(run["head_sha"]==src and run["head_branch"]==BRANCH and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"wrong actual supplemental producer")
        jobs=objects.api_request(token,"GET","/actions/runs/"+str(rid)+"/jobs?per_page=100")["jobs"]
        good=[v for v in jobs if v["id"]==spec["job"] and v["status"]=="completed" and v["conclusion"]=="failure" and v["name"] in {"recover (qwen, "+batch+")","recover (qwen, "+batch+", preferred-erp-v3, .65)"}]
        rq(len(good)==1,"not the exact failed actual recovery producer job")
        official=objects.api_request(token,"GET","/actions/artifacts/"+str(aid));w=official["workflow_run"];a=spec["artifact"]
        rq(official["name"]=="recovered-natural-diagnostic-qwen-"+batch and not official["expired"] and official["id"]==aid and official["size_in_bytes"]==a["bytes"] and official["digest"]==a["digest"] and w["id"]==rid and w["head_sha"]==src and w["head_branch"]==BRANCH and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"supplemental official exact artifact identity differs")
        with tempfile.TemporaryDirectory(prefix="natural-supplement-zip-") as td:
            archive=Path(td)/"actual.zip";objects.download_archive(token,aid,archive,a["bytes"],a["digest"])
            rq(archive.stat().st_size==a["bytes"] and "sha256:"+base.digest(archive)==a["digest"],"actual supplemental artifact ZIP bytes differ")
            with zipfile.ZipFile(archive) as z:
                infos=z.infolist();rq(len(infos)<200 and len(set(z.namelist()))==len(infos) and sum(i.file_size for i in infos)<500000000,"supplemental actual archive inventory differs")
                for i in infos:
                    q=PurePosixPath(i.filename);rq(q.parts and not q.is_absolute() and ".." not in q.parts and chr(92) not in i.filename,"unsafe supplemental ZIP")
                folder=dest/lid;folder.mkdir(exist_ok=True)
                for ext,key in ((".wav","raw_wav_sha256"),(".json","meta_sha256")):
                    filename="group-%03d"%group+ext;member=z.getinfo(lid+"/"+filename);rq((member.external_attr>>16)&0o170000 in (0,stat.S_IFREG) and 0<member.file_size<95000000,"unsafe actual supplemental member")
                    target=folder/filename
                    with z.open(member) as f,target.open("xb") as out_file:shutil.copyfileobj(f,out_file)
                    rq(base.digest(target)==spec[key],"supplemental actual selected member bytes differ")
                meta=base.read_json(folder/("group-%03d.json"%group));pr=meta["profile"];cad=pr["cadence_selection"];repair=cad["explicit_same_voice_repair"]
                rq(meta["raw_wav_sha256"]==spec["raw_wav_sha256"] and meta["used_pcm_sha256"]==spec["used_pcm_sha256"] and pr["raw_pcm_sha256"]==spec["raw_pcm16_sha256"] and pr["id"]==lid and pr["group"]==group and pr["cues"]==spec["cues"] and cad["selected_seed"]==spec["seed"]==pr["seed"] and cad["selected_raw_pcm16_sha256"]==pr["raw_pcm_sha256"] and repair["actual_prior_run"]==origin_run and repair["actual_prior_artifact"]==entry["diagnostic"]["id"] and repair["new_actual_calls"]==1,"supplemental original-to-new exact take provenance differs")
        print(json.dumps({"actual_supplemental_waveform_precisely_preserved":True,"id":lid,"group":group,"run":rid,"artifact":aid,"raw_wav_sha256":spec["raw_wav_sha256"],"used_pcm_sha256":spec["used_pcm_sha256"]}),flush=True)
    return requested
def prepare(root,engine,batch,out):
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"wrong exact repository or work branch")
    base.source_identity();req=base.read_json(root/"course/natural-resume-request.json")
    run_id=req["origin_run"];origin_source=req["origin_source"];origin_kind=req.get("origin_kind","comparison")
    rq(type(run_id) is int and run_id>0 and re.fullmatch("[0-9a-f]{40}",origin_source) and engine in ("qwen","kokoro") and batch in GROUPS and origin_kind in ("comparison","d-pilot","full","recovery"),"invalid explicit recovery identity")
    rq(subprocess.run(["git","merge-base","--is-ancestor",origin_source,base.source_identity()]).returncode==0,"prior producer is not a verified ancestor of current authorized source")
    if origin_kind=="comparison":rq(run_id==RUN and origin_source==ORIGIN,"comparison pilot origin differs")
    if origin_kind=="d-pilot":rq(batch=="02" and engine=="kokoro","invalid selected D pilot scope")
    entry=next(x for x in req["entries"] if x["engine"]==engine and x["batch"]==batch)
    token=os.environ["READ_TOKEN"]
    run=objects.api_request(token,"GET","/actions/runs/"+str(run_id))
    rq(run["head_sha"]==origin_source and run["head_branch"]==BRANCH and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"prior actual producer ownership differs")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(run_id)+"/jobs?per_page=100")["jobs"]
    def valid_name(name):
        if origin_kind=="d-pilot":return name=="render"
        if origin_kind=="recovery":return name in {"recover ("+engine+", "+batch+")","recover ("+engine+", "+batch+", preferred-erp-v3, .65)"}
        return name.startswith("render ("+batch+",") and name.endswith(", "+engine+")")
    valid=[x for x in jobs if x["id"]==entry["origin_job"] and valid_name(x["name"]) and x["status"]=="completed" and x["conclusion"]=="failure"]
    rq(len(valid)==1,"origin exact job is not actual terminal failure")
    actual={x["name"]:x for x in objects.api_request(token,"GET","/actions/runs/"+str(run_id)+"/artifacts?per_page=100")["artifacts"]}
    out.mkdir()
    for kind in ("diagnostic","completed"):
        target=out/("raw" if kind=="diagnostic" else "complete");target.mkdir()
        expected=entry.get(kind)
        if expected is None:continue
        if origin_kind=="d-pilot":name="natural-d-pilot-"+("diagnostic" if kind=="diagnostic" else "media")
        else:name=("recovered-" if origin_kind=="recovery" else "")+"natural-"+("diagnostic" if kind=="diagnostic" else "render")+"-"+engine+"-"+batch
        v=actual[name];w=v["workflow_run"]
        rq(not v["expired"] and v["id"]==expected["id"] and v["size_in_bytes"]==expected["bytes"] and v["digest"]==expected["digest"] and w["id"]==run_id and w["head_sha"]==origin_source and w["head_branch"]==BRANCH and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"actual immutable artifact metadata differ")
        detail=objects.api_request(token,"GET","/actions/artifacts/"+str(v["id"]))
        rq(detail["digest"]==expected["digest"] and detail["workflow_run"]["head_sha"]==origin_source,"artifact identity differs")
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
                        rq(len(p.parts)==2 and p.parts[0] in GROUPS[batch] and (re.fullmatch(r"group-[0-9]{3}\.(?:wav|json|cadence\.json)",p.name) or re.fullmatch(r"candidate-group-[0-9]{3}-2027010[123]\.wav",p.name) or p.name=="alignment-failures.json"),"unexpected raw actual paragraph path")
                    else:
                        rq((len(p.parts)==2 and p.parts[0] in GROUPS[batch] and p.name in {p.parts[0]+x for x in SUFFIX}) or (len(p.parts)==1 and p.name in {"batch-"+batch+".json","failed-batch-"+batch+".json"}),"unexpected actual completed media path")
                    dest=target.joinpath(*p.parts);dest.parent.mkdir(exist_ok=True,parents=True)
                    with z.open(m) as src,dest.open("xb") as dst:shutil.copyfileobj(src,dst)
                    rq(dest.stat().st_size==m.file_size,"previous actual file bytes differ");seen.add(str(p))
        print(json.dumps({"kind":kind,"artifact":v["id"],"bytes":v["size_in_bytes"],"digest":v["digest"],"actual_files":len(seen)}),flush=True)
    hints=entry.get("resegment_hints",[])
    rq(isinstance(hints,list) and len(hints)<=60,"invalid exact acoustic locator list")
    for h in hints:
        rq(h["id"] in GROUPS[batch] and type(h["group"]) is int and 0<=h["group"]<100 and h["cues"]==sorted(set(h["cues"])) and len(h["cues"])>=1 and h["target_cue"] in h["cues"] and h["original_error"].strip(),"invalid exact acoustic locator")
        rq(all(re.fullmatch(r"[0-9a-f]{64}",h[k]) for k in ("old_raw_sha256","old_meta_sha256","failure_sha256","used_pcm_sha256","speech_inventory_sha256")),"invalid locator hashes")
        rq(h.get("method","strict-overlap") in ("strict-overlap","reviewed-term-resample-16k"),"unknown actual acoustic locator method")
        if h.get("method")=="reviewed-term-resample-16k":rq(isinstance(h["term"],str) and h["term"].strip() and isinstance(h["spoken_variant"],str) and h["spoken_variant"].strip() and len(h["crop_starts"])==2 and all(type(x) is int and x>0 for x in h["crop_starts"]) and type(h["expected_early_sample"]) is int and h["expected_early_sample"]>0,"invalid exact reviewed term/crop request")
    rq(len({(h["id"],h["group"]) for h in hints})==len(hints),"duplicate acoustic locator")
    supplemental_paragraphs=supplemental(root,out,entry,token,run_id,origin_source,engine,batch)
    duration_reviews=entry.get("duration_reviews",[])
    rq(type(duration_reviews) is list and len({q["id"] for q in duration_reviews})==len(duration_reviews) and all(q["id"] in GROUPS[batch] and q["previous_release"]=="d1c9c67d1fea17729c4fd6e0143929a6aa4e228a" and 1.0<=q["max_previous_full_ratio"]<=1.25 and q["reason"].strip() for q in duration_reviews),"invalid exact duration review scope")
    replay_only=entry.get("replay_only",False)
    rq(type(replay_only) is bool and (not replay_only or engine=="qwen" and entry.get("diagnostic") is not None and all("saved_alternate" in a for a in entry.get("replace_groups",[]))),"invalid zero-synthesis recovery boundary")
    base.write_json(out/"origin.json",{"origin_run":run_id,"origin_source":origin_source,"origin_kind":origin_kind,"actual_job":entry["origin_job"],"engine":engine,"batch":batch,"diagnostic":entry["diagnostic"],"completed":entry.get("completed"),"replace_groups":entry.get("replace_groups",[]),"resegment_hints":hints,"replay_only":replay_only,"supplemental_paragraphs":supplemental_paragraphs,"duration_reviews":duration_reviews})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True);p.add_argument("--batch",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();prepare(Path(".").resolve(),a.engine,a.batch,a.out)
