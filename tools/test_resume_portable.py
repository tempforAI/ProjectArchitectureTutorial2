"""Actual 04 artifact component checks + clearly isolated mocked API guard regressions."""
from pathlib import Path,PurePosixPath
import argparse,copy,hashlib,importlib.util,json,shutil,tempfile,urllib.error,zipfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--module",type=Path,required=True)
p.add_argument("--render-zip",type=Path,required=True)
p.add_argument("--asr-zip",type=Path,required=True)
p.add_argument("--source-dir",type=Path,required=True)
p.add_argument("--upstream-release-dir",type=Path,required=True)
args=p.parse_args()
spec=importlib.util.spec_from_file_location("reviewed_finish_resume",args.module.resolve(strict=True))
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
scratch=tempfile.TemporaryDirectory(prefix="finish-resume-regression-")
root=Path(scratch.name);upstream=args.upstream_release_dir.resolve(strict=True);old=args.source_dir.resolve(strict=True)
for path,identity in r.DATA_OIDS.items():
    assert r.oid(r.regular(old/path))==identity,"reviewed input source differs"
for kind,src,digest,size in (
    ("render",args.render_zip,"188def3fd04313ac1152ea07cc6fdb0c852c4eaf6725929b3eef12af7392e8f5",16742598),
    ("asr",args.asr_zip,"921311c0fbcfe1d504f14982a2cadd608ad11838e23517cb4a1e04ec6eeead49",22654),
):
    src=src.resolve(strict=True);assert src.stat().st_size==size and r.sha(src)==digest,"not the exact 04 official archive"
    local=root/("04-"+kind+".zip");shutil.copyfile(src,local)
    dest=root/("04-"+kind);dest.mkdir()
    with zipfile.ZipFile(local) as z:
        seen=set();assert len(z.infolist())<=100
        for m in z.infolist():
            name=PurePosixPath(m.filename);mode=(m.external_attr>>16)&0o170000
            assert name.parts and not name.is_absolute() and ".." not in name.parts and "\\" not in m.filename
            assert mode in (0,0o100000,0o040000) and m.filename not in seen and 0<=m.file_size<95000000
            seen.add(m.filename)
        z.extractall(dest)
seconds,classes,phrasing,quotes=r.decisions(old);prior=r.prior_index(upstream,seconds)
def rejects(f):
    try:f()
    except (ValueError,KeyError):return
    raise AssertionError("bad evidence accepted")
meta_digit={"render":{"id":18356933539,"name":"spoken-render-04","official_archive_digest":"sha256:188def3fd04313ac1152ea07cc6fdb0c852c4eaf6725929b3eef12af7392e8f5","archive_bytes":16742598},
"asr":{"id":18356303359,"name":"final-asr-04","official_archive_digest":"sha256:921311c0fbcfe1d504f14982a2cadd608ad11838e23517cb4a1e04ec6eeead49","archive_bytes":22654}}
pair={"run":r.PRIOR_RUN,"producer_source":r.PRIOR_SOURCE,"job_conclusion":"success","artifacts":meta_digit}
batch=r.validate_batch(root/"04-render",root/"04-asr","04",r.PRIOR_SOURCE,r.PRIOR_RUN,pair,upstream,prior,seconds,classes,phrasing,quotes)
# Exercise actual downloaded ZIP content against the actual extracted directory,
# replacing only the network redirect with a test stub; no GitHub writes.
real_open,real_urlopen=r.urllib.request.build_opener,r.urllib.request.urlopen
class Redirect:
    def open(self,req,timeout):
        aid=req.full_url.split("/")[-2];assert req.get_header("Authorization")=="Bearer fixture-only"
        raise urllib.error.HTTPError(req.full_url,302,"fixture redirect",{"Location":"https://artifact-fixture.invalid/"+aid},None)
def signed_download(req,timeout):
    assert req.get_header("Authorization") is None
    aid=req.full_url.rsplit("/",1)[-1];kind="render" if aid=="18356933539" else "asr"
    return (root/("04-"+kind+".zip")).open("rb")
r.urllib.request.build_opener=lambda *_:Redirect()
r.urllib.request.urlopen=signed_download
for k,meta in meta_digit.items():
    assert r.verify_downloaded_archive("fixture-only",meta,root/("04-"+k))["archive_digest_verified"]
bad=copy.deepcopy(meta_digit["asr"]);bad["official_archive_digest"]="sha256:"+"a"*64
rejects(lambda:r.verify_downloaded_archive("fixture-only",bad,root/"04-asr"))
r.urllib.request.build_opener, r.urllib.request.urlopen=real_open,real_urlopen
# Use a deliberately marked assembly-only fixture identifier, never modify GITHUB_SHA.
with tempfile.TemporaryDirectory(prefix="resume-actual04-transfer-tests-") as d:
    p=Path(d);rr=p/"renders";aa=p/"reports";rr.mkdir();aa.mkdir()
    r.transfer_validated(batch,root/"04-render",root/"04-asr","fixture-assembly-only",rr,aa)
    derived=r.read(rr/"batch-04.json");assert derived["source"]=="fixture-assembly-only" and derived["actual_producer_source"]==r.PRIOR_SOURCE
    for orig,new in zip(batch["original_batch_manifest"]["records"],derived["records"]):
        assert new["source"]=="fixture-assembly-only" and new["actual_producer_source"]==r.PRIOR_SOURCE
        for field in ("media_render_source","qa_measurement_source","audio_origin","previous_media_source","files"):
            assert new[field]==orig[field]
        assert (aa/(orig["id"]+".asr.json")).read_bytes()==(root/"04-asr"/(orig["id"]+".asr.json")).read_bytes()
    # Original source attribution and all ASR time/hash values must survive exact transfer.
    first=derived["records"][0];lid=first["id"];tm=r.media_clock(root/"04-render"/lid,lid)
    report=r.read(root/"04-asr"/(lid+".asr.json"))
    q=p/"bad-asr.json"
    for mutate in (lambda j:j.update(render_source="b"*40),lambda j:j["inputs"].update(video_sha256="c"*64),
                   lambda j:j["cues"][0].update(caption="错句"),lambda j:j["cues"][0].update(seek="99:00:00.000")):
        variant=copy.deepcopy(report);mutate(variant);r.write(q,variant)
        rejects(lambda:r.verify_asr(q,lid,r.PRIOR_SOURCE,first["files"],tm))
    # Tamper actual downloaded manifest or actual media bytes and ensure pretransfer rejection.
    corrupted=p/"bad-render";shutil.copytree(root/"04-render",corrupted)
    doc=r.read(corrupted/"batch-04.json");doc["source"]="d"*40;r.write(corrupted/"batch-04.json",doc)
    rejects(lambda:r.validate_batch(corrupted,root/"04-asr","04",r.PRIOR_SOURCE,r.PRIOR_RUN,pair,upstream,prior,seconds,classes,phrasing,quotes))
    shutil.copyfile(root/"04-render"/"batch-04.json",corrupted/"batch-04.json")
    victim=corrupted/lid/(lid+".srt");victim.write_bytes(victim.read_bytes()+b"\n")
    rejects(lambda:r.validate_batch(corrupted,root/"04-asr","04",r.PRIOR_SOURCE,r.PRIOR_RUN,pair,upstream,prior,seconds,classes,phrasing,quotes))
# Mock the API only for terminal-run gate tests. No actual reuse list is inferred here.
source=r.PRIOR_SOURCE;run=r.PRIOR_RUN
jobs=[{"name":"plan","conclusion":"success"}]
artifacts=[]
for i,bid in enumerate(r.BATCHES):
    job={"name":f"render ({bid}, true, true)","status":"completed","conclusion":"failure" if bid=="00" else "success","id":100+i,
        "steps":[{"name":"Retain actual ASR results separately from released media","conclusion":"success"},
                 {"name":"Retain only the completed batch's six public deliverables per lesson","conclusion":"success"}]}
    jobs.append(job)
    if bid=="00":continue
    for j,prefix in enumerate(("spoken-render-","final-asr-")):
        artifacts.append({"id":200+i*2+j,"name":prefix+bid,"expired":False,"size_in_bytes":101,
            "digest":"sha256:"+"e"*64,"workflow_run":{"id":run,"head_sha":source,
            "head_branch":"work/spoken-edition","repository_id":r.REPO_ID,"head_repository_id":r.REPO_ID}})
info={"id":run,"head_sha":source,"event":"push","head_branch":"work/spoken-edition","repository":{"id":r.REPO_ID},
      "head_repository":{"id":r.REPO_ID},"run_attempt":1,"status":"completed","conclusion":"failure"}
def mock(token,path):
    if path==f"/actions/runs/{run}":return copy.deepcopy(info)
    if path.endswith("/jobs?per_page=100"):return {"total_count":len(jobs),"jobs":copy.deepcopy(jobs)}
    if path.endswith("/artifacts?per_page=100"):return {"total_count":len(artifacts),"artifacts":copy.deepcopy(artifacts)}
    aid=int(path.rsplit("/",1)[-1]);return copy.deepcopy(next(a for a in artifacts if a["id"]==aid))
r.api=mock
ok,missing=r.run_batches("mock",run,source);assert list(ok)==r.BATCHES[1:] and missing==["00"]
info["status"]="in_progress";rejects(lambda:r.run_batches("mock",run,source));info["status"]="completed"
info["run_attempt"]=2;rejects(lambda:r.run_batches("mock",run,source));info["run_attempt"]=1
removed=artifacts.pop();rejects(lambda:r.run_batches("mock",run,source));artifacts.append(removed)
artifacts[0]["workflow_run"]["head_sha"]="0"*40;rejects(lambda:r.run_batches("mock",run,source));artifacts[0]["workflow_run"]["head_sha"]=source
jobs[2]["steps"][0]["conclusion"]="failure";rejects(lambda:r.run_batches("mock",run,source))
print(json.dumps({"actual_04_media_files":36,"actual_04_asr_reports":6,"actual_04_cues":134,
    "actual_archive_digest_and_extracted_bytes_verified":2,"actual_transfer_files_unchanged":42,
    "bad_archive_digest_rejected":True,"bad_asr_source_hash_cue_seek_rejected":4,
    "bad_manifest_source_and_media_hash_rejected":2,"mock_terminal_gate_negative_cases":5,
    "GITHUB_SHA_overridden":False,"github_writes":0,"note":"Terminal-set tests used explicit mocks only; do not freeze real run from these fixtures."}))

scratch.cleanup()
