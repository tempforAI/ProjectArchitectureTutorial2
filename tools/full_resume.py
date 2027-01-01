#!/usr/bin/env python3
"""Complete missing full-content lessons, retaining exact verified initial-run media.

No artifact is accepted on a name or status alone. Read the official previous
run and its artifact receipts, verify the per-lesson measured QA and seven
actual hashes, and keep the original producer source and run. The user's
duration reference is editorial guidance; failed/missing lessons are measured
under individually documented reasonable ranges, never sped up to pass.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile,time
from pathlib import Path, PurePosixPath
import stat,zipfile
import batch_render as base
import full_revision as fr
import stage_render_objects as objects
rq=base.require
BASE_RELEASE=fr.BASE_RELEASE
SOURCE=fr.SOURCE
FIRST_SOURCE="490a9f5d250baeff3660beff92a61c3e68cb9ed3"
FIRST_RUN=53133284108
BRANCH="work/spoken-full-revision"
REQ="course/full-resume-request.json"
IDS=fr.IDS
SUFFIX=fr.SUFFIX
FILES=fr.FILES
FIXED_RENDER_TOOLS=("tools/voice.py","tools/draw.py","tools/route_draw.py","tools/asr.py","tools/full_frontend.py","tools/screen_spoken_v2.py")
def jread(p):return base.read_json(p)
def jwrite(p,v):base.write_json(p,v)
def record(p):return fr.byte_record(p)
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def source(root):
    s=base.source_identity();r=jread(root/REQ)
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"not the authorized revision branch")
    rq(r.get("schema")==1 and r.get("edition")=="spoken-full-revision-resume" and r["first_source"]==FIRST_SOURCE and r["first_run"]==FIRST_RUN and r["previous_release"]==BASE_RELEASE,"wrong resume source")
    rq(git(root,"show","-s","--format=%P","HEAD")==FIRST_SOURCE,"resume must be exact ordinary child of first production source")
    missing=r["render_ids"];rq(len(missing)>0 and len(set(missing))==len(missing) and missing==[i for i in IDS if i in set(missing)],"noncanonical resume ids")
    rq(set(r["duration_review"])==set(missing),"need per-missing-lesson duration review")
    for lid,rule in r["duration_review"].items():
        rq(.65<=rule["min"]<rule["max"]<=1.35 and isinstance(rule["reason"],str) and rule["reason"].strip(),"invalid per-lesson content/runtime review")
    return s,r
def groups(r):return [[lid] for lid in r["render_ids"]]  # independent one-lesson jobs; preserve all others if one needs review
def previous_api(r,token):
    old=objects.api_request(token,"GET","/actions/runs/"+str(FIRST_RUN))
    rq(old["id"]==FIRST_RUN and old["head_sha"]==FIRST_SOURCE and old["head_branch"]==BRANCH and old["event"]=="push" and old["status"]=="completed" and old["conclusion"] in ("success","failure") and old["repository"]["id"]==objects.REPO_ID and old["head_repository"]["id"]==objects.REPO_ID,"previous production run not terminal or wrong source")
    obj=objects.api_request(token,"GET","/actions/runs/"+str(FIRST_RUN)+"/artifacts?per_page=100")
    official={x["name"]:x for x in obj["artifacts"] if x["name"].startswith("full-render-")}
    expected={x["name"]:x for x in r["artifacts"]}
    rq(set(official)==set(expected),"previous artifact inventory changed")
    for n,q in expected.items():
        v=official[n];rq(not v["expired"] and v["id"]==q["id"] and v["size_in_bytes"]==q["size"] and v["digest"]==q["digest"] and v["workflow_run"]["head_sha"]==FIRST_SOURCE and v["workflow_run"]["id"]==FIRST_RUN and v["workflow_run"]["head_branch"]==BRANCH and v["workflow_run"]["repository_id"]==objects.REPO_ID and v["workflow_run"]["head_repository_id"]==objects.REPO_ID,"previous artifact receipt differs: "+n)
def download_prior(r,token,prior):
    # Do not rely on an extracted artifact name. Fetch and verify each official
    # archived byte count + SHA256 before allowing any file into the prior tree.
    previous_api(r,token);prior.mkdir(parents=False,exist_ok=False)
    extracted=set()
    for item in r["artifacts"]:
        name=item["name"];m=re.fullmatch(r"full-render-([0-9]{2})",name)
        rq(m is not None and 0<=int(m[1])<len(fr.GROUPS),"bad prior archive name")
        batch=m[1];group=fr.GROUPS[int(batch)]
        allowed={"batch-"+batch+".json"}|{i+"/"+i+suffix for i in group for suffix in SUFFIX}
        with tempfile.TemporaryDirectory(prefix="prior-course-artifact-") as t:
            archive=Path(t)/"verified-original.zip"
            objects.download_archive(token,item["id"],archive,item["size"],item["digest"])
            rq(archive.stat().st_size==item["size"] and "sha256:"+base.digest(archive)==item["digest"],"actual prior archive digest differs")
            with zipfile.ZipFile(archive) as z:
                raw=z.infolist();rq(len(raw)<40 and sum(v.file_size for v in raw)<500000000,"unexpected prior artifact expansion")
                local=set()
                for member in raw:
                    q=PurePosixPath(member.filename);mode=(member.external_attr>>16)&0o170000
                    rq(q.parts and not q.is_absolute() and ".." not in q.parts and "\\" not in member.filename and str(q) not in local,"unsafe or duplicated actual artifact entry")
                    local.add(str(q))
                    if member.is_dir():
                        rq(len(q.parts)==1 and q.parts[0] in group and mode in (0,stat.S_IFDIR),"unexpected archive directory");continue
                    rq(mode in (0,stat.S_IFREG) and str(q) in allowed and str(q) not in extracted and 0<member.file_size<95000000,"unexpected artifact file, duplicate or special")
                    target=prior.joinpath(*q.parts);target.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(member) as inp,target.open("xb") as dst:shutil.copyfileobj(inp,dst)
                    rq(target.stat().st_size==member.file_size,"actual extracted archive size mismatch")
                    extracted.add(str(q))
        print(json.dumps({"verified_archive":name,"artifact_id":item["id"],"actual_archive_bytes":item["size"],"sha256":item["digest"],"cumulative_extracted_files":len(extracted)},ensure_ascii=False),flush=True)
def compatible(root,old):
    rq(git(old,"rev-parse","HEAD")==FIRST_SOURCE,"wrong frozen first production source")
    for f in FIXED_RENDER_TOOLS:rq((root/f).read_bytes()==(old/f).read_bytes(),"renderer changed outside lesson-local content: "+f)
    now_qa=(root/"tools/check_render.py").read_text();past_qa=(old/"tools/check_render.py").read_text()
    # Original measured media gates stay identical. Only documented review bounds
    # may permit a lesson to extend slightly beyond the earlier self-set cap.
    rq(now_qa==past_qa or now_qa==past_qa.replace("args.max_ratio<=1.2","args.max_ratio<=1.35"),"unexpected measured QA changes")
    rq((root/"course/source-seconds.json").read_bytes()==(old/"course/source-seconds.json").read_bytes(),"original timing reference changed")
    before=jread(old/"course/full-pronunciation.json");after=jread(root/"course/full-pronunciation.json")
    for field in ("overrides","english_overrides"):
        rq(all(after.get(field,{}).get(w)==ph for w,ph in before.get(field,{}).items()),"existing contextual pronunciation dictionary changed")
    extra={k:set(after.get(k,{}))-set(before.get(k,{})) for k in ("overrides","english_overrides")}
    return extra
def same_input(oldlesson,newlesson,extra):
    if oldlesson!=newlesson:return False
    spoken="\n".join(b.get("speech",b["say"]) for scene in newlesson["scenes"] for b in scene["beats"])
    if any(w in spoken for w in extra["overrides"]):return False
    if any(re.search(r"(?<![a-z])"+re.escape(w)+r"(?![a-z])",spoken.lower()) for w in extra["english_overrides"]):return False
    return True
def verify_item(folder,rec,lesson,original,producer_source,producer_run):
    lid=lesson["id"];names={lid+s for s in SUFFIX}
    rq(folder.is_dir() and not folder.is_symlink() and {p.name for p in folder.iterdir()}==names and set(rec["files"])==names,lid+" wrong media file set")
    rq(rec["id"]==lid and rec["source"]==producer_source and rec["run"]==producer_run,lid+" wrong actual producer")
    for n in names:
        p=folder/n;rq(not p.is_symlink() and 0<p.stat().st_size<95000000 and record(p)==rec["files"][n],lid+" prior/actual bytes differ")
    qa=base.checked_qa(folder/(lid+".qa.json"),lid,original);tm=jread(folder/(lid+".timing.json"));scr=jread(folder/(lid+fr.ASR_SUFFIX));front=scr["fixed_model_frontend"]
    expected=[(si,bi,cap) for si,s in enumerate(lesson["scenes"]) for bi,b in enumerate(s["beats"]) for cap in fr.lines(b["say"])]
    rq(expected==[(q["scene"],q["beat"],q["caption"]) for q in tm["lines"]],lid+" media timing not the named producer lesson")
    rq(len(expected)==len(scr["cues"])==rec["cues"]==front["all_cues"] and [v["caption"] for v in scr["cues"]]==[v["caption"] for v in tm["lines"]]
       and all(v["recognized"].strip() for v in scr["cues"]) and front["actual_oov_words_or_characters"]==0 and front["all_expected_han_covered"] is True
       and front["model_sha256"]==base.MODEL_SHA256 and [v["caption"] for v in front["cues"]]==[v["caption"] for v in tm["lines"]],lid+" actual voice/frontend receipt missing")
    rq(abs(float(qa["media"]["durations_seconds"]["format"])-float(rec["seconds"]))<1e-6,lid+" recorded actual duration changed")
    for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):rq(rec["files"][lid+ext]["sha256"]==qa["inputs"][key]["sha256"],lid+" QA input changed")
    rq(rec["files"][lid+".contact.png"]["sha256"]==qa["contact_sheet"]["sha256"],lid+" contact receipt changed")
    return qa,scr
def prior_records(root,old,prior,r):
    extra=compatible(root,old);current,seconds,_=fr.schema(root);prev,pseconds,_=fr.schema(old)
    by={v["id"]:v for v in current};pb={v["id"]:v for v in prev}
    receipts={x["name"]:x for x in r["artifacts"]}
    expected=set();reuse={};actual={}
    for n in sorted(receipts):
        match=re.fullmatch(r"full-render-([0-9]{2})",n);rq(match is not None,"unexpected previous artifact name")
        batch=match[1];group=fr.GROUPS[int(batch)]
        mf=prior/("batch-"+batch+".json");doc=jread(mf);expected.add(mf.name)
        rr=doc["records"];ids=[v["id"] for v in rr]
        rq(doc["schema"]==1 and doc["batch"]==batch and doc["source"]==FIRST_SOURCE and doc["run"]==FIRST_RUN and ids==group[:len(ids)]
           and 0<len(ids)<=len(group) and doc["complete"]==(len(ids)==len(group)),"prior batch not actual complete prefix")
        for rec in rr:
            lid=rec["id"];rq(lid not in actual,"duplicate prior film")
            folder=prior/lid;expected.add(lid)
            qa,scr=verify_item(folder,rec,pb[lid],pseconds[lid],FIRST_SOURCE,FIRST_RUN)
            rq(.8<=rec["seconds"]/pseconds[lid]<=1.12,"recorded previous pass not within original measured gate")
            actual[lid]=rec
            if same_input(pb[lid],by[lid],extra) and lid not in r.get("force_rebuild",[]):
                reuse[lid]={"rec":rec,"folder":folder,"mode":"retained_verified_first_run","manifest_sha256":base.digest(mf),"bounds":{"min":.8,"max":1.12,"reason":"retained exact original green media under stricter first-run duration gate"}}
    rq({x.name for x in prior.iterdir()}==expected,"unexpected prior artifact path set")
    missing=[i for i in IDS if i not in reuse]
    rq(missing==r["render_ids"],"actual prior artifact / unchanged source selection differs from requested missing IDs: "+str(missing))
    return reuse,current,seconds
def plan(root,old,prior,output,token):
    source_sha,r=source(root);download_prior(r,token,prior)
    reuse,_,_=prior_records(root,old,prior,r)
    matrix={"include":[{"batch":f"r{i:02}","ids":g} for i,g in enumerate(groups(r))]}
    with output.open("a",encoding="utf-8") as f:f.write("source="+source_sha+"\nmatrix="+json.dumps(matrix,separators=(",",":"))+"\n")
    print(json.dumps({"source":source_sha,"verified_reused":len(reuse),"reused_ids":list(reuse),"render_missing":r["render_ids"],"matrix":matrix},ensure_ascii=False))
def render(root,batch,ids,model,asr,work,dist):
    source_sha,r=source(root);lessons,seconds,_=fr.schema(root)
    m=re.fullmatch(r"r([0-9]{2})",batch);rq(m is not None and int(m[1])<len(groups(r)) and ids==groups(r)[int(m[1])],"incorrect selected missing group")
    import route_draw
    from asr import run as recognize
    work.mkdir();dist.mkdir();records=[]
    subprocess.run([sys.executable,str(root/"tools/full_frontend.py"),"--root",str(root),"--model",str(model),"--ids",*ids,"--out",str(work/"frontend.json")],cwd=root,check=True)
    front=jread(work/"frontend.json");voice,tts=fr.model_context(root,model,lessons)
    for lesson in [l for l in lessons if l["id"] in ids]:
        lid=lesson["id"];folder=work/lid;rule=r["duration_review"][lid]
        print(json.dumps({"id":lid,"phase":"resume synthesizing","reviewed_duration_reference":rule},ensure_ascii=False),flush=True)
        voice.narrate(lesson,tts,folder,14,work/"voice-cache")
        tm=jread(folder/"timing.json");n=fr.timing_check(lesson,tm);sec=tm["total_samples"]/24000
        print(json.dumps({"id":lid,"real_spoken_seconds":sec,"original_seconds":seconds[lid],"ratio":sec/seconds[lid],"cues":n},ensure_ascii=False),flush=True)
        rq(rule["min"]<=sec/seconds[lid]<=rule["max"],lid+" substantive duration requires additional editorial review: "+str(sec)+" vs "+str(seconds[lid]))
        route_draw.render(lesson,folder,24,False);route_draw.render(lesson,folder,24,True)
        subprocess.run([sys.executable,str(root/"tools/check_render.py"),"--out",str(folder),"--id",lid,"--source-seconds",str(seconds[lid]),"--min-ratio",str(rule["min"]),"--max-ratio",str(rule["max"])],cwd=root,check=True)
        qa=base.checked_qa(folder/(lid+".qa.json"),lid,seconds[lid]);fr.timing_check(lesson,jread(folder/"timing.json"))
        recognize(folder,lid,asr);screen=jread(folder/(lid+fr.ASR_SUFFIX));direct=[v for v in front["cues"] if v["id"]==lid]
        rq(len(screen["cues"])==n and [v["caption"] for v in direct]==[v["caption"] for v in screen["cues"]] and all(v["recognized"].strip() for v in screen["cues"]),lid+" actual resumed speech screen failed")
        screen["fixed_model_frontend"]={"model_sha256":front["model_sha256"],"all_cues":len(direct),"human_listened":False,"method":front["method"],"matched_contextual_override_positions":sum(len(v["reviewed_dictionary_tokens"]) for v in direct),"actual_oov_words_or_characters":front["actual_oov_words_or_characters"],"all_expected_han_covered":front["all_expected_han_covered"],"han_numeric_normalizations":[v for v in front["han_numeric_normalizations"] if v["id"]==lid],"possible_overlapping_overrides":[v for v in front["unmatched_possible_overlapping_overrides"] if v["id"]==lid],"cues":direct}
        jwrite(folder/(lid+fr.ASR_SUFFIX),screen)
        target=dist/lid;target.mkdir()
        for ext in SUFFIX:shutil.copyfile(folder/("timing.json" if ext==".timing.json" else lid+ext),target/(lid+ext))
        actual={"id":lid,"source":source_sha,"run":int(os.environ["GITHUB_RUN_ID"]),"seconds":qa["media"]["durations_seconds"]["format"],"cues":n,"high_review_count":screen["high_review_count"],"files":{lid+e:record(target/(lid+e)) for e in SUFFIX}}
        verify_item(target,actual,lesson,seconds[lid],source_sha,int(os.environ["GITHUB_RUN_ID"]));records.append(actual)
        jwrite(dist/("resume-"+batch+".json"),{"schema":1,"batch":batch,"source":source_sha,"run":int(os.environ["GITHUB_RUN_ID"]),"complete":len(records)==len(ids),"records":records})
        print(json.dumps({"id":lid,"stage":"resume render/QA/ASR complete","seconds":actual["seconds"],"files":len(actual["files"])},ensure_ascii=False),flush=True)
    rq(len(records)==len(ids),"incomplete targeted render group")
def assemble(root,old,prior,new,bundle,token):
    s,r=source(root);download_prior(r,token,prior)
    reuse,lessons,seconds=prior_records(root,old,prior,r);by={v["id"]:v for v in lessons};all_files=dict(reuse)
    expected=set();run=int(os.environ["GITHUB_RUN_ID"])
    for n,ids in enumerate(groups(r)):
        batch=f"r{n:02}";mf=new/("resume-"+batch+".json");expected.add(mf.name);doc=jread(mf)
        rq(doc["batch"]==batch and doc["source"]==s and doc["run"]==run and doc["complete"] is True and [v["id"] for v in doc["records"]]==ids,"incomplete actual resumed group")
        for rec in doc["records"]:
            lid=rec["id"];expected.add(lid);rq(lid not in all_files,"duplicated producer result")
            folder=new/lid;verify_item(folder,rec,by[lid],seconds[lid],s,run)
            all_files[lid]={"rec":rec,"folder":folder,"mode":"rendered_on_resume","manifest_sha256":base.digest(mf),"bounds":r["duration_review"][lid]}
    rq({p.name for p in new.iterdir()}==expected and set(all_files)==set(IDS),"42 actual distinct lesson results required")
    bundle.mkdir();(bundle/"videos").mkdir();(bundle/"chapters").mkdir()
    rows=[];measured=[]
    for l in lessons:
        i=l["id"];v=all_files[i];rec=v["rec"];folder=v["folder"];rule=v["bounds"];ratio=rec["seconds"]/seconds[i]
        qa,scr=verify_item(folder,rec,l,seconds[i],rec["source"],rec["run"])
        rq(rule["min"]<=ratio<=rule["max"],"duration outside documented editorial review")
        good=qa["passed"] is True and all(x is True for x in qa["checks"].values()) and scr["fixed_model_frontend"]["actual_oov_words_or_characters"]==0 and scr["fixed_model_frontend"]["all_expected_han_covered"] is True
        rq(good,"actual full media or pronunciation QA failed");measured.append(good)
        shutil.copytree(folder,bundle/"videos"/i);(bundle/"chapters"/(i+".md")).write_text(base.lesson_notes(l),encoding="utf-8")
        rows.append({"id":i,"title":l["title"],"question":l["question"],"video":f"videos/{i}/{i}.mp4","subtitles":f"videos/{i}/{i}.srt","notes":f"chapters/{i}.md","seconds":rec["seconds"],"original_seconds":seconds[i],"files":rec["files"],"source":rec["source"],"actual_producer_run":rec["run"],"delivery_mode":v["mode"],"producer_batch_manifest_sha256":v["manifest_sha256"],"subtitle_cues":rec["cues"],"high_asr_review_count":rec["high_review_count"],"duration_review":{**rule,"actual_ratio":ratio}})
    total=sum(q["seconds"] for q in rows);oldtotal=sum(seconds.values())
    index={"schema":1,"edition":"spoken-full-revision","lessons":42,"render_source":s,"original_commit":SOURCE,"previous_release":BASE_RELEASE,"original_repository":"tempforAI/ProjectArchitectureTutorial","all_measured_checks_passed":len(measured)==len(IDS) and all(measured),"human_listening_verified":False,"model":{"id":base.MODEL,"sha256":base.MODEL_SHA256,"speaker":14},"coverage_sha256":base.digest(root/fr.COVERAGE),"original_total_seconds":oldtotal,"total_seconds":total,"original_duration_reference_ratio":total/oldtotal,"subtitle_cues":sum(q["subtitle_cues"] for q in rows),"actual_producers":{"first_source":FIRST_SOURCE,"first_run":FIRST_RUN,"resume_source":s,"resume_run":run,"retained_exact_films":len(reuse),"new_films":len(r["render_ids"])},"review_limits":["The original durations are reference values rather than a self-imposed 112 percent cap. Every new film keeps the normal speech rate and has an explicit duration review.","Machine checks and ASR are not human listening; matching transcripts do not prove tones.","Content coverage records the reviewed original knowledge map."],"items":rows}
    jwrite(bundle/"videos/index.json",index)
    def fulltime(t):
        z=round(t);return f"{z//3600}小时{z//60%60}分{z%60}秒"
    lines=["# 架构怎么选：第二版完整讲解","","保留原有42课的知识量，把为什么、怎么做、例子、失败原因和什么时候不适用讲清楚，不再把内容压成一两分钟。","","全套实际时长："+fulltime(total)+"（原课 "+fulltime(oldtotal)+"）。各课以实际音视频文件为准；时长是参考，保留有意义的解释比机械卡秒更重要。","","| 课号 | 主题 | 成片 | 图文 / 字幕 |","| --- | --- | --- | --- |"]
    for q in rows:
        parts=q["id"].split("-",2);no=parts[0][2:]+("."+parts[1] if parts[1].isdigit() else "")
        lines.append(f'| {no} | [{q["title"]}]({q["video"]}) | {base.minutes(q["seconds"])} | [图文]({q["notes"]}) / [字幕]({q["subtitles"]}) |')
    lines+=["","[原版图文与代码](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/"+SOURCE+") · [前一精简发行](https://github.com/tempforAI/ProjectArchitectureTutorial2/tree/"+BASE_RELEASE+")","","[原知识点覆盖清单](course/full-coverage.json) · [固定模型读音复验摘要](course/full-frontend-summary.json) · [成片实测清单与文件摘要](videos/index.json)","","旁白为普通话合成声，未加入音乐。字幕以真实音轨采样时间为准。每集通过完整音画与字幕检查、独立识别及词法漏读检查；自动化检查并不代替真人逐句试听。","","保留 "+str(len(reuse))+" 集首次实际合格成片的原七件文件，仅补渲 "+str(len(r["render_ids"]))+" 集未完成/实需修订的成片；各课实际生产提交和运行号见清单，不把旧实测冒作新源实跑。",""]
    (bundle/"README.md").write_text("\n".join(lines),encoding="utf-8")
    rq({p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}==FILES,"wrong final assembly paths")
    print(json.dumps({"complete":len(rows),"retained":len(reuse),"new":len(r["render_ids"]),"actual_seconds":total,"original_seconds":oldtotal,"reference_ratio":total/oldtotal,"cues":index["subtitle_cues"],"actual_paths":len(FILES)},ensure_ascii=False,flush=True))
def stage(root,bundle,out):
    # Source and artifact parent are independently verified, then exactly the
    # same reviewed object-only Git staging algorithm is used. No refs API.
    s,r=source(root);token=os.environ["OBJECT_TOKEN"]
    paths={p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}
    rq(paths==FILES and all(not p.is_symlink() for p in bundle.rglob("*")),"publication path set differs")
    idx=jread(bundle/"videos/index.json");rq(idx["render_source"]==s and idx["previous_release"]==BASE_RELEASE and idx["coverage_sha256"]==base.digest(root/fr.COVERAGE)
       and idx["all_measured_checks_passed"] is True and [v["id"] for v in idx["items"]]==IDS,"wrong assembled source or missing actual QA")
    lessons,seconds,_=fr.schema(root);by={v["id"]:v for v in lessons};run=int(os.environ["GITHUB_RUN_ID"])
    for v in idx["items"]:
        i=v["id"];folder=bundle/"videos"/i;old=v["delivery_mode"]=="retained_verified_first_run"
        rq((v["source"],v["actual_producer_run"])==((FIRST_SOURCE,FIRST_RUN) if old else (s,run)),"incorrect real producer source and run")
        rec={"id":i,"source":v["source"],"run":v["actual_producer_run"],"seconds":v["seconds"],"cues":v["subtitle_cues"],"files":v["files"]}
        verify_item(folder,rec,by[i],seconds[i],rec["source"],rec["run"])
    root_tree=git(root,"rev-parse",s+"^{tree}")
    remote=objects.api_request(token,"GET","/git/commits/"+s);rq(remote["tree"]["sha"]==root_tree,"source tree differs")
    inventory={};entries=[];known=set();seen=set()
    for row in git(root,"ls-tree","-r",s).splitlines():
        hdr,rel=row.split("\t",1);m,k,obj=hdr.split()
        if k=="blob" and m=="100644":known.add(obj)
    for rel in sorted(FILES):
        v=(bundle/rel).read_bytes();rq(0<len(v)<95000000,"unexpected output file")
        h=objects.oid(v);inventory[rel]={"oid":h,**record(bundle/rel)}
        if h not in known and h not in seen:
            start=time.monotonic();a=objects.api_request(token,"POST","/git/blobs",{"encoding":"base64","content":base64.b64encode(v).decode("ascii")});rq(a["sha"]==h,"staged blob bytes differ");seen.add(h);time.sleep(max(0,1.25-(time.monotonic()-start)))
        entries.append({"path":rel,"mode":"100644","type":"blob","sha":h})
        if len(entries)%30==0:print(json.dumps({"staged":len(entries),"total":len(FILES)}),flush=True)
    with tempfile.TemporaryDirectory(prefix="full-recovery-index-") as d:
        env=os.environ.copy();env["GIT_INDEX_FILE"]=str(Path(d)/"idx");objects.git(root,"read-tree",s,env=env)
        for rel in sorted(FILES):rq(objects.git(root,"hash-object","-w","--stdin",data=(bundle/rel).read_bytes())==inventory[rel]["oid"],"local blob mismatch")
        payload="".join("100644 "+inventory[rel]["oid"]+"\t"+rel+"\n" for rel in sorted(FILES)).encode()
        objects.git(root,"update-index","--index-info",env=env,data=payload);local_tree=objects.git(root,"write-tree",env=env)
    t=objects.api_request(token,"POST","/git/trees",{"base_tree":root_tree,"tree":entries});rq(t["sha"]==local_tree,"remote tree differs from exact local tree")
    commit=objects.api_request(token,"POST","/git/commits",{"message":"Publish all 42 verified full-content tutorial lessons, preserving exact rendered media provenance","tree":local_tree,"parents":[s]})["sha"]
    got=objects.api_request(token,"GET","/git/commits/"+commit);rq(got["tree"]["sha"]==local_tree and [p["sha"] for p in got["parents"]]==[s],"publication tree or source differs")
    out.mkdir();receipt={"schema":1,"source":s,"run":run,"publication":commit,"tree":local_tree,"paths":len(FILES),"media_files":sum(len(i["files"]) for i in idx["items"]),"total_seconds":idx["total_seconds"],"subtitle_cues":idx["subtitle_cues"],"actual_producers":idx["actual_producers"],"inventory":inventory,"refs_written":False,"human_listening_verified":False}
    jwrite(out/"object-receipt.json",receipt);print(json.dumps({k:v for k,v in receipt.items() if k!="inventory"},ensure_ascii=False),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."))
    q=p.add_subparsers(dest="cmd",required=True)
    a=q.add_parser("plan")
    for k in ("baseline-source","prior-artifacts","github-output"):a.add_argument("--"+k,required=True,type=Path)
    a=q.add_parser("render");a.add_argument("--batch",required=True);a.add_argument("--ids",required=True)
    for k in ("model","asr","work","dist"):a.add_argument("--"+k,required=True,type=Path)
    a=q.add_parser("assemble")
    for k in ("baseline-source","prior-artifacts","new-artifacts","bundle"):a.add_argument("--"+k,required=True,type=Path)
    a=q.add_parser("stage");a.add_argument("--bundle",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=a.root.resolve()
    if a.cmd=="plan":plan(r,a.baseline_source,a.prior_artifacts,a.github_output,os.environ["READ_TOKEN"])
    elif a.cmd=="render":render(r,a.batch,json.loads(a.ids),a.model,a.asr,a.work,a.dist)
    elif a.cmd=="assemble":assemble(r,a.baseline_source,a.prior_artifacts,a.new_artifacts,a.bundle,os.environ["READ_TOKEN"])
    else:stage(r,a.bundle,a.out)
if __name__=="__main__":main()
