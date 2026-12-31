#!/usr/bin/env python3
"""Only transfer complete, officially successful original/new six-film batches.
No rewriting source environment variables, no GitHub write API, no refs.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, math, os, re, shutil, subprocess, tempfile
from pathlib import Path
import urllib.error, urllib.request, urllib.parse, zipfile
from pathlib import PurePosixPath
import unicodedata

REPO="tempforAI/ProjectArchitectureTutorial2";REPO_ID=1519813252
PRIOR_SOURCE="f6b9512588bed8b77c07c72e6c3dec06abd888d2";PRIOR_RUN=53030279026
VISUAL_RELEASE="692db1988e19891914b0c395dcd0c1654edd373c"
VISUAL_SOURCE="8fa993c8c7872fa141e62c6b463f32025addd681"
FIRST_SOURCE="b410b9ce02c8c9cbe4a1c61708f10bbbdff89605"
MODEL_SHA="6ea79a9e7384721688b715d0fd4075a057559ca98e82b17760ead993918c777c"
ASR_SHA="da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450"
ASR_MODEL="sherpa-onnx-paraformer-zh-small-2024-03-09"
BATCHES=[f"{i:02}" for i in range(7)]
IDS=[
"ch01-methodology","ch02-01-monolith","ch02-02-layered","ch02-03-modular-monolith",
"ch02-04-hexagonal-clean","ch02-05-soa-esb","ch02-06-microservices",
"ch02-07-event-driven","ch02-08-cqrs-event-sourcing","ch02-09-serverless",
"ch02-10-evolution","ch02-11-decision-tree","ch03-01-cohesion-coupling",
"ch03-02-solid","ch03-03-design-patterns","ch03-04-when-to-use-patterns",
"ch03-05-ddd-tactical","ch03-06-module-layers","ch03-07-decision-tree",
"ch04-01-redis","ch04-02-kafka","ch04-03-rabbitmq-rocketmq",
"ch04-04-mysql-postgresql","ch04-05-elasticsearch","ch04-06-mongodb",
"ch04-07-nginx-gateway","ch04-08-nacos-consul","ch04-09-docker-kubernetes",
"ch04-10-observability","ch04-11-tool-selection","ch05-01-cap-base",
"ch05-02-cache-consistency","ch05-03-idempotency","ch05-04-distributed-transactions",
"ch05-05-rate-limit-circuit-breaker","ch05-06-distributed-id-lock",
"ch06-01-day-one-monolith","ch06-02-add-redis","ch06-03-add-kafka",
"ch06-04-microservices","ch06-05-big-sale","ch06-06-retrospective"]
SUFFIXES=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png")
DATA_OIDS={
"course/lessons.json":"ad2b3ff3a75b2330ea5eb03610a5c28bcb2e558a",
"course/pronunciation-decisions.json":"998d53faf178c76c52f60dc062b04d081b949160",
"course/caption-decisions.json":"41e7fa5a169df1745041ec22df6a0fc2dae490ec",
"course/phrasing-decisions.json":"06334b7a299e8c19401e63d4e8ea756cf997b900",
"course/source-seconds.json":"c28ba2dbd20a93a94567526f714e308a839af7da",
"course/finish-request.json":"24e67286a40f5f7f1087997d4976e9b4cdee0606",
"course/phoneme-comparison.json":"91bd408db501005661c783db8cb88d27cb9a5322"}
SPEECH="new_speech_and_picture";PUNCT="corrected_caption_same_audio";UNCHANGED="unchanged_six_files"
def require(ok,message):
    if not ok:raise ValueError(message)
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1048576),b""):h.update(chunk)
    return h.hexdigest()
def oid(path):
    raw=path.read_bytes();return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
def regular(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size>0,"missing or nonregular file: "+str(path));return path
def read(path):
    return json.loads(regular(path).read_text(encoding="utf-8"))
def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def head(path):
    return subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()
def context(root):
    source=os.environ.get("GITHUB_SHA","");run=os.environ.get("GITHUB_RUN_ID","")
    require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("GITHUB_REF")=="refs/heads/work/spoken-edition"
            and re.fullmatch(r"[0-9a-f]{40}",source) and source!=PRIOR_SOURCE
            and head(root)==source and re.fullmatch(r"\d{7,16}",run) and int(run)!=PRIOR_RUN,
            "not the exact authorized resume checkout/run")
    req=read(root/"course/resume-request.json")
    require(set(req)=={"schema","prior_source","prior_run","visual_release","reuse_batches","regenerate_batches"}
            and req["schema"]==1 and req["prior_source"]==PRIOR_SOURCE and req["prior_run"]==PRIOR_RUN
            and req["visual_release"]==VISUAL_RELEASE,"wrong resume request")
    for k in ("reuse_batches","regenerate_batches"):
        ids=req[k];require(isinstance(ids,list) and ids==sorted(set(ids)) and set(ids)<=set(BATCHES),
                           "unsorted/duplicate/foreign batch request")
    require(req["reuse_batches"] and req["regenerate_batches"] and
            sorted(req["reuse_batches"]+req["regenerate_batches"])==BATCHES,"resume does not partition all batches")
    for path,identity in DATA_OIDS.items():require(oid(regular(root/path))==identity,"reviewed source content changed: "+path)
    return source,int(run),req
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def api(token,path):
    require(re.fullmatch(r"/actions/(?:runs/\d+(?:/jobs\?per_page=100|/artifacts\?per_page=100)?|artifacts/\d+)",path),
            "not the read-only Actions API")
    require(bool(token),"missing Actions read token")
    q=urllib.request.Request("https://api.github.com/repos/"+REPO+path,
        headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
            "X-GitHub-Api-Version":"2022-11-28","User-Agent":"spoken-v2-finish-resume"},method="GET")
    try:
        with urllib.request.build_opener(NoRedirect).open(q,timeout=90) as r:return json.load(r)
    except urllib.error.HTTPError as e:raise RuntimeError(f"read-only Actions API failed ({e.code}) {path}") from None
def verify_downloaded_archive(token,meta,folder):
    """Bind extracted bytes to official exact archive digest, without trusting a derived ZIP."""
    aid=meta["id"];size=meta["archive_bytes"]
    require(type(aid) is int and 0<aid<10**15 and 0<size<1000000000,"invalid archive bound")
    request=urllib.request.Request(f"https://api.github.com/repos/{REPO}/actions/artifacts/{aid}/zip",
        headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
            "X-GitHub-Api-Version":"2022-11-28","User-Agent":"spoken-v2-finish-resume"},method="GET")
    try:
        with urllib.request.build_opener(NoRedirect).open(request,timeout=90):
            raise ValueError("expected official artifact redirect")
    except urllib.error.HTTPError as e:
        require(e.code in (301,302,303,307,308),"official archive redirect failed")
        target=e.headers.get("Location","")
    url=urllib.parse.urlsplit(target)
    require(url.scheme=="https" and url.hostname and url.username is None and url.password is None
            and url.port in (None,443),"unsafe artifact redirect")
    actual={}
    for p in folder.rglob("*"):
        require(not p.is_symlink(),"symlink in downloaded artifact")
        if p.is_file():actual[p.relative_to(folder).as_posix()]=(p.stat().st_size,sha(p))
    with tempfile.TemporaryDirectory(prefix="actual-artifact-identity-") as tmp:
        archive=Path(tmp)/"archive.zip"
        try:
            # A signed storage URL never receives the GitHub bearer token.
            with urllib.request.urlopen(urllib.request.Request(target,headers={"User-Agent":"spoken-v2-finish-resume"}),timeout=180) as src,archive.open("xb") as dst:
                count=0
                while block:=src.read(1048576):
                    count+=len(block);require(count<=size,"archive size exceeds official metadata");dst.write(block)
        except urllib.error.URLError:raise RuntimeError("official artifact storage download failed") from None
        require(count==size and "sha256:"+sha(archive)==meta["official_archive_digest"],
                "downloaded original artifact size/hash differs from official metadata")
        with zipfile.ZipFile(archive) as z:
            seen=set();entries=z.infolist();require(len(entries)<=100,"unexpected archive entries")
            for m in entries:
                p=PurePosixPath(m.filename);mode=(m.external_attr>>16)&0o170000
                require(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in m.filename,
                        "unsafe original artifact archive path")
                if m.is_dir():
                    require(mode in (0,0o040000) and any(n.startswith(m.filename) for n in actual),
                            "unexpected archive directory");continue
                require(mode in (0,0o100000) and m.filename not in seen and m.filename in actual,
                        "missing, duplicate or special original archive path")
                n,h=actual[m.filename];require(0<n<95000000 and m.file_size==n,"archive file size differs")
                hash_=hashlib.sha256();read_bytes=0
                with z.open(m) as src:
                    while block:=src.read(1048576):
                        read_bytes+=len(block);require(read_bytes<=n,"artifact member expands beyond metadata");hash_.update(block)
                require(read_bytes==n and hash_.hexdigest()==h,"extracted file differs from official archive: "+m.filename)
                seen.add(m.filename)
            require(seen==set(actual),"archive/download inventory differs")
    return {"archive_digest_verified":True,"exact_extracted_files_verified":len(actual)}
def batch_id(job):
    m=re.fullmatch(r"render \((0[0-6])(?:, (?:true|false)){2}\)",job["name"])
    return m.group(1) if m else None
def artifact_meta(token,row,run,source,expected_name):
    a=api(token,f"/actions/artifacts/{row['id']}")
    w=a.get("workflow_run",{})
    require(a["id"]==row["id"] and a["name"]==row["name"]==expected_name and not a["expired"]
            and a["size_in_bytes"]==row["size_in_bytes"] and a["digest"]==row["digest"]
            and re.fullmatch(r"sha256:[0-9a-f]{64}",a["digest"]) and 0<a["size_in_bytes"]<1000000000
            and w["id"]==run and w["head_sha"]==source and w["head_branch"]=="work/spoken-edition"
            and w["repository_id"]==w["head_repository_id"]==REPO_ID,"artifact is not from its exact authorized run")
    return {"id":a["id"],"name":a["name"],"official_archive_digest":a["digest"],"archive_bytes":a["size_in_bytes"]}
def run_batches(token,run,source,wanted=None):
    """wanted=None: freeze original terminal run. wanted=list: current already completed render jobs."""
    info=api(token,f"/actions/runs/{run}")
    require(info["id"]==run and info["head_sha"]==source and info["event"]=="push"
            and info["head_branch"]=="work/spoken-edition" and info["repository"]["id"]==REPO_ID
            and info["head_repository"]["id"]==REPO_ID,"Actions run/source/repository differs")
    require(info.get("run_attempt")==1,"ambiguous rerun attempts are not accepted")
    if wanted is None:
        require(run==PRIOR_RUN and source==PRIOR_SOURCE and info["status"]=="completed"
                and info["conclusion"]=="failure","wait for exact original failed terminal run")
        expected=BATCHES
    else:
        require(run!=PRIOR_RUN and source!=PRIOR_SOURCE and info["status"] in ("in_progress","completed"),"wrong new run")
        expected=list(wanted)
    jobs=api(token,f"/actions/runs/{run}/jobs?per_page=100")
    require(jobs.get("total_count",len(jobs["jobs"]))==len(jobs["jobs"]),"truncated job inventory")
    plan=[j for j in jobs["jobs"] if j["name"]=="plan"]
    require(len(plan)==1 and plan[0]["conclusion"]=="success","original/new plan not successful")
    shards={}
    for j in jobs["jobs"]:
        bid=batch_id(j)
        if bid is not None:
            require(bid in expected and bid not in shards,"unexpected/duplicate render job");shards[bid]=j
    require(sorted(shards)==expected,"incomplete exact render job population")
    artifacts=api(token,f"/actions/runs/{run}/artifacts?per_page=100")
    require(artifacts.get("total_count",len(artifacts["artifacts"]))==len(artifacts["artifacts"]),"truncated artifact inventory")
    pairs={};missing=[]
    for bid in expected:
        job=shards[bid];require(job["status"]=="completed","render job not terminal")
        if job["conclusion"]!="success":
            require(wanted is None,"new repair job is not successful")
            missing.append(bid);continue
        steps={s["name"]:s for s in job["steps"]}
        # Both uploads must be from an entirely successful completed job.
        for name in ("Retain actual ASR results separately from released media",
                     "Retain only the completed batch's six public deliverables per lesson"):
            require(name in steps and steps[name]["conclusion"]=="success","successful job missing successful artifact upload")
        pair={}
        for key,prefix in (("render","spoken-render-"),("asr","final-asr-")):
            name=prefix+bid;rows=[a for a in artifacts["artifacts"] if a["name"]==name and not a["expired"]]
            require(len(rows)==1,"missing or duplicate active artifact: "+name)
            pair[key]=artifact_meta(token,rows[0],run,source,name)
        require(pair["render"]["id"]!=pair["asr"]["id"],"artifact pair aliases")
        pairs[bid]={"run":run,"producer_source":source,"job_id":job["id"],"artifacts":pair,
                    "job_conclusion":"success"}
    if wanted is None:
        require(bool(missing) and bool(pairs),"original run is not a partial successful population")
    return pairs,missing
def decisions(root):
    seconds=read(root/"course/source-seconds.json")
    pron=read(root/"course/pronunciation-decisions.json")
    speech={i["id"] for i in pron["items"]}
    phrasing=read(root/"course/phrasing-decisions.json");speech|={i["id"] for i in phrasing}
    quotes=read(root/"course/caption-decisions.json")
    classes={lid:SPEECH if lid in speech else PUNCT if any(i["id"]==lid for i in quotes) else UNCHANGED for lid in IDS}
    require(set(seconds)==set(IDS) and speech<=set(IDS) and all(q["id"] in IDS for q in quotes),"invalid reviewed decisions")
    return seconds,classes,phrasing,quotes
def matrix(root,output):
    source,run,req=context(root);pairs,missing=run_batches(os.environ.get("READ_TOKEN",""),PRIOR_RUN,PRIOR_SOURCE)
    require(list(pairs)==req["reuse_batches"] and missing==req["regenerate_batches"],"resume request not exact terminal successful pairs")
    _,classes,_,_=decisions(root);include=[]
    for bid in missing:
        kinds=[classes[i] for i in IDS[int(bid)*6:(int(bid)+1)*6]]
        include.append({"batch":bid,"redraw":"true" if any(k!=UNCHANGED for k in kinds) else "false",
                        "respeak":"true" if SPEECH in kinds else "false"})
    value={"include":include}
    if output:
        with output.open("a",encoding="utf-8") as f:
            f.write("matrix="+json.dumps(value,separators=(",",":"))+"\n")
            f.write("reuse_batches="+json.dumps(list(pairs),separators=(",",":"))+"\n")
            f.write("regenerate_batches="+json.dumps(missing,separators=(",",":"))+"\n")
    print(json.dumps({"source":source,"current_run":run,"original_run":PRIOR_RUN,
        "original_successful_pairs":list(pairs),"missing_batches":missing,"matrix":value,"original_artifacts":pairs}))
def exact_contents(folder,names):
    require(folder.is_dir() and not folder.is_symlink() and set(p.name for p in folder.iterdir())==set(names),
            "wrong artifact directory inventory: "+str(folder))
def media_hashes(folder,lid):
    names=[lid+s for s in SUFFIXES];exact_contents(folder,names)
    result={}
    for name in names:
        p=regular(folder/name);require(p.stat().st_size<95000000,"oversized film output")
        result[name]={"bytes":p.stat().st_size,"sha256":sha(p)}
    return result
def verify_qa(folder,lid,seconds,files):
    q=read(folder/(lid+".qa.json"))
    require(q.get("schema")==1 and q.get("id")==lid and q.get("passed") is True
            and q.get("checks",{}).get("completed_all_measurements") is True and bool(q.get("unverified"))
            and all(x is True for x in q["checks"].values())
            and abs(float(q["media"]["original_seconds"])-seconds)<=1e-6,"measured QA failed: "+lid)
    for e,k in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
        require(q["inputs"][k]["sha256"]==files[lid+e]["sha256"],"QA input differs: "+lid)
    require(q["contact_sheet"]["sha256"]==files[lid+".contact.png"]["sha256"],"wrong QA contact")
    return q
def media_clock(folder,lid):
    tm=read(folder/(lid+".timing.json"));rows=tm["lines"];rate=tm["sample_rate"];total=tm["total_samples"]
    require(tm["id"]==lid and rate==24000 and tm["model"]=="kokoro-int8-multi-lang-v1_1" and tm["speaker"]==14
            and type(total) is int and total>0 and 0<len(rows)<500,"invalid sample clock")
    text=regular(folder/(lid+".srt")).read_text(encoding="utf-8-sig").replace("\r\n","\n").strip()
    chunks=re.split(r"\n[ \t]*\n",text)
    require(len(chunks)==len(rows),"SRT count differs: "+lid)
    prev=0;stamp=r"(\d{2,}):(\d\d):(\d\d),(\d{3})"
    for n,(block,row) in enumerate(zip(chunks,rows),1):
        parts=block.splitlines();require(len(parts)>=3 and parts[0]==str(n),"bad sequential SRT index")
        match=re.fullmatch(stamp+r" --> "+stamp,parts[1]);require(match is not None,"bad SRT stamp")
        values=list(map(int,match.groups()));ms=lambda a:((a[0]*60+a[1])*60+a[2])*1000+a[3]
        s,e,nxt=(row[k] for k in ("start_sample","end_sample","next_sample"))
        require(all(type(x) is int for x in (s,e,nxt,row["scene"],row["beat"],row["focus"]))
                and prev==s<e<=nxt<=total and min(row["scene"],row["beat"],row["focus"])>=0,
                "invalid clock rows")
        require("\n".join(parts[2:])==row["caption"] and row["caption"].strip() and row["speech"].strip()
                and abs(ms(values[:4])-s*1000/rate)<=1.1 and abs(ms(values[4:])-e*1000/rate)<=1.1,
                "SRT and actual synthesis clock differ: "+lid)
        prev=nxt
    require(prev==total,"sample clock not closed")
    return tm
def expected_lines(old,phrasing,quotes,lid):
    rows=copy.deepcopy(old["lines"])
    for edit in phrasing:
        if edit["id"]!=lid:continue
        r=rows[edit["cue"]-1]
        require(r["scene"]==edit["scene"] and r["beat"]==edit["beat"] and r["caption"]==r["speech"]==edit["previous"],
                "wrong original wording preimage")
        r["caption"]=r["speech"]=edit["revised"]
    for q in quotes:
        if q["id"]!=lid:continue
        i=q["index"]-1
        require(0<i<len(rows) and rows[i-1]["caption"]==q["previous"] and rows[i]["caption"]==q["current"]
                and q["closer"]=="”" and q["current"].startswith("”"),"wrong original quote preimage")
        rows[i-1]["caption"]+="”";rows[i]["caption"]=rows[i]["caption"][1:]
    return rows
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC",s).lower() if c.isalnum())
def distance(a,b):
    row=list(range(len(b)+1))
    for i,c in enumerate(a,1):
        nxt=[i]
        for j,d in enumerate(b,1):nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+(c!=d)))
        row=nxt
    return row[-1]
def verify_asr(path,lid,producer,files,tm):
    r=read(path)
    require(r.get("id")==lid and r.get("render_source")==producer and r.get("screening_only") is True
            and r.get("human_listened") is False and r.get("actual_decoded_audio") is True
            and r.get("model")==ASR_MODEL and r.get("model_archive_sha256")==ASR_SHA
            and r.get("schema")==1 and r["cue_count"]==len(r["cues"])==len(tm["lines"]),
            "ASR not from actual exact producer film: "+lid)
    for e,k in ((".mp4","video_sha256"),(".srt","srt_sha256"),(".timing.json","timing_sha256")):
        require(r["inputs"][k]==files[lid+e]["sha256"],"ASR input digest differs: "+lid)
    chars=edits=high=0
    for n,(a,t) in enumerate(zip(r["cues"],tm["lines"]),1):
        require(a["cue"]==n and a["scene"]==t["scene"] and a["beat"]==t["beat"]
                and a["caption"]==t["caption"] and a["synthesized_words"]==t["speech"]
                and abs(a["start_seconds"]-t["start_sample"]/24000)<=1e-8
                and abs(a["end_seconds"]-t["end_sample"]/24000)<=1e-8
                and isinstance(a["recognized"],str),"ASR cue not exact actual timing: "+lid)
        ms=round(t["start_sample"]/24000*1000)
        seek=f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"
        require(a["seek"]==seek,"ASR seek timestamp differs: "+lid)
        expected,observed=norm(a["caption"]),norm(a["recognized"]);e=distance(expected,observed)
        flag=not observed or e>max(2,len(expected)*.22)
        require(a["raw_character_edits"]==e and a["expected_alnum_chars"]==len(expected)
                and a["high_risk"] is flag,"incorrect ASR review aggregate: "+lid)
        chars+=len(expected);edits+=e;high+=flag
    require(r["high_risk_cues"]==high and r["attention_cues"]==sum(bool(c["attention"]) for c in r["cues"])
            and abs(r["raw_character_error_rate"]-edits/max(1,chars))<1e-8,
            "ASR report aggregate differs: "+lid)
    return {"sha256":sha(path),"bytes":path.stat().st_size,"cue_count":len(r["cues"]),"high_risk_cues":high}
def prior_index(upstream,seconds):
    require(upstream.is_dir() and not upstream.is_symlink() and head(upstream)==VISUAL_RELEASE,"prior actual checkout SHA differs")
    doc=read(upstream/"videos/index.json")
    require(doc.get("render_source")==VISUAL_SOURCE and doc.get("all_measured_checks_passed") is True
            and doc.get("human_listening_verified") is False and [r["id"] for r in doc["items"]]==IDS,
            "wrong previous public edition")
    out={}
    for item in doc["items"]:
        lid=item["id"];folder=upstream/"videos"/lid;actual=media_hashes(folder,lid)
        require(actual==item["files"] and item["media_render_source"] in (FIRST_SOURCE,VISUAL_SOURCE)
                and item["qa_measurement_source"]==item["media_render_source"],"prior media provenance differs")
        verify_qa(folder,lid,seconds[lid],actual);out[lid]=item
    return out
def validate_batch(render,asr,bid,producer,producer_run,pair,upstream,previous,seconds,classes,phrasing,quotes):
    ids=IDS[int(bid)*6:(int(bid)+1)*6]
    exact_contents(render,set(ids)|{f"batch-{bid}.json"});exact_contents(asr,[lid+".asr.json" for lid in ids])
    manifest_path=regular(render/f"batch-{bid}.json");doc=read(manifest_path);manifest_sha=sha(manifest_path)
    require(doc.get("schema")==1 and doc.get("batch")==bid and doc.get("source")==producer
            and doc.get("ids")==ids and doc.get("model_sha256")==MODEL_SHA
            and [r["id"] for r in doc["records"]]==ids,"wrong producer batch manifest")
    reports={}
    for row in doc["records"]:
        lid=row["id"];folder=render/lid;actual=media_hashes(folder,lid);prior=previous[lid]
        require(row["source"]==producer and row["measured_qa_passed"] is True and row["files"]==actual,
                "manifest/file digest differs: "+lid)
        q=verify_qa(folder,lid,seconds[lid],actual)
        require(abs(float(row["duration_seconds"])-float(q["media"]["durations_seconds"]["format"]))<=1e-6,
                "manifest duration differs")
        k=classes[lid];origin=prior["media_render_source"]
        require(row["correction_class"]==k and row["upstream_release"]==VISUAL_RELEASE
                and row["previous_media_source"]==origin and row["media_render_source"]==(origin if k==UNCHANGED else producer)
                and row["qa_measurement_source"]==(origin if k==UNCHANGED else producer)
                and row["audio_origin"]==(producer if k==SPEECH else origin),
                "per-film actual production provenance mismatch: "+lid)
        old=media_clock(upstream/"videos"/lid,lid);tm=media_clock(folder,lid);wanted=expected_lines(old,phrasing,quotes,lid)
        require([(c["scene"],c["beat"],c["caption"],c["speech"]) for c in tm["lines"]]
                ==[(c["scene"],c["beat"],c["caption"],c["speech"]) for c in wanted],
                "finished narration or captions differ: "+lid)
        if k!=SPEECH:
            require([(c["start_sample"],c["end_sample"],c["next_sample"]) for c in tm["lines"]]
                    ==[(c["start_sample"],c["end_sample"],c["next_sample"]) for c in old["lines"]],
                    "carried narration clock changed: "+lid)
        if k==UNCHANGED:require(actual==prior["files"],"unchanged six files not byte-identical: "+lid)
        else:require(actual[lid+".mp4"]!=prior["files"][lid+".mp4"],"corrected film unchanged: "+lid)
        if k==PUNCT:
            require(q.get("caption_only",{}).get("packet_copy_verified") is True
                    and q["caption_only"]["full_pcm_copy_verified"] is True
                    and q["media"].get("video_profile")=="High" and int(q["media"]["video_level"])<=40,
                    "quote-only exact AAC evidence missing: "+lid)
        if k==SPEECH:
            require(q.get("pronunciation_revision",{}).get("whole_lesson_re_synthesized") is True,
                    "new speech measured evidence missing: "+lid)
        reports[lid]=verify_asr(asr/(lid+".asr.json"),lid,producer,actual,tm)
    return {"batch":bid,"producer_source":producer,"producer_run":producer_run,"official_pair":pair,
            "original_batch_manifest_sha256":manifest_sha,"original_batch_manifest":doc,
            "asr_reports":reports,"verified_media_files":36,"verified_asr_reports":6,
            "source_manifest_path":str(manifest_path)}
def transfer_validated(batch,render,asr,new_source,renders,reports):
    # Derived assembly metadata only; actual original media reports remain byte-identical.
    doc=copy.deepcopy(batch["original_batch_manifest"])
    producer=batch["producer_source"];run=batch["producer_run"];identity=batch["original_batch_manifest_sha256"]
    provenance={"actual_producer_source":producer,"actual_producer_run":run,"original_batch_manifest_sha256":identity}
    doc.update({"source":new_source,**provenance})
    for row in doc["records"]:row.update({"source":new_source,**provenance})
    for row in doc["records"]:
        lid=row["id"];target=renders/lid;target.mkdir()
        for name,entry in row["files"].items():
            shutil.copyfile(render/lid/name,target/name)
            require(sha(target/name)==entry["sha256"] and (target/name).stat().st_size==entry["bytes"],"media changed during transfer")
        filename=lid+".asr.json";shutil.copyfile(asr/filename,reports/filename)
        require(sha(reports/filename)==batch["asr_reports"][lid]["sha256"],"ASR bytes changed during transfer")
    write(renders/("batch-"+batch["batch"]+".json"),doc)
def assemble_inputs(root,upstream,original_render,original_asr,new_render,new_asr,renders,reports,receipt):
    source,run,req=context(root);token=os.environ.get("READ_TOKEN","")
    original,missing=run_batches(token,PRIOR_RUN,PRIOR_SOURCE)
    require(list(original)==req["reuse_batches"] and missing==req["regenerate_batches"],"original terminal pair partition changed")
    newest,new_missing=run_batches(token,run,source,missing);require(not new_missing,"new repair batch missing")
    for directory,prefix,bids in ((original_render,"spoken-render-",list(original)),(original_asr,"final-asr-",list(original)),
                                  (new_render,"spoken-render-",list(newest)),(new_asr,"final-asr-",list(newest))):
        exact_contents(directory,[prefix+b for b in bids])
    require(not renders.exists() and not reports.exists() and not receipt.exists(),"assembly outputs must be fresh")
    require(not receipt.resolve().is_relative_to(renders.resolve()) and not receipt.resolve().is_relative_to(reports.resolve()),
            "transfer receipt must be outside media and ASR inventories")
    seconds,classes,phrasing,quotes=decisions(root);previous=prior_index(upstream,seconds)
    verified=[]
    for bid in BATCHES:
        resumed=bid in original;pair=original[bid] if resumed else newest[bid]
        rr=(original_render if resumed else new_render)/("spoken-render-"+bid)
        aa=(original_asr if resumed else new_asr)/("final-asr-"+bid)
        b=validate_batch(rr,aa,bid,pair["producer_source"],pair["run"],pair,upstream,previous,seconds,classes,phrasing,quotes)
        b["official_archive_verification"]={kind:verify_downloaded_archive(token,pair["artifacts"][kind],directory)
            for kind,directory in (("render",rr),("asr",aa))}
        verified.append((b,rr,aa))
    require(sum(sum(r["cue_count"] for r in b["asr_reports"].values()) for b,_,_ in verified)==973,
            "all film/cue population differs")
    # No partial output is published. Assemble under a fresh same-filesystem temporary directory.
    renders.parent.mkdir(parents=True,exist_ok=True);reports.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="resume-transfer-",dir=renders.parent) as d:
        rr=Path(d)/"renders";aa=Path(d)/"reports";rr.mkdir();aa.mkdir()
        for b,old_r,old_a in verified:transfer_validated(b,old_r,old_a,source,rr,aa)
        exact_contents(rr,set(IDS)|{f"batch-{b}.json" for b in BATCHES});exact_contents(aa,[i+".asr.json" for i in IDS])
        os.replace(rr,renders);os.replace(aa,reports)
    for b,_,_ in verified:b.pop("source_manifest_path")
    evidence={"schema":1,"assembly_source":source,"assembly_run":run,"visual_release":VISUAL_RELEASE,
        "prior_source":PRIOR_SOURCE,"prior_run":PRIOR_RUN,"reused_batches":list(original),
        "regenerated_batches":missing,"verified_media_files":252,"verified_asr_reports":42,
        "verified_asr_cues":973,"human_listened":False,"batches":[b for b,_,_ in verified]}
    receipt.parent.mkdir(parents=True,exist_ok=True)
    write(receipt,evidence)
    print(json.dumps({k:v for k,v in evidence.items() if k!="batches"}))
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    for name in ("matrix","assemble-inputs"):
        q=sub.add_parser(name);q.add_argument("--root",type=Path,default=Path("."))
        if name=="matrix":q.add_argument("--github-output",type=Path)
        else:
            for key in ("original-render","original-asr","new-render","new-asr","renders","reports"):
                q.add_argument("--"+key,type=Path,required=True)
            q.add_argument("--upstream-release-dir",type=Path,default=Path("_baseline_release"))
            q.add_argument("--receipt",type=Path,default=Path("_resume_evidence/transfer.json"))
    a=p.parse_args();root=a.root.resolve(strict=True)
    if a.action=="matrix":matrix(root,a.github_output)
    else:assemble_inputs(root,a.upstream_release_dir.resolve(strict=True),a.original_render,a.original_asr,
        a.new_render,a.new_asr,a.renders,a.reports,a.receipt)
if __name__=="__main__":main()
