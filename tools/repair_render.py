#!/usr/bin/env python3
"""Rebuild only explicitly reviewed route-map films; preserve exact baseline bytes elsewhere."""
from __future__ import annotations
import argparse, copy, json, math, os
from pathlib import Path
import re, shutil, subprocess, sys
import batch_render as base

BASELINE_SOURCE="b410b9ce02c8c9cbe4a1c61708f10bbbdff89605"
MANIFEST="course/visual-repair.json"
FROZEN=("tools/draw.py","tools/voice.py","tools/check_render.py","tools/batch_render.py")
PINS={"numpy==2.3.5","pillow==13.0.0","sherpa-onnx==2.0.4","sherpa-onnx-core==2.0.4"}
MODES={"parallel","directed","fork","choice","chain","fan_in","separate","directory",
       "partition","span","fields","shared_source","cache_aside","forms"}
TITLE_EXCEPTION=("ch02-07-event-driven",1,"一条事实，三份进度","同一条消息，各组各记各的")
PAYLOAD_EXCEPTION=("ch06-02-add-redis",1,1,"留副本","商品资料")
require=base.require
def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def revision(root):
    source=base.source_identity()
    require(source!=BASELINE_SOURCE,"repair needs a new reviewed source")
    data=base.read_json(root/MANIFEST)
    require(set(data)=={"schema","baseline_source","baseline_release","repaired_ids"}
            and data["schema"]==1 and data["baseline_source"]==BASELINE_SOURCE,"unexpected repair manifest")
    require(isinstance(data["baseline_release"],str)
            and re.fullmatch("[0-9a-f]{40}",data["baseline_release"]),"need an exact baseline release commit")
    ids=data["repaired_ids"]
    require(isinstance(ids,list) and bool(ids) and ids==[i for i in base.IDS if i in ids],
            "repair ids must be unique original ids, in course order")
    return source,data
def describe(root,output):
    source,data=revision(root)
    if output:
        with output.open("a",encoding="utf-8") as f:
            f.write("source="+source+"\nbaseline_release="+data["baseline_release"]+"\n")
    print(json.dumps({"source":source,"baseline_source":BASELINE_SOURCE,
                     "baseline_release":data["baseline_release"],"intended_regenerated":len(data["repaired_ids"])}))
def beat_captions(beat):
    # Exact caption side of the frozen voice.paired; no TTS/native imports in plan.
    split=lambda value:re.findall(r"[^。！？；!?;\n]+[。！？；!?;]*",value.strip())
    captions=split(beat["say"]);spoken=split(beat.get("speech",beat["say"]))
    return captions if len(captions)==len(spoken) else [beat["say"]]
def route_schema(scene,lesson_id=None,scene_index=None):
    route=scene["route_map"];n=len(scene["items"])
    require(isinstance(route,dict) and {"mode","edges","paths","timing"}<=set(route)
            and set(route)<={"mode","edges","paths","timing","order","origin","values","cue_actions"},"incomplete route_map")
    require(route["mode"] in MODES and route["timing"] in ("simultaneous","sequence"),"unknown route mode")
    integer=lambda x:isinstance(x,int) and not isinstance(x,bool) and 0<=x<n
    edges=route["edges"]
    require(isinstance(edges,list),"edges must be a list")
    require(all(isinstance(e,list) and len(e)==2 and all(integer(v) for v in e)
                and e[0]!=e[1] for e in edges),"invalid directed edge")
    require(len({tuple(e) for e in edges})==len(edges),"duplicate edge")
    paths=route["paths"]
    require(isinstance(paths,list) and len(paths)==len(scene["beats"]),"one paths entry is required per beat")
    for entry in paths:
        require(isinstance(entry,list),"beat paths must be a list")
        require(all(isinstance(path,list) and 2<=len(path)<=20 and all(integer(v) for v in path)
                    and all(a!=b for a,b in zip(path,path[1:])) for path in entry),"invalid moving path")
    if route["mode"]=="forms":
        require(lesson_id=="ch02-05-soa-esb" and scene_index==1 and len(scene.get("forms",[]))==2,
                "forms mode is only the exact existing 2.5 two-form scene")
        require(set(route)=={"mode","edges","paths","timing"} and edges==[]
                and all(entry==[] for entry in paths),"forms correction cannot add any moving paths or edge")
    if "cue_actions" in route:
        actions=route["cue_actions"]
        require(isinstance(actions,list) and len(actions)<=500,"cue_actions must be a bounded list")
        seen=set()
        for action in actions:
            require(isinstance(action,dict) and set(action)=={"beat","cue","expect","focus","paths"},
                    "invalid cue action fields")
            bi,ci=action["beat"],action["cue"]
            require(isinstance(bi,int) and not isinstance(bi,bool) and 0<=bi<len(scene["beats"]),
                    "cue action beat out of range")
            captions=beat_captions(scene["beats"][bi])
            require(isinstance(ci,int) and not isinstance(ci,bool) and 0<=ci<len(captions),
                    "cue action caption out of range")
            require(isinstance(action["expect"],str) and action["expect"]==captions[ci],
                    "cue action caption preimage mismatch")
            require((bi,ci) not in seen,"duplicate cue action");seen.add((bi,ci))
            require(integer(action["focus"]),"cue focus out of range")
            require(isinstance(action["paths"],list) and all(isinstance(path,list) and 2<=len(path)<=20
                    and all(integer(v) for v in path) and all(a!=b for a,b in zip(path,path[1:]))
                    for path in action["paths"]),"invalid cue moving path")
    if "order" in route:
        require(isinstance(route["order"],list) and len(route["order"])==n
                and all(integer(v) for v in route["order"]) and sorted(route["order"])==list(range(n)),
                "order must be a full node permutation")
    if "origin" in route:
        require(route["mode"]=="shared_source" and isinstance(route["origin"],str)
                and 0<len(route["origin"].strip())<=60,"origin is only for shared_source")
    if "values" in route:
        require(route["mode"]=="span" and isinstance(route["values"],list) and 2<=len(route["values"])<=20
                and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
                        and 0<=v<100000000 for v in route["values"]),"values are only for span")
def classify(old,new):
    require(old["id"]==new["id"],"lesson id changed")
    require(not any("route_map" in s for s in old["scenes"]),"baseline unexpectedly already uses route_map")
    marked=any("route_map" in s for s in new["scenes"])
    if not marked:
        require(canonical(old)==canonical(new),new["id"]+" changed without route_map")
        return "reused"
    stripped=copy.deepcopy(new)
    for i,scene in enumerate(stripped["scenes"]):
        if "route_map" in scene:
            route_schema(scene,new["id"],i);scene.pop("route_map")
            lid,index,before,after=TITLE_EXCEPTION
            if new["id"]==lid and i==index and scene["title"]==after:
                require(old["scenes"][i]["title"]==before,"title exception preimage differs")
                scene["title"]=before
            lid,index,bi,before,after=PAYLOAD_EXCEPTION
            if new["id"]==lid and i==index and scene["beats"][bi].get("payload")==after:
                require(old["scenes"][i]["beats"][bi].get("payload")==before,"payload exception preimage differs")
                scene["beats"][bi]["payload"]=before
    require(canonical(stripped)==canonical(old),
            new["id"]+" changed outside route_map or the two exact display-only corrections")
    return "regenerated"
def exact_checkout(folder,sha):
    require(folder.is_dir() and not folder.is_symlink(),"missing baseline checkout")
    actual=subprocess.check_output(["git","-C",str(folder),"rev-parse","HEAD"],text=True).strip()
    require(actual==sha,"baseline checkout is not exact")
    clean=subprocess.run(["git","-C",str(folder),"diff","--quiet","HEAD","--"],check=False)
    require(clean.returncode==0,"baseline tracked files changed after checkout")
def regular(root,name):
    path=root/name
    require(path.is_file() and all(not p.is_symlink() for p in (path,*path.parents) if p!=root.parent),
            "not a regular baseline file: "+name)
    return path
def validate(root,source_root,release_root,check_files=True):
    source,manifest=revision(root)
    exact_checkout(source_root,BASELINE_SOURCE);exact_checkout(release_root,manifest["baseline_release"])
    for name in FROZEN:
        require(regular(root,name).read_bytes()==regular(source_root,name).read_bytes()
                ==regular(release_root,name).read_bytes(),"frozen producer changed: "+name)
    pin_pattern=r"(?:numpy|pillow|sherpa-onnx(?:-core)?)==[0-9.]+"
    for directory in (root,source_root,release_root):
        text=regular(directory,".github/workflows/render-spoken-v2.yml").read_text()
        require(set(re.findall(pin_pattern,text))==PINS,"rendering dependency pins changed")
    lessons,seconds=base.load_course(root)
    old_lessons,old_seconds=base.load_course(source_root)
    require(canonical(lessons) == canonical(base.read_json(root/"course/lessons.json")),"course reader changed")
    require(canonical(old_lessons)==canonical(base.read_json(release_root/"course/lessons.json")),
            "release lessons differ from exact baseline source")
    require(canonical(seconds)==canonical(old_seconds)
            ==canonical(base.read_json(release_root/"course/source-seconds.json")),"original durations changed")
    index=base.read_json(release_root/"videos/index.json")
    require(index.get("schema")==1 and index.get("edition")=="spoken-v2" and index.get("lessons")==42
            and index.get("render_source")==BASELINE_SOURCE and index.get("all_measured_checks_passed") is True
            and index.get("human_listening_verified") is False,"baseline release identity mismatch")
    require(index.get("model")=={"id":base.MODEL,"sha256":base.MODEL_SHA256,"speaker":14},"baseline voice model changed")
    require([i.get("id") for i in index.get("items",[])]==base.IDS,"incomplete baseline lesson list")
    classes={lesson["id"]:classify(old,lesson) for old,lesson in zip(old_lessons,lessons)}
    require([i for i in base.IDS if classes[i]=="regenerated"]==manifest["repaired_ids"],
            "marked lessons differ from reviewed repair manifest")
    require((root/"tools/route_draw.py").is_file() and not (root/"tools/route_draw.py").is_symlink(),
            "missing explicit route renderer")
    by_id={item["id"]:item for item in index["items"]}
    if check_files:
        for lesson in lessons: baseline_files(release_root,by_id[lesson["id"]],seconds[lesson["id"]])
    return source,manifest,lessons,seconds,classes,by_id
def baseline_files(release_root,item,seconds):
    lid=item["id"];folder=release_root/"videos"/lid
    require(item.get("video")==f"videos/{lid}/{lid}.mp4" and item.get("subtitles")==f"videos/{lid}/{lid}.srt",
            lid+" has unexpected baseline paths")
    names=base.public_names(lid)
    require(set(item["files"])==set(names),"baseline six-file list differs")
    require(folder.is_dir() and not folder.is_symlink() and set(p.name for p in folder.iterdir())==set(names),
            lid+" has incomplete or extra baseline media")
    for name in names:
        path=regular(folder,name);entry=item["files"][name]
        require(0<path.stat().st_size<95000000 and path.stat().st_size==entry["bytes"]
                and base.digest(path)==entry["sha256"],lid+" baseline bytes changed: "+name)
    qa=base.checked_qa(folder/(lid+".qa.json"),lid,seconds)
    for extension,key in ((".mp4","video"),(".srt","srt"),(".timing.json","timing")):
        require(item["files"][lid+extension]["sha256"]==qa["inputs"][key]["sha256"],lid+" baseline QA input differs")
    require(item["files"][lid+".contact.png"]["sha256"]==qa["contact_sheet"]["sha256"],lid+" baseline contact differs")
    return folder
def plan(root,source_root,release_root,output):
    source,manifest,lessons,_,classes,_=validate(root,source_root,release_root)
    matrix={"include":[{"batch":f"{i:02}","redraw":"true" if any(classes[l["id"]]=="regenerated"
                for l in lessons[i*6:(i+1)*6]) else "false"} for i in range(7)]}
    if output:
        with output.open("a",encoding="utf-8") as f: f.write("matrix="+json.dumps(matrix,separators=(",",":"))+"\n")
    print(json.dumps({"source":source,"baseline":manifest["baseline_release"],"verified_baseline_files":252,
        "regenerated":len(manifest["repaired_ids"]),"reused":42-len(manifest["repaired_ids"])}))
def render(root,source_root,release_root,batch,model_dir,work,dist):
    source,manifest,lessons,seconds,classes,old_index=validate(root,source_root,release_root,False)
    require(re.fullmatch("0[0-6]",batch),"invalid six-lesson batch")
    selected=lessons[int(batch)*6:(int(batch)+1)*6]
    require(not work.exists() and not dist.exists(),"render destinations must be fresh")
    work.mkdir(parents=True);dist.mkdir(parents=True);tts=None;records=[]
    if any(classes[l["id"]]=="regenerated" for l in selected):
        from voice import make_tts,narrate
        from route_draw import render as route_render
        require(model_dir is not None and model_dir.is_dir(),"this batch needs the pinned synthesis model")
        tts=make_tts(str(model_dir),2)
    for lesson in selected:
        lid=lesson["id"];kind=classes[lid];original=baseline_files(release_root,old_index[lid],seconds[lid])
        destination=dist/lid;destination.mkdir()
        if kind=="reused":
            for name in base.public_names(lid): shutil.copyfile(original/name,destination/name)
            media_source=BASELINE_SOURCE
        else:
            print(json.dumps({"id":lid,"phase":"regenerate-route-map","source":source}),flush=True)
            folder=work/lid
            narrate(lesson,tts,folder,14,work/"voice-cache")
            route_render(lesson,folder,24,poster=False);route_render(lesson,folder,24,poster=True)
            subprocess.run([sys.executable,str(root/"tools/check_render.py"),"--out",str(folder),"--id",lid,
                            "--source-seconds",str(seconds[lid])],cwd=root,check=True)
            qa=base.checked_qa(folder/(lid+".qa.json"),lid,seconds[lid])
            for name,key in ((lid+".mp4","video"),(lid+".srt","srt"),("timing.json","timing")):
                require(base.digest(folder/name)==qa["inputs"][key]["sha256"],lid+" changed after measured QA")
            require(base.digest(folder/(lid+".mp4"))!=old_index[lid]["files"][lid+".mp4"]["sha256"],
                    lid+" marked repair produced no actual changed film")
            shutil.copyfile(folder/"timing.json",destination/(lid+".timing.json"))
            for name in base.public_names(lid):
                if name!=lid+".timing.json": shutil.copyfile(folder/name,destination/name)
            media_source=source
        qa=base.checked_qa(destination/(lid+".qa.json"),lid,seconds[lid])
        record={"id":lid,"source":source,"measured_qa_passed":True,"duration_seconds":qa["media"]["durations_seconds"]["format"],
            "delivery_classification":kind,"media_render_source":media_source,"qa_measurement_source":media_source,
            "baseline_release":manifest["baseline_release"],
            "files":{name:{"sha256":base.digest(destination/name),"bytes":(destination/name).stat().st_size}
                     for name in base.public_names(lid)}}
        records.append(record)
        print(json.dumps({"id":lid,"phase":"verified-delivery","classification":kind,"media_render_source":media_source}),flush=True)
    base.write_json(dist/("batch-"+batch+".json"),{"schema":1,"batch":batch,"source":source,
        "ids":[l["id"] for l in selected],"model_sha256":base.MODEL_SHA256,"records":records})
def assemble(root,source_root,release_root,artifacts,bundle):
    source,manifest,lessons,seconds,classes,old_index=validate(root,source_root,release_root)
    provenance={}
    for batch in range(7):
        doc=base.read_json(artifacts/f"batch-{batch:02}.json")
        require(doc.get("source")==source,"wrong assembly source")
        require([r["id"] for r in doc.get("records",[])]==base.IDS[batch*6:(batch+1)*6],"missing batch records")
        for record in doc["records"]:
            lid=record["id"];kind=classes[lid];origin=source if kind=="regenerated" else BASELINE_SOURCE
            require(record.get("delivery_classification")==kind and record.get("media_render_source")==origin
                    and record.get("qa_measurement_source")==origin and record.get("baseline_release")==manifest["baseline_release"],
                    lid+" delivery provenance mismatch")
            if kind=="reused":
                require(record["files"]==old_index[lid]["files"],lid+" reused bytes differ from baseline")
            else:
                require(record["files"][lid+".mp4"]["sha256"]!=old_index[lid]["files"][lid+".mp4"]["sha256"],
                        lid+" repaired MP4 unchanged")
            provenance[lid]={k:record[k] for k in ("delivery_classification","media_render_source","qa_measurement_source","baseline_release")}
    base.assemble(root,artifacts,bundle)
    index=base.read_json(bundle/"videos/index.json")
    regenerated=len(manifest["repaired_ids"]);reused=42-regenerated
    index.update({"incremental_visual_repair":True,"baseline":{"render_source":BASELINE_SOURCE,"release_commit":manifest["baseline_release"]},
        "delivery_counts":{"regenerated":regenerated,"reused":reused},"new_measured_qa_films":regenerated,
        "baseline_measured_qa_preserved_films":reused})
    index["review_limits"]+=["Only marked films were encoded and measured in this source. Reused films and their QA preserve exact baseline bytes."]
    for item in index["items"]: item.update(provenance[item["id"]])
    base.write_json(bundle/"videos/index.json",index)
    lines=["# 架构怎么选：普通话精讲第二版","","四十二个短课，跟着一笔订单，讲清系统怎样分工、什么条件下值得拆开。",
        "",f"本次：**{regenerated} 集按已审分镜重新编码，{reused} 集原样复用已核实的基线成片。**",
        "复用不是重新渲染。复用片和原检查报告的六份交付文件均与基线逐字节相同；新编码片逐集重新执行完整解码、采样时钟和字幕检查。",
        "两类都没有被冒称真人逐句试听。","","## 42 课","","| 课号 | 课名 / 成片 | 时长 | 本次处理 | 图文 / 字幕 |",
        "| --- | --- | --- | --- | --- |"]
    for item in index["items"]:
        lid=item["id"];p=lid.split("-",2);no=p[0][2:]+("."+p[1] if p[1].isdigit() else "")
        label="重绘编码" if classes[lid]=="regenerated" else "基线复用"
        lines.append(f'| {no} | [{item["title"]}]({item["video"]}) | {base.minutes(item["seconds"])} | {label} | [图文]({item["notes"]}) / [字幕]({item["subtitles"]}) |')
    lines+=["","## 原例、制作和来源","",
        "[逐课原例与阅读稿](COURSE.md) · [普通话与制作口径](PRODUCTION.md) · [本次图示修订说明](course/visual-changes.json)",
        f"[原版案例与 Java / Python 实作](https://github.com/tempforAI/ProjectArchitectureTutorial/tree/{base.SOURCE_COMMIT})保留，没有改原仓。",
        "声音是 Kokoro v1.1 中文合成，不是真人录音，没有克隆个人声音，制作中不加音乐。",
        "自动识别可以提示漏字；命中不等于声调、停顿和自然度全部正确，实际听感仍未获真人逐句验收。","",
        "字幕来自实际采样点，不按字数猜时长。GitHub 内不能直接播放时，请打开原文件或下载。","",
        "[完整文件清单和逐课来源](videos/index.json)明确记录 media_render_source、qa_measurement_source 和本次处理分类。",
        f"本次整合源提交：{source}。",
        f"基线渲染源提交：{BASELINE_SOURCE}；基线成片提交：{manifest['baseline_release']}。",
        "本次只新增一个独立 release 分支，没有改写 main。",""]
    (bundle/"README.md").write_text("\n".join(lines),encoding="utf-8")
    print(json.dumps({"source":source,"verified_deliveries":42,"regenerated":regenerated,"reused":reused,
                      "new_measured_qa_films":regenerated,"human_listened":False}))
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    d=sub.add_parser("describe");d.add_argument("--github-output",type=Path)
    for action in ("plan","render","assemble"):
        q=sub.add_parser(action);q.add_argument("--baseline-source-dir",type=Path,required=True);q.add_argument("--baseline-release-dir",type=Path,required=True)
        if action=="plan":q.add_argument("--github-output",type=Path)
        elif action=="render":
            q.add_argument("--batch",required=True);q.add_argument("--model",type=Path)
            q.add_argument("--work",type=Path,required=True);q.add_argument("--dist",type=Path,required=True)
        else:q.add_argument("--artifacts",type=Path,required=True);q.add_argument("--bundle",type=Path,required=True)
    a=p.parse_args();root=Path.cwd().resolve(strict=True)
    if a.action=="describe":describe(root,a.github_output)
    elif a.action=="plan":plan(root,a.baseline_source_dir.resolve(strict=True),a.baseline_release_dir.resolve(strict=True),a.github_output)
    elif a.action=="render":render(root,a.baseline_source_dir.resolve(strict=True),a.baseline_release_dir.resolve(strict=True),a.batch,a.model,a.work,a.dist)
    else:assemble(root,a.baseline_source_dir.resolve(strict=True),a.baseline_release_dir.resolve(strict=True),a.artifacts,a.bundle)
if __name__=="__main__":main()
