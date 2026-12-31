#!/usr/bin/env python3
"""Move four specifically mis-split closing quotes, keeping the original AAC stream.
No narration synthesis, no change to the source lesson, no invented source WAV.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, math, os, re, shutil
from pathlib import Path
import subprocess, tempfile, struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import draw
import check_render as qa

W,H,FPS,RATE=1280,720,24,24000
# Even chroma alignment; strictly inside original dark subtitle panel and outside ornament.
RECT=(76,554,1224,664)
FIXES={
"ch02-11-decision-tree":(2,"“用分层还是用微服务？","”这像在问“租几个店，还是厨房分几个工位”。"),
"ch04-04-mysql-postgresql":(15,"直接说：“如果还有，就替我扣一件。","”判断和扣减写成同一条更新。"),
"ch04-09-docker-kubernetes":(2,"新同事说：“在我电脑上能跑。","”上线却缺了一个库。"),
"ch04-11-tool-selection":(2,"评审会上有人说：“大促快到了，上缓存吧。","”先别投票。"),
}
SUFFIXES=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png")
WAV_CHECKS={"source_pcm_format","source_pcm_sample_count","source_audio_is_finite_and_non_silent",
    "source_audio_not_obviously_clipped","every_utterance_has_audio","explicit_sentence_gaps_are_silent"}
def require(ok,message):
    if not ok:raise ValueError(message)
def read(path):
    require(path.is_file() and not path.is_symlink(),"non-regular input "+str(path))
    return json.loads(path.read_text(encoding="utf-8"))
def dump(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def checked_input(folder,lesson,source_seconds,expected_files):
    lid=lesson["id"];require(lid in FIXES,"lesson is outside the four approved quote fixes")
    names={lid+s for s in SUFFIXES}
    require(set(p.name for p in folder.iterdir())==names,"need exact six released media files")
    if expected_files is None:
        index=read(folder.parent/"index.json");matches=[i for i in index.get("items",[]) if i.get("id")==lid]
        require(len(matches)==1,"missing exact release manifest");expected_files=matches[0]["files"]
    require(set(expected_files)==names,"wrong upstream manifest inventory")
    for name in sorted(names):
        p=folder/name;entry=expected_files[name]
        require(p.is_file() and not p.is_symlink() and p.stat().st_size==entry["bytes"]
                and qa.sha256(p)==entry["sha256"],"upstream file identity differs: "+name)
    report=read(folder/(lid+".qa.json"))
    require(report.get("schema")==1 and report.get("id")==lid and report.get("passed") is True
            and report.get("checks",{}).get("completed_all_measurements") is True
            and all(x is True for x in report["checks"].values()) and set(report["checks"])>=WAV_CHECKS,
            "upstream measured QA incomplete")
    require(abs(float(report["media"]["original_seconds"])-source_seconds)<=1e-6,"original duration differs")
    for ext,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
        require(report["inputs"][key]["sha256"]==expected_files[lid+ext]["sha256"],"upstream QA input hash mismatch")
    require(report["contact_sheet"]["sha256"]==expected_files[lid+".contact.png"]["sha256"],"upstream contact hash mismatch")
    require(re.fullmatch(r"[0-9a-f]{64}",report["inputs"]["wav"]["sha256"]) is not None,"missing original WAV provenance")
    timing=read(folder/(lid+".timing.json"));captions=qa.read_srt(folder/(lid+".srt"))
    require(timing["id"]==lid and timing["sample_rate"]==RATE and len(captions)==len(timing["lines"]),"upstream clock identity differs")
    total=timing["total_samples"];require(type(total) is int and total>0,"invalid upstream duration")
    previous=0
    # Reconcile the supplied source lesson, not just an arbitrary caption-shaped input.
    split=lambda x:re.findall(r"[^。！？；!?;\n]+[。！？；!?;]*",x.strip())
    expected=[]
    for si,scene in enumerate(lesson["scenes"]):
        for bi,beat in enumerate(scene["beats"]):
            a,b=split(beat["say"]),split(beat.get("speech",beat["say"]))
            expected.extend((si,bi,c) for c in (a if len(a)==len(b) else [beat["say"]]))
    require(len(expected)==len(captions),"supplied lesson's original sentence count changed")
    for line,c,(si,bi,caption) in zip(timing["lines"],captions,expected):
        require((line["scene"],line["beat"],line["caption"])==(si,bi,caption),"wrong source lesson or changed narration")
        start,end,nxt=(line[k] for k in ("start_sample","end_sample","next_sample"))
        require(all(type(x) is int for x in (start,end,nxt)) and previous==start<end<=nxt<=total,
                "upstream nonmonotonic sample clock")
        require(c["caption"]==caption and abs(c["start_ms"]-1000*start/RATE)<=1.1
                and abs(c["end_ms"]-1000*end/RATE)<=1.1,"upstream subtitle differs from sample clock")
        previous=nxt
    require(previous==total,"clock does not cover original film")
    n,before,after=FIXES[lid];lines=timing["lines"]
    require(lines[n-2]["caption"]==before and lines[n-1]["caption"]==after
            and after.startswith("”") and lines[n-2]["scene"]==lines[n-1]["scene"]
            and lines[n-2]["beat"]==lines[n-1]["beat"],"closing quote exact preimage mismatch")
    require(not lines[n-1]["speech"].startswith("”"),"source utterance unexpectedly includes quote")
    return timing,report,expected_files
def corrected(timing):
    t=copy.deepcopy(timing);n,before,after=FIXES[t["id"]]
    t["lines"][n-2]["caption"]=before+"”";t["lines"][n-1]["caption"]=after[1:]
    return t
def stamp(sample):
    ms=round(sample*1000/RATE)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
def write_srt(path,timing):
    path.write_text("\n\n".join(f"{i}\n{stamp(c['start_sample'])} --> {stamp(c['end_sample'])}\n{c['caption']}"
        for i,c in enumerate(timing["lines"],1))+"\n",encoding="utf-8")
def probe(path):
    return json.loads(qa.command(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)]))
def audio_packets(path):
    data=json.loads(qa.command(["ffprobe","-v","error","-select_streams","a:0","-show_packets","-show_data_hash","sha256",
        "-show_entries","packet=pts,dts,duration,size,data_hash,side_data_list","-of","json",str(path)]))
    rows=data["packets"];require(bool(rows) and all(r.get("data_hash","").startswith("SHA256:") for r in rows),"missing packet hashes")
    raw=json.dumps(rows,sort_keys=True,separators=(",",":")).encode()
    return rows,hashlib.sha256(raw).hexdigest()
def decode_pcm(path):
    return qa.command(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),"-map","0:a:0",
        "-ac","1","-ar","48000","-f","f32le","pipe:1"],timeout=240)
def caption_patch(caption):
    # Render exactly the frozen original project's text styling, then convert to native YUV420.
    img=Image.new("RGB",(W,H),draw.NAVY);d=ImageDraw.Draw(img);size=29;lines=draw.wrap(d,caption,size,1098)
    while len(lines)>2 and size>17:size-=1;lines=draw.wrap(d,caption,size,1098)
    require(len(lines)<=2,"corrected caption overflow")
    for i,line in enumerate(lines):draw.txt(d,(88,608+(i-(len(lines)-1)/2)*(size+11)),line,size,"#FFFDF4")
    x0,y0,x1,y1=RECT;w,h=x1-x0,y1-y0
    data=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-f","rawvideo","-pixel_format","rgb24",
        "-video_size",f"{w}x{h}","-i","pipe:0","-frames:v","1","-pix_fmt","yuv420p","-f","rawvideo","pipe:1"],
        input=img.crop(RECT).tobytes())
    require(len(data)==w*h*3//2,"caption patch YUV size differs")
    return np.frombuffer(data,dtype=np.uint8)
def paste_patch(frame,patch):
    a=np.frombuffer(frame,dtype=np.uint8).copy();x0,y0,x1,y1=RECT;w=x1-x0;h=y1-y0
    a[:W*H].reshape(H,W)[y0:y1,x0:x1]=patch[:w*h].reshape(h,w)
    for i in range(2):
        dst=W*H+i*W*H//4;src=w*h+i*w*h//4
        a[dst:dst+W*H//4].reshape(H//2,W//2)[y0//2:y1//2,x0//2:x1//2]=patch[src:src+w*h//4].reshape(h//2,w//2)
    return a.tobytes()
def windows(timing):
    n,_,_=FIXES[timing["id"]];result=[]
    for index in (n-2,n-1):
        row=timing["lines"][index]
        begin=(row["start_sample"]*FPS+RATE-1)//RATE;end=(row["end_sample"]*FPS+RATE-1)//RATE
        require(begin<end,"caption frame window has no frames")
        result.append({"cue":index+1,"first_frame":begin,"last_frame_inclusive":end-1,
            "start_sample":row["start_sample"],"end_sample":row["end_sample"],"caption":row["caption"]})
    return result
def video_raw(path):
    return subprocess.Popen(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(path),"-map","0:v:0",
        "-pix_fmt","yuv420p","-f","rawvideo","pipe:1"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
def raw_hash(path):
    size=W*H*3//2;h=hashlib.sha256();count=0
    with video_raw(path) as p:
        for chunk in iter(lambda:p.stdout.read(size),b""):
            require(len(chunk)==size,"partial raw frame");h.update(chunk);count+=1
        require(p.wait()==0,"failed exact decoded frame scan")
    return count,h.hexdigest()
def faststart(path):
    size=path.stat().st_size;position=0;seen=[]
    with path.open("rb") as f:
        while position<size:
            f.seek(position);head=f.read(8);require(len(head)==8,"truncated MP4 top-level atom")
            length,kind=struct.unpack(">I4s",head);header=8
            if length==1:
                ext=f.read(8);require(len(ext)==8,"truncated extended atom")
                length=struct.unpack(">Q",ext)[0];header=16
            elif length==0:length=size-position
            require(header<=length<=size-position,"invalid MP4 atom size")
            seen.append(kind.decode("ascii",errors="replace"));position+=length
    require("moov" in seen and "mdat" in seen and seen.index("moov")<seen.index("mdat"),"MP4 is not faststart")
    return seen
def region_diff(left,right):
    # Return total and inside-caption YUV absolute/squared errors separately.
    np_left=np.frombuffer(left,dtype=np.uint8);np_right=np.frombuffer(right,dtype=np.uint8)
    diff=np_left.astype(np.int16)-np_right.astype(np.int16)
    absolute=np.abs(diff);squared=np.square(diff,dtype=np.int32)
    total_abs=int(absolute.sum(dtype=np.int64));total_sq=int(squared.sum(dtype=np.int64));inside_abs=inside_sq=inside_n=0
    x0,y0,x1,y1=RECT;n=W*H
    for offset,width,height,scale in ((0,W,H,1),(n,W//2,H//2,2),(n+n//4,W//2,H//2,2)):
        r=(slice(y0//scale,y1//scale),slice(x0//scale,x1//scale))
        ins_abs=absolute[offset:offset+width*height].reshape(height,width)[r]
        ins_sq=squared[offset:offset+width*height].reshape(height,width)[r]
        inside_abs+=int(ins_abs.sum(dtype=np.int64));inside_sq+=int(ins_sq.sum(dtype=np.int64));inside_n+=ins_abs.size
    return total_abs,total_sq,inside_abs,inside_sq,inside_n
def psnr(squared,samples):
    return 99.0 if squared==0 else 10*math.log10(255**2*samples/squared)
def compare_standard(source,dest,timing,span,patches,expected_hash):
    size=W*H*3//2;expected=hashlib.sha256();actual=hashlib.sha256();outside_abs=outside_sq=outside_n=0
    worst_psnr=99.0;worst_mae=0.;worst_psnr_frame=worst_mae_frame=0;counter=0;cue_stats={}
    with video_raw(source) as before,video_raw(dest) as after:
        while True:
            old=before.stdout.read(size);new=after.stdout.read(size)
            if not old and not new:break
            require(len(old)==len(new)==size,"repaired video frame counts differ")
            window=None;correct=old
            for w,p in zip(span,patches):
                if w["first_frame"]<=counter<=w["last_frame_inclusive"]:
                    window=w;correct=paste_patch(old,p);break
            expected.update(correct);actual.update(new)
            abs_all,sq_all,ab_in,sq_in,n_in=region_diff(old,new)
            abs_out,sq_out,n_out=(abs_all-ab_in,sq_all-sq_in,size-n_in) if window else (abs_all,sq_all,size)
            outside_abs+=abs_out;outside_sq+=sq_out;outside_n+=n_out
            f_psnr=psnr(sq_out,n_out);f_mae=abs_out/n_out
            if f_psnr<worst_psnr:worst_psnr=f_psnr;worst_psnr_frame=counter
            if f_mae>worst_mae:worst_mae=f_mae;worst_mae_frame=counter
            if window:
                _,_,a_correct,e_correct,n_correct=region_diff(correct,new)
                _,_,a_wrong,e_wrong,n_wrong=region_diff(correct,old)
                require(n_correct==n_wrong==n_in,"caption measurement scope differs")
                row=cue_stats.setdefault(window["cue"],{"frames":0,"samples":0,"corrected_abs":0,
                    "corrected_sse":0,"wrong_abs":0,"wrong_sse":0})
                row["frames"]+=1;row["samples"]+=n_correct;row["corrected_abs"]+=a_correct
                row["corrected_sse"]+=e_correct;row["wrong_abs"]+=a_wrong;row["wrong_sse"]+=e_wrong
            counter+=1
        require(before.wait()==after.wait()==0,"complete frame decode failed")
    require(expected.hexdigest()==expected_hash,"independent pre-encode expected frame hash differs")
    require(counter==math.ceil(timing["total_samples"]*FPS/RATE),"actual full frame count mismatch")
    aggregate={"samples":outside_n,"mae":outside_abs/outside_n,"psnr_db":psnr(outside_sq,outside_n),
        "worst_frame_psnr_db":worst_psnr,"worst_frame_psnr_index":worst_psnr_frame,
        "worst_frame_mae":worst_mae,"worst_frame_mae_index":worst_mae_frame}
    # Conventional high fidelity guard, never a claim of zero codec difference.
    require(aggregate["psnr_db"]>=40 and worst_psnr>=32 and aggregate["mae"]<=2 and worst_mae<=4,
            "standard encode introduced too much change outside intended rectangle")
    for cue,row in cue_stats.items():
        require(row["wrong_sse"]>0 and row["corrected_sse"]<row["wrong_sse"],
                "encoded corrected cue is not closer than original wrong caption")
        count=row["samples"]
        row.update({"corrected_mae":row["corrected_abs"]/count,"wrong_mae":row["wrong_abs"]/count,
            "corrected_psnr_db":psnr(row["corrected_sse"],count),"wrong_psnr_db":psnr(row["wrong_sse"],count),
            "corrected_closer_to_expected_than_original":True})
    require(set(cue_stats)=={w["cue"] for w in span},"not all corrected cue windows compared")
    return {"frames":counter,"new_decoded_yuv_sha256":actual.hexdigest(),"independent_expected_yuv_sha256":expected.hexdigest(),
        "non_target_yuv":aggregate,"target_cues":cue_stats,
        "interpretation":"Pre-encode changes restricted to caption rectangle; lossy High-profile re-encoding causes measured pixel error throughout."}
def reencode(source,dest,timing):
    size=W*H*3//2;span=windows(timing);patches=[caption_patch(w["caption"]) for w in span]
    total=math.ceil(timing["total_samples"]*FPS/RATE);old=hashlib.sha256();expected=hashlib.sha256()
    count=0;updated=0;frame_hashes=[]
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pixel_format","yuv420p",
        "-video_size",f"{W}x{H}","-framerate","24","-i","pipe:0","-i",str(source),
        "-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-crf","12","-profile:v","high",
        "-level:v","4.0","-threads","2","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",str(dest)]
    with video_raw(source) as dec,subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as enc:
        try:
            for frame in iter(lambda:dec.stdout.read(size),b""):
                require(len(frame)==size,"partial input frame");old.update(frame);new=frame
                for window,patch in zip(span,patches):
                    if window["first_frame"]<=count<=window["last_frame_inclusive"]:
                        new=paste_patch(frame,patch);updated+=1
                        if count==(window["first_frame"]+window["last_frame_inclusive"])//2:
                            frame_hashes.append({"frame":count,"cue":window["cue"],"before":hashlib.sha256(frame).hexdigest(),
                                "expected_after":hashlib.sha256(new).hexdigest()})
                        break
                expected.update(new);enc.stdin.write(new);count+=1
        finally:enc.stdin.close()
        error=enc.stderr.read()
        require(dec.wait()==0 and enc.wait()==0,"caption frame encode failed: "+error.decode(errors="replace")[-300:])
    require(count==total and updated==sum(w["last_frame_inclusive"]-w["first_frame"]+1 for w in span),"unexpected corrected frame count")
    require(dest.stat().st_size<95000000,"repaired film exceeds publication size bound")
    measured=compare_standard(source,dest,timing,span,patches,expected.hexdigest())
    return {"rect_luma_xyxy_exclusive":RECT,"frame_windows":span,"frames":count,"patched_frames":updated,
        "old_decoded_yuv_sha256":old.hexdigest(),"expected_pre_encode_yuv_sha256":expected.hexdigest(),
        "pre_encode_correction_is_rectangle_only":True,"lossy_video_reencoding":True,
        "comparison_frames":frame_hashes,"faststart_top_level_atoms":faststart(dest),**measured}
def contact_measure(video,timing,output):
    duration=timing["total_samples"]/RATE;chosen={}
    for cue in timing["lines"]:
        chosen.setdefault(cue["scene"],(cue["start_sample"]+cue["end_sample"])/(2*RATE))
    times=list(chosen.values())+[duration*v for v in (.1,.3,.5,.7,.9)]
    for w in windows(timing):times.append((w["first_frame"]+w["last_frame_inclusive"])/(2*FPS))
    times=sorted(set(round(min(max(0,x),max(0,duration-.08)),4) for x in times))[:16]
    images=[];metrics=[]
    for sec in times:
        data=qa.command(["ffmpeg","-nostdin","-v","error","-ss",str(sec),"-i",str(video),"-map","0:v:0",
            "-frames:v","1","-vf","scale=384:216","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
        require(len(data)==384*216*3,"missing decoded sample frame")
        im=Image.frombytes("RGB",(384,216),data);luma=np.asarray(im.convert("L"));images.append(im)
        metrics.append({"time_seconds":sec,"rgb_sha256":hashlib.sha256(data).hexdigest(),
                        "mean_luma":float(luma.mean()),"luma_standard_deviation":float(luma.std())})
    distinct=len({m["rgb_sha256"] for m in metrics})
    require(distinct>=2 and all(2<m["mean_luma"]<253 and m["luma_standard_deviation"]>3 for m in metrics),"bad actual visual samples")
    sheet=Image.new("RGB",(1152,240*math.ceil(len(images)/3)),"#F8F5EC");d=ImageDraw.Draw(sheet)
    font=ImageFont.truetype("DejaVuSans.ttf",13)
    for i,(im,m) in enumerate(zip(images,metrics)):
        x=i%3*384;y=i//3*240;sheet.paste(im,(x,y));d.text((x+8,y+219),f"decoded {m['time_seconds']:.2f}s",font=font,fill="#172E34")
    sheet.save(output)
    return {"method":"Actual decoded repaired MP4 samples, including corrected caption times","samples":metrics,
            "distinct_rgb_samples":distinct,"limitations":"Not human visual or speech-quality approval."}
def measured_report(source,dest,timing,old,original_seconds,patch,original_inputs):
    lid=timing["id"];video=dest/(lid+".mp4")
    p0,p1=probe(source/(lid+".mp4")),probe(video)
    v=next(x for x in p1["streams"] if x["codec_type"]=="video");a=next(x for x in p1["streams"] if x["codec_type"]=="audio")
    require(len(p1["streams"])==2 and v["codec_name"]=="h264" and v["width"]==W and v["height"]==H
            and v["pix_fmt"]=="yuv420p" and v["profile"]=="High" and int(v["level"])<=40
            and qa.fraction(v["avg_frame_rate"])==FPS
            and a["codec_name"]=="aac" and int(a["sample_rate"])==48000 and a["channels"]==1,"repaired output codec mismatch")
    old_packets,packet_hash0=audio_packets(source/(lid+".mp4"));new_packets,packet_hash1=audio_packets(video)
    require(old_packets==new_packets and packet_hash0==packet_hash1,"original AAC packet bytes/timestamps/side data differ")
    pcm0=decode_pcm(source/(lid+".mp4"));pcm1=decode_pcm(video)
    require(pcm0==pcm1,"original decoded PCM differs")
    audio=qa.measure_audio(np.frombuffer(pcm1,dtype="<f4"))
    duration=timing["total_samples"]/RATE;durations={"format":float(p1["format"]["duration"]),"video":float(v["duration"]),"audio":float(a["duration"])}
    require(all(abs(x-duration)<=.12 for x in durations.values()) and durations["format"]/original_seconds<=1.05
            and abs(len(pcm1)/4/48000-duration)<=.12 and audio["finite"] and audio["rms_dbfs"]>-45
            and audio["near_full_scale_fraction"]<.001,"decoded output audio/duration failed")
    new_srt=qa.read_srt(dest/(lid+".srt"));lines=timing["lines"]
    require(len(new_srt)==len(lines),"subtitle count differs")
    deltas=[abs(c[k]/1000-t[k2]/RATE) for c,t in zip(new_srt,lines) for k,k2 in
            (("start_ms","start_sample"),("end_ms","end_sample"))]
    require(max(deltas)<=.0011 and all(c["caption"]==t["caption"] for c,t in zip(new_srt,lines))
            and all(a["end_ms"]<=b["start_ms"] for a,b in zip(new_srt,new_srt[1:])),"repaired subtitle alignment failed")
    for key,value in original_inputs.items():
        require(qa.sha256(source/key)==value["sha256"],"source file changed during repair")
    contact=dest/(lid+".contact.png");visual=contact_measure(video,timing,contact)
    # The original WAV is absent, and these checks are strictly inherited.
    inherited={key:{"passed":old["checks"][key],"basis":"original synthesized WAV; not rerun",
        "original_qa_sha256":original_inputs[lid+".qa.json"]["sha256"]} for key in sorted(WAV_CHECKS)}
    newly={"inputs_are_regular_non_symlink_files":True,"timing_identity_and_clock":True,
        "original_narration_sample_boundaries_unchanged":True,"srt_cue_count":True,
        "srt_text_matches_segment_captions":True,"srt_boundaries_match_audio_clock":True,"srt_non_overlapping":True,
        "exactly_one_video_and_one_audio_stream":True,"video_format":True,"audio_format":True,
        "container_and_stream_durations_match_source":True,"not_longer_than_105_percent_of_original":True,
        "complete_media_decode":True,"actual_decoded_frame_count_matches_clock":True,
        "decoded_audio_is_finite_and_non_silent":True,"decoded_audio_not_obviously_clipped":True,
        "decoded_audio_duration_matches":True,"all_original_aac_packets_exact":True,"decoded_pcm_exact":True,
        "pre_encode_caption_rectangle_only":True,"non_target_codec_error_measured_and_bounded":True,
        "corrected_cues_closer_to_expected":True,"standard_high_profile_level_and_faststart":True,"actual_decoded_picture_changes":True,"sampled_frames_not_blank":True,
        "original_input_hashes_unchanged":True,"completed_all_measurements":True}
    files={"video":video,"srt":dest/(lid+".srt"),"timing":dest/(lid+".timing.json")}
    inputs={k:{"name":p.name,"bytes":p.stat().st_size,"sha256":qa.sha256(p)} for k,p in files.items()}
    inputs["wav"]={**old["inputs"]["wav"],"measurement_origin":"original QA only; source WAV unavailable"}
    warnings=old.get("warnings",[])+[{"kind":"standard_high_profile_caption_reencode","profile":v.get("profile"),
        "note":"Standard H.264 High/yuv420p level 4.0; video recompression is lossy. Non-target pixel error measured, not zero. AAC is copied exactly."}]
    return {"schema":1,"id":lid,"checks":newly,"passed":True,"warnings":warnings,
        "unverified":old.get("unverified",[])+["Original synthesized WAV absent: its explicit source-only measurements are inherited, not repeated.",
            "No new human listening or delivery-device playback test."],
        "inputs":inputs,"inherited_original_qa":{"sha256":original_inputs[lid+".qa.json"]["sha256"],
            "checks":inherited,"source_audio":old["source_audio"],"utterance_measurements":old["utterance_measurements"],
            "timing":old["timing"]},
        "timing":old["timing"],"subtitles":{"cues":len(lines),"max_boundary_delta_ms":max(deltas)*1000},
        "media":{"container":p1["format"]["format_name"],"video_codec":"h264","width":W,"height":H,"pixel_format":"yuv420p",
            "video_profile":v.get("profile"),"video_level":v.get("level"),"fps":FPS,"audio_codec":"aac","audio_rate":48000,"audio_channels":1,
            "durations_seconds":durations,"original_seconds":original_seconds,"duration_ratio":durations["format"]/original_seconds,
            "allowed_clock_tolerance_seconds":.12},"decode":{"frames":patch["frames"],"finished":True},"decoded_audio":audio,
        "visual_samples":visual,"contact_sheet":{"name":contact.name,"sha256":qa.sha256(contact)},
        "caption_only":{**patch,"audio_packet_count":len(new_packets),"audio_packet_signature_sha256":packet_hash1,
            "decoded_audio_f32le_sha256":hashlib.sha256(pcm1).hexdigest(),"decoded_audio_f32le_bytes":len(pcm1),
            "packet_copy_verified":True,"full_pcm_copy_verified":True,"upstream_files":original_inputs}}
def repair(input_media_dir,dest_dir,lesson,original_seconds,expected_files=None):
    source=Path(input_media_dir).resolve(strict=True);dest=Path(dest_dir)
    require(not dest.exists(),"caption repair destination must be fresh")
    original,old,inputs=checked_input(source,lesson,original_seconds,expected_files);fixed=corrected(original);lid=lesson["id"]
    # Only the two caption strings may change. All speech/diagram/clock metadata stays exact.
    reverse=copy.deepcopy(fixed);n,before,after=FIXES[lid];reverse["lines"][n-2]["caption"]=before;reverse["lines"][n-1]["caption"]=after
    require(reverse==original,"non-caption timing changed")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="caption-only-",dir=dest.parent) as work:
        ready=Path(work)/"ready";ready.mkdir()
        dump(ready/(lid+".timing.json"),fixed);write_srt(ready/(lid+".srt"),fixed)
        shutil.copyfile(source/(lid+"-poster.png"),ready/(lid+"-poster.png"))
        # The frozen production poster is from scene 1; all four corrected scenes are 0 or 2.
        require(fixed["lines"][n-1]["scene"]!=1,"repair unexpectedly intersects poster scene")
        patch=reencode(source/(lid+".mp4"),ready/(lid+".mp4"),fixed)
        report=measured_report(source,ready,fixed,old,original_seconds,patch,inputs)
        dump(ready/(lid+".qa.json"),report)
        require(set(p.name for p in ready.iterdir())=={lid+s for s in SUFFIXES},"unexpected delivered files")
        os.replace(ready,dest)
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--input",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--lessons",type=Path,required=True);p.add_argument("--id",required=True);p.add_argument("--source-seconds",type=float,required=True)
    a=p.parse_args();lessons=read(a.lessons);lesson=next(l for l in lessons if l["id"]==a.id)
    result=repair(a.input,a.out,lesson,a.source_seconds)
    print(json.dumps({"id":a.id,"caption_only":True,"passed_new_measured_checks":result["passed"],
        "inherited_source_WAV_checks":len(result["inherited_original_qa"]["checks"]),
        "frames":result["decode"]["frames"],"aac_packets":result["caption_only"]["audio_packet_count"],
        "aac_packet_and_pcm_exact":True,"human_listened":False},ensure_ascii=False))
if __name__=="__main__":main()
