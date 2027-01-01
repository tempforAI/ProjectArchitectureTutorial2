#!/usr/bin/env python3
"""Assemble exactly 42 actual verified Qwen films from independently recovered batch artifacts.
No synthesis, no fabricated success or ref updates; every real producer is retained."""
from __future__ import annotations
import argparse, json, os, re, shutil, stat, subprocess, tempfile, zipfile
from pathlib import Path, PurePosixPath
import batch_render as base
import natural_revision as nr
import stage_render_objects as objects
rq=base.require
def actual_origin(root,entry,token):
    rid=entry["run"];sha=entry["source"];batch=entry["batch"]
    rq(type(rid) is int and rid>0 and re.fullmatch("[0-9a-f]{40}",sha) and re.fullmatch("(?:0[0-9]|1[0-9]|20)",batch),"invalid explicitly named actual producer")
    rq(subprocess.run(["git","merge-base","--is-ancestor",sha,base.source_identity()]).returncode==0,"actual producer not on authorized previous-release chain")
    run=objects.api_request(token,"GET","/actions/runs/"+str(rid));rq(run["status"]=="completed" and run["head_sha"]==sha and run["head_branch"]==nr.BRANCH and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"actual producer run ownership/state differs")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(rid)+"/jobs?per_page=100")["jobs"]
    targeted=entry["name"]=="targeted-natural-render-qwen-"+batch
    if targeted:
        # True word-level independent final-AAC check is part of this actual job.
        # A red targeted job may contain engineering media, but must not be selected.
        rq(batch in {"02","04"},"unexpected successful-lesson targeted scope")
        named=[v for v in jobs if v["id"]==entry["job"] and v["status"]=="completed" and v["conclusion"]=="success" and v["name"]=="targeted"]
    else:
        named=[v for v in jobs if v["id"]==entry["job"] and v["status"]=="completed" and v["conclusion"] in ("success","failure") and (v["name"].startswith("render ("+batch+",") and v["name"].endswith(", qwen)") or v["name"] in {"recover (qwen, "+batch+")","recover (qwen, "+batch+", preferred-erp-v3, .65)"})]
    rq(len(named)==1,"actual producing terminal job not found")
    allowed={"natural-render-qwen-"+batch,"recovered-natural-render-qwen-"+batch,"targeted-natural-render-qwen-"+batch}
    rq(entry["name"] in allowed,"unexpected actual artifact role")
    items=objects.api_request(token,"GET","/actions/runs/"+str(rid)+"/artifacts?per_page=100")["artifacts"]
    matches=[a for a in items if a["id"]==entry["artifact"] and a["name"]==entry["name"]]
    rq(len(matches)==1,"no exact official artifact")
    a=matches[0];w=a["workflow_run"]
    rq(not a["expired"] and a["size_in_bytes"]==entry["bytes"] and a["digest"]==entry["digest"] and w["head_sha"]==sha and w["id"]==rid and w["head_branch"]==nr.BRANCH and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"actual previous artifact metadata changed")
    return run,named[0],a
def extract(root,entry,token,out):
    run,job,a=actual_origin(root,entry,token);b=int(entry["batch"]);allowed_ids=set(nr.GROUPS[b]);out.mkdir()
    with tempfile.TemporaryDirectory(prefix="natural-finalization-") as td:
        archive=Path(td)/"actual.zip";objects.download_archive(token,a["id"],archive,a["size_in_bytes"],a["digest"])
        rq(archive.stat().st_size==a["size_in_bytes"] and "sha256:"+base.digest(archive)==a["digest"],"actual previous ZIP bytes differ")
        seen=set()
        with zipfile.ZipFile(archive) as z:
            m=z.infolist();rq(len(m)<80 and sum(v.file_size for v in m)<200000000,"unexpected prior ZIP size")
            for v in m:
                p=PurePosixPath(v.filename);mode=(v.external_attr>>16)&0o170000
                rq(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in v.filename,"unsafe previous ZIP path")
                if v.is_dir():rq(len(p.parts)==1 and p.parts[0] in allowed_ids and mode in (0,stat.S_IFDIR),"unexpected actual directory");continue
                rq(mode in (0,stat.S_IFREG) and 0<v.file_size<95000000 and str(p) not in seen,"bad actual artifact entry")
                valid=(len(p.parts)==2 and p.parts[0] in allowed_ids and p.name in {p.parts[0]+s for s in nr.SUFFIX}) or (len(p.parts)==1 and p.name in {"batch-"+entry["batch"]+".json","failed-batch-"+entry["batch"]+".json"})
                rq(valid,"unexpected prior bundle path")
                dest=out.joinpath(*p.parts);dest.parent.mkdir(exist_ok=True,parents=True)
                with z.open(v) as src,dest.open("xb") as dst:shutil.copyfileobj(src,dst)
                rq(dest.stat().st_size==v.file_size,"actual artifact transfer differs");seen.add(str(p))
    manifest=base.read_json(out/("batch-"+entry["batch"]+".json"))
    rq(manifest["source"]==entry["source"] and manifest["run"]==entry["run"] and manifest["complete"] in (True,False),"actual producer manifest identity differs")
    records={v["id"]:v for v in manifest["records"]};rq(len(records)==len(manifest["records"]) and set(records)<=allowed_ids and set(entry["lessons"])<=set(records),"cannot promote non-verified or absent actual lesson")
    if job["conclusion"]=="success":rq(manifest["complete"] is True and set(records)==allowed_ids,"successful job does not contain complete verified batch")
    return records
def assemble(root,out,work):
    s=nr.source(root);ls,seconds=nr.schema(root);run=int(os.environ["GITHUB_RUN_ID"]);token=os.environ["READ_TOKEN"]
    req=base.read_json(root/"course/natural-finalize-request.json")
    rq(req["previous_release"]==nr.OLD and req["preferred_wav_sha256"]=="4adb084d02f0e317984048ad7620104fb215ae3bf91323a32de8f732e39530da","wrong previous release or chosen voice")
    by={l["id"]:l for l in ls};found={};work.mkdir()
    for k,entry in enumerate(req["artifacts"]):
        src=work/("artifact-%03d"%k);records=extract(root,entry,token,src)
        for lid in entry["lessons"]:
            rq(lid not in found,"same lesson selected twice")
            r=records[lid];actual_folder=src/lid
            qa,pr,screen,files=nr.verified(actual_folder,by[lid],seconds[lid],r)
            if (r["source"],r["run"])!=(entry["source"],entry["run"]):
                rq(r.get("rebound_only") is True and r.get("verification_run")==entry["run"] and r.get("verification_source")==entry["source"],"prior actual producer claim not backed by exact rebound receipt")
            rq(pr["model"]["reference"]["user_preferred_edited_wav_sha256"]==req["preferred_wav_sha256"] and pr["model"]["speaker"]=="serena","media not actual selected user voice")
            found[lid]=(r,actual_folder,entry)
        print(json.dumps({"actual_verified_artifact":entry["artifact"],"run":entry["run"],"source":entry["source"],"accepted_lessons":entry["lessons"]}),flush=True)
    rq(set(found)==set(nr.IDS),"cannot assemble without exactly 42 actual independently verified lessons")
    out.mkdir();(out/"videos").mkdir();(out/"chapters").mkdir();rows=[];models=set()
    for l in ls:
        lid=l["id"];r,f,entry=found[lid]
        qa,pros,screen,files=nr.verified(f,l,seconds[lid],r)
        shutil.copytree(f,out/"videos"/lid);shutil.copyfile(root/"chapters"/(lid+".md"),out/"chapters"/(lid+".md"));models.add(json.dumps(pros["model"],sort_keys=True))
        rows.append({"id":lid,"title":l["title"],"question":l["question"],"seconds":r["seconds"],"original_seconds":seconds[lid],"files":files,"source":r["source"],"actual_producer_run":r["run"],"verification_source":entry["source"],"verification_run":entry["run"],"producer_artifact_id":entry["artifact"],"producer_artifact_sha256":entry["digest"],"subtitle_cues":r["cues"],"paragraph_syntheses":r["calls"],"high_asr_review_count":r["high_review_count"],"video":f"videos/{lid}/{lid}.mp4","subtitles":f"videos/{lid}/{lid}.srt","notes":f"chapters/{lid}.md"})
    rq(len(models)==1,"mixed actual voice models")
    total=sum(x["seconds"] for x in rows);cues=sum(x["subtitle_cues"] for x in rows);calls=sum(x["paragraph_syntheses"] for x in rows)
    rq(cues==2225 and calls<cues*.55,"incomplete original script or noncontinuous narration")
    idx={"schema":1,"edition":"natural-paragraph-v2","previous_release":nr.OLD,"render_source":s,"actual_producer_run":None,"assembly_run":run,"actual_producers":req["artifacts"],"lessons":42,"original_total_seconds":sum(seconds.values()),"total_seconds":total,"subtitle_cues":cues,"paragraph_syntheses":calls,"model":json.loads(models.pop()),"all_measured_checks_passed":True,"human_listening_verified":False,"items":rows}
    base.write_json(out/"videos/index.json",idx)
    def fmt(t):
        n=round(t);return f"{n//3600}小时{n//60%60}分{n%60}秒"
    lines=["# 架构怎么选：第二版连贯语音修订","","使用你亲耳选中的新版ERP亲切普通话声线与连贯语义段落，保留完整42课及原有字幕，按实际音轨重新对齐动画。","","总时长："+fmt(total)+"（原课程："+fmt(sum(seconds.values()))+"）。","","| 课号 | 主题 | 成片 | 图文 / 字幕 |","| --- | --- | --- | --- |"]
    for r in rows:
        p=r["id"].split("-",2);no=p[0][2:]+("."+p[1] if p[1].isdigit() else "")
        lines.append(f'| {no} | [{r["title"]}]({r["video"]}) | {base.minutes(r["seconds"])} | [图文]({r["notes"]}) / [字幕]({r["subtitles"]}) |')
    lines+=["","[前一完整版本留档](https://github.com/"+nr.REPO+"/tree/"+nr.OLD+") · [你选择的实际ERP语音试样](https://github.com/tempforAI/ProjectArchitectureTutorial3/actions/runs/53203091941) · [完整成片与逐段验证信息](videos/index.json)","","旁白使用指定合成声音。时间戳、独立识别、语速和实际音画检查不等于真人逐句试听。实际已完成的合格成片/语段原样保留，只恢复实际缺失或经证据指出需修改的部分。"]
    (out/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    rq({p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}==nr.PATHS,"unexpected actual release inventory")
    print(json.dumps({"actual_complete_lessons":42,"actual_producing_artifacts":len(req["artifacts"]),"actual_subtitle_cues":cues,"actual_paragraphs":calls,"total_seconds":total}),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--bundle",required=True,type=Path);p.add_argument("--work",required=True,type=Path);a=p.parse_args();assemble(Path(".").resolve(),a.bundle,a.work)
