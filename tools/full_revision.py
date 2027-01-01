#!/usr/bin/env python3
"""Full-content second edition: preserve the reviewed original scope and every actual media receipt."""
from __future__ import annotations
import argparse, copy, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import batch_render as base
import stage_render_objects as objects
BASE_RELEASE="bbb24f6b5c096088831f3a0d3e84534f01f266b9"
SOURCE=base.SOURCE_COMMIT
BRANCH="work/spoken-full-revision"
REQ="course/full-revision-request.json"
COVERAGE="course/full-coverage.json"
ASR_SUFFIX=".asr.json"
SUFFIX=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",ASR_SUFFIX)
IDS=base.IDS
# Three lessons per runner gives individual batches a bounded retry and memory footprint.
GROUPS=[IDS[i:i+3] for i in range(0,42,3)]
FILES={"README.md","videos/index.json"}|{f"chapters/{i}.md" for i in IDS}|{f"videos/{i}/{i}{s}" for i in IDS for s in SUFFIX}
rq=base.require

def byte_record(p): return {"bytes":p.stat().st_size,"sha256":base.digest(p)}
def jread(p): return base.read_json(p)
def jwrite(p,d): base.write_json(p,d)
def lines(text):
    chunks=re.findall(r"[^。！？；!?;\n]+[。！？；!?;]*",text.strip())
    out=[]
    for chunk in chunks:
        # attach a closing quote after sentence punctuation to the preceding subtitle
        if out:
            m=re.match(r'^[”’」』）】》]+',chunk)
            if m:
                out[-1]+=m[0];chunk=chunk[len(m[0]):]
        if chunk.strip():out.append(chunk.strip())
    return out
def pairs(beat):
    import voice
    a=lines(beat["say"]);b=lines(beat.get("speech",beat["say"]))
    rq(len(a)==len(b)>0,"nonparallel speech override")
    return list(zip(a,map(voice.terms,b)))
def content_pairs(lesson):
    for si,scene in enumerate(lesson["scenes"]):
        for bi,beat in enumerate(scene["beats"]):
            for cap,spoken in pairs(beat):yield si,bi,cap,spoken
def configure_voice(root):
    import voice
    reviewed=jread(root/"course/pronunciation-decisions.json")
    rq(reviewed["frozen_model_sha256"]==base.MODEL_SHA256 and set(voice.OVERRIDES).isdisjoint(reviewed["overrides"]),"reviewed voice dictionary mismatch")
    voice.OVERRIDES.update(reviewed["overrides"])
    # Add only explicitly reviewed contextual entries, not blanket single-character overrides.
    opt=root/"course/full-pronunciation.json"
    if opt.is_file():
        new=jread(opt)
        rq(new["model_sha256"]==base.MODEL_SHA256 and set(new["overrides"]).isdisjoint(voice.OVERRIDES),"unexpected new context dictionary")
        rq(all(len(k)>1 and len(v.strip())>1 for k,v in new["overrides"].items()),"single-character or empty override")
        voice.OVERRIDES.update(new["overrides"])
        voice.ENGLISH_OVERRIDES.update(new.get("english_overrides",{}))
    voice.paired=pairs
    return voice

def source(root):
    s=base.source_identity()
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"incorrect authorized project or branch")
    req=jread(root/REQ)
    rq(req=={"schema":1,"edition":"spoken-full-revision","previous_release":BASE_RELEASE,"original_source":SOURCE,"lessons":42,"batch_size":3,"speaker":14},"wrong content revision request")
    from subprocess import check_output
    rq(check_output(["git","show","-s","--format=%P","HEAD"],cwd=root,text=True).strip()==BASE_RELEASE,"wrong exact previous version")
    return s

def schema(root):
    lessons,seconds=base.load_course(root)
    cov=jread(root/COVERAGE)
    rq(cov.get("source")==SOURCE and cov.get("previous_release")==BASE_RELEASE,"content coverage evidence does not use fixed originals")
    rq(cov.get("published_source_json_sha256")==base.digest(root/"course/lessons.json"),"coverage map is stale relative to the actual complete script")
    rq([row["id"] for row in cov["lessons"]]==IDS,"need every original lesson coverage row in order")
    for l,row in zip(lessons,cov["lessons"]):
        rq(isinstance(row.get("points"),list) and len(row["points"])>=4,"no individual knowledge point mapping: "+l["id"])
        srt=row["original_srt_receipt"];rq(srt["id"]==l["id"] and srt["srt_path"]=="videos/"+l["id"]+".srt" and re.fullmatch(r"[0-9a-f]{40}",srt["srt_sha"]) and srt["source_caption_chars"]>0,"original SRT source receipt differs")
        rq(abs(row["original_runtime_seconds"]-seconds[l["id"]])<1e-6,"original runtime receipt differs")
        rq(row["new_source_caption_cues"]==sum(len(lines(b["say"])) for sc in l["scenes"] for b in sc["beats"]),"coverage file stale relative to revised narration")

        for k in row["points"]:
            rq(isinstance(k["point"],str) and bool(k["point"].strip()) and isinstance(k["scene"],int) and 0<=k["scene"]<len(l["scenes"]) and isinstance(k["beat"],int) and 0<=k["beat"]<len(l["scenes"][k["scene"]]["beats"]),"invalid coverage locator: "+l["id"])
        for s in l["scenes"]:
            m=s.get("route_map")
            if m is None: continue
            rq(len(m["paths"])==len(s["beats"]),"route paths vs beats")
            rq(all(len(e)==2 and e[0]!=e[1] and all(type(i)==int and 0<=i<len(s["items"]) for i in e) for e in m["edges"]),"bad background edges")
            n=len(s["items"]); edges={tuple(e) for e in m["edges"]}
            def pathok(p):
                return all(type(i)==int and 0<=i<n for i in p) and len(p)>=2 and all(i!=j for i,j in zip(p,p[1:]))
            rq(all(pathok(p) for pp in m["paths"] for p in pp),"invalid active path nodes; reverse reply paths need not be static background edges")
            for a in m.get("cue_actions",[]):
                rq(type(a["beat"])==int and 0<=a["beat"]<len(s["beats"]) and type(a["focus"])==int and 0<=a["focus"]<n and all(pathok(p) for p in a["paths"]),"bad cue action")
                rq(lines(s["beats"][a["beat"]]["say"]).count(a["expect"])==1,"visual cue anchor must occur exactly once: "+l["id"]+" "+a["expect"])
    audit=jread(root/"course/full-frontend-summary.json")
    reviewed=jread(root/"course/full-pronunciation.json")
    rq(audit["source_sha256"]==base.digest(root/"course/lessons.json") and audit["coverage_sha256"]==base.digest(root/COVERAGE)
       and audit["pronunciation_dictionary_sha256"]==base.digest(root/"course/full-pronunciation.json") and audit["voice_script_sha256"]==base.digest(root/"tools/voice.py")
       and audit["fixed_frontend_script_sha256"]==base.digest(root/"tools/full_frontend.py") and audit["model_sha256"]==base.MODEL_SHA256,
       "source-card or actual frontend acceptance summary is stale")
    source_cues=sum(len(lines(b["say"])) for l in lessons for sc in l["scenes"] for b in sc["beats"])
    rq(audit["actual_cues"]==audit["actual_caption_cards"]==source_cues and audit["actual_oov_words_or_characters"]==0
       and audit["expected_han_covered"] is True and audit["new_context_words_matched"]==len(reviewed["overrides"]),
       "actual full-source pronunciation or visual acceptance evidence failed")
    return lessons,seconds,cov

def captions(root):
    import draw
    from PIL import Image,ImageDraw
    voice=configure_voice(root)
    lessons,seconds,cov=schema(root)
    d=ImageDraw.Draw(Image.new("RGB",(1280,720)))
    records=[]
    for lesson in lessons:
        phrases=list(content_pairs(lesson));rq(len(phrases)>=30,lesson["id"]+" still over-compressed")
        for si,bi,cap,spoken in phrases:
            rq(len(cap)>1 and len(spoken)>1 and not cap.startswith(tuple("”’）』」】》")),"detached punctuation or empty speech")
            rq(len(draw.wrap(d,cap,26,1098))<=2,lesson["id"]+" subtitle too long at a legible size: "+cap)
        records.append({"id":lesson["id"],"cue_count":len(phrases),"text_chars":sum(len(a) for _,_,a,_ in phrases)})
    print(json.dumps({"lessons":42,"cue_count":sum(x["cue_count"] for x in records),"records":records},ensure_ascii=False))
    return lessons,seconds,cov

def plan(root,output):
    s=source(root);schema(root)
    matrix={"include":[{"batch":f"{i:02}","ids":g} for i,g in enumerate(GROUPS)]}
    with output.open("a",encoding="utf-8") as f: f.write("source="+s+"\nmatrix="+json.dumps(matrix,separators=(",",":"))+"\n")
    print(json.dumps({"source":s,"matrix":matrix,"lessons":42,"previous_release":BASE_RELEASE}))

def model_context(root, model, lessons):
    # Every delivered cue is bound to exactly the reviewed source and pinned model.
    voice=configure_voice(root);tt=voice.make_tts(str(model),2)
    return voice,tt

def timing_check(lesson, tm):
    proposed=list(content_pairs(lesson))
    got=[(x["scene"],x["beat"],x["caption"],x["speech"]) for x in tm["lines"]]
    rq(got==proposed,lesson["id"]+" rendered captions/speech diverged from reviewed content")
    return len(got)

def render(root,batch,model,asr,work,dist):
    s=source(root);lessons,seconds,_=schema(root);k=int(batch)
    rq(batch==f"{k:02}" and 0<=k<len(GROUPS),"unknown runner batch")
    import route_draw
    from asr import run as recognize
    # Independently collect actual dictionary trace for every revised caption before real synthesis.
    work.mkdir();dist.mkdir();records=[]
    subprocess.run([sys.executable,str(root/"tools/full_frontend.py"),"--root",str(root),"--model",str(model),"--ids",*GROUPS[k],"--out",str(work/"frontend.json")],cwd=root,check=True)
    front=jread(work/"frontend.json")
    # terminology/quote corrections and sample-accurate captions use the existing synthesizer
    voice,tts=model_context(root,model,lessons)
    for lesson in [l for l in lessons if l["id"] in GROUPS[k]]:
        lid=lesson["id"];folder=work/lid
        print(json.dumps({"id":lid,"phase":"synthesizing"},ensure_ascii=False),flush=True)
        voice.narrate(lesson,tts,folder,14,work/"voice-cache")
        tm=jread(folder/"timing.json");n=timing_check(lesson,tm)
        sec=tm["total_samples"]/24000
        rq(.80<=sec/seconds[lid]<=1.12,lid+" measured duration "+str(sec)+" vs original "+str(seconds[lid])+"; revise content rather than change speech speed")
        print(json.dumps({"id":lid,"spoken_seconds":sec,"original_seconds":seconds[lid],"cues":n}),flush=True)
        route_draw.render(lesson,folder,24,False);route_draw.render(lesson,folder,24,True)
        subprocess.run([sys.executable,str(root/"tools/check_render.py"),"--out",str(folder),"--id",lid,"--source-seconds",str(seconds[lid]),"--min-ratio",".8","--max-ratio","1.12"],cwd=root,check=True)
        qa=base.checked_qa(folder/(lid+".qa.json"),lid,seconds[lid])
        timing_check(lesson,jread(folder/"timing.json"))
        recognize(folder,lid,asr)
        screen=jread(folder/(lid+ASR_SUFFIX));rq(len(screen["cues"])==n and screen["human_listened"] is False and all(x["recognized"].strip() for x in screen["cues"]),"empty or incomplete recognized speech: "+lid)
        direct=[v for v in front["cues"] if v["id"]==lid]
        rq([v["caption"] for v in direct]==[v["caption"] for v in screen["cues"]],lid+" frontend/source and actual audio ASR captions differ")
        screen["fixed_model_frontend"]={"model_sha256":front["model_sha256"],"all_cues":len(direct),"human_listened":False,"method":front["method"],
            "matched_contextual_override_positions":sum(len(v["reviewed_dictionary_tokens"]) for v in direct),
            "actual_oov_words_or_characters":front["actual_oov_words_or_characters"],"all_expected_han_covered":front["all_expected_han_covered"],
            "han_numeric_normalizations":[v for v in front["han_numeric_normalizations"] if v["id"]==lid],
            "possible_overlapping_overrides":[v for v in front["unmatched_possible_overlapping_overrides"] if v["id"]==lid],"cues":direct}
        jwrite(folder/(lid+ASR_SUFFIX),screen)
        target=dist/lid;target.mkdir()
        for ext in SUFFIX:
            path=folder/("timing.json" if ext==".timing.json" else lid+ext)
            shutil.copyfile(path,target/(lid+ext))
        files={lid+x:byte_record(target/(lid+x)) for x in SUFFIX}
        for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
            rq(files[lid+ext]["sha256"]==qa["inputs"][key]["sha256"],"QA file differs before artifact")
        records.append({"id":lid,"source":s,"run":int(os.environ["GITHUB_RUN_ID"]),"seconds":qa["media"]["durations_seconds"]["format"],"cues":n,"high_review_count":screen["high_review_count"],"files":files})
        # Checkpoint only genuinely completed seven-file deliveries. A later
        # failure must leave the existing verified artifact recoverable, never
        # allow an incomplete group to enter full-course assembly.
        jwrite(dist/("batch-"+batch+".json"),{"schema":1,"batch":batch,"source":s,"run":int(os.environ["GITHUB_RUN_ID"]),"complete":len(records)==len(GROUPS[k]),"records":records})
        print(json.dumps({"id":lid,"stage":"render/QA/ASR complete","seconds":sec,"files":7}),flush=True)
    rq(len(records)==len(GROUPS[k]),"batch did not complete")


def assemble(root,artifacts,bundle):
    s=source(root);lessons,seconds,cov=schema(root)
    rq(set(x.name for x in artifacts.iterdir())==set(IDS)|{f"batch-{i:02}.json" for i in range(14)},"incomplete rendered artifact set")
    rec={}
    for n,group in enumerate(GROUPS):
        b=jread(artifacts/f"batch-{n:02}.json")
        rq(b["source"]==s and b["batch"]==f"{n:02}" and b["run"]==int(os.environ["GITHUB_RUN_ID"]) and b.get("complete") is True and [r["id"] for r in b["records"]]==group,"incorrect batch producer")
        for r in b["records"]: rec[r["id"]]=r
    bundle.mkdir();(bundle/"videos").mkdir();(bundle/"chapters").mkdir()
    rows=[];measured_results=[]
    for lesson in lessons:
        i=lesson["id"];r=rec[i];f=artifacts/i;names={i+ext for ext in SUFFIX}
        rq(set(p.name for p in f.iterdir())==names and set(r["files"])==names,"wrong delivery file set")
        rq(all(byte_record(f/x)==r["files"][x] for x in names),"artifact bytes differ")
        qa=base.checked_qa(f/(i+".qa.json"),i,seconds[i]);tm=jread(f/(i+".timing.json"));scr=jread(f/(i+ASR_SUFFIX))
        rq(len(tm["lines"])==len(scr["cues"])==r["cues"] and all(x["recognized"].strip() for x in scr["cues"]),"audio-screen mismatch")
        front=scr["fixed_model_frontend"];rq(front["model_sha256"]==base.MODEL_SHA256 and front["all_cues"]==r["cues"] and front["actual_oov_words_or_characters"]==0 and front["all_expected_han_covered"] is True and [x["caption"] for x in front["cues"]]==[x["caption"] for x in tm["lines"]],"frontend receipt differs from rendered source")
        rq(all(qa["inputs"][key]["sha256"]==r["files"][i+ext]["sha256"] for ext,key in [(".mp4","video"),(".srt","srt"),(".timing.json","timing")]),"media and QA receipts differ")
        rq(qa["contact_sheet"]["sha256"]==r["files"][i+".contact.png"]["sha256"],"contact receipt differs")
        rq(.8<=r["seconds"]/seconds[i]<=1.12,"duration not retained")
        actual_verified=qa["passed"] is True and bool(qa["checks"]) and all(v is True for v in qa["checks"].values()) and front["actual_oov_words_or_characters"]==0 and front["all_expected_han_covered"] is True
        rq(actual_verified,"actual lesson measurement did not pass")
        measured_results.append(actual_verified)
        shutil.copytree(f,bundle/"videos"/i)
        (bundle/"chapters"/(i+".md")).write_text(base.lesson_notes(lesson),encoding="utf-8")
        rows.append({"id":i,"title":lesson["title"],"question":lesson["question"],"video":f"videos/{i}/{i}.mp4","subtitles":f"videos/{i}/{i}.srt","notes":f"chapters/{i}.md","seconds":r["seconds"],"original_seconds":seconds[i],"files":r["files"],"source":s,"actual_producer_run":r["run"],"subtitle_cues":r["cues"],"high_asr_review_count":r["high_review_count"]})
    total=sum(r["seconds"] for r in rows);old_total=sum(seconds.values())
    rq(.90<=total/old_total<=1.10,"course needs original content density, not short edition")
    index={"schema":1,"edition":"spoken-full-revision","lessons":42,"render_source":s,"original_commit":SOURCE,"previous_release":BASE_RELEASE,"original_repository":"tempforAI/ProjectArchitectureTutorial","all_measured_checks_passed":len(measured_results)==len(IDS) and all(measured_results),"human_listening_verified":False,"model":{"id":base.MODEL,"sha256":base.MODEL_SHA256,"speaker":14},"coverage_sha256":base.digest(root/COVERAGE),"original_total_seconds":old_total,"total_seconds":total,"subtitle_cues":sum(r["subtitle_cues"] for r in rows),"review_limits":["Machine checks and ASR are not human listening; matching transcripts do not prove tones.","Content coverage map records our comparison with the source; not a claim every pedagogical choice is objectively perfect."],"items":rows}
    jwrite(bundle/"videos/index.json",index)
    def fulltime(t):
        n=round(t);return f"{n//3600}小时{n//60%60}分{n%60}秒"
    intro=["# 架构怎么选：第二版完整讲解","","本次保留原来四十二课的知识量，补全为什么、怎么做、什么时候不适用、实际例子和故障边界。避免上一版过度压缩。","","总时长："+fulltime(total)+"（原课程 "+fulltime(old_total)+"）；每课时长为实际成片实测。","","| 课号 | 主题 | 成片 | 图文 / 字幕 |","| --- | --- | --- | --- |"]
    for row in rows:
        p=row["id"].split("-",2);no=p[0][2:]+("."+p[1] if p[1].isdigit() else "")
        intro.append(f'| {no} | [{row["title"]}]({row["video"]}) | {base.minutes(row["seconds"])} | [图文]({row["notes"]}) / [字幕]({row["subtitles"]}) |')
    intro+=["","原教程与代码示例：[固定原版](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/"+SOURCE+")。","[先前精简版（保留存档）](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/"+BASE_RELEASE+")。","[原版知识点覆盖清单](course/full-coverage.json) · [实际媒体与校验文件](videos/index.json)","","旁白使用固定的公开普通话模型合成，没有加入音乐；字幕依据真实样本计时。每集经过机器完整音画检查与独立语音识别筛查，不能冒充真人逐句试听或声调的完美证明。","","复现入口：tools/full_revision.py 和 .github/workflows/render-full-revision.yml。源提交："+s+"。",""]
    (bundle/"README.md").write_text("\n".join(intro),encoding="utf-8")
    rq({p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}==FILES,"invalid publication file set")
    print(json.dumps({"complete":42,"public_files":len(FILES),"actual_media_files":42*7,"total_seconds":total,"original_seconds":old_total,"subtitle_cues":index["subtitle_cues"]},ensure_ascii=False))

def stage(root,bundle,out):
    s=source(root);token=os.environ["OBJECT_TOKEN"]
    paths={p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}
    rq(paths==FILES and all(not p.is_symlink() for p in bundle.rglob("*")),"unexpected publication input")
    idx=jread(bundle/"videos/index.json")
    rq(idx["render_source"]==s and idx["previous_release"]==BASE_RELEASE and idx["coverage_sha256"]==base.digest(root/COVERAGE) and [v["id"] for v in idx["items"]]==IDS,"incorrect publication index")
    rq(idx.get("all_measured_checks_passed") is True,"bundle has not passed actual measured gates")
    for item in idx["items"]:
        i=item["id"]
        for name,q in item["files"].items():rq(byte_record(bundle/"videos"/i/name)==q,"staging bytes differ")
        check=base.checked_qa(bundle/"videos"/i/(i+".qa.json"),i,item["original_seconds"])
        screen=jread(bundle/"videos"/i/(i+ASR_SUFFIX));front=screen["fixed_model_frontend"]
        rq(front["actual_oov_words_or_characters"]==0 and front["all_expected_han_covered"] is True and front["all_cues"]==item["subtitle_cues"],"staging actual frontend gate differs")
        rq(all(check["inputs"][key]["sha256"]==item["files"][i+ext]["sha256"] for ext,key in [(".mp4","video"),(".srt","srt"),(".timing.json","timing")]),"staging actual measured data mismatches")

    # Authoritative Git API stages verified objects; refs are deliberately not written.
    root_tree=objects.git(root,"rev-parse",s+"^{tree}")
    remote=objects.api_request(token,"GET","/git/commits/"+s);rq(remote["tree"]["sha"]==root_tree,"source tree differs")
    inventory={}; entries=[];known=set();seen=set()
    for row in objects.git(root,"ls-tree","-r",s).splitlines():
        hdr,rel=row.split("\t",1);m,k,obj=hdr.split()
        if k=="blob" and m=="100644":known.add(obj)
    import base64
    for rel in sorted(paths):
        v=(bundle/rel).read_bytes();rq(0<len(v)<95000000,"oversized or empty output")
        h=objects.oid(v);inventory[rel]={"oid":h,**byte_record(bundle/rel)}
        if h not in known and h not in seen:
            start=time.monotonic()
            a=objects.api_request(token,"POST","/git/blobs",{"encoding":"base64","content":base64.b64encode(v).decode("ascii")})
            rq(a["sha"]==h,"Git blob SHA differs")
            seen.add(h);time.sleep(max(0,1.25-(time.monotonic()-start)))
        entries.append({"path":rel,"mode":"100644","type":"blob","sha":h})
        if len(entries)%30==0:print(json.dumps({"staged":len(entries),"total":len(paths)}),flush=True)
    with tempfile.TemporaryDirectory(prefix="full-revision-git-") as d:
        env=os.environ.copy();env["GIT_INDEX_FILE"]=str(Path(d)/"idx");objects.git(root,"read-tree",s,env=env)
        for rel in sorted(paths):
            h=objects.git(root,"hash-object","-w","--stdin",data=(bundle/rel).read_bytes())
            rq(h==inventory[rel]["oid"],"hash-object mismatch")
        payload="".join("100644 "+inventory[rel]["oid"]+"\t"+rel+"\n" for rel in sorted(paths)).encode()
        objects.git(root,"update-index","--index-info",env=env,data=payload);local_tree=objects.git(root,"write-tree",env=env)
    result=objects.api_request(token,"POST","/git/trees",{"base_tree":root_tree,"tree":entries})
    rq(result["sha"]==local_tree,"public Git tree does not match exact local tree")
    commit=objects.api_request(token,"POST","/git/commits",{"message":"Publish all 42 measured full-content architecture lessons","tree":local_tree,"parents":[s]})["sha"]
    got=objects.api_request(token,"GET","/git/commits/"+commit)
    rq(got["tree"]["sha"]==local_tree and [p["sha"] for p in got["parents"]]==[s],"publication parent/tree differs")
    out.mkdir()
    receipt={"schema":1,"source":s,"run":int(os.environ["GITHUB_RUN_ID"]),"publication":commit,"tree":local_tree,"paths":len(paths),"media_files":294,"total_seconds":idx["total_seconds"],"subtitle_cues":idx["subtitle_cues"],"inventory":inventory,"refs_written":False,"human_listening_verified":False}
    jwrite(out/"object-receipt.json",receipt)
    print(json.dumps({k:v for k,v in receipt.items() if k!="inventory"}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    q=p.add_subparsers(dest="cmd",required=True)
    a=q.add_parser("plan");a.add_argument("--github-output",required=True,type=Path)
    q.add_parser("caption-check")
    a=q.add_parser("render")
    a.add_argument("--batch",required=True)
    for key in ("model","asr","work","dist"):a.add_argument("--"+key,required=True,type=Path)
    a=q.add_parser("assemble");a.add_argument("--artifacts",required=True,type=Path);a.add_argument("--bundle",required=True,type=Path)
    a=q.add_parser("stage");a.add_argument("--bundle",required=True,type=Path);a.add_argument("--out",required=True,type=Path)
    a=p.parse_args();r=a.root.resolve()
    if a.cmd=="plan":plan(r,a.github_output)
    elif a.cmd=="caption-check":captions(r)
    elif a.cmd=="render":render(r,a.batch,a.model,a.asr,a.work,a.dist)
    elif a.cmd=="assemble":assemble(r,a.artifacts,a.bundle)
    else:stage(r,a.bundle,a.out)
if __name__=="__main__":main()
