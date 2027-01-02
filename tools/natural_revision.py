#!/usr/bin/env python3
"""Continuous narration edition. Render complete course without changing the approved captions."""
from __future__ import annotations
import argparse, json, math, os, shutil, subprocess, sys, time, tempfile, base64
from pathlib import Path
import batch_render as base
import full_revision as fr
import stage_render_objects as objects
OLD="d1c9c67d1fea17729c4fd6e0143929a6aa4e228a"
BRANCH="work/natural-prosody-v2"
REPO="tempforAI/ProjectArchitectureTutorial2"
SCRIPT_SHA="3720e7339693aa71dd0034f98c0f132f6b9ff0734b23817494604ed861d41d65"
SUFFIX=(*fr.SUFFIX, ".prosody.json")
IDS=base.IDS
rq=base.require
jread=base.read_json
jwrite=base.write_json
GROUPS=[IDS[i:i+2] for i in range(0,42,2)]
PATHS={"README.md","videos/index.json"}|{f"videos/{i}/{i}{s}" for i in IDS for s in SUFFIX}|{f"chapters/{i}.md" for i in IDS}
def git(*args): return subprocess.check_output(["git",*args],text=True).strip()
def source(root):
    sha=base.source_identity()
    rq(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"incorrect render repo/ref")
    rq(subprocess.run(["git","merge-base","--is-ancestor",OLD,sha]).returncode==0,"not based on verified complete course")
    rq(base.digest(root/"course/lessons.json")==SCRIPT_SHA,"approved full course text changed")
    return sha
def schema(root):
    lessons,seconds=base.load_course(root)
    rq(len(lessons)==42 and len(seconds)==42,"incomplete course")
    return lessons,seconds
def rec(path): return {"bytes":path.stat().st_size,"sha256":base.digest(path)}
def plan(root,out):
    s=source(root); schema(root)
    req=jread(root/"course/natural-render-request.json");mode=req["mode"]
    rq(mode in ("pilot","full") and req["previous_release"]==OLD,"incorrect run request")
    selected=[i for i in range(len(GROUPS)) if mode=="full" or i in {2,9}]
    engines=["qwen","kokoro"] if mode=="pilot" else [req["engine"]]
    rq(all(v in {"qwen","kokoro"} for v in engines),"unclear voice engine")
    scale=".65" if mode=="pilot" else "not-applicable"
    repair="none" if mode=="pilot" else req["term_repair"]
    if mode=="full":rq(engines==["qwen"] and repair=="preferred-erp-v3" and req["voice_reference_sha256"]=="4adb084d02f0e317984048ad7620104fb215ae3bf91323a32de8f732e39530da","full production must use the user explicitly preferred real ERP voice")
    matrix={"include":[{"batch":f"{i:02}","ids":GROUPS[i],"engine":e} for e in engines for i in selected]}
    with out.open("a",encoding="utf-8") as f:f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\nsource="+s+"\nmode="+mode+"\nscale="+scale+"\nterm_repair="+repair+"\n")
    print(json.dumps({"source":s,"batches":len(matrix["include"]),"lessons":sum(len(GROUPS[i]) for i in selected),"engines":engines,"mode":mode}))
def verified(folder,l,original,record=None):
    lid=l["id"];tm=jread(folder/(lid+".timing.json"));qa=base.checked_qa(folder/(lid+".qa.json"),lid,original)
    screen=jread(folder/(lid+".asr.json"));pros=jread(folder/(lid+".prosody.json"))
    import natural_voice
    n=natural_voice.timing_check(l,tm)
    rq(n==len(tm["lines"])==len(screen["cues"]) and all(x["recognized"].strip() for x in screen["cues"]),"caption or independent speech recognition incomplete")
    rq(tm["sample_rate"]==24000 and tm["total_samples"]>0,"invalid audio clock")
    rq(pros["cue_count"]==n and pros["human_listening_verified"] is False and pros["all_alignment_checks_passed"] is True,"incomplete actual paragraph-alignment evidence")
    rq(pros["synthetic_calls"]>=1 and pros["synthetic_calls"]<n and pros["continuous_multicue_paragraphs"]>=1,"not a genuine continuous narration improvement")
    rq(pros["inserted_sentence_silence_samples"]==0,"per-subtitle artificial silence reintroduced")
    rq(pros["audio_sample_count"]==tm["total_samples"] and pros["timing_sha256"]==base.digest(folder/(lid+".timing.json")),"paragraph receipt does not match delivered clock")
    groups=pros["groups"];profiles=pros["actual_acoustic_profiles"];rq(len(groups)==len(profiles)==pros["synthetic_calls"] and sum(len(g["cues"])>1 for g in groups)==pros["continuous_multicue_paragraphs"],"incorrect actual continuous paragraph inventory")
    pos=0;covered=[]
    for i,(g,profile) in enumerate(zip(groups,profiles,strict=True)):
        rq(g["group"]==profile["group"]==i and g["cues"]==profile["cues"] and g["start_sample"]==pos<g["end_sample"] and len(g["boundary_evidence"])==len(g["cues"]) and bool(g["token_timestamps"]),"wrong actual paragraph evidence")
        rq(g["end_sample"]-g["start_sample"]==profile["samples"],"actual paragraph sample count differs")
        if "used_pcm_sha256" in profile:rq(profile["used_pcm_sha256"]==g["pcm16_sha256"],"actual paragraph used PCM hash differs")
        rows=[x for x in tm["lines"] if x["paragraph"]==i]
        rq([x["cue"] for x in rows]==g["cues"] and rows[0]["start_sample"]==g["start_sample"] and rows[-1]["next_sample"]==g["end_sample"],"caption boundaries do not cover exact actual paragraph")
        covered.extend(g["cues"]);pos=g["end_sample"]
    rq(covered==list(range(1,n+1)) and pos==tm["total_samples"],"incomplete or duplicated actual paragraph timeline")
    rq(pros["pcm_sha256"]==qa["inputs"]["wav"]["sha256"],"measured paragraph audio differs from render inputs")
    rq(all(qa["inputs"][key]["sha256"]==base.digest(folder/(lid+ext)) for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing"))),"checked media differs")
    rq(base.digest(folder/(lid+".contact.png"))==qa["contact_sheet"]["sha256"],"contact sheet differs")
    expected={lid+x for x in SUFFIX}
    rq({p.name for p in folder.iterdir()}==expected and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),"wrong course output inventory")
    files={v:rec(folder/v) for v in sorted(expected)}
    if record is not None:
        rq(record["files"]==files and record.get("cues",record.get("subtitle_cues"))==n and record["seconds"]==qa["media"]["durations_seconds"]["format"],"production receipt differs")
    return qa,pros,screen,files
def render(root,batch,model,align,asr,work,dist):
    s=source(root);ls,seconds=schema(root);run=int(os.environ["GITHUB_RUN_ID"])
    k=int(batch);rq(0<=k<len(GROUPS) and batch==f"{k:02}","invalid batch")
    import natural_voice,route_draw
    from asr import run as recognize
    work.mkdir();dist.mkdir();engine=natural_voice.make_engine(model,align)
    records=[];failed=[]
    for l in [v for v in ls if v["id"] in GROUPS[k]]:
        try:
            lid=l["id"];f=work/lid;print(json.dumps({"id":lid,"phase":"continuous narration"}),flush=True)
            prior=os.environ.get("NATURAL_PRIOR")
            candidate=Path(prior)/"complete"/lid if prior else None
            complete_candidate=(candidate is not None and candidate.is_dir() and {p.name for p in candidate.iterdir()}=={lid+x for x in SUFFIX} and jread(candidate/(lid+".qa.json")).get("passed") is True)
            if complete_candidate:
                from natural_repair import repair_complete
                origin=jread(Path(prior)/"origin.json")
                origin["raw_root"]=str(Path(prior)/"raw")
                target=dist/lid;original_folder=Path(prior)/"complete"/lid
                if jread(original_folder/(lid+".prosody.json"))["timing_sha256"]!=base.digest(original_folder/(lid+".timing.json")):
                    repair_complete(original_folder,target,l,seconds[lid],origin)
                else:
                    verified(original_folder,l,seconds[lid]);shutil.copytree(original_folder,target)
                qa,pros,screen,files=verified(target,l,seconds[lid])
                actual_companion=origin.get("companion_producer")
                if actual_companion is not None:
                    rq(actual_companion["id"]==lid and actual_companion["files"]==files and actual_companion["cues"]==pros["cue_count"],"actual retained companion exact files or source clock differ")
                old_source=actual_companion["source"] if actual_companion is not None else origin["origin_source"]
                old_run=actual_companion["run"] if actual_companion is not None else origin["origin_run"]
                records.append({"id":lid,"source":old_source,"run":old_run,"rebound_only":True,"verification_source":s,"verification_run":run,"seconds":qa["media"]["durations_seconds"]["format"],"cues":pros["cue_count"],"calls":pros["synthetic_calls"],"high_review_count":screen["high_review_count"],"files":files})
                jwrite(dist/("batch-"+batch+".json"),{"schema":1,"source":s,"run":run,"complete":len(records)==len(GROUPS[k]),"records":records})
                print(json.dumps({"id":lid,"actual_prior_complete_media_retained":True,"original_producer_run":old_run}),flush=True)
                continue
            natural_voice.narrate(l,engine,f)
            tm=jread(f/"timing.json"); n=natural_voice.timing_check(l,tm)
            before_digest=base.digest(f/"timing.json")
            route_draw.render(l,f,24,False);route_draw.render(l,f,24,True)
            # Semantic rendering appends visual metadata only. Bind actual final
            # timing bytes without letting it change audio/caption/paragraph boundaries.
            final_tm=jread(f/"timing.json")
            rq({k:v for k,v in tm.items() if k!="lines"}=={k:v for k,v in final_tm.items() if k!="lines"} and len(tm["lines"])==len(final_tm["lines"]),"visual renderer changed actual audio clock")
            for previous,current in zip(tm["lines"],final_tm["lines"],strict=True):
                sc=l["scenes"][current["scene"]]
                if "route_map" not in sc:rq(previous==current,"non-route timing changed")
                else:
                    allowed={"focus","transfer","diagram"}
                    rq({k:v for k,v in previous.items() if k not in allowed}=={k:v for k,v in current.items() if k not in allowed},"visual renderer changed actual spoken source or sample boundary")
                    focus,paths,_=route_draw.effective(sc,current["beat"],current["caption"])
                    rq(current["focus"]==focus and current["diagram"]["focus"]==focus and current["diagram"]["paths"]==paths and current["diagram"]["mode"]==sc["route_map"]["mode"],"visual semantic route metadata differs")
            rq(natural_voice.timing_check(l,final_tm)==n,"final visual timing changed original captions")
            pp=f/(lid+".prosody.json");pros=jread(pp)
            rq(pros["timing_sha256"]==before_digest,"original narration timing binding differs")
            pros["pre_visual_timing_sha256"]=before_digest;pros["timing_sha256"]=base.digest(f/"timing.json");pros["visual_only_timing_metadata_verified"]=True
            max_ratio=1.35;duration_review_args=[]
            if prior:
                original=jread(Path(prior)/"origin.json");reviews=[v for v in original.get("duration_reviews",[]) if v["id"]==lid]
                rq(len(reviews)<=1,"ambiguous course duration review")
                if reviews:
                    review=reviews[0]
                    # Full prior V2 is the appropriate voice-only baseline. The
                    # original V1 duration remains in QA metadata; no content is
                    # shortened or globally accelerated to game that stale ratio.
                    prev=json.loads(git("show",OLD+":videos/index.json"))
                    older=next(v for v in prev["items"] if v["id"]==lid)
                    rq(review["previous_release"]==OLD and math.isclose(older["original_seconds"],seconds[lid],abs_tol=1e-6) and math.isclose(older["seconds"],review["previous_full_seconds"],abs_tol=1e-6) and 1.0<=review["max_previous_full_ratio"]<=1.25,"reviewed previous immutable complete lesson duration differs")
                    max_ratio=max(1.35,older["seconds"]*review["max_previous_full_ratio"]/seconds[lid]);duration_review_args=["--prior-expanded-seconds",str(older["seconds"])]
                    pros["explicit_full_prior_duration_review"]={**review,"original_v1_seconds":seconds[lid],"effective_max_original_v1_ratio":max_ratio,"new_actual_pcm_seconds":final_tm["total_samples"]/24000,"content_unchanged":True,"no_rate_adjustment_for_duration":True}
            jwrite(pp,pros)
            # Original full audio, subtitle, render checks still run; reviewed
            # duration exception relates only to one explicitly identified lesson.
            subprocess.run([sys.executable,str(root/"tools/check_render.py"),"--out",str(f),"--id",lid,"--source-seconds",str(seconds[lid]),"--min-ratio",".60","--max-ratio",str(max_ratio)]+duration_review_args,cwd=root,check=True)
            recognize(f,lid,asr)
            from natural_audit import audit
            audit(root,lid,f)
            target=dist/lid;target.mkdir()
            for ext in SUFFIX:shutil.copyfile(f/("timing.json" if ext==".timing.json" else lid+ext),target/(lid+ext))
            qa,pros,screen,files=verified(target,l,seconds[lid])
            records.append({"id":lid,"source":s,"run":run,"seconds":qa["media"]["durations_seconds"]["format"],"cues":n,"calls":pros["synthetic_calls"],"high_review_count":screen["high_review_count"],"files":files})
            jwrite(dist/("batch-"+batch+".json"),{"schema":1,"source":s,"run":run,"complete":len(records)==len(GROUPS[k]),"records":records})
            print(json.dumps({"id":lid,"cues":n,"seconds":records[-1]["seconds"],"calls":pros["synthetic_calls"],"complete":True},ensure_ascii=False),flush=True)
        except Exception as error:
            import traceback
            traceback.print_exc()
            failed.append({"id":l["id"],"error":type(error).__name__+": "+str(error),"actual_producer_source":s,"actual_producer_run":run})
            jwrite(dist/("failed-batch-"+batch+".json"),{"source":s,"run":run,"failed":failed,"completed_ids":[v["id"] for v in records]})
            print(json.dumps({"id":l["id"],"actual_render_failed":True,"error":str(error),"independent_other_lessons_continue":True},ensure_ascii=False),flush=True)
    if hasattr(engine,"close"):engine.close()
    rq(not failed and len(records)==len(GROUPS[k]),"at least one actual lesson failed; retained independent completed media and raw evidence")
def assemble(root,artifacts,bundle):
    s=source(root);ls,seconds=schema(root);run=int(os.environ["GITHUB_RUN_ID"])
    expected=set(IDS)|{f"batch-{i:02}.json" for i in range(len(GROUPS))}
    rq({p.name for p in artifacts.iterdir()}==expected,"incomplete or extra render artifacts")
    manifests={}
    for i,g in enumerate(GROUPS):
        m=jread(artifacts/f"batch-{i:02}.json")
        rq(m["run"]==run and m["source"]==s and m["complete"] is True and [v["id"] for v in m["records"]]==g,"wrong producer or incomplete batch")
        for item in m["records"]:manifests[item["id"]]=item
    bundle.mkdir();(bundle/"videos").mkdir();(bundle/"chapters").mkdir()
    rows=[];models=set()
    for l in ls:
        lid=l["id"];r=manifests[lid];f=artifacts/lid
        qa,pros,screen,files=verified(f,l,seconds[lid],r)
        shutil.copytree(f,bundle/"videos"/lid);shutil.copyfile(root/"chapters"/(lid+".md"),bundle/"chapters"/(lid+".md"))
        models.add(json.dumps(pros["model"],sort_keys=True))
        rows.append({"id":lid,"title":l["title"],"question":l["question"],"seconds":r["seconds"],"original_seconds":seconds[lid],"files":files,"source":s,"actual_producer_run":run,"subtitle_cues":r["cues"],"paragraph_syntheses":r["calls"],"high_asr_review_count":r["high_review_count"],"video":f"videos/{lid}/{lid}.mp4","subtitles":f"videos/{lid}/{lid}.srt","notes":f"chapters/{lid}.md"})
    rq(len(models)==1 and len(rows)==42,"inconsistent speaker/model or missing course")
    total=sum(r["seconds"] for r in rows);cues=sum(r["subtitle_cues"] for r in rows);calls=sum(r["paragraph_syntheses"] for r in rows)
    rq(cues==2225 and calls<cues*.55,"paragraph synthesis not sufficiently replacing previous cue resets")
    index={"schema":1,"edition":"natural-paragraph-v2","previous_release":OLD,"render_source":s,"actual_producer_run":run,"lessons":42,"original_total_seconds":sum(seconds.values()),"total_seconds":total,"subtitle_cues":cues,"paragraph_syntheses":calls,"model":json.loads(models.pop()),"all_measured_checks_passed":True,"human_listening_verified":False,"items":rows}
    jwrite(bundle/"videos/index.json",index)
    def fmt(t):
        n=round(t);return f"{n//3600}小时{n//60%60}分{n%60}秒"
    lines=["# 架构怎么选：第二版连贯语音修订","","针对断句机械、语调反复重置的问题，旁白改为有上下文的连续段落合成，再以实际音轨时间戳对齐字幕和动画。原42集完整讲稿逐字保留。","","全套实际时长："+fmt(total)+"，原课程："+fmt(sum(seconds.values()))+"。","","| 课号 | 主题 | 成片时长 | 图文 / 字幕 |","| --- | --- | --- | --- |"]
    for r in rows:
        p=r["id"].split("-",2);no=p[0][2:]+("."+p[1] if p[1].isdigit() else "")
        lines.append(f'| {no} | [{r["title"]}]({r["video"]}) | {base.minutes(r["seconds"])} | [图文]({r["notes"]}) / [字幕]({r["subtitles"]}) |')
    lines+=["","[上一个完整版本留档](https://github.com/"+REPO+"/tree/"+OLD+") · [完整成片校验及语音生产记录](videos/index.json)","","语音仍为合成普通话。语音段落、识别与实际音画时钟的机器检查并不等同于真人逐句试听。"]
    (bundle/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    rq({p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}==PATHS,"incomplete release tree")
    print(json.dumps({"lessons":42,"media":42*len(SUFFIX),"seconds":total,"cues":cues,"paragraph_calls":calls}),flush=True)
def stage(root,bundle,out):
    s=source(root);ls,seconds=schema(root)
    index=jread(bundle/"videos/index.json");rq(index["render_source"]==s and index.get("assembly_run",index["actual_producer_run"])==int(os.environ["GITHUB_RUN_ID"]) and index["all_measured_checks_passed"] is True,"wrong actual publication source")
    rq({p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}==PATHS and all(not p.is_symlink() for p in bundle.rglob("*")),"wrong bundle inventory")
    for l,r in zip(ls,index["items"],strict=True):
        rq(l["id"]==r["id"],"incorrect actual lesson identity")
        verified(bundle/"videos"/l["id"],l,seconds[l["id"]],r)
        rq((bundle/"chapters"/(l["id"]+".md")).read_bytes()==(root/"chapters"/(l["id"]+".md")).read_bytes(),"published complete notes changed")
    token=os.environ["OBJECT_TOKEN"];root_tree=git("rev-parse",s+"^{tree}")
    remote=objects.api_request(token,"GET","/git/commits/"+s);rq(remote["tree"]["sha"]==root_tree,"source tree mismatch")
    known={line.split("\t",1)[0].split()[2] for line in git("ls-tree","-r",s).splitlines() if line.startswith("100644 blob ")}
    inventory={};entries=[];seen=set()
    for rel in sorted(PATHS):
        v=(bundle/rel).read_bytes();rq(0<len(v)<95000000,"invalid publication file")
        h=objects.oid(v);inventory[rel]={"oid":h,**rec(bundle/rel)}
        if h not in known and h not in seen:
            started=time.monotonic();a=objects.api_request(token,"POST","/git/blobs",{"encoding":"base64","content":base64.b64encode(v).decode("ascii")})
            rq(a["sha"]==h,"remote staged bytes mismatch");seen.add(h);time.sleep(max(0,1.25-(time.monotonic()-started)))
        entries.append({"path":rel,"mode":"100644","type":"blob","sha":h})
        if len(entries)%30==0:print(json.dumps({"staged":len(entries),"total":len(PATHS)}),flush=True)
    with tempfile.TemporaryDirectory(prefix="natural-public-index-") as d:
        env=os.environ.copy();env["GIT_INDEX_FILE"]=str(Path(d)/"idx");objects.git(root,"read-tree",s,env=env)
        for rel in sorted(PATHS):rq(objects.git(root,"hash-object","-w","--stdin",data=(bundle/rel).read_bytes())==inventory[rel]["oid"],"local Git blob mismatch")
        payload="".join("100644 "+inventory[rel]["oid"]+"\t"+rel+"\n" for rel in sorted(PATHS)).encode()
        objects.git(root,"update-index","--index-info",env=env,data=payload);tree=objects.git(root,"write-tree",env=env)
    result=objects.api_request(token,"POST","/git/trees",{"base_tree":root_tree,"tree":entries});rq(result["sha"]==tree,"remote tree mismatch")
    sha=objects.api_request(token,"POST","/git/commits",{"message":"Publish 42 complete architecture lessons with continuous natural Mandarin narration","tree":tree,"parents":[s]})["sha"]
    got=objects.api_request(token,"GET","/git/commits/"+sha);rq(got["tree"]["sha"]==tree and [p["sha"] for p in got["parents"]]==[s],"remote commit mismatch")
    out.mkdir();receipt={"source":s,"run":index.get("assembly_run",index["actual_producer_run"]),"publication":sha,"tree":tree,"paths":len(PATHS),"inventory":inventory,"total_seconds":index["total_seconds"],"paragraph_syntheses":index["paragraph_syntheses"],"subtitle_cues":index["subtitle_cues"],"refs_written":False}
    jwrite(out/"object-receipt.json",receipt);print(json.dumps({k:v for k,v in receipt.items() if k!="inventory"}),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("plan");a.add_argument("--github-output",type=Path,required=True)
    a=sub.add_parser("render");a.add_argument("--batch",required=True)
    for v in ("model","align","asr","work","dist"):a.add_argument("--"+v,required=True,type=Path)
    a=sub.add_parser("assemble");a.add_argument("--artifacts",type=Path,required=True);a.add_argument("--bundle",type=Path,required=True)
    a=sub.add_parser("stage");a.add_argument("--bundle",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    if a.cmd=="plan":plan(root,a.github_output)
    elif a.cmd=="render":render(root,a.batch,a.model,a.align,a.asr,a.work,a.dist)
    elif a.cmd=="assemble":assemble(root,a.artifacts,a.bundle)
    else:stage(root,a.bundle,a.out)
if __name__=="__main__":main()
