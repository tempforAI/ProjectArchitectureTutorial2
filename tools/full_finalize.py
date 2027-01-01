#!/usr/bin/env python3
"""Recovery of a logging-only assembly failure. No media generation or ref writes."""
from __future__ import annotations
import argparse,base64,json,os,re,shutil,stat,subprocess,sys,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
import batch_render as base
import full_revision as fr
import stage_render_objects as objects
from full_resume import BASE_RELEASE,SOURCE,FIRST_SOURCE,FIRST_RUN,BRANCH,IDS,SUFFIX,FILES,rq,jread,jwrite,record,git,groups,download_prior,prior_records,verify_item
RESUME_SOURCE="6c6997c164ae68229e984ba3433bf34c56003cc6"
RESUME_RUN=53137641973
FINAL_REQ="course/full-finalize-request.json"
def source_final(root):
    current=base.source_identity()
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"unexpected finalization project/ref")
    rq(git(root,"show","-s","--format=%P","HEAD")==RESUME_SOURCE,"finalization must be ordinary child of actual last rendering source")
    changes=set(git(root,"diff","--name-only",RESUME_SOURCE,"HEAD").splitlines())
    allowed={FINAL_REQ,"tools/full_finalize.py","tools/full_resume.py",".github/workflows/finalize-full-revision.yml"}
    rq(changes==allowed,"unexpected source changes during finalization")
    old=subprocess.check_output(["git","-C",str(root),"show",RESUME_SOURCE+":tools/full_resume.py"])
    before=b'},ensure_ascii=False,flush=True))';after=b'},ensure_ascii=False),flush=True)'
    rq(old.count(before)==1 and (root/"tools/full_resume.py").read_bytes()==old.replace(before,after),"original producer logic changed other than proven print-only bug")
    r=jread(root/"course/full-resume-request.json");q=jread(root/FINAL_REQ)
    rq(q["schema"]==1 and q["edition"]=="spoken-full-revision-finalize-only" and q["resume_source"]==RESUME_SOURCE and q["resume_run"]==RESUME_RUN and q["resume_attempt"]==2 and q["failed_assemble_job"]==164682635048 and q["first_source"]==FIRST_SOURCE and q["first_run"]==FIRST_RUN,"wrong finalization provenance")
    rq(len(q["artifacts"])==len(groups(r))==12 and q["first_source"]==r["first_source"] and q["first_run"]==r["first_run"],"wrong source/actual artifact scope")
    return current,r,q
def download_resume(r,q,token,dest):
    meta=objects.api_request(token,"GET","/actions/runs/"+str(RESUME_RUN))
    rq(meta["id"]==RESUME_RUN and meta["head_sha"]==RESUME_SOURCE and meta["head_branch"]==BRANCH and meta["status"]=="completed" and meta["conclusion"]=="failure" and meta["run_attempt"]==2 and meta["repository"]["id"]==objects.REPO_ID and meta["head_repository"]["id"]==objects.REPO_ID,"wrong prior actual resume run")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(RESUME_RUN)+"/jobs?per_page=100")["jobs"]
    render=[j for j in jobs if j["name"].startswith("render (")]
    rq(len(render)==12 and all(j["status"]=="completed" and j["conclusion"]=="success" for j in render),"prior actual 12 renders not all successful")
    rq(any(j["id"]==q["failed_assemble_job"] and j["name"]=="assemble" and j["conclusion"]=="failure" for j in jobs),"wrong prior assembly-only failure")
    rows=objects.api_request(token,"GET","/actions/runs/"+str(RESUME_RUN)+"/artifacts?per_page=100")["artifacts"]
    actual={v["name"]:v for v in rows if re.fullmatch(r"full-resume-r[0-9]{2}",v["name"])}
    expected={v["name"]:v for v in q["artifacts"]}
    rq(set(actual)==set(expected)=={"full-resume-r%02d"%i for i in range(len(groups(r)))},"actual resume artifact inventory differs")
    dest.mkdir(exist_ok=False);seen=set()
    for name,item in sorted(expected.items()):
        v=actual[name];owner=v["workflow_run"];rq(not v["expired"] and v["id"]==item["id"] and v["size_in_bytes"]==item["size"] and v["digest"]==item["digest"] and owner["head_sha"]==RESUME_SOURCE and owner["id"]==RESUME_RUN and owner["repository_id"]==objects.REPO_ID and owner["head_repository_id"]==objects.REPO_ID and owner["head_branch"]==BRANCH,"actual resume artifact metadata differs")
        batch=name.rsplit("-",1)[1];ids=groups(r)[int(batch[1:])]
        allowed={"resume-"+batch+".json"}|{i+"/"+i+suf for i in ids for suf in SUFFIX}
        with tempfile.TemporaryDirectory(prefix="resume-original-zip-") as temp:
            zpath=Path(temp)/"artifact.zip"
            objects.download_archive(token,item["id"],zpath,item["size"],item["digest"])
            rq(zpath.stat().st_size==item["size"] and "sha256:"+base.digest(zpath)==item["digest"],"actual ZIP digest differs")
            with zipfile.ZipFile(zpath) as z:
                members=z.infolist();rq(len(members)<20 and sum(m.file_size for m in members)<500000000,"unexpected resume archive expansion")
                found=set()
                for m in members:
                    p=PurePosixPath(m.filename);mode=(m.external_attr>>16)&0o170000
                    rq(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in m.filename,"unsafe artifact path")
                    if m.is_dir():
                        rq(len(p.parts)==1 and p.parts[0] in ids and mode in (0,stat.S_IFDIR),"unexpected artifact directory");continue
                    name0=str(p);rq(mode in (0,stat.S_IFREG) and name0 in allowed and name0 not in seen and 0<m.file_size<95000000,"unexpected actual artifact file or duplicate")
                    out=dest.joinpath(*p.parts);out.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(m) as reader,out.open("xb") as writer:shutil.copyfileobj(reader,writer)
                    rq(out.stat().st_size==m.file_size,"actual file size differs");seen.add(name0);found.add(name0)
                rq(found==allowed,"actual one-lesson artifact incomplete")
        print(json.dumps({"actual_resume_archive":name,"id":item["id"],"bytes":item["size"],"digest":item["digest"],"extracted":len(found)},ensure_ascii=False),flush=True)
def assemble(root,old,prior,new,bundle,token):
    assembly,r,q=source_final(root);s=RESUME_SOURCE;download_prior(r,token,prior);download_resume(r,q,token,new)
    reuse,lessons,seconds=prior_records(root,old,prior,r);by={v["id"]:v for v in lessons};all_files=dict(reuse)
    expected=set();run=RESUME_RUN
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
    index["assembly_provenance"]={"source":assembly,"run":int(os.environ["GITHUB_RUN_ID"]),"previous_attempt":2,"media_re_rendered":0,"reason":"Log-only finalization repair; exact earlier producer media."}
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
    print(json.dumps({"complete":len(rows),"retained":len(reuse),"new":len(r["render_ids"]),"actual_seconds":total,"original_seconds":oldtotal,"reference_ratio":total/oldtotal,"cues":index["subtitle_cues"],"actual_paths":len(FILES)},ensure_ascii=False),flush=True)
def stage(root,bundle,out):
    # Source and artifact parent are independently verified, then exactly the
    # same reviewed object-only Git staging algorithm is used. No refs API.
    assembly,r,q=source_final(root);s=RESUME_SOURCE;token=os.environ["OBJECT_TOKEN"]
    paths={p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}
    rq(paths==FILES and all(not p.is_symlink() for p in bundle.rglob("*")),"publication path set differs")
    idx=jread(bundle/"videos/index.json");rq(idx["render_source"]==s and idx["previous_release"]==BASE_RELEASE and idx["coverage_sha256"]==base.digest(root/fr.COVERAGE)
       and idx["all_measured_checks_passed"] is True and [v["id"] for v in idx["items"]]==IDS,"wrong assembled source or missing actual QA")
    lessons,seconds,_=fr.schema(root);by={v["id"]:v for v in lessons};run=RESUME_RUN
    for v in idx["items"]:
        i=v["id"];folder=bundle/"videos"/i;old=v["delivery_mode"]=="retained_verified_first_run"
        rq((v["source"],v["actual_producer_run"])==((FIRST_SOURCE,FIRST_RUN) if old else (s,run)),"incorrect real producer source and run")
        rec={"id":i,"source":v["source"],"run":v["actual_producer_run"],"seconds":v["seconds"],"cues":v["subtitle_cues"],"files":v["files"]}
        verify_item(folder,rec,by[i],seconds[i],rec["source"],rec["run"])
    rq(idx["assembly_provenance"]["source"]==assembly and idx["assembly_provenance"]["run"]==int(os.environ["GITHUB_RUN_ID"]),"wrong actual assembly provenance")
    root_tree=git(root,"rev-parse",assembly+"^{tree}")
    remote=objects.api_request(token,"GET","/git/commits/"+assembly);rq(remote["tree"]["sha"]==root_tree,"source tree differs")
    inventory={};entries=[];known=set();seen=set()
    for row in git(root,"ls-tree","-r",assembly).splitlines():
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
        env=os.environ.copy();env["GIT_INDEX_FILE"]=str(Path(d)/"idx");objects.git(root,"read-tree",assembly,env=env)
        for rel in sorted(FILES):rq(objects.git(root,"hash-object","-w","--stdin",data=(bundle/rel).read_bytes())==inventory[rel]["oid"],"local blob mismatch")
        payload="".join("100644 "+inventory[rel]["oid"]+"\t"+rel+"\n" for rel in sorted(FILES)).encode()
        objects.git(root,"update-index","--index-info",env=env,data=payload);local_tree=objects.git(root,"write-tree",env=env)
    t=objects.api_request(token,"POST","/git/trees",{"base_tree":root_tree,"tree":entries});rq(t["sha"]==local_tree,"remote tree differs from exact local tree")
    commit=objects.api_request(token,"POST","/git/commits",{"message":"Publish all 42 verified full-content tutorial lessons, preserving exact rendered media provenance","tree":local_tree,"parents":[assembly]})["sha"]
    got=objects.api_request(token,"GET","/git/commits/"+commit);rq(got["tree"]["sha"]==local_tree and [p["sha"] for p in got["parents"]]==[assembly],"publication tree or source differs")
    out.mkdir();receipt={"schema":1,"source":assembly,"render_source":s,"run":int(os.environ["GITHUB_RUN_ID"]),"publication":commit,"tree":local_tree,"paths":len(FILES),"media_files":sum(len(i["files"]) for i in idx["items"]),"total_seconds":idx["total_seconds"],"subtitle_cues":idx["subtitle_cues"],"actual_producers":idx["actual_producers"],"inventory":inventory,"refs_written":False,"human_listening_verified":False}
    jwrite(out/"object-receipt.json",receipt);print(json.dumps({k:v for k,v in receipt.items() if k!="inventory"},ensure_ascii=False),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."))
    cmds=p.add_subparsers(dest="cmd",required=True)
    a=cmds.add_parser("assemble")
    for k in ("baseline-source","prior-artifacts","new-artifacts","bundle"):a.add_argument("--"+k,required=True,type=Path)
    a=cmds.add_parser("stage");a.add_argument("--bundle",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    if a.cmd=="assemble":assemble(root,a.baseline_source,a.prior_artifacts,a.new_artifacts,a.bundle,os.environ["READ_TOKEN"])
    else:stage(root,a.bundle,a.out)
if __name__=="__main__":main()
