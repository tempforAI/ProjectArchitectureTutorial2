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
def approved_candidates(root,out,entry,token,origin_run,engine,batch):
    """Read only actually accepted official native single-paragraph pilot media.
    The precise new spoken input, original source group and actual chosen wave
    are all bound, with no additional generation or reinterpretation of red output.
    """
    requested=entry.get("approved_candidate_paragraphs",[])
    rq(type(requested) is list and len({(r["id"],r["group"]) for r in requested})==len(requested),"duplicate actual pilot candidate")
    if not requested:return []
    dest=out/"approved-candidates";dest.mkdir()
    for spec in requested:
        rid=spec["run"];src=spec["source"];a=spec["artifact"];aid=a["id"];lid=spec["id"];group=spec["group"]
        rq(engine=="qwen" and lid in GROUPS[batch] and type(group) is int and 0<=group<100 and type(rid) is int and rid>0 and rid!=origin_run and re.fullmatch("[0-9a-f]{40}",src) and spec["branch"] in {"work/mysql-final-cue54","work/mysql-final-cue54-review","work/redis-token-bucket-homophone-review","work/soa-group10-review","work/soa-lexeme-edit-review","work/cap-base-acronym-review"},"invalid approved native pilot scope")
        rq(subprocess.run(["git","merge-base","--is-ancestor",spec["pinned_source"],base.source_identity()]).returncode==0,"approved pilot provider source is not on complete course lineage")
        run=objects.api_request(token,"GET","/actions/runs/"+str(rid))
        cap_trial=spec["branch"]=="work/cap-base-acronym-review"
        rq(not cap_trial or batch=="15" and lid=="ch05-01-cap-base" and group in (2,9),"wrong exact CAP/BASE one-candidate scope")
        rq(run["status"]=="completed" and (run["conclusion"]=="success" or cap_trial and run["conclusion"]=="failure") and run["head_sha"]==src and run["head_branch"]==spec["branch"] and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"wrong actual single native pilot producer")
        jobs=objects.api_request(token,"GET","/actions/runs/"+str(rid)+"/jobs?per_page=100")["jobs"]
        rq(len([v for v in jobs if v["id"]==spec["job"] and v["name"]==("actual-cap-base-"+("CAP" if group==2 else "BASE") if cap_trial else {"work/mysql-final-cue54":"actual-final-one-cue","work/mysql-final-cue54-review":"independent-native-review","work/redis-token-bucket-homophone-review":"independent-native-review","work/soa-group10-review":"actual-one-group","work/soa-lexeme-edit-review":"actual-native-edit-review"}[spec["branch"]]) and v["status"]=="completed" and v["conclusion"]=="success"])==1,"actual approved pilot job not independently green")
        official=objects.api_request(token,"GET","/actions/artifacts/"+str(aid));w=official["workflow_run"]
        rq(official["name"]==a["name"] and not official["expired"] and official["id"]==aid and official["size_in_bytes"]==a["bytes"] and official["digest"]==a["digest"] and w["id"]==rid and w["head_sha"]==src and w["head_branch"]==spec["branch"] and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"approved exact pilot artifact identity differs")
        folder=dest/lid;folder.mkdir(exist_ok=True)
        prefix="group-%03d"%group
        source_group=spec.get("source_group",group)
        raw=out/"raw"/lid/("group-%03d.wav"%source_group);meta=raw.with_suffix(".json")
        rq(raw.is_file() and meta.is_file() and base.digest(raw)==spec["original_raw_wav_sha256"] and base.digest(meta)==spec["original_meta_sha256"],"candidate original native paragraph does not match exact official prior")
        original=base.read_json(meta);p=original["profile"]
        rq(p["id"]==lid and p["group"]==source_group and p["capture_text_sha256"]==spec["original_capture_text_sha256"] and original["text"].count(spec["original_spoken_cue"])==1 and base.digest(meta)==spec["original_meta_sha256"],"candidate approved original spoken source differs")
        if spec.get("split_final_cue"):
            rq(lid=="ch04-04-mysql-postgresql" and source_group==12 and group==13 and p["cues"]==[49,50,51,52,53,54] and spec["cues"]==[54] and original["text"].endswith(spec["original_spoken_cue"]) and spec["new_spoken_cue"]==spec["candidate_input"],"approved final cue-only source split differs")
        else:
            rq(source_group==group and p["cues"]==spec["cues"] and original["text"].replace(spec["original_spoken_cue"],spec["new_spoken_cue"])==spec["candidate_input"],"candidate exact original single spoken cue replacement differs")
        with tempfile.TemporaryDirectory(prefix="natural-approved-pilot-") as td:
            archive=Path(td)/"actual.zip";objects.download_archive(token,aid,archive,a["bytes"],a["digest"])
            rq(archive.stat().st_size==a["bytes"] and "sha256:"+base.digest(archive)==a["digest"],"actual approved native pilot ZIP bytes differ")
            with zipfile.ZipFile(archive) as z:
                infos=z.infolist();rq(len(infos)<100 and len(set(z.namelist()))==len(infos) and sum(i.file_size for i in infos)<120000000,"invalid native pilot archive inventory")
                for i in infos:
                    q=PurePosixPath(i.filename);rq(q.parts and not q.is_absolute() and ".." not in q.parts and chr(92) not in i.filename,"unsafe pilot ZIP")
                for srcfield,dstname,hashfield in (("raw_file",prefix+".wav","raw_wav_sha256"),("used_file",prefix+".used.wav","used_wav_sha256"),("report_file",prefix+".report.json","report_sha256")):
                    member=z.getinfo(spec[srcfield]);rq((member.external_attr>>16)&0o170000 in (0,stat.S_IFREG) and 0<member.file_size<95000000,"unsafe actual candidate member")
                    target=folder/dstname
                    with z.open(member) as f,target.open("xb") as out_file:shutil.copyfileobj(f,out_file)
                    rq(base.digest(target)==spec[hashfield],"actual accepted candidate member bytes differ")
        report=base.read_json(folder/(prefix+".report.json"))
        rq(report["source"]==spec["pinned_source"] and report[spec["success_field"]] is True and report[spec["new_call_field"]]==1 and report["candidate_capture_text_sha256"]==spec["candidate_capture_text_sha256"] and report["candidate_speech_inventory_sha256"]==spec["candidate_speech_inventory_sha256"] and report["new_raw_pcm_sha256"]==spec["raw_pcm16_sha256"] and report["new_used_pcm_sha256"]==spec["used_pcm_sha256"] and report["new_strict_cuts"]==spec["strict_cuts"] and report["human_listened"] is False,"approved one actual pilot report does not bind exact green cue content and sound")
        if spec.get("native_composite"):
            composite=spec["native_composite"]
            rq(lid=="ch02-05-soa-esb" and batch=="02" and group==10 and spec["branch"]=="work/soa-lexeme-edit-review" and report["schema"]=="actual-zero-synthesis-native-lexeme-edit/1" and report["synthetic_single_take"] is False and report["new_actual_synthesis_calls"]==0 and report["no_added_silence"] is True and report["no_gain_no_fade_no_speed_change"] is True and report["whole_B_rejected"] is True and report["original_A"]==composite["original_A"] and report["actual_B"]==composite["actual_B"] and report["exact_native_pieces"]==composite["exact_native_pieces"] and report["actual_join_sample_jump"]==[0,0] and report["new_raw_pcm_sha256"]==report["new_used_pcm_sha256"] and report["new_pause_receipt"]["removed_samples"]==0 and all(report["gates"].values()),"actual native edit provenance or exact zero-synthesis review differs")
        print(json.dumps({"prior_actual_accepted_candidate_retained":True,"id":lid,"group":group,"run":rid,"artifact":aid,"raw_wav_sha256":spec["raw_wav_sha256"],"used_pcm_sha256":spec["used_pcm_sha256"]}),flush=True)
    return requested
def semantic_split_proof(root,out,entry,token,batch,supplements):
    spec=entry.get("semantic_split")
    if spec is None:return None
    rq(batch=="11" and spec["id"]=="ch04-04-mysql-postgresql" and spec["original_group"]==12 and spec["prefix_group"]==12 and spec["suffix_group"]==13 and spec["original_cues"]==[49,50,51,52,53,54] and spec["prefix_cues"]==[49,50,51,52,53] and spec["suffix_cues"]==[54],"unsupported native semantic split scope")
    rq(spec["prefix_samples"]>0 and len(spec["actual_original_prefix_cuts"])==5 and spec["actual_original_prefix_cuts"][0]==0 and all(a<b for a,b in zip(spec["actual_original_prefix_cuts"],spec["actual_original_prefix_cuts"][1:])) and spec["actual_original_prefix_cuts"][-1]<spec["prefix_samples"] and spec["prefix_used_pcm_sha256"] and spec["prefix_capture_text_sha256"],"invalid actual complete prefix clock scope")
    match=[s for s in supplements if s["id"]==spec["id"] and s["group"]==12 and s["used_pcm_sha256"]==spec["original_full_used_pcm_sha256"]]
    rq(len(match)==1,"original whole-group native precursor not exactly preserved")
    prov=spec["prefix_alignment_proof"];rid=prov["run"];src=prov["source"];aid=prov["artifact"]["id"];a=prov["artifact"]
    # This earlier actual A/B trial is still red for B, and we do not use B.
    # Its A-only unchanged full-native alignment was independently successful.
    run=objects.api_request(token,"GET","/actions/runs/"+str(rid));rq(run["status"]=="completed" and run["conclusion"]=="failure" and run["head_sha"]==src and run["head_branch"]=="work/mysql-group12-pronunciation" and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"wrong archived actual A-only prefix proof producer")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(rid)+"/jobs?per_page=100")["jobs"]
    rq(len([j for j in jobs if j["id"]==prov["job"] and j["name"]=="actual-one-group" and j["status"]=="completed" and j["conclusion"]=="failure"])==1,"archived A-only proof job identity differs")
    official=objects.api_request(token,"GET","/actions/artifacts/"+str(aid));w=official["workflow_run"]
    rq(official["name"]=="actual-mysql-group12-pronunciation" and official["id"]==aid and not official["expired"] and official["size_in_bytes"]==a["bytes"] and official["digest"]==a["digest"] and w["id"]==rid and w["head_sha"]==src and w["head_branch"]=="work/mysql-group12-pronunciation" and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"wrong exact actual A-only artifact identity")
    with tempfile.TemporaryDirectory(prefix="actual-prefix-proof-") as td:
        archive=Path(td)/"actual.zip";objects.download_archive(token,aid,archive,a["bytes"],a["digest"])
        rq(archive.stat().st_size==a["bytes"] and "sha256:"+base.digest(archive)==a["digest"],"actual A-only proof ZIP bytes differ")
        with zipfile.ZipFile(archive) as z:
            member=z.getinfo("native-and-alignment.json");rq((member.external_attr>>16)&0o170000 in (0,stat.S_IFREG) and 0<member.file_size<1000000,"invalid actual A-only prefix receipt member")
            result=out/"semantic-prefix-proof.json"
            with z.open(member) as f,result.open("xb") as fout:shutil.copyfileobj(f,fout)
    rq(base.digest(result)==prov["receipt_sha256"],"actual immutable A-only prefix receipt differs")
    proof=base.read_json(result)
    rq(proof["source"]==match[0]["source"] and proof["old_native_raw_sha256"]==match[0]["raw_pcm16_sha256"] and proof["old_native_used_sha256"]==spec["original_full_used_pcm_sha256"] and proof["old_strict_cuts"]==spec["actual_original_prefix_cuts"]+[spec["prefix_samples"]] and len(proof["old_strict_alignment"]["boundary_evidence"])==6 and proof["human_listened"] is False,"wrong actual full original A reference/clock")
    return spec
def prepare(root,engine,batch,out):
    rq(os.environ.get("GITHUB_REPOSITORY")=="tempforAI/ProjectArchitectureTutorial2" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"wrong exact repository or work branch")
    base.source_identity();req=base.read_json(root/"course/natural-resume-request.json")
    run_id=req["origin_run"];origin_source=req["origin_source"];origin_kind=req.get("origin_kind","comparison")
    rq(type(run_id) is int and run_id>0 and re.fullmatch("[0-9a-f]{40}",origin_source) and engine in ("qwen","kokoro") and batch in GROUPS and origin_kind in ("comparison","d-pilot","full","recovery","targeted"),"invalid explicit recovery identity")
    rq(subprocess.run(["git","merge-base","--is-ancestor",origin_source,base.source_identity()]).returncode==0,"prior producer is not a verified ancestor of current authorized source")
    if origin_kind=="comparison":rq(run_id==RUN and origin_source==ORIGIN,"comparison pilot origin differs")
    if origin_kind=="d-pilot":rq(batch=="02" and engine=="kokoro","invalid selected D pilot scope")
    if origin_kind=="targeted":rq(batch=="02" and engine=="qwen","only actual ERP targeted recovery scope")
    entry=next(x for x in req["entries"] if x["engine"]==engine and x["batch"]==batch)
    token=os.environ["READ_TOKEN"]
    run=objects.api_request(token,"GET","/actions/runs/"+str(run_id))
    rq(run["head_sha"]==origin_source and run["head_branch"]==BRANCH and run["repository"]["id"]==objects.REPO_ID and run["head_repository"]["id"]==objects.REPO_ID,"prior actual producer ownership differs")
    jobs=objects.api_request(token,"GET","/actions/runs/"+str(run_id)+"/jobs?per_page=100")["jobs"]
    def valid_name(name):
        if origin_kind=="d-pilot":return name=="render"
        if origin_kind=="targeted":return name=="targeted"
        if origin_kind=="recovery":return name in {"recover ("+engine+", "+batch+")","recover ("+engine+", "+batch+", preferred-erp-v3, .65)"}
        return name.startswith("render ("+batch+",") and name.endswith(", "+engine+")")
    valid=[x for x in jobs if x["id"]==entry["origin_job"] and valid_name(x["name"]) and x["status"]=="completed" and x["conclusion"]=="failure"]
    rq(len(valid)==1,"origin exact job is not actual terminal failure")
    actual={x["name"]:x for x in objects.api_request(token,"GET","/actions/runs/"+str(run_id)+"/artifacts?per_page=100")["artifacts"]}
    out.mkdir()
    rerender=entry.get("rerender_complete_lesson")
    rq(rerender is None or ((origin_kind=="targeted" and rerender=="ch02-05-soa-esb") or (origin_kind=="full" and batch=="15" and rerender=="ch05-01-cap-base" and entry.get("replacement_completed_producer"))) and any(q["id"]==rerender for q in entry.get("approved_candidate_paragraphs",[])),"only the actual independently approved target lesson may replace previous complete candidate")
    # Only the two independently reviewed key acronym corrections to one
    # already-verified CAP/BASE lesson may recover from the original full
    # native evidence while taking its companion from the later verified
    # cache-consistency recovery. Neither companion rerender nor new TTS is allowed.
    replacement_finished=entry.get("replacement_completed_producer")
    if replacement_finished:
        rq(origin_kind=="full" and batch=="15" and rerender=="ch05-01-cap-base" and entry.get("replay_only") is True and len(entry.get("approved_candidate_paragraphs",[]))>=1 and all(q["id"]==rerender for q in entry["approved_candidate_paragraphs"]),"invalid explicit CAP/BASE companion recovery scope")
        complete_run=replacement_finished["run"];complete_source=replacement_finished["source"]
        rq(complete_run!=run_id and re.fullmatch("[0-9a-f]{40}",complete_source) and subprocess.run(["git","merge-base","--is-ancestor",complete_source,base.source_identity()]).returncode==0,"invalid independently recovered actual companion source")
        r=objects.api_request(token,"GET","/actions/runs/"+str(complete_run))
        rq(r["head_sha"]==complete_source and r["head_branch"]==BRANCH and r["status"]=="completed" and r["repository"]["id"]==objects.REPO_ID and r["head_repository"]["id"]==objects.REPO_ID,"actual independently recovered companion run identity differs")
        jobs=objects.api_request(token,"GET","/actions/runs/"+str(complete_run)+"/jobs?per_page=100")["jobs"]
        rq(len([j for j in jobs if j["id"]==replacement_finished["job"] and j["name"]=="recover (qwen, 15, preferred-erp-v3, .65)" and j["status"]=="completed" and j["conclusion"]=="success"])==1,"actual independently recovered companion job not green")
        other_actual={j["name"]:j for j in objects.api_request(token,"GET","/actions/runs/"+str(complete_run)+"/artifacts?per_page=100")["artifacts"]}
    for kind in ("diagnostic","completed"):
        target=out/("raw" if kind=="diagnostic" else "complete");target.mkdir()
        expected=entry.get(kind)
        if expected is None:continue
        if origin_kind=="d-pilot":name="natural-d-pilot-"+("diagnostic" if kind=="diagnostic" else "media")
        elif origin_kind=="targeted":name="targeted-natural-"+("evidence" if kind=="diagnostic" else "render")+"-"+engine+"-"+batch
        else:name=("recovered-" if origin_kind=="recovery" else "")+"natural-"+("diagnostic" if kind=="diagnostic" else "render")+"-"+engine+"-"+batch
        producer_run=run_id;producer_source=origin_source;art_map=actual
        if kind=="completed" and replacement_finished:
            name="recovered-natural-render-qwen-"+batch;producer_run=complete_run;producer_source=complete_source;art_map=other_actual
        v=art_map[name];w=v["workflow_run"]
        rq(not v["expired"] and v["id"]==expected["id"] and v["size_in_bytes"]==expected["bytes"] and v["digest"]==expected["digest"] and w["id"]==producer_run and w["head_sha"]==producer_source and w["head_branch"]==BRANCH and w["repository_id"]==objects.REPO_ID and w["head_repository_id"]==objects.REPO_ID,"actual immutable artifact metadata differ")
        detail=objects.api_request(token,"GET","/actions/artifacts/"+str(v["id"]))
        rq(detail["digest"]==expected["digest"] and detail["workflow_run"]["head_sha"]==producer_source,"artifact identity differs")
        with tempfile.TemporaryDirectory(prefix="natural-recovery-zip-") as td:
            archive=Path(td)/"actual.zip";objects.download_archive(token,v["id"],archive,expected["bytes"],expected["digest"])
            rq(archive.stat().st_size==expected["bytes"] and "sha256:"+base.digest(archive)==expected["digest"],"actual previous ZIP bytes differ")
            with zipfile.ZipFile(archive) as z:
                members=z.infolist();rq(len(members)<200 and sum(i.file_size for i in members)<500000000,"unexpected actual prior archive size")
                seen=set()
                for m in members:
                    p=PurePosixPath(m.filename);mode=(m.external_attr>>16)&0o170000
                    rq(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in m.filename,"unsafe prior artifact path")
                    if origin_kind=="targeted" and kind=="diagnostic":
                        if p.parts in (("prior",),("prior","targeted"),("rendered",),("rendered","paragraph-evidence")):
                            rq(m.is_dir(),"unexpected actual targeted archive prefix file");continue
                        if p.parts[:2]==("prior","targeted"):
                            rq(len(p.parts)==3 and p.name in {"replay-progress.json","targeted-final-report.json","targeted-final-word-actual-AAC.json"} and not m.is_dir() and mode in (0,stat.S_IFREG),"unexpected prior actual target receipt");continue
                        rq(p.parts[:2]==("rendered","paragraph-evidence") and len(p.parts)>=3,"unexpected actual target-native path")
                        p=PurePosixPath(*p.parts[2:])
                    if m.is_dir():rq(len(p.parts)==1 and p.parts[0] in GROUPS[batch] and mode in (0,stat.S_IFDIR),"unexpected prior folder");continue
                    rq(mode in (0,stat.S_IFREG) and 0<m.file_size<95000000 and str(p) not in seen,"unexpected actual prior file")
                    if kind=="diagnostic":
                        rq(len(p.parts)==2 and p.parts[0] in GROUPS[batch] and (re.fullmatch(r"group-[0-9]{3}\.(?:wav|json|cadence\.json)",p.name) or re.fullmatch(r"candidate-group-[0-9]{3}-2027010[123]\.wav",p.name) or p.name=="alignment-failures.json"),"unexpected raw actual paragraph path")
                    else:
                        rq((len(p.parts)==2 and p.parts[0] in GROUPS[batch] and p.name in {p.parts[0]+x for x in SUFFIX}) or (len(p.parts)==1 and p.name in {"batch-"+batch+".json","failed-batch-"+batch+".json"}),"unexpected actual completed media path")
                    if kind=="completed" and len(p.parts)==2 and p.parts[0]==rerender:continue # preserve original artifact, but do not reuse its superseded known-risk media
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
        if h.get("archived_cloud_clock"):
            scope=h["archived_cloud_clock"]
            rq(batch=="11" and h["id"]=="ch04-04-mysql-postgresql" and h["group"]==11 and h["cues"]==[47,48] and h["target_cue"]==48 and h["used_pcm_sha256"]=="c56124eb36644692027c217b6ca69b1d0faa640a3144e78dc22f7ba1b2340615" and len(scope)==3 and [a["path"] for a in scope]==["course/natural-clock-evidence/mysql-tidb-observed-first.json","course/natural-clock-evidence/mysql-tidb-projected-first.json","course/natural-clock-evidence/mysql-tidb-observed-independent-second.json"] and all(re.fullmatch("[0-9a-f]{64}",a["sha256"]) and base.digest(root/a["path"])==a["sha256"] for a in scope),"wrong exact independently observed original TiDB native word-clock archive")
    rq(len({(h["id"],h["group"]) for h in hints})==len(hints),"duplicate acoustic locator")
    companion_producer=None
    if origin_kind=="targeted":
        manifest=base.read_json(out/"complete"/("batch-"+batch+".json"))
        rq(manifest["source"]==origin_source and manifest["run"]==run_id and manifest["complete"] is True and len(manifest["records"])==2,"actual targeted complete provenance manifest differs")
        companion=[r for r in manifest["records"] if r["id"]!=rerender]
        rq(len(companion)==1 and companion[0]["id"]=="ch02-04-hexagonal-clean" and companion[0]["source"]==entry["original_companion_source"] and companion[0]["run"]==entry["original_companion_run"] and companion[0]["rebound_only"] is True and companion[0]["verification_source"]==origin_source and companion[0]["verification_run"]==run_id,"actual original companion lineage differs")
        companion_producer=companion[0]
    if replacement_finished:
        manifest=base.read_json(out/"complete"/("batch-"+batch+".json"))
        rq(manifest["source"]==complete_source and manifest["run"]==complete_run and manifest["complete"] is True and len(manifest["records"])==2,"actual independently recovered complete batch provenance differs")
        companion=[r for r in manifest["records"] if r["id"]=="ch05-02-cache-consistency"]
        rq(len(companion)==1 and companion[0]["source"]==complete_source and companion[0]["run"]==complete_run and not companion[0].get("rebound_only"),"actual independently recovered cache-consistency producer differs")
        companion_producer=companion[0]
    supplemental_paragraphs=supplemental(root,out,entry,token,run_id,origin_source,engine,batch)
    approved_candidate_paragraphs=approved_candidates(root,out,entry,token,run_id,engine,batch)
    semantic_split=semantic_split_proof(root,out,entry,token,batch,supplemental_paragraphs)
    duration_reviews=entry.get("duration_reviews",[])
    rq(type(duration_reviews) is list and len({q["id"] for q in duration_reviews})==len(duration_reviews) and all(q["id"] in GROUPS[batch] and q["previous_release"]=="d1c9c67d1fea17729c4fd6e0143929a6aa4e228a" and 1.0<=q["max_previous_full_ratio"]<=1.25 and q["reason"].strip() for q in duration_reviews),"invalid exact duration review scope")
    replay_only=entry.get("replay_only",False)
    rq(type(replay_only) is bool and (not replay_only or engine=="qwen" and entry.get("diagnostic") is not None and all("saved_alternate" in a for a in entry.get("replace_groups",[]))),"invalid zero-synthesis recovery boundary")
    base.write_json(out/"origin.json",{"origin_run":run_id,"origin_source":origin_source,"origin_kind":origin_kind,"actual_job":entry["origin_job"],"engine":engine,"batch":batch,"diagnostic":entry["diagnostic"],"completed":entry.get("completed"),"replace_groups":entry.get("replace_groups",[]),"resegment_hints":hints,"replay_only":replay_only,"supplemental_paragraphs":supplemental_paragraphs,"duration_reviews":duration_reviews,"approved_candidate_paragraphs":approved_candidate_paragraphs,"semantic_split":semantic_split,"companion_producer":companion_producer})
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True);p.add_argument("--batch",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();prepare(Path(".").resolve(),a.engine,a.batch,a.out)
