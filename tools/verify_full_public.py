"""Verify an explicitly identified public release at immutable URLs.
Only reads the public tutorial repository. Writes into a new audit directory.
Usage: python verify_public.py RELEASE_COMMIT RENDER_SOURCE NEW_DIR SOURCE_IDS_JSON
Needs only the Python standard library, ffprobe and ffmpeg.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from urllib import request
import hashlib,json,math,os,re,subprocess,sys,tempfile,time
REPO="tempforAI/ProjectArchitectureTutorial2"

def check(v,why):
    if not v: raise ValueError(why)
def get(url,cap,output):
    for attempt in range(3):
        try:
            h=hashlib.sha256();count=0
            with request.urlopen(request.Request(url,headers={"User-Agent":"architecture-tutorial-public-acceptance/2"}),timeout=75) as r, output.open("wb") as f:
                check(r.status==200,"not a public 200")
                check(r.geturl().split("/")[:3] in (["https:","","raw.githubusercontent.com"],["https:","","media.githubusercontent.com"]),"unexpected publication CDN")
                while buf:=r.read(524288):
                    count+=len(buf);check(count<=cap,"public file exceeds declared budget");h.update(buf);f.write(buf)
            return count,h.hexdigest()
        except Exception:
            if attempt==2: raise
            time.sleep(2**attempt)
def main():
    sha,SOURCE,folder,ids_path=sys.argv[1:]
    check(re.fullmatch('[a-f0-9]{40}',SOURCE),'require exact render source')
    check(re.fullmatch("[a-f0-9]{40}",sha),"require immutable release SHA")
    root=Path(folder);root.mkdir(mode=0o700,parents=False,exist_ok=False)
    ids0=json.loads(Path(ids_path).read_text());ids=[x["id"] if isinstance(x,dict) else x for x in ids0]
    check(len(ids)==len(set(ids))==42 and all(re.fullmatch(r"ch[0-9]{2}(?:-[a-z0-9]+)+",i) for i in ids),"not 42 reviewed safe ids")
    base=f"https://raw.githubusercontent.com/{REPO}/{sha}/"
    ib,ih=get(base+"videos/index.json",2000000,root/"index.json");idx=json.loads((root/"index.json").read_text());items=idx["items"]
    check(idx["render_source"]==SOURCE and idx["original_commit"]=="1f9e492ddf603499b701d7b5c8834b1b366a485a" and idx["all_measured_checks_passed"] is True and idx["human_listening_verified"] is False,"wrong source or unsupported acceptance claim")
    check(idx["lessons"]==42 and ids==[r["id"] for r in items],"release identities differ")
    check(idx["edition"]=="spoken-full-revision" and idx["previous_release"]=="bbb24f6b5c096088831f3a0d3e84534f01f266b9","wrong edition or previous version")
    _,coverage_hash=get(base+"course/full-coverage.json",4000000,root/"full-coverage.json")
    check(coverage_hash==idx["coverage_sha256"],"public coverage map differs")
    cov=json.loads((root/"full-coverage.json").read_text());check([v["id"] for v in cov["lessons"]]==ids,"coverage identities differ")
    _,source_hash=get(base+"course/lessons.json",2000000,root/"lessons.json")
    check(source_hash==cov["published_source_json_sha256"],"public source JSON differs from reviewed coverage")
    lessons=json.loads((root/"lessons.json").read_text());check([l["id"] for l in lessons]==ids,"public source lesson order differs")
    by_lesson={l["id"]:l for l in lessons}
    _,readme_hash=get(base+"README.md",1000000,root/"README.md")
    links=re.findall(r"\]\(([^)]+)\)",(root/"README.md").read_text())
    required=[r[k] for r in items for k in ("video","notes","subtitles")]
    check(len(set(required))==126 and all(links.count(v)==1 for v in required),"public course README does not link exactly one exact video, notes and subtitle for every lesson")
    def lesson_notes(l):
        lines=["# "+l["title"],"","## 这一课先问什么","",l["question"],""]
        for scene in l["scenes"]:
            lines+=["## "+scene["title"],""]
            for beat in scene["beats"]:lines += [beat["say"],""]
        return "\n".join(lines+["## 把判断带走","",l["answer"],""])
    def beat_lines(t):
        out=[]
        for c in re.findall(r"[^。！？；!?;\n]+[。！？；!?;]*",t.strip()):
            if out:
                m=re.match(r'^[”’」』）】》]+',c)
                if m:out[-1]+=m[0];c=c[len(m[0]):]
            if c.strip():out.append(c.strip())
        return out
    def one(r):
        i=r["id"];path=root/i;path.mkdir();suffixes=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",".asr.json")
        names={i+s for s in suffixes};check(set(r["files"])==names,i+" file set")
        check(r["video"]=="videos/"+i+"/"+i+".mp4" and r["subtitles"]=="videos/"+i+"/"+i+".srt",i+" routes")
        total=0
        for name in sorted(names):
            expected=r["files"][name];size=expected["bytes"];sh=expected["sha256"]
            check(type(size)==int and 0<size<95000000 and re.fullmatch("[a-f0-9]{64}",sh),i+" incorrect declared size/hash")
            n,h=get(base+"videos/"+i+"/"+name,size,path/name);check((n,h)==(size,sh),i+"/"+name+" content mismatch");total+=n
        meta=json.loads((path/(i+".qa.json")).read_text());tm=json.loads((path/(i+".timing.json")).read_text());srt=(path/(i+".srt")).read_text()
        is_caption=r.get("correction_class")=="corrected_caption_same_audio"
        is_ledger=r.get("last_change")=="ledger_picture_only_same_audio"
        check(meta["id"]==tm["id"]==i and meta["passed"] and len(meta["checks"])>=(24 if (is_caption or is_ledger) else 36)
              and all(x is True for x in meta["checks"].values()),i+" failed objective checks")
        if is_ledger:
            proof=meta.get("visual_only_release_proof",{})
            check(i=="ch06-01-day-one-monolith" and r.get("audio_origin")=="d5da0c91508582ffb28d6c04ff802f20de4c04fe" and r.get("actual_producer_source")==SOURCE and proof.get("source")==SOURCE
                  and proof.get("original_public_commit")=="0e9d4ec304607f775f29da0d0e77440aa4e92c84" and proof.get("original_qa_sha256")==r.get("ledger_picture_only",{}).get("original_qa_sha256")=="136188e65c17a28ca72e66e69780d6098baa6427612b9cea101c9328e20521aa"
                  and r["files"][i+".srt"]["sha256"]=="43150f65f30df9b92c086b625b31ce46c6d4c031c95e6c761801fe654b29bf0b" and r["files"][i+".timing.json"]["sha256"]=="bad874eb7974cc3ab1019d3b0e04422acab00cfe6d8063e88bae682aeaa44643" and r["files"][i+"-poster.png"]["sha256"]=="828aca0ff93f9a5c07e83eab1b1bd2fb5c729f6dc0e943a350f3a467ebdabfe3"
                  and proof.get("original_packets_byte_and_timestamp_identical") is True and proof.get("packet_count")==4831 and re.fullmatch("[a-f0-9]{64}",proof.get("packet_time_and_data_sha256",""))
                  and proof.get("same_srt_and_timing_bytes") is True and proof.get("same_poster_bytes") is True and proof.get("human_listened") is False
                  and all(proof.get("entire_pcm_exact",{}).get(rate,{}).get("bytes",0)>0 and re.fullmatch("[a-f0-9]{64}",proof["entire_pcm_exact"][rate]["sha256"]) for rate in ("24000","48000")),
                i+" unproven picture-only old voice / new picture")
        if is_caption:
            inherited=meta.get("inherited_original_qa",{});cq=meta.get("caption_only",{})
            check(re.fullmatch(r"[a-f0-9]{64}",inherited.get("sha256","")) and meta["checks"].get("decoded_pcm_exact") is True
                and meta["checks"].get("all_original_aac_packets_exact") is True and cq.get("packet_copy_verified") is True,i+" unproven preserved audio")
        if idx.get("final_mandarin_caption_revision"):
            check(r.get("machine_speech_screen",{}).get("cues")==len(tm["lines"]),i+" different final ASR input size")
        check(meta["inputs"]["video"]["sha256"]==r["files"][i+".mp4"]["sha256"] and meta["inputs"]["srt"]["sha256"]==r["files"][i+".srt"]["sha256"],i+" inconsistent checked media")
        cues=len(tm["lines"]);check(cues==len(srt.strip().split("\n\n"))==r["subtitle_cues"],i+" public caption count")
        lesson=by_lesson[i]
        expected=[(si,bi,caption) for si,sc in enumerate(lesson["scenes"]) for bi,bt in enumerate(sc["beats"]) for caption in beat_lines(bt["say"])]
        check(expected==[(q["scene"],q["beat"],q["caption"]) for q in tm["lines"]],i+" published captions differ from reviewed source")
        check(r["notes"]=="chapters/"+i+".md",i+" wrong notes path")
        _,note_hash=get(base+r["notes"],1000000,path/"lecture-notes.md")
        check((path/"lecture-notes.md").read_text()==lesson_notes(lesson),i+" notes do not match full reviewed narration")
        scr=json.loads((path/(i+".asr.json")).read_text())
        check(scr["human_listened"] is False and len(scr["cues"])==cues and [a["caption"] for a in scr["cues"]]==[c["caption"] for c in tm["lines"]] and all(a["recognized"].strip() for a in scr["cues"]),i+" public speech screen differs")
        front=scr["fixed_model_frontend"];check(front["all_cues"]==cues and front["human_listened"] is False and front["actual_oov_words_or_characters"]==0 and front["all_expected_han_covered"] is True and front["model_sha256"]==idx["model"]["sha256"] and [f["caption"] for f in front["cues"]]==[c["caption"] for c in tm["lines"]],i+" public fixed frontend receipt differs")
        prod=idx.get("actual_producers")
        if prod:
            check(prod["first_source"]=="490a9f5d250baeff3660beff92a61c3e68cb9ed3" and prod["first_run"]==53133284108 and prod["resume_source"]==SOURCE and type(prod["resume_run"]) is int,i+" unexpected actual production provenance")
            carried=r["delivery_mode"]=="retained_verified_first_run"
            check(carried or r["delivery_mode"]=="rendered_on_resume",i+" wrong delivery mode")
            want=(prod["first_source"],prod["first_run"]) if carried else (prod["resume_source"],prod["resume_run"])
            check((r["source"],r["actual_producer_run"])==want and re.fullmatch(r"[0-9a-f]{64}",r["producer_batch_manifest_sha256"]),i+" producer receipt differs")
            review=r["duration_review"];ratio=r["seconds"]/r["original_seconds"]
            check(.65<=review["min"]<=ratio<=review["max"]<=1.35 and abs(review["actual_ratio"]-ratio)<1e-8 and isinstance(review["reason"],str) and bool(review["reason"].strip()),i+" actual measured duration outside individually reviewed range")
            if carried:check(review["min"]==.8 and review["max"]==1.12,i+" carried original QA threshold changed")
        else:
            check(r["source"]==SOURCE and type(r["actual_producer_run"]) is int and r["actual_producer_run"]>0,i+" wrong actual producer")
            check(.80<=r["seconds"]/r["original_seconds"]<=1.12,i+" duration outside reviewed range")
        def stamp(text):
            v=re.fullmatch(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})",text);check(v is not None,i+" invalid SRT timestamp")
            h,m,s,ms=map(int,v.groups());return 3600*h+60*m+s+ms/1000
        for n,(j,c) in enumerate(zip(srt.strip().split("\n\n"),tm["lines"]),1):
            parts=j.splitlines();check(len(parts)>=3 and parts[0]==str(n) and "\n".join(parts[2:])==c["caption"],i+" lost or skipped public caption")
            st,en=(stamp(v) for v in parts[1].split(" --> "));check(abs(st-c["start_sample"]/24000)<=.0011 and abs(en-c["end_sample"]/24000)<=.0011,i+" SRT timing differs from raw samples")
            if idx.get("final_mandarin_caption_revision"):check(not c["caption"].startswith(tuple("”’）』」】》")),i+" orphan closer in final captions")
        for wording in idx.get("editorial_clarifications",[]):
            if wording["id"]==i:
                c=tm["lines"][wording["cue"]-1];check(c["caption"]==c["speech"]==wording["new"],"missing reviewed wording or narration")
        vv=str(path/(i+".mp4"));probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_type,codec_name,profile,level,pix_fmt,sample_rate,channels,width,height,r_frame_rate","-of","json",vv]))
        v=[s for s in probe["streams"] if s["codec_type"]=="video"];a=[s for s in probe["streams"] if s["codec_type"]=="audio"]
        check(len(v)==len(a)==1 and (v[0]["width"],v[0]["height"],v[0]["r_frame_rate"],v[0]["codec_name"],a[0]["codec_name"])==(1280,720,"24/1","h264","aac"),i+" codec")
        check(v[0].get("profile") in ("High","Main","Constrained Baseline","Baseline") and v[0].get("pix_fmt")=="yuv420p"
            and int(v[0].get("level",255))<=40 and str(a[0].get("sample_rate"))=="48000" and a[0].get("channels")==1,i+" nonportable media format or unexpected speaker format")
        duration=float(probe["format"]["duration"]);check(abs(duration-r["seconds"])<.02,i+" duration")
        subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-threads","1","-i",vv,"-map","0:v:0","-map","0:a:0","-f","null","-"],stdin=subprocess.DEVNULL,check=True)
        rec={"id":i,"title":r["title"],"files_downloaded_and_sha256_verified":len(names),"downloaded_bytes":total,"seconds":duration,"original_seconds":r["original_seconds"],"subtitle_cues":cues,"measured_checks_passed":len(meta["checks"]),"full_av_decode":True,"notes_sha256":note_hash,"notes_match_reviewed_source":True,"sha256":r["files"][i+".mp4"]["sha256"]}
        print(i,duration,cues,flush=True);return rec
    with ThreadPoolExecutor(max_workers=4) as ex: rows=list(ex.map(one,items))
    check(len({r["sha256"] for r in rows})==42,"release repeats an encoded file")
    check(sum(r["subtitle_cues"] for r in rows)==idx["subtitle_cues"],"unexpected number of final captions")
    actual_ratio=sum(r["seconds"] for r in rows)/sum(r["original_seconds"] for r in rows)
    if idx.get("actual_producers"):
        check(abs(actual_ratio-idx["original_duration_reference_ratio"])<1e-8 and abs(sum(r["seconds"] for r in rows)-idx["total_seconds"])<.02,"actual full course duration disagrees with measured publication index")
        reused=sum(v["delivery_mode"]=="retained_verified_first_run" for v in items)
        check(idx["actual_producers"]["retained_exact_films"]==reused and idx["actual_producers"]["new_films"]==len(items)-reused,"producer counts differ from actual entries")
    else:check(.90<=actual_ratio<=1.10,"course content/runtime not restored")
    check(sum(r["files_downloaded_and_sha256_verified"] for r in rows)==294,"not all 294 files downloaded")
    if idx.get("final_mandarin_caption_revision"):
        check(idx.get("machine_speech_review",{}).get("counts",{}).get("cues")==973 and idx["machine_speech_review"]["counts"]["films"]==42,"final independent ASR results missing")
    rep={"verified_utc":datetime.now(timezone.utc).isoformat(),"repository":REPO,"release_commit":sha,"render_source":SOURCE,"index_sha256":ih,"downloaded_media_files":sum(x["files_downloaded_and_sha256_verified"] for x in rows),"downloaded_media_bytes":sum(x["downloaded_bytes"] for x in rows),"full_av_decodes":len(rows),"subtitle_cues":sum(x["subtitle_cues"] for x in rows),"duration_seconds":round(sum(x["seconds"] for x in rows),3),"original_duration_seconds":round(sum(x["original_seconds"] for x in rows),3),"human_listening_verified":False,"limitations":["Decoded footage, real subtitle timings and SHA-256 are tested. They do not prove human naturalness or assert perfect word pronunciation."],"items":rows}
    rep.update({"actual_duration_reference_ratio":actual_ratio,"public_source_sha256":source_hash,"public_course_readme_sha256":readme_hash,
                "actual_course_index_links":len(required),"downloaded_notes_matching_full_source":sum(bool(v.get("notes_match_reviewed_source")) for v in rows)})
    if idx.get("actual_producers"):rep.update({"actual_producers":idx["actual_producers"],"preserved_exact_films":reused})
    (root/"public-acceptance.json").write_text(json.dumps(rep,ensure_ascii=False,indent=2)+"\n");print(json.dumps({k:v for k,v in rep.items() if k not in ("items","limitations")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
