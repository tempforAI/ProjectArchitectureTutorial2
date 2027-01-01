#!/usr/bin/env python3
"""Independent public readback of one immutable complete natural-narration release."""
import argparse, concurrent.futures, hashlib, json, re, subprocess, time, urllib.request
from pathlib import Path, PurePosixPath
import batch_render as base
OLD="d1c9c67d1fea17729c4fd6e0143929a6aa4e228a"
REPO="tempforAI/ProjectArchitectureTutorial2"
SOURCE_SHA="3720e7339693aa71dd0034f98c0f132f6b9ff0734b23817494604ed861d41d65"
SUFFIX=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",".asr.json",".prosody.json")
rq=base.require
def pull(commit,rel,dest,expected=None):
    p=PurePosixPath(rel);rq(not p.is_absolute() and ".." not in p.parts,"unexpected remote path")
    dst=dest.joinpath(*p.parts);dst.parent.mkdir(parents=True,exist_ok=True)
    def valid(path):
        return path.is_file() and not path.is_symlink() and path.stat().st_size>0 and (expected is None or (path.stat().st_size==expected["bytes"] and base.digest(path)==expected["sha256"]))
    if valid(dst):return dst
    for attempt in range(4):
        tmp=dst.with_name(dst.name+".part")
        try:
            with urllib.request.urlopen("https://raw.githubusercontent.com/"+REPO+"/"+commit+"/"+rel,timeout=90) as remote,tmp.open("wb") as out:
                n=0
                while block:=remote.read(1024*1024):
                    n+=len(block);rq(n<96000000,"unexpected public object size");out.write(block)
            rq(valid(tmp),"public transfer incomplete or hash mismatch "+rel)
            tmp.replace(dst);return dst
        except Exception:
            if attempt==3:raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")
def verify_release(commit,work):
    rq(re.fullmatch("[0-9a-f]{40}",commit) and commit!=OLD,"need new immutable candidate")
    work.mkdir(parents=True,exist_ok=True)
    marker=work/"immutable-release.json"
    if marker.exists():rq(base.read_json(marker)=={"release":commit},"verification directory belongs to a different immutable release")
    else:rq(not list(work.iterdir()),"verification directory must be empty for a new release");base.write_json(marker,{"release":commit})
    base_index=pull(commit,"videos/index.json",work)
    idx=base.read_json(base_index);rq(idx["edition"]=="natural-paragraph-v2" and idx["previous_release"]==OLD and idx["all_measured_checks_passed"] is True and idx["human_listening_verified"] is False,"wrong release identity")
    rq([r["id"] for r in idx["items"]]==base.IDS and len(idx["items"])==42,"incomplete 42-course index")
    rq(idx["model"]["speaker"]=="serena" and idx["model"]["reference"]["user_preferred_edited_wav_sha256"]=="4adb084d02f0e317984048ad7620104fb215ae3bf91323a32de8f732e39530da" and idx["model"]["engine_revision"]=="f7e9ad57e01b2fb6a3f55785d683e09a19cc0153","wrong personally selected voice or approved engine")
    source=pull(commit,"course/lessons.json",work);rq(base.digest(source)==SOURCE_SHA,"published approved transcript changed")
    from full_revision import lines as caption_lines
    lessons={l["id"]:l for l in base.read_json(source)};rq(list(lessons)==base.IDS,"actual source course differs")
    root_readme=pull(commit,"README.md",work).read_text(encoding="utf-8");old_notes=work/"old"
    def lesson(r):
        lid=r["id"];prefix="videos/"+lid+"/";expected={lid+x for x in SUFFIX}
        rq(set(r["files"])==expected,"wrong advertised publication paths")
        for f,d in r["files"].items():pull(commit,prefix+f,work,d)
        note=pull(commit,"chapters/"+lid+".md",work);previous=pull(OLD,"chapters/"+lid+".md",old_notes)
        rq(note.read_bytes()==previous.read_bytes(),"original full lesson notes changed")
        rq(all("("+r[k]+")" in root_readme for k in ["video","subtitles","notes"]),"missing actual public README lesson link")
        folder=work/prefix
        tm=base.read_json(folder/(lid+".timing.json"));qa=base.read_json(folder/(lid+".qa.json"));sc=base.read_json(folder/(lid+".asr.json"));pr=base.read_json(folder/(lid+".prosody.json"))
        rq(qa["passed"] is True and all(v is True for v in qa["checks"].values()) and pr["all_alignment_checks_passed"] is True,"invalid actual QA")
        rq(tm["sample_rate"]==24000 and len(tm["lines"])==r["subtitle_cues"]==pr["cue_count"]==len(sc["cues"]),"actual caption mismatch")
        want=[(si,bi,c) for si,s in enumerate(lessons[lid]["scenes"]) for bi,b in enumerate(s["beats"]) for c in caption_lines(b["say"])]
        rq(want==[(x["scene"],x["beat"],x["caption"]) for x in tm["lines"]],"actual public captions differ from frozen original full course")
        def stamp(x):
            n=round(x*1000/24000);return f"{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}"
        expected_srt="\n\n".join(f'{i}\n{stamp(x["start_sample"])} --> {stamp(x["end_sample"])}\n{x["caption"]}' for i,x in enumerate(tm["lines"],1))+"\n"
        rq((folder/(lid+".srt")).read_text(encoding="utf-8")==expected_srt,"actual public SRT differs from measured full clock or source")
        rq(pr["synthetic_calls"]==r["paragraph_syntheses"]<r["subtitle_cues"] and pr["inserted_sentence_silence_samples"]==0 and pr["human_listening_verified"] is False,"old per-sentence generation or inaccurate listening claim")
        rq(pr["timing_sha256"]==r["files"][lid+".timing.json"]["sha256"] and pr["pcm_sha256"]==qa["inputs"]["wav"]["sha256"],"new measured narration clock differs")
        rq(all(len(g["cues"])==len(g["boundary_evidence"]) and bool(g["token_timestamps"]) for g in pr["groups"]),"missing actual acoustic anchor evidence")
        for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
            rq(r["files"][lid+ext]["sha256"]==qa["inputs"][key]["sha256"],"actual checked component bytes differ")
        rq(tm["total_samples"]==pr["audio_sample_count"] and len(tm["lines"])>0 and tm["lines"][0]["start_sample"]==0 and tm["lines"][-1]["next_sample"]==tm["total_samples"],"actual complete PCM clock differs")
        for i,line in enumerate(tm["lines"]):
            rq(line["start_sample"]<line["end_sample"]<=line["next_sample"] and (i==0 or line["start_sample"]==tm["lines"][i-1]["next_sample"]),"subtitle clocks not contiguous")
        rq(pr["model"]==idx["model"],"inconsistent final narration engine")
        media=folder/(lid+".mp4")
        subprocess.run(["ffmpeg","-nostdin","-xerror","-v","error","-threads","2","-i",str(media),"-map","0:v:0","-map","0:a:0","-f","null","-"],check=True,timeout=360)
        probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(media)],text=True))
        streams=probe["streams"];vq=[x for x in streams if x["codec_type"]=="video"];aq=[x for x in streams if x["codec_type"]=="audio"]
        rq(len(vq)==len(aq)==1 and vq[0]["codec_name"]=="h264" and (vq[0]["width"],vq[0]["height"])==(1280,720) and aq[0]["codec_name"]=="aac" and int(aq[0]["sample_rate"])==48000,"actual public media profile differs")
        rq(abs(float(probe["format"]["duration"])-r["seconds"])<.01,"actual published duration differs")
        return {"id":lid,"actual_public_files":len(expected),"actual_bytes":sum(x["bytes"] for x in r["files"].values()),"actual_seconds":r["seconds"],"actual_cues":r["subtitle_cues"],"actual_paragraphs":r["paragraph_syntheses"],"notes_match":True,"full_av_decode":True}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows=[]
        for f in concurrent.futures.as_completed([pool.submit(lesson,r) for r in idx["items"]]):
            v=f.result();rows.append(v);print(json.dumps(v,ensure_ascii=False),flush=True)
    rq(len(rows)==42 and sum(x["actual_cues"] for x in rows)==idx["subtitle_cues"]==2225,"incomplete actual verification")
    rq(sum(x["actual_paragraphs"] for x in rows)==idx["paragraph_syntheses"],"actual synthesis call manifest differs")
    receipt={"release":commit,"index_sha256":base.digest(base_index),"source_sha256":base.digest(source),"actual_lessons":42,"actual_public_files":sum(v["actual_public_files"] for v in rows),"actual_bytes":sum(v["actual_bytes"] for v in rows),"actual_total_seconds":sum(v["actual_seconds"] for v in rows),"actual_cues":idx["subtitle_cues"],"actual_paragraphs":idx["paragraph_syntheses"],"human_listening_verified":False,"actual_full_decodes":42,"actual_unchanged_notes":42,"rows":sorted(rows,key=lambda r:base.IDS.index(r["id"]))}
    base.write_json(work/"public-acceptance.json",receipt)
    print(json.dumps({k:v for k,v in receipt.items() if k!="rows"},ensure_ascii=False),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("commit");p.add_argument("--out",required=True,type=Path);a=p.parse_args();verify_release(a.commit,a.out)
