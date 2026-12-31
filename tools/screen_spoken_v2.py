#!/usr/bin/env python3
"""Read-only independent ASR screening. Completion never means human listening."""
from __future__ import annotations
import argparse, difflib, hashlib, json, os, re, subprocess, tarfile, unicodedata, urllib.request
from pathlib import Path, PurePosixPath

REPO="tempforAI/ProjectArchitectureTutorial2"
MODEL="sherpa-onnx-paraformer-zh-small-2024-03-09"
MODEL_URL="https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"+MODEL+".tar.bz2"
MODEL_SHA="da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450"
REQUEST="course/audio-review-request.json"
WORKFLOW=".github/workflows/screen-spoken-v2.yml"
SCRIPT="tools/screen_spoken_v2.py"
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
LIMITS=[
"ASR screening, not human listening or acceptance.",
"Homophones, tones, English names and spoken numbers can produce false alarms.",
"A matching transcript does not establish correct tones, delivery or naturalness.",
"No report may be described as a human listening pass."]
POLYPHONES={"重试":"chong2 shi4","重发":"chong2 fa1","重放":"chong2 fang4",
"重复":"chong2 fu4","权重":"quan2 zhong4","行号":"hang2 hao4","订单行":"ding4 dan1 hang2",
"一行":"yi4 hang2","运行":"yun4 xing2","应付金额":"ying1 fu4 jin1 e2","处理":"chu3 li3",
"存储":"cun2 chu3","角色":"jue2 se4","得先":"dei3 xian1","得看":"dei3 kan4",
"长大":"zhang3 da4","长短":"chang2 duan3","调度":"diao4 du4","调试":"tiao2 shi4"}
def require(ok,message):
    if not ok: raise ValueError(message)
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1048576),b""): h.update(block)
    return h.hexdigest()
def read_json(path):
    require(path.is_file() and not path.is_symlink(),"not a regular JSON file: "+str(path))
    return json.loads(path.read_text(encoding="utf-8"))
def write_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def regular(root,rel):
    p=PurePosixPath(rel)
    require(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in rel,"unsafe path")
    require(all(not root.joinpath(*p.parts[:i]).is_symlink() for i in range(1,len(p.parts)+1)),"symlink input")
    result=root.joinpath(*p.parts);require(result.is_file(),"missing input: "+rel)
    return result
def identity(root):
    require(os.environ.get("GITHUB_REPOSITORY")==REPO,"not the authorized repository")
    head=os.environ.get("GITHUB_SHA","")
    require(re.fullmatch(r"[0-9a-f]{40}",head) and git(root,"rev-parse","HEAD")==head,"wrong checkout")
    req=read_json(root/REQUEST)
    keys={"schema","edition","total","batch_size","release_ref","release_commit","render_source"}
    require(set(req)==keys and req["schema"]==1 and req["edition"]=="spoken-v2"
            and req["total"]==42 and req["batch_size"]==6,"unexpected request")
    source,release=req["render_source"],req["release_commit"]
    require(isinstance(source,str) and re.fullmatch(r"[0-9a-f]{40}",source),"invalid render source")
    require(isinstance(release,str) and re.fullmatch(r"[0-9a-f]{40}",release),"invalid release commit")
    require(req["release_ref"]=="release/spoken-v2-"+source[:10],"wrong release ref")
    require(os.environ.get("GITHUB_REF")=="refs/heads/qa/spoken-v2-"+source[:10],"wrong QA branch")
    require(git(root,"show","-s","--format=%P","HEAD")==release,"release must be the sole QA parent")
    changed=set(git(root,"diff","--name-only",release,head).splitlines())
    require(changed=={REQUEST,WORKFLOW,SCRIPT},"QA commit changed released inputs")
    published=json.loads(git(root,"show",release+":videos/index.json"))
    index=read_json(root/"videos/index.json")
    require(index==published and index.get("schema")==1 and index.get("edition")=="spoken-v2"
            and index.get("lessons")==42 and index.get("render_source")==source
            and index.get("all_measured_checks_passed") is True
            and index.get("human_listening_verified") is False,"release identity mismatch")
    require([x.get("id") for x in index.get("items",[])]==IDS,"need exactly 42 original lessons")
    return req,index
def verify_item(root,item):
    lid=item["id"]
    require(lid in IDS and item.get("video")==f"videos/{lid}/{lid}.mp4"
            and item.get("subtitles")==f"videos/{lid}/{lid}.srt","unexpected film path")
    suffixes=(".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png")
    require(set(item["files"])=={lid+s for s in suffixes},"released file set differs")
    for name,entry in item["files"].items():
        p=regular(root,f"videos/{lid}/{name}")
        require(0<p.stat().st_size<95000000 and p.stat().st_size==entry["bytes"]
                and digest(p)==entry["sha256"],"changed released file: "+name)
    return root/"videos"/lid
def plan(root,output):
    req,index=identity(root)
    for item in index["items"]: verify_item(root,item)
    matrix={"include":[{"batch":f"{i:02}"} for i in range(7)]}
    if output:
        with output.open("a",encoding="utf-8") as f:
            f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\n")
    print(json.dumps({"release":req["release_commit"],"films":42,"verified_files":252,"human_listened":False}))
def safe_members(entries):
    require(len(entries)<64 and sum(m.size for m in entries)<100000000,"unexpected model expansion")
    for member in entries:
        p=PurePosixPath(member.name)
        require(p.parts and p.parts[0]==MODEL and ".." not in p.parts and not p.is_absolute()
                and "\\" not in member.name and (member.isfile() or member.isdir()),"unsafe model archive")
def download_model(destination):
    require(not destination.exists(),"model destination must be fresh");destination.mkdir(parents=True)
    archive=destination/(MODEL+".tar.bz2")
    with urllib.request.urlopen(MODEL_URL,timeout=120) as remote,archive.open("xb") as target:
        size=0
        while block:=remote.read(1048576):
            size+=len(block);require(size<=77920048,"oversized model archive");target.write(block)
    require(size==77920048 and digest(archive)==MODEL_SHA,"model hash or size mismatch")
    with tarfile.open(archive) as handle:
        entries=handle.getmembers();safe_members(entries)
        selected=[m for m in entries if m.name in (MODEL+"/tokens.txt",MODEL+"/model.int8.onnx")]
        require(len(selected)==2 and all(m.isfile() for m in selected),"missing model files")
        # Do not extract bundled scripts or example recordings.
        handle.extractall(destination,members=selected,filter="data")
    print(json.dumps({"model":MODEL,"sha256":MODEL_SHA,"bytes":size,"extracted_files":2}))
def norm(value):
    return "".join(c for c in unicodedata.normalize("NFKC",value).lower() if c.isalnum())
def distance(a,b):
    row=list(range(len(b)+1))
    for i,c in enumerate(a,1):
        nxt=[i]
        for j,d in enumerate(b,1): nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+(c!=d)))
        row=nxt
    return row[-1]
def stamp(seconds):
    n=round(seconds*1000)
    return f"{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02}.{n%1000:03}"
def srt_cues(path):
    text=path.read_text(encoding="utf-8").replace("\r\n","\n").strip();rows=[]
    pattern=r"(\d\d):(\d\d):(\d\d),(\d{3})"
    for i,block in enumerate(re.split(r"\n\s*\n",text),1):
        ls=block.splitlines();require(len(ls)>=3 and ls[0]==str(i),"invalid SRT sequence")
        match=re.fullmatch(pattern+r" --> "+pattern,ls[1]);require(match is not None,"invalid SRT time")
        v=list(map(int,match.groups()));seconds=lambda a:a[0]*3600+a[1]*60+a[2]+a[3]/1000
        rows.append((seconds(v[:4]),seconds(v[4:]),"\n".join(ls[2:])))
    return rows
def timeline(tm,subtitles):
    rate,total=tm["sample_rate"],tm["total_samples"]
    require(isinstance(rate,int) and 8000<=rate<=48000 and isinstance(total,int) and total>0,"bad sample clock")
    rows,cues=tm["lines"],srt_cues(subtitles);previous=0
    require(len(rows)==len(cues) and 0<len(rows)<500,"SRT/timing count mismatch")
    for row,(begin,end,text) in zip(rows,cues):
        start,stop,nxt=(row[k] for k in ("start_sample","end_sample","next_sample"))
        require(all(isinstance(n,int) for n in (start,stop,nxt)) and previous<=start<stop<=nxt<=total,"nonmonotonic clock")
        require(text==row["caption"] and abs(start/rate-begin)<=.0011 and abs(stop/rate-end)<=.0011,"SRT/sample clock mismatch")
        previous=nxt
    return rate,total,rows
def recognize(video,timing_path,subtitles,model_dir):
    import numpy as np
    import sherpa_onnx as so
    tm=read_json(timing_path);rate,total,rows=timeline(tm,subtitles)
    decoded=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(video),
        "-map","0:a:0","-ac","1","-ar",str(rate),"-f","s16le","-"],timeout=180)
    samples=np.frombuffer(decoded,"<i2").astype("float32")/32768
    require(abs(len(samples)-total)<=int(.2*rate),"decoded audio length differs from clock")
    rec=so.OfflineRecognizer.from_paraformer(tokens=str(model_dir/"tokens.txt"),
        paraformer=str(model_dir/"model.int8.onnx"),num_threads=2)
    results=[];num_pattern=r"\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百千万亿]+(?:点[零〇一二两三四五六七八九]+)?"
    for i,row in enumerate(rows,1):
        stream=rec.create_stream()
        stream.accept_waveform(rate,samples[row["start_sample"]:min(len(samples),row["end_sample"]+round(.035*rate))])
        rec.decode_stream(stream);observed,expected=stream.result.text,row["caption"]
        a,b=norm(expected),norm(observed);edits=distance(a,b);risks=[]
        high=not b or edits>max(2,len(a)*.22)
        if high:risks.append("transcript_difference")
        numbers,heard_numbers=re.findall(num_pattern,expected),re.findall(num_pattern,observed)
        if numbers!=heard_numbers:risks.append("number_spellings_need_review")
        names=re.findall(r"[A-Za-z][A-Za-z0-9+.\-]*",expected)
        if names:risks.append("latin_terms_need_listening")
        polyphones=[{"phrase":k,"contextual_pinyin":v} for k,v in POLYPHONES.items() if k in expected]
        if polyphones:risks.append("polyphone_tones_need_listening")
        diffs=[{"operation":op,"expected":a[x:y],"recognized":b[u:v]}
            for op,x,y,u,v in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if op!="equal"]
        results.append({"cue":i,"scene":row["scene"],"beat":row["beat"],
            "start_seconds":row["start_sample"]/rate,"end_seconds":row["end_sample"]/rate,
            "seek":stamp(row["start_sample"]/rate),"caption":expected,"synthesized_words":row.get("speech"),
            "recognized":observed,"raw_character_edits":edits,"expected_alnum_chars":len(a),
            "attention":risks,"high_risk":high,"differences":diffs,
            "caption_numbers":numbers,"recognized_numbers":heard_numbers,"latin_terms":names,"polyphone_contexts":polyphones})
    chars=sum(x["expected_alnum_chars"] for x in results)
    return {"schema":1,"id":tm["id"],"screening_only":True,"human_listened":False,"limitations":LIMITS,
        "model":MODEL,"model_archive_sha256":MODEL_SHA,"actual_decoded_audio":True,
        "inputs":{"video_sha256":digest(video),"timing_sha256":digest(timing_path),"srt_sha256":digest(subtitles)},
        "cues":results,"cue_count":len(results),"high_risk_cues":sum(x["high_risk"] for x in results),
        "attention_cues":sum(bool(x["attention"]) for x in results),
        "raw_character_error_rate":sum(x["raw_character_edits"] for x in results)/max(1,chars)}
def screen(root,batch,model_dir,output):
    req,index=identity(root);require(re.fullmatch(r"0[0-6]",batch),"invalid batch")
    require(not output.exists(),"output destination must be fresh");output.mkdir(parents=True);records=[]
    for item in index["items"][int(batch)*6:(int(batch)+1)*6]:
        lid=item["id"];folder=verify_item(root,item)
        print(json.dumps({"id":lid,"phase":"ASR","human_listened":False}),flush=True)
        report=recognize(folder/(lid+".mp4"),folder/(lid+".timing.json"),folder/(lid+".srt"),model_dir)
        report.update({"release_commit":req["release_commit"],"render_source":req["render_source"]})
        write_json(output/(lid+".asr.json"),report)
        records.append({"id":lid,"file":lid+".asr.json","sha256":digest(output/(lid+".asr.json")),
                        "cues":report["cue_count"],"high_risk_cues":report["high_risk_cues"]})
    write_json(output/("batch-"+batch+".json"),{"schema":1,"batch":batch,"release_commit":req["release_commit"],
        "render_source":req["render_source"],"human_listened":False,"screening_only":True,"records":records})
def assemble(root,artifacts,output):
    req,index=identity(root);require(not output.exists(),"summary destination must be fresh")
    index_items={x["id"]:x for x in index["items"]}
    output.mkdir(parents=True);records=[];reports=[]
    for batch in range(7):
        manifest=read_json(artifacts/("batch-"+f"{batch:02}"+".json"))
        require(manifest["batch"]==f"{batch:02}" and manifest["release_commit"]==req["release_commit"]
                and manifest["render_source"]==req["render_source"] and manifest["human_listened"] is False
                and manifest["screening_only"] is True,"batch identity mismatch")
        require([x["id"] for x in manifest["records"]]==IDS[batch*6:(batch+1)*6],"missing or duplicate film")
        for row in manifest["records"]:
            p=regular(artifacts,row["file"])
            require(row["file"]==row["id"]+".asr.json" and digest(p)==row["sha256"],"report differs from manifest")
            r=read_json(p)
            require(r["id"]==row["id"] and r["release_commit"]==req["release_commit"]
                    and r["render_source"]==req["render_source"] and r["human_listened"] is False
                    and r["screening_only"] is True and r["actual_decoded_audio"] is True
                    and len(r["cues"])==row["cues"]==r["cue_count"]
                    and r["model"]==MODEL and r["model_archive_sha256"]==MODEL_SHA
                    and r["high_risk_cues"]==row["high_risk_cues"]==sum(bool(c["high_risk"]) for c in r["cues"]),
                    "incomplete report")
            for extension,key in ((".mp4","video_sha256"),(".timing.json","timing_sha256"),(".srt","srt_sha256")):
                require(r["inputs"][key]==index_items[r["id"]]["files"][r["id"]+extension]["sha256"],"wrong screened input")
            records.append(row);reports.append(r)
            write_json(output/"reports"/(r["id"]+".asr.json"),r)
    require([x["id"] for x in records]==IDS,"need exactly 42 completed films")
    summary={"schema":1,"screening_only":True,"human_listened":False,"release_commit":req["release_commit"],
        "render_source":req["render_source"],"model":MODEL,"model_archive_sha256":MODEL_SHA,
        "films_screened":42,"cue_count":sum(r["cue_count"] for r in reports),
        "high_risk_cues":sum(r["high_risk_cues"] for r in reports),
        "attention_cues":sum(r["attention_cues"] for r in reports),"limitations":LIMITS,"records":records,
        "priority_cues":[dict(id=r["id"],**c) for r in reports for c in r["cues"] if c["high_risk"]],
        "attention_queue":[dict(id=r["id"],**c) for r in reports for c in r["cues"] if c["attention"]]}
    write_json(output/"summary.json",summary)
    lines=["# 中文成片：独立语音识别筛查","","这不是人耳验收。逐句听写只帮助定位漏字、数字、专名和停顿附近的疑点。",
        "同音字、声调和真人自然度仍须实际试听；识别相同不代表读音正确。","",
        f"实际读取42集；识别 {summary['cue_count']} 条字幕；高优先级疑点 {summary['high_risk_cues']} 条。",
        f"成片提交：{req['release_commit']}。","","## 优先打开这些时刻",""]
    for r in reports:
        for c in r["cues"]:
            if c["high_risk"]:
                lines += [f"### {r['id']} · {c['seek']} · 字幕 {c['cue']}","",
                    "原句："+c["caption"],"","识别："+c["recognized"],"","注意："+", ".join(c["attention"]),""]
    if not summary["high_risk_cues"]:
        lines += ["没有达到自动高差异阈值的句子。不代表多音字、声调或自然度全部正确。",""]
    lines += ["## 数字、专名与多音字","","逐句 JSON 的 attention 是人工回看清单，不是错误数。",
        "数字写法未做语义等价化，可能误报；拉丁专名和多音字列出原句与时刻，不能将识别命中当作真人验听。",""]
    (output/"REVIEW.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps({k:summary[k] for k in ("films_screened","cue_count","high_risk_cues","human_listened")}))
def self_test():
    import tempfile
    require(len(IDS)==42 and len(set(IDS))==42,"id test")
    require(norm("JSON，１７号！")=="json17号","unicode test")
    require(distance("留两台","留一台")==1 and distance("","台")==1,"distance test")
    require(stamp(3661.234)=="01:01:01.234","time format test")
    with tempfile.TemporaryDirectory(prefix="speech-screen-test-") as d:
        p=Path(d)/"a.srt";p.write_text("1\n00:00:00,105 --> 00:00:01,105\n留两台。\n",encoding="utf-8")
        tm={"sample_rate":24000,"total_samples":30000,"lines":[{"start_sample":2520,
            "end_sample":26520,"next_sample":30000,"caption":"留两台。"}]}
        require(timeline(tm,p)[0]==24000,"sample clock test");tm["lines"][0]["start_sample"]=3000
        try:timeline(tm,p)
        except ValueError:pass
        else:raise AssertionError("bad clock accepted")
    for name in (MODEL+"/../../escape","/absolute",MODEL+"/link"):
        m=tarfile.TarInfo(name);m.size=1
        if name.endswith("/link"):m.type=tarfile.SYMTYPE
        try:safe_members([m])
        except ValueError:pass
        else:raise AssertionError("unsafe archive accepted")
    print("self-test passed; no audio inference or human listening implied")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."))
    sub=p.add_subparsers(dest="action",required=True)
    x=sub.add_parser("plan");x.add_argument("--github-output",type=Path)
    x=sub.add_parser("model");x.add_argument("--destination",type=Path,required=True)
    x=sub.add_parser("screen");x.add_argument("--batch",required=True);x.add_argument("--model",type=Path,required=True);x.add_argument("--out",type=Path,required=True)
    x=sub.add_parser("assemble");x.add_argument("--artifacts",type=Path,required=True);x.add_argument("--out",type=Path,required=True)
    sub.add_parser("self-test");a=p.parse_args();root=a.root.resolve(strict=True)
    if a.action=="self-test":self_test()
    elif a.action=="model":download_model(a.destination)
    elif a.action=="plan":plan(root,a.github_output)
    elif a.action=="screen":screen(root,a.batch,a.model,a.out)
    else:assemble(root,a.artifacts,a.out)
if __name__=="__main__":main()
