#!/usr/bin/env python3
"""Finish the edition from the exact visual-release SHA. Re-encode only verified defects."""
from __future__ import annotations
import argparse, collections, copy, hashlib, json, os, re, shutil, subprocess, sys, wave
from pathlib import Path
import batch_render as base
import repair_render as verified
require=base.require
PRIOR_SOURCE="8fa993c8c7872fa141e62c6b463f32025addd681"
FIRST_RELEASE="67dca77da4ebabd56975acae276bbfc30e6a28ee"
FIRST_SOURCE="b410b9ce02c8c9cbe4a1c61708f10bbbdff89605"
REQUEST="course/finish-request.json"
PHONES="course/pronunciation-decisions.json"
QUOTES="course/caption-decisions.json"
WORDING="course/phrasing-decisions.json"
WORD_ID="ch06-02-add-redis"
OLD_WORD="别把剩余库存跟名字捆成一包。"
NEW_WORD="商品名和剩余库存要分开存。"
EDITS={"ch02-11-decision-tree":[2,0,12,"这个团购系统没拆服务，照样可以在下单之后发事件，让通知和积分分别接。","这个团购系统没拆服务，照样可以在下单后发个事件，让通知稍后再办。"],"ch06-02-add-redis":[2,0,12,"别把剩余库存跟名字捆成一包。","商品名和剩余库存要分开存。"]}

KINDS=("new_speech_and_picture","corrected_caption_same_audio","unchanged_six_files")
TOOLS=("draw.py","voice.py","route_draw.py","check_render.py","batch_render.py","repair_render.py")
def instructions(root):
    s=base.source_identity();request=base.read_json(root/REQUEST)
    require(set(request)=={"schema","edition","prior_source","prior_release","total","fps","speaker"}
            and request["schema"]==1 and request["edition"]=="spoken-v2" and request["prior_source"]==PRIOR_SOURCE
            and re.fullmatch(r"[0-9a-f]{40}",request["prior_release"]) and request["total"]==42
            and request["fps"]==24 and request["speaker"]==14 and s!=PRIOR_SOURCE,"invalid final render request")
    return s,request
def emit(target,**data):
    if target:
        with target.open("a",encoding="utf-8") as f:
            for k,v in data.items():f.write(k+"="+(v if isinstance(v,str) else json.dumps(v,separators=(",",":")))+"\n")
def group(data,key):
    groups=collections.defaultdict(list)
    for item in data:groups[item[key]].append(item)
    return dict(groups)
def corrected(lines,requests):
    out=copy.deepcopy(lines)
    for rule in requests:
        i=rule["index"]-1;c=rule["closer"]
        require(0<i<len(out) and c=="”" and out[i-1]["caption"]==rule["previous"]
                and out[i]["caption"]==rule["current"] and rule["current"].startswith(c)
                and rule["previous"].endswith(("。","？","！")),"caption correction preimage differs")
        out[i-1]["caption"]+=c;out[i]["caption"]=out[i]["caption"][1:]
    require(all(not v["caption"].startswith(tuple("”’）』」】》")) for v in out),"orphan closing punctuation remains")
    require("".join(x["caption"] for x in out)=="".join(x["caption"] for x in lines),"caption content was lost")
    return out
def smooth(lines,lid):
    lines=copy.deepcopy(lines)
    if lid in EDITS:
        si,bi,n,old,new=EDITS[lid];v=lines[n-1]
        require(v["scene"]==si and v["beat"]==bi and v["speech"]==v["caption"]==old,
                "editorial clarification no longer matches the original cue")
        v["speech"]=v["caption"]=new
    return lines
def verify(root,old,all_files=False):
    source,r= instructions(root)
    verified.exact_checkout(old,r["prior_release"])
    for script in TOOLS:
        require(verified.regular(root,"tools/"+script).read_bytes()==verified.regular(old,"tools/"+script).read_bytes(),
                "frozen renderer differs: "+script)
    lessons,seconds=base.load_course(root);old_lessons,old_seconds=base.load_course(old)
    ed=base.read_json(root/WORDING)
    require(len(ed)==len(EDITS) and {q["id"]:[q["scene"],q["beat"],q["cue"],q["previous"],q["revised"]] for q in ed}==EDITS,
            "editorial clarifications do not match the reviewed input")
    permitted=copy.deepcopy(old_lessons)
    for lid,(si,bi,n,before,after) in EDITS.items():
        l=next(y for y in permitted if y["id"]==lid);beat=l["scenes"][si]["beats"][bi]
        require(beat["say"].count(before)==1 and before in beat["say"] and "speech" not in beat,"original wording changed")
        beat["say"]=beat["say"].replace(before,after,1)
    require(lessons==permitted and seconds==old_seconds,"lesson content/diagram/duration changed outside reviewed editorial clarifications")
    prev=base.read_json(old/"videos/index.json")
    require(prev.get("render_source")==PRIOR_SOURCE and prev.get("incremental_visual_repair") is True
            and prev.get("delivery_counts")=={"regenerated":31,"reused":11}
            and prev.get("baseline")=={"render_source":FIRST_SOURCE,"release_commit":FIRST_RELEASE}
            and prev.get("all_measured_checks_passed") is True and prev.get("human_listening_verified") is False
            and prev.get("model")=={"id":base.MODEL,"sha256":base.MODEL_SHA256,"speaker":14}
            and [i.get("id") for i in prev["items"]]==base.IDS,"incorrect previous 42-film release")
    prev={v["id"]:v for v in prev["items"]}
    report=base.read_json(root/PHONES);quotes=base.read_json(root/QUOTES)
    require(report.get("schema")==1 and report.get("frozen_model_sha256")==base.MODEL_SHA256
            and report.get("reviewed_original_utterances")==973 and report.get("human_listened") is False
            and len(report.get("items",[]))==report["word_positions"] and report["word_positions"]>0,"no complete frontend verdict")
    evidence=base.read_json(root/"course/phoneme-comparison.json")
    require(base.digest(root/"course/phoneme-comparison.json")=="85367f7f6eaf38e597fd6d17438e67a52febb863690ca462ab98c0718526181f"
            and evidence["exact_old_new_delta_match"] is True and evidence["unplanned_phone_differences"]==[]
            and evidence["total_cues"]==973 and evidence["planned_fixes"]==report["word_positions"]
            and evidence["actual_changed_cues"]==report["changed_utterances"] and evidence["untouched_cues"]==report["unchanged_utterances"],
            "fixed frontend evidence changed")
    patches=report["overrides"];require(isinstance(patches,dict) and 0<len(patches)<=200,"no bounded patch set")
    require(all(isinstance(w,str) and 2<=len(w)<=16 and isinstance(ph,str) and 1<len(ph)<150 and "\n" not in ph
                for w,ph in patches.items()),"not a context-level lexicon")
    require({x["proposed_word"] for x in report["items"]}==set(patches),"every added word must have evidence")
    require(0<len(quotes)<=30 and all(set(q)=={"id","index","previous","current","closer"} for q in quotes),"invalid punctuation evidence")
    dic=group(report["items"],"id");marks=group(quotes,"id")
    for lid in EDITS:dic.setdefault(lid,[])
    require((set(dic)|set(marks))<=set(base.IDS),"unknown corrected lesson id")
    require(len(set((q["id"],q["index"]) for q in quotes))==len(quotes),"duplicate subtitle correction")
    for lid in base.IDS:
        item=prev[lid]
        require(item["delivery_classification"] in ("regenerated","reused") and item["media_render_source"] in (FIRST_SOURCE,PRIOR_SOURCE)
                and item["qa_measurement_source"]==item["media_render_source"],"previous provenance differs")
        if all_files:verified.baseline_files(old,item,seconds[lid])
        tm=base.read_json(old/"videos"/lid/(lid+".timing.json"));lines=tm["lines"]
        require(tm["model"]==base.MODEL and tm["speaker"]==14 and tm["sample_rate"]==24000,"previous voice differs")
        corrected(smooth(lines,lid),marks.get(lid,[]))
        for fix in dic.get(lid,[]):
            i=fix["cue"]-1;w=fix["proposed_word"]
            require(0<=i<len(lines) and lines[i]["speech"]==fix["speech"]
                    and w in fix["speech"] and patches[w]==fix["proposed_phones"]
                    and fix["old_phones"]!=fix["new_phones"],"published speech/lexicon evidence differs: "+lid+" / "+str(i+1))
    return source,r,lessons,seconds,prev,report,dic,marks
def kind(lid,speech,punctuation):
    return KINDS[0] if lid in speech else KINDS[1] if lid in punctuation else KINDS[2]
def plan(root,old,output):
    source,r,lessons,_,_,rep,sp,pu=verify(root,old,True)
    classes={l["id"]:kind(l["id"],sp,pu) for l in lessons}
    matrix={"include":[]}
    for j in range(7):
        group0=tuple(classes[l["id"]] for l in lessons[j*6:(j+1)*6])
        # any caption-only runner also needs Pillow/FFmpeg; the speech model is only needed for actual speech changes.
        matrix["include"].append({"batch":f"{j:02}","redraw":"true" if any(k!=KINDS[2] for k in group0) else "false",
                                  "respeak":"true" if KINDS[0] in group0 else "false"})
    emit(output,matrix=matrix)
    print(json.dumps({"source":source,"upstream_release":r["prior_release"],"verified_upstream_media":252,
        "classes":dict(collections.Counter(classes.values())),"targeted_word_positions":rep["word_positions"],
        "targeted_subtitle_boundaries":sum(map(len,pu.values())),"human_listened":False},sort_keys=True))
def new_speech(root,oldfolder,dest,workspace,lesson,seconds,tts,marks,fixes):
    import voice
    from route_draw import render
    lid=lesson["id"];folder=workspace/lid
    voice.narrate(lesson,tts,folder,14,workspace/"voice-cache")
    tm=base.read_json(folder/"timing.json");before=base.read_json(oldfolder/(lid+".timing.json"))
    projected=smooth(before["lines"],lid)
    require([c["speech"] for c in projected]==[c["speech"] for c in tm["lines"]]
            and [c["caption"] for c in projected]==[c["caption"] for c in tm["lines"]],
            "new source changed lesson wording/cue count")
    tm["lines"]=corrected(tm["lines"],marks)
    base.write_json(folder/"timing.json",tm)
    (folder/(lid+".srt")).write_text("\n\n".join(f'{n}\n{voice.stamp(c["start_sample"]/24000)} --> {voice.stamp(c["end_sample"]/24000)}\n{c["caption"]}' for n,c in enumerate(tm["lines"],1))+"\n",encoding="utf-8")
    render(lesson,folder,24,False);render(lesson,folder,24,True)
    subprocess.run([sys.executable,str(root/"tools/check_render.py"),"--out",str(folder),"--id",lid,
                    "--source-seconds",str(seconds)],cwd=root,check=True)
    qa=base.checked_qa(folder/(lid+".qa.json"),lid,seconds)
    qa["pronunciation_revision"]={"whole_lesson_re_synthesized":True,"same_pinned_model_and_voice":True,
        "specific_word_positions":len(fixes),"source_cues":sorted(set(f["cue"] for f in fixes)),
        "corrected_quote_boundaries":len(marks),"human_listening_verified":False,
        "method":"Contextual phoneme revisions verified in the fixed model frontend. PCM and cue boundaries measured after synthesis."}
    # Check the actual regenerated raw PCM before export and the decoded target
    # samples in both encoded films. Signal differences alone do not prove pronunciation.
    import numpy as np
    def decoded(mp4):
        return subprocess.check_output(["ffmpeg","-v","error","-nostdin","-xerror","-i",str(mp4),"-map","0:a:0",
            "-ac","1","-ar","24000","-f","s16le","pipe:1"],stdin=subprocess.DEVNULL,timeout=120)
    def piece(buffer,cue):
        start=cue["start_sample"];end=cue["end_sample"];part=buffer[start*2:end*2]
        require(len(part)==(end-start)*2 and len(part)>=7200,"targeted waveform is missing")
        x=np.frombuffer(part,dtype="<i2").astype(np.float64)/32768
        rms=float(np.sqrt(np.mean(x*x)));require(.002<rms<.8,"targeted waveform has no plausible active audio")
        return {"samples":end-start,"sha256":hashlib.sha256(part).hexdigest(),"rms":round(rms,7)}
    oldsignal=decoded(oldfolder/(lid+".mp4"));newsignal=decoded(folder/(lid+".mp4"))
    with wave.open(str(folder/"speech.wav"),"rb") as wav:
        require((wav.getframerate(),wav.getnchannels(),wav.getsampwidth())==(24000,1,2),"invalid target synthesis PCM")
        raw=wav.readframes(wav.getnframes())
    signals=[]
    for nn in sorted({f["cue"] for f in fixes}|({EDITS[lid][2]} if lid in EDITS else set())):
        oc=before["lines"][nn-1];nc=tm["lines"][nn-1]
        early=piece(oldsignal,oc);late=piece(newsignal,nc);generated=piece(raw,nc)
        require(early["sha256"]!=late["sha256"],"target audio not regenerated")
        signals.append({"cue":nn,"old_bounds":[oc["start_sample"],oc["end_sample"]],"new_bounds":[nc["start_sample"],nc["end_sample"]],
                        "original_decoded_24khz":early,"revised_decoded_24khz":late,"revised_raw_synthesis_24khz":generated,
                        "reviewed_phrases":[f["proposed_word"] for f in fixes if f["cue"]==nn],
                        "editorial_clarification":bool(lid in EDITS and nn==EDITS[lid][2])})
    qa["pronunciation_revision"]["actual_target_cue_signals"]=signals
    qa["pronunciation_revision"]["evidence_limit"]="These hashes prove real signals, not audible quality. Pronunciation evidence is the separate exact model frontend replay."
    base.write_json(folder/(lid+".qa.json"),qa)
    dest.mkdir();shutil.copyfile(folder/"timing.json",dest/(lid+".timing.json"))
    for n in base.public_names(lid):
        if n!=lid+".timing.json":shutil.copyfile(folder/n,dest/n)
def render_batch(root,old,batch,model_dir,work,dist):
    source,r,lessons,seconds,old_index,report,speech,punc=verify(root,old)
    require(re.fullmatch("0[0-6]",batch) and not work.exists() and not dist.exists(),"new batch destinations required")
    work.mkdir(parents=True);dist.mkdir(parents=True);sub=lessons[int(batch)*6:(int(batch)+1)*6];tts=None
    if any(ls["id"] in speech for ls in sub):
        import voice
        # Reviewed across the complete fixed course. No generic single-character overrides.
        if not set(voice.OVERRIDES).isdisjoint(report["overrides"]):raise ValueError("would overwrite an established course override")
        voice.OVERRIDES.update(report["overrides"])
        tts=voice.make_tts(model_dir,2)
    entries=[]
    for l in sub:
        lid=l["id"];item=old_index[lid];original=verified.baseline_files(old,item,seconds[lid])
        k=kind(lid,speech,punc);dest=dist/lid
        print(json.dumps({"id":lid,"phase":k},ensure_ascii=False),flush=True)
        if k==KINDS[0]:
            new_speech(root,original,dest,work,l,seconds[lid],tts,punc.get(lid,[]),speech[lid])
        elif k==KINDS[1]:
            from caption_finish import repair as caption_only
            caption_only(original,dest,l,seconds[lid],item["files"])
        else:
            dest.mkdir()
            for n in base.public_names(lid):shutil.copyfile(original/n,dest/n)
        qa=base.checked_qa(dest/(lid+".qa.json"),lid,seconds[lid])
        measured={n:{"sha256":base.digest(dest/n),"bytes":(dest/n).stat().st_size} for n in base.public_names(lid)}
        for suffix,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
            require(measured[lid+suffix]["sha256"]==qa["inputs"][key]["sha256"],lid+" QA input digest diverges")
        require(measured[lid+".contact.png"]["sha256"]==qa["contact_sheet"]["sha256"],"wrong final contact")
        orig=base.read_json(original/(lid+".timing.json"));now=base.read_json(dest/(lid+".timing.json"))
        want=corrected(smooth(orig["lines"],lid),punc.get(lid,[]))
        require([c["caption"] for c in want]==[c["caption"] for c in now["lines"]]
                and [c["speech"] for c in want]==[c["speech"] for c in now["lines"]],"wrong finished subtitle or wording")
        if k!=KINDS[0]:require([(c["start_sample"],c["end_sample"],c["next_sample"]) for c in orig["lines"]]==[(c["start_sample"],c["end_sample"],c["next_sample"]) for c in now["lines"]],"untouched speech clock changed")
        if k==KINDS[2]:require(measured==item["files"],"carried output bytes differ from upstream")
        else:require(measured[lid+".mp4"]!=item["files"][lid+".mp4"],"corrected film did not change")
        entries.append(dict(id=lid,source=source,measured_qa_passed=True,duration_seconds=qa["media"]["durations_seconds"]["format"],
            correction_class=k,upstream_release=r["prior_release"],previous_media_source=item["media_render_source"],
            media_render_source=item["media_render_source"] if k==KINDS[2] else source,
            qa_measurement_source=item["qa_measurement_source"] if k==KINDS[2] else source,
            audio_origin=source if k==KINDS[0] else item["media_render_source"],files=measured))
    base.write_json(dist/("batch-"+batch+".json"),dict(schema=1,batch=batch,source=source,ids=[l["id"] for l in sub],
          model_sha256=base.MODEL_SHA256,records=entries))
def assemble(root,old,artifacts,bundle):
    source,r,lessons,seconds,old_index,report,speech,punc=verify(root,old,True)
    import resume_identity as origins
    request=origins.selection(root);runid=int(os.environ["GITHUB_RUN_ID"])
    rec={}
    for n in range(7):
        for row in base.read_json(artifacts/f"batch-{n:02}.json")["records"]:rec[row["id"]]=row
    base.assemble(root,artifacts,bundle)
    index=base.read_json(bundle/"videos/index.json");counts=collections.Counter()
    first=0
    for item in index["items"]:
        lid=item["id"];row=rec[lid];prev=old_index[lid];k=kind(lid,speech,punc);counts[k]+=1
        require(row["correction_class"]==k and row["upstream_release"]==r["prior_release"]
                and row["previous_media_source"]==prev["media_render_source"] and item["files"]==row["files"],
                "incorrect final per-film provenance")
        producer,producer_run=origins.identity(root,lid,source,runid)
        if request is not None:
            require(row.get("actual_producer_source")==producer and row.get("actual_producer_run")==producer_run
                    and re.fullmatch(r"[0-9a-f]{64}",row.get("original_batch_manifest_sha256","")),
                    "false original run/source/batch receipt")
            for key in ("actual_producer_source","actual_producer_run","original_batch_manifest_sha256"):item[key]=row[key]
        require(row["media_render_source"]==(prev["media_render_source"] if k==KINDS[2] else producer)
                and row["qa_measurement_source"]==(prev["qa_measurement_source"] if k==KINDS[2] else producer)
                and row["audio_origin"]==(producer if k==KINDS[0] else prev["media_render_source"]),
                "invalid inherited or generated film/voice/QA origin")
        if k==KINDS[2]:require(item["files"]==prev["files"],lid+" inherited set was modified")
        else:require(item["files"][lid+".mp4"]!=prev["files"][lid+".mp4"],lid+" new movie unchanged")
        item.update({k0:row[k0] for k0 in ("correction_class","upstream_release","previous_media_source","media_render_source","qa_measurement_source","audio_origin")})
        if item["media_render_source"]==FIRST_SOURCE:first+=1
    index.update({"final_mandarin_caption_revision":True,"previous_visual_release":{"commit":r["prior_release"],"source":PRIOR_SOURCE},
        "first_release":{"commit":FIRST_RELEASE,"source":FIRST_SOURCE},"final_delivery_counts":{k:counts[k] for k in KINDS},
        "unchanged_since_first_release":first,"targeted_word_positions":report["word_positions"],
        "targeted_caption_boundaries":sum(map(len,punc.values())),"editorial_clarifications":[{"id":lid,"cue":rule[2],"new":rule[4]} for lid,rule in EDITS.items()],
        "original_utterances_screened":973})
    if request is not None:
        index["production_sources"]={"assembly_commit":source,"assembly_run":runid,
            "preserved_successful_batches":{"source":request["prior_source"],"run":request["prior_run"],"batches":request["reuse_batches"]},
            "completed_missing_batches":{"source":source,"run":runid,"batches":request["regenerate_batches"]},
            "original_public_inputs_unchanged":True}
    index["review_limits"]+=["Source and final phonemes can be inspected in the fixed synthesizer. ASR/phonemes are not human listening.",
        "All carried films keep their six upstream SHA-256 values; subtitle-only corrections reuse the encoded AAC without re-synthesis."]
    base.write_json(bundle/"videos/index.json",index)
    total=sum(float(i["seconds"]) for i in index["items"]);prior_total=sum(seconds.values())
    lines=["# 架构怎么选：普通话精讲第二版","","看一笔订单怎么走、哪一步会出错，才能判断东西该不该拆。42个短课，原来的案例和动手代码都保留。",
        "",f"新版连看 **{round(total/60)} 分钟**（原版约 {round(prior_total/60)} 分钟）。每集有可下载的视频、字幕和图文。",
        "先试一集：[老 ERP 为什么不能直接读 JSON？](videos/ch02-05-soa-esb/ch02-05-soa-esb.mp4) · [消息发出后，通知和积分谁等谁？](videos/ch02-07-event-driven/ch02-07-event-driven.mp4)",
        "","## 42 课","","| 课号 | 视频 | 时长 | 配套 |","| --- | --- | --- | --- |"]
    for i in index["items"]:
        lid=i["id"];p=lid.split("-",2);no=str(int(p[0][2:]))+("."+str(int(p[1])) if p[1].isdigit() else "")
        lines.append(f'| {no} | [{i["title"]}]({i["video"]}) | {base.minutes(i["seconds"])} | [图文]({i["notes"]}) · [字幕]({i["subtitles"]}) |')
    lines+=["","## 是怎么做的","",
        "先改成能讲出口的短句，再把字和箭头贴到真实声音的时间线上。用表格的“行”、重新选择的“重”，都得按照句子里的意思读。",
        f"末轮修了 {report['word_positions']} 处有实际音素证据的词位，以及 {sum(map(len,punc.values()))} 处挪错位置的闭引号；旁白需要改变的 {counts[KINDS[0]]} 集重新合成、按实测采样点画图和排字幕。只改字幕的 {counts[KINDS[1]]} 集保留原 AAC，另外 {counts[KINDS[2]]} 集与上一轮的六份文件逐字节相同。",
        "2.11 的事件示意一拍只亮通知，因此旁白只讲让通知稍后再办；查询侧留到下一拍解释。",
        "6.2 还把一句容易被识别成相反意思的话改成了正面说法：“商品名和剩余库存要分开存。”画里的字、外挂字幕和声音一同修改。",
        "Kokoro v1.1 中文合成，没有克隆个人声音，不加背景音乐。机器核对了实际发音输入、字幕时间与音画解码；这不等于真人逐句听审，也不声称每个字都不可能念错。",
        "手机横屏看字段和箭头更清楚。GitHub 内不能播放时，点 **Download raw file**。","",
        "[完整文件清单及 SHA-256](videos/index.json) · [逐课原版案例与代码](COURSE.md) · [发音修订依据](course/pronunciation-decisions.json) · [分镜修改说明](course/visual-changes.json) · [制作方式](PRODUCTION.md)",
        f"本合集的实际整合源：{source}。原始课程固定在 [ProjectArchitectureTutorial](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/{base.SOURCE_COMMIT})，未改动。",""]
    if request is not None:
        lines+=["","### 为什么有两次生产记录","",
            "首轮有一个旧字幕输入测试用了新稿，严格比对正确地停下了。这里保留该次真正成功的批次，只补当时没完成的批次。"
            "成功批次的六件媒体和逐句识别记录原样保留；新的整合记录没有把它们说成本轮重新编码。",
            f"逐课实际 producer、原始运行和输入摘要均在 [完整清单](videos/index.json)。",""]
    (bundle/"README.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps({"source":source,"completed_films":42,"verified_media":252,"counts":dict(counts),"seconds":total,"human_listened":False}))
def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest="action",required=True)
    d=sub.add_parser("describe");d.add_argument("--github-output",type=Path)
    for act in ("plan","render","assemble"):
        q=sub.add_parser(act);q.add_argument("--baseline-release-dir",type=Path,required=True)
        if act=="plan":q.add_argument("--github-output",type=Path)
        elif act=="render":
            q.add_argument("--batch",required=True);q.add_argument("--model",type=Path);q.add_argument("--work",type=Path,required=True);q.add_argument("--dist",type=Path,required=True)
        else:q.add_argument("--artifacts",type=Path,required=True);q.add_argument("--bundle",type=Path,required=True)
    a=ap.parse_args();root=Path.cwd().resolve(strict=True)
    if a.action=="describe":
        s,r=instructions(root);emit(a.github_output,source=s,baseline_release=r["prior_release"]);return
    old=a.baseline_release_dir.resolve(strict=True)
    if a.action=="plan":plan(root,old,a.github_output)
    elif a.action=="render":render_batch(root,old,a.batch,a.model,a.work,a.dist)
    else:assemble(root,old,a.artifacts,a.bundle)
if __name__=="__main__":main()
