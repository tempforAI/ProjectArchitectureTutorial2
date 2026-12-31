#!/usr/bin/env python3
"""Recover exact retained build artifacts into Git objects only. Never write a ref."""
from __future__ import annotations
import argparse, base64, hashlib, json, os, re, subprocess, tempfile
from pathlib import Path, PurePosixPath
import urllib.error, urllib.parse, urllib.request, zipfile
import time

REPO="tempforAI/ProjectArchitectureTutorial2"
REPO_ID=1519813252
BASELINE="b410b9ce02c8c9cbe4a1c61708f10bbbdff89605"
BASE_RUN=53022626682
BASE_ARTIFACT=18355540764
BASE_DIGEST="sha256:b53618b0477c50b7617e77c9c9aed448b75c96f02a82317baf09dbce5d83a723"
API="https://api.github.com/repos/"+REPO
REQUEST="course/recovery-request.json"
IDS=[
"ch01-methodology",
"ch02-01-monolith","ch02-02-layered","ch02-03-modular-monolith",
"ch02-04-hexagonal-clean","ch02-05-soa-esb","ch02-06-microservices",
"ch02-07-event-driven","ch02-08-cqrs-event-sourcing","ch02-09-serverless",
"ch02-10-evolution","ch02-11-decision-tree",
"ch03-01-cohesion-coupling","ch03-02-solid","ch03-03-design-patterns",
"ch03-04-when-to-use-patterns","ch03-05-ddd-tactical","ch03-06-module-layers","ch03-07-decision-tree",
"ch04-01-redis","ch04-02-kafka","ch04-03-rabbitmq-rocketmq","ch04-04-mysql-postgresql",
"ch04-05-elasticsearch","ch04-06-mongodb","ch04-07-nginx-gateway","ch04-08-nacos-consul",
"ch04-09-docker-kubernetes","ch04-10-observability","ch04-11-tool-selection",
"ch05-01-cap-base","ch05-02-cache-consistency","ch05-03-idempotency",
"ch05-04-distributed-transactions","ch05-05-rate-limit-circuit-breaker","ch05-06-distributed-id-lock",
"ch06-01-day-one-monolith","ch06-02-add-redis","ch06-03-add-kafka",
"ch06-04-microservices","ch06-05-big-sale","ch06-06-retrospective"]
SUFFIXES=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png")
ALLOWED={"README.md","videos/index.json"}|{f"chapters/{lid}.md" for lid in IDS}|{
    f"videos/{lid}/{lid}{suffix}" for lid in IDS for suffix in SUFFIXES}
def require(ok,message):
    if not ok: raise ValueError(message)
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1048576),b""): h.update(chunk)
    return h.hexdigest()
def oid(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii")+data).hexdigest()
def json_read(path):
    require(path.is_file() and not path.is_symlink(),"not a regular JSON input")
    return json.loads(path.read_text(encoding="utf-8"))
def json_write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def git(folder,*args,env=None,data=None):
    return subprocess.check_output(["git","-C",str(folder),*args],env=env,input=data).decode().strip()
def request(root):
    data=json_read(root/REQUEST)
    require(set(data)=={"schema","source_commit","run_id","artifact_id","release_ref"}
            and data["schema"]==1,"unexpected recovery request")
    source=data["source_commit"]
    require(isinstance(source,str) and re.fullmatch(r"[0-9a-f]{40}",source),"bad source commit")
    for k in ("run_id","artifact_id"):
        require(type(data[k]) is int and 0<data[k]<10**15,"bad numeric recovery identifier")
    require(data["release_ref"]=="release/spoken-v2-"+source[:10],"bad intended release ref")
    if source==BASELINE:
        require(data["run_id"]==BASE_RUN and data["artifact_id"]==BASE_ARTIFACT,"baseline artifact is frozen")
    require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_ACTIONS")=="true",
            "wrong recovery repository")
    require(os.environ.get("GITHUB_REF")=="refs/heads/recover/spoken-v2-"+source[:10],"wrong recovery branch")
    require(git(root,"rev-parse","HEAD")==os.environ.get("GITHUB_SHA"),"recovery checkout differs")
    return data
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
def api_request(token,method,path,payload=None):
    # Deliberately exclude every ref-writing endpoint. No arbitrary URLs or methods.
    get_pattern=r"/(?:actions/runs/\d+(?:/jobs\?per_page=100|/artifacts\?per_page=100)?|actions/artifacts/\d+|git/commits/[0-9a-f]{40}|git/trees/[0-9a-f]{40})"
    require((method=="GET" and re.fullmatch(get_pattern,path)) or
        (method=="POST" and path in {"/git/blobs","/git/trees","/git/commits"}),"disallowed GitHub API operation")
    require(bool(token),"missing scoped token")
    data=json.dumps(payload,separators=(",",":")).encode() if payload is not None else None
    req=urllib.request.Request(API+path,data=data,method=method,headers={
        "Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","Content-Type":"application/json","User-Agent":"spoken-v2-object-recovery"})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub API {method} {path} failed ({e.code}); no ref written") from None
def download_archive(token,artifact_id,destination,size,digest):
    # First retrieve the official temporary URL. Never forward the bearer token.
    path=f"/actions/artifacts/{artifact_id}/zip"
    req=urllib.request.Request(API+path,headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","User-Agent":"spoken-v2-object-recovery"},method="GET")
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=60):
            raise RuntimeError("expected the official archive redirect")
    except urllib.error.HTTPError as e:
        require(e.code in (301,302,303,307,308),"artifact download did not return a redirect")
        target=e.headers.get("Location","")
    url=urllib.parse.urlsplit(target)
    require(url.scheme=="https" and bool(url.hostname) and url.username is None and url.password is None
            and url.port in (None,443),"unsafe artifact redirect")
    # Do not emit its signed query string in an exception or log.
    try:
        with urllib.request.urlopen(urllib.request.Request(target,headers={"User-Agent":"spoken-v2-object-recovery"}),timeout=120) as r,destination.open("xb") as f:
            count=0
            while chunk:=r.read(1048576):
                count+=len(chunk);require(count<=size,"archive larger than official metadata");f.write(chunk)
    except (urllib.error.URLError,urllib.error.HTTPError):
        raise RuntimeError("artifact storage download failed; no ref written") from None
    require(count==size and "sha256:"+sha(destination)==digest,"downloaded archive digest/size differs")
def validated_origin(token,req):
    rid,aid,source=req["run_id"],req["artifact_id"],req["source_commit"]
    run=api_request(token,"GET",f"/actions/runs/{rid}")
    require(run.get("id")==rid and run.get("head_sha")==source and run.get("head_branch")=="work/spoken-edition"
            and run.get("event")=="push" and run.get("status")=="completed"
            and run.get("repository",{}).get("id")==REPO_ID and run.get("head_repository",{}).get("id")==REPO_ID
            and run.get("conclusion") in ("failure","success"),"original run identity differs")
    jobs=api_request(token,"GET",f"/actions/runs/{rid}/jobs?per_page=100")["jobs"]
    shards=[j for j in jobs if re.match(r"render \(0[0-6](?:,|\))",j.get("name",""))]
    require(len(shards)==7 and {re.match(r"render \((0[0-6])",j["name"]).group(1) for j in shards}
            =={f"{i:02}" for i in range(7)} and all(j["conclusion"]=="success" for j in shards),
            "not all seven original render shards succeeded")
    publish=[j for j in jobs if j.get("name")=="publish"]
    require(len(publish)==1,"no unique original publish job")
    steps=publish[0].get("steps",[])
    artifact_step=next((i for i,s in enumerate(steps) if s["name"]=="Retain the complete verified publication bundle"),None)
    push_step=next((i for i,s in enumerate(steps) if s["name"] in ("Create one new release branch, never update main","Stage exact Git blobs, tree and commit only (do not write refs)")),None)
    require(artifact_step is not None and push_step is not None and artifact_step+1==push_step
            and all(s["conclusion"]=="success" for s in steps[:artifact_step+1])
            and steps[push_step]["conclusion"] in ("failure","success"),"failure did not occur after verification")
    if run["conclusion"]=="failure": require(steps[push_step]["conclusion"]=="failure","unexpected original failure")
    artifacts=api_request(token,"GET",f"/actions/runs/{rid}/artifacts?per_page=100")["artifacts"]
    complete=[a for a in artifacts if a["name"]=="complete-spoken-edition" and not a["expired"]]
    require(len(complete)==1 and complete[0]["id"]==aid,"wrong complete artifact")
    require({a["name"] for a in artifacts if not a["expired"]}>={f"spoken-render-{i:02}" for i in range(7)},
            "missing original shard artifacts")
    artifact=api_request(token,"GET",f"/actions/artifacts/{aid}")
    require(artifact["id"]==aid and artifact["name"]=="complete-spoken-edition" and not artifact["expired"]
            and artifact.get("workflow_run",{}).get("id")==rid
            and artifact["workflow_run"].get("repository_id")==REPO_ID
            and artifact["workflow_run"].get("head_repository_id")==REPO_ID
            and artifact["workflow_run"].get("head_sha")==source,"artifact not retained from exact original run")
    digest=artifact["digest"];size=artifact["size_in_bytes"]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}",digest) and 0<size<1000000000,"missing bounded archive identity")
    if source==BASELINE: require(digest==BASE_DIGEST and size==105308535,"baseline archive identity changed")
    return {"source_commit":source,"run_id":rid,"artifact_id":aid,"artifact_digest":digest,"archive_bytes":size,
            "original_run_conclusion":run["conclusion"],"verified_original_shards":7,"human_listened":False}
def extract(archive,destination):
    require(not destination.exists(),"bundle destination must be fresh");destination.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist();actual=set();total=0
        require(len(entries)<=350,"unexpected archive entry count")
        for info in entries:
            p=PurePosixPath(info.filename)
            require(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in info.filename,
                    "unsafe ZIP path")
            mode=(info.external_attr>>16)&0o170000
            if info.is_dir():
                require(mode in (0,0o040000) and any(n.startswith(info.filename) for n in ALLOWED),"unknown ZIP directory")
                continue
            require(mode in (0,0o100000) and info.filename in ALLOWED and info.filename not in actual,
                    "unexpected/special/duplicate ZIP file")
            require(0<info.file_size<95000000,"oversized ZIP member")
            actual.add(info.filename);total+=info.file_size;require(total<1000000000,"archive expansion exceeds bound")
        require(actual==ALLOWED and len(actual)==296,"incomplete publication archive")
        for info in entries:
            if info.is_dir():continue
            p=destination/info.filename;p.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src,p.open("xb") as out:
                count=0
                while chunk:=src.read(1048576):
                    count+=len(chunk);require(count<=info.file_size,"ZIP member expansion differs");out.write(chunk)
                require(count==info.file_size,"ZIP member length differs")
def verify_bundle(bundle,source,source_dir):
    actual=set()
    for p in bundle.rglob("*"):
        require(not p.is_symlink(),"symlink in retained bundle")
        if p.is_file():actual.add(p.relative_to(bundle).as_posix())
    require(actual==ALLOWED and len(actual)==296,"wrong publication path set")
    require(git(source_dir,"rev-parse","HEAD")==source,"wrong source checkout")
    seconds=json_read(source_dir/"course/source-seconds.json")
    index=json_read(bundle/"videos/index.json")
    require(index.get("schema")==1 and index.get("edition")=="spoken-v2" and index.get("lessons")==42
            and index.get("render_source")==source and index.get("all_measured_checks_passed") is True
            and index.get("human_listening_verified") is False
            and [k.get("id") for k in index.get("items",[])]==IDS,"wrong retained bundle identity")
    require(index.get("model")=={"id":"kokoro-int8-multi-lang-v1_1","sha256":"6ea79a9e7384721688b715d0fd4075a057559ca98e82b17760ead993918c777c","speaker":14},"wrong fixed voice model")
    if index.get("final_mandarin_caption_revision") is True:
        import finish_render as final
        require(index.get("previous_visual_release")=={"commit":json_read(source_dir/final.REQUEST)["prior_release"],"source":final.PRIOR_SOURCE}
                and index.get("first_release")=={"commit":final.FIRST_RELEASE,"source":final.FIRST_SOURCE},
                "final provenance does not descend from the actual visual release")
        prev_sha=index["previous_visual_release"]["commit"];old=source_dir/"_baseline_release"
        require(git(old,"rev-parse","HEAD")==prev_sha,"need frozen previous media checkout")
        asr=index.get("machine_speech_review",{})
        require(asr.get("render_source")==source and asr.get("human_listened") is False
                and asr.get("model_archive_sha256")=="da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450"
                and asr.get("counts",{}).get("films")==42 and asr.get("counts",{}).get("cues")==973
                and sum(row.get("machine_speech_screen",{}).get("cues",0) for row in index["items"])==973,
                "final screening was not bound to the 42 deliverable videos")
        previous=json_read(old/"videos/index.json")
        require(previous["render_source"]==final.PRIOR_SOURCE and [it["id"] for it in previous["items"]]==IDS,
                "wrong previous release for final staging")
        old_rows={it["id"]:it for it in previous["items"]};counts={k:0 for k in final.KINDS}
        import resume_identity as origins
        resumed=origins.selection(source_dir)
        marked={i["id"] for i in json_read(source_dir/final.PHONES)["items"]}|set(final.EDITS)
        punct=set(i["id"] for i in json_read(source_dir/final.QUOTES))
        for item in index["items"]:
            lid=item["id"];k=final.kind(lid,marked,punct);before=old_rows[lid];counts[k]+=1
            prod,runid=origins.identity(source_dir,lid,source,int(os.environ["GITHUB_RUN_ID"]))
            if resumed is not None:
                require(item["actual_producer_source"]==prod and item["actual_producer_run"]==runid,"wrong final producer")
            require(item["correction_class"]==k and item["upstream_release"]==prev_sha and item["previous_media_source"]==before["media_render_source"]
                    and item["audio_origin"]==(prod if k==final.KINDS[0] else before["media_render_source"]),"wrong final voice provenance")
            origin=before["media_render_source"] if k==final.KINDS[2] else prod
            require(item["media_render_source"]==origin and item["qa_measurement_source"]==origin,"wrong final QA origin")
            if k==final.KINDS[2]:require(item["files"]==before["files"],"carried release bytes were changed")
            else:require(item["files"][lid+".mp4"]!=before["files"][lid+".mp4"],"fixed clip did not change")
        require(counts==index["final_delivery_counts"] and sum(counts.values())==42
                and index["unchanged_since_first_release"]==sum(it["media_render_source"]==final.FIRST_SOURCE for it in index["items"]),"wrong final counts")
    elif source!=BASELINE:
        require(index.get("incremental_visual_repair") is True,"non-baseline source lacks incremental provenance")
        counts=index.get("delivery_counts",{});observed={"regenerated":0,"reused":0}
        baseline=index.get("baseline",{})
        require(baseline.get("render_source")==BASELINE and re.fullmatch(r"[0-9a-f]{40}",baseline.get("release_commit","")),
                "wrong incremental baseline")
        for item in index["items"]:
            kind=item.get("delivery_classification");require(kind in observed,"bad delivery class");observed[kind]+=1
            origin=source if kind=="regenerated" else BASELINE
            require(item.get("media_render_source")==origin and item.get("qa_measurement_source")==origin
                    and item.get("baseline_release")==baseline["release_commit"],"incorrect per-film provenance")
        require(counts==observed and sum(counts.values())==42 and index["new_measured_qa_films"]==counts["regenerated"]
                and index["baseline_measured_qa_preserved_films"]==counts["reused"],"source counts differ")
    for item in index["items"]:
        lid=item["id"];folder=bundle/"videos"/lid
        require(item.get("video")==f"videos/{lid}/{lid}.mp4" and item.get("subtitles")==f"videos/{lid}/{lid}.srt"
                and item.get("notes")==f"chapters/{lid}.md" and set(item["files"])=={lid+s for s in SUFFIXES}
                and abs(float(item["original_seconds"])-float(seconds[lid]))<=.000001,"lesson path/duration differs")
        for name,entry in item["files"].items():
            p=folder/name
            require(0<p.stat().st_size<95000000 and entry["bytes"]==p.stat().st_size and entry["sha256"]==sha(p),
                    "retained media bytes differ: "+name)
        q=json_read(folder/(lid+".qa.json"))
        require(q.get("schema")==1 and q.get("id")==lid and q.get("passed") is True
                and q.get("checks",{}).get("completed_all_measurements") is True
                and all(v is True for v in q["checks"].values()) and bool(q.get("unverified"))
                and abs(float(q["media"]["original_seconds"])-float(seconds[lid]))<=.000001,
                "retained measured QA mismatch: "+lid)
        for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
            require(q["inputs"][key]["sha256"]==item["files"][lid+ext]["sha256"],"retained QA input differs")
        require(q["contact_sheet"]["sha256"]==item["files"][lid+".contact.png"]["sha256"],"retained QA contact differs")
    inventory={}
    for rel in sorted(ALLOWED):
        p=bundle/rel;data=p.read_bytes()
        require(0<len(data)<95000000,"unexpected output file size")
        inventory[rel]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"oid":oid(data)}
    return inventory
def prepare(root,source_dir,output):
    req=request(root);token=os.environ["READ_TOKEN"];origin=validated_origin(token,req)
    require(not output.exists(),"prepare output must be fresh");output.mkdir(parents=True)
    archive=output/"original.zip";download_archive(token,req["artifact_id"],archive,origin["archive_bytes"],origin["artifact_digest"])
    extract(archive,output/"bundle")
    inventory=verify_bundle(output/"bundle",req["source_commit"],source_dir)
    json_write(output/"receipt.json",{**origin,"schema":1,"inventory":inventory,
        "publication_paths":296,"verified_media_files":252,"no_refs_written":True})
    print(json.dumps({"prepared":296,"verified_media_files":252,"source":req["source_commit"],"archive_digest":origin["artifact_digest"]}))
def build_objects(source_dir,bundle,inventory,source,token):
    # Compute the exact expected Git tree using a separate temporary local index.
    require(not subprocess.run(["git","-C",str(source_dir),"diff","--quiet","HEAD","--"]).returncode,
            "source checkout modified after verification")
    initial_tree=git(source_dir,"rev-parse",source+"^{tree}")
    remote=api_request(token,"GET","/git/commits/"+source)
    require(remote["sha"]==source and remote["tree"]["sha"]==initial_tree,"remote source tree differs")
    tracked=set(git(source_dir,"ls-tree","-r","--name-only",source).splitlines())
    require((tracked&ALLOWED)=={"README.md"},"source unexpectedly contains generated publication paths")
    with tempfile.TemporaryDirectory(prefix="recovery-index-") as temporary:
        env=os.environ.copy();env["GIT_INDEX_FILE"]=str(Path(temporary)/"index")
        git(source_dir,"read-tree",source,env=env);lines=[]
        for rel in sorted(ALLOWED):
            data=(bundle/rel).read_bytes()
            actual=git(source_dir,"hash-object","-w","--stdin",data=data)
            require(actual==inventory[rel]["oid"],"local Git agrees neither with bytes nor receipt")
            lines.append("100644 "+actual+"\t"+rel+"\n")
        git(source_dir,"update-index","--index-info",data="".join(lines).encode(),env=env)
        expected_tree=git(source_dir,"write-tree",env=env)
    def upload(rel):
        data=(bundle/rel).read_bytes()
        require(oid(data)==inventory[rel]["oid"] and hashlib.sha256(data).hexdigest()==inventory[rel]["sha256"],
                "file changed immediately before upload")
        result=api_request(token,"POST","/git/blobs",{"encoding":"base64","content":base64.b64encode(data).decode("ascii")})
        require(result["sha"]==inventory[rel]["oid"],"server blob SHA differs from local Git OID")
        return {"path":rel,"mode":"100644","type":"blob","sha":result["sha"]}
    # Git Data API avoids the original git push failure: no refs endpoint exists here.
    # A low parallelism respects secondary API limits and avoids memory spikes.
    entries=[];seen={};known=set()
    # Existing verified public objects need not be posted a second time. Trust only
    # the tree of the exact prior release read back from this repository, not a cache.
    old=source_dir/"_baseline_release";manifest=source_dir/"course/finish-request.json"
    if manifest.is_file():
        previous=json_read(manifest)["prior_release"]
        require(re.fullmatch("[a-f0-9]{40}",previous) and git(old,"rev-parse","HEAD")==previous,"wrong prior SHA for object reuse")
        past=api_request(token,"GET","/git/commits/"+previous)
        require(past["sha"]==previous and past["tree"]["sha"]==git(old,"rev-parse","HEAD^{tree}"),"previous remote tree differs")
        for row in git(old,"ls-tree","-r",previous).splitlines():
            info,rel=row.split("\t",1)
            mode,kind,sha=info.split()
            if rel in ALLOWED and mode=="100644" and kind=="blob":known.add(sha)
    for rel in sorted(ALLOWED):
        # At most 48 object-creation requests per minute, under the secondary
        # per-minute content creation budget. Equal Git OIDs need only one post.
        sha1=inventory[rel]["oid"]
        if sha1 in seen or sha1 in known:entries.append({"path":rel,"mode":"100644","type":"blob","sha":sha1})
        else:
            started=time.monotonic();entry=upload(rel);seen[sha1]=True;entries.append(entry)
            time.sleep(max(0,1.25-(time.monotonic()-started)))
        if len(entries)%30==0:print(json.dumps({"staged_paths":len(entries),"total_paths":296}),flush=True)

    created=api_request(token,"POST","/git/trees",{"base_tree":initial_tree,"tree":entries})
    require(created["sha"]==expected_tree,"created tree differs from local exact Git tree")
    verified_tree=api_request(token,"GET","/git/trees/"+expected_tree)
    require(verified_tree["sha"]==expected_tree,"can't read created tree")
    commit=api_request(token,"POST","/git/commits",{"message":"Recover 42 verified spoken architecture deliveries from "+source[:10],
        "tree":expected_tree,"parents":[source]})
    new=commit["sha"];require(re.fullmatch(r"[0-9a-f]{40}",new),"bad returned commit ID")
    confirmed=api_request(token,"GET","/git/commits/"+new)
    require(confirmed["sha"]==new and confirmed["tree"]["sha"]==expected_tree
            and [p["sha"] for p in confirmed["parents"]]==[source],"created commit is not exact verified source child")
    return {"commit_sha":new,"tree_sha":expected_tree,"base_tree_sha":initial_tree,"parent_sha":source,
            "objects_verified":len(entries),"unique_blob_posts":len(seen),"previous_objects_reused":sum(e["sha"] in known for e in entries),"refs_written":False}
def upload(root,source_dir,prepared,output):
    req=request(root);token=os.environ["OBJECT_TOKEN"]
    receipt=json_read(prepared/"receipt.json")
    require(all(receipt[k]==req[k] for k in ("source_commit","run_id","artifact_id")) and receipt["no_refs_written"] is True,"prepared receipt request differs")
    origin=validated_origin(token,req)
    require(all(receipt[k]==v for k,v in origin.items()),"original archive metadata differs")
    require("sha256:"+sha(prepared/"original.zip")==origin["artifact_digest"] and
            (prepared/"original.zip").stat().st_size==origin["archive_bytes"],"prepared raw ZIP identity differs")
    require(not output.exists(),"receipt destination must be fresh");output.mkdir(parents=True)
    # Independently re-extract the original archival bytes instead of trusting a derived bundle.
    with tempfile.TemporaryDirectory(prefix="recovery-object-verification-") as d:
        bundle=Path(d)/"bundle";extract(prepared/"original.zip",bundle)
        inventory=verify_bundle(bundle,req["source_commit"],source_dir)
        require(inventory==receipt["inventory"],"second artifact inventory differs")
        result=build_objects(source_dir,bundle,inventory,req["source_commit"],token)
    report={**origin,**result,"intended_release_ref":req["release_ref"],"verified_media_files":252,
            "human_listened":False,"no_refs_written":True}
    json_write(output/"object-receipt.json",report);print(json.dumps(report,separators=(",",":")))
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as f:
            f.write("## Verified Git objects only\n\n"
                f"Commit: {result['commit_sha']}\n\nTree: {result['tree_sha']}\n\n"
                f"Exact parent: {result['parent_sha']}\n\n296 files; 252 verified media deliverables. No refs written; not human listening approval.\n")
def stage_current(root,bundle,output):
    source=os.environ.get("GITHUB_SHA","")
    require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("GITHUB_REF")=="refs/heads/work/spoken-edition"
            and re.fullmatch(r"[0-9a-f]{40}",source) and git(root,"rev-parse","HEAD")==source,
            "stage requires the exact authorized production source")
    require(bundle.resolve().is_relative_to(root) and not output.exists(),"unexpected bundle or receipt destination")
    token=os.environ.get("OBJECT_TOKEN","");require(bool(token),"missing job-scoped object-write token")
    inventory=verify_bundle(bundle,source,root)
    result=build_objects(root,bundle,inventory,source,token)
    result.update({"source_commit":source,"intended_release_ref":"release/spoken-v2-"+source[:10],
        "verified_media_files":252,"publication_paths":296,"no_refs_written":True,
        "human_listened":False,"run_id":int(os.environ["GITHUB_RUN_ID"])})
    output.mkdir(parents=True);json_write(output/"object-receipt.json",result)
    print(json.dumps(result,separators=(",",":")),flush=True)
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as f:
            f.write("## Verified Git objects only\n\n"
                f"Commit: {result['commit_sha']}\n\nTree: {result['tree_sha']}\n\n"
                f"Exact parent: {result['parent_sha']}\n\n296 files; 252 verified media deliverables. No refs written; not human listening approval.\n")
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    d=sub.add_parser("describe");d.add_argument("--github-output",type=Path,required=True)
    for action in ("prepare","upload"):
        q=sub.add_parser(action);q.add_argument("--source-dir",type=Path,required=True);q.add_argument("--out",type=Path,required=True)
        if action=="upload":q.add_argument("--prepared",type=Path,required=True)
    q=sub.add_parser("stage-current");q.add_argument("--bundle",type=Path,required=True);q.add_argument("--out",type=Path,required=True)
    a=p.parse_args();root=Path.cwd().resolve(strict=True)
    if a.action=="describe":
        req=request(root)
        with a.github_output.open("a",encoding="utf-8") as f:f.write("source="+req["source_commit"]+"\n")
    elif a.action=="prepare":prepare(root,a.source_dir,a.out)
    elif a.action=="upload":upload(root,a.source_dir,a.prepared,a.out)
    else:stage_current(root,a.bundle.resolve(strict=True),a.out)
if __name__=="__main__":main()
