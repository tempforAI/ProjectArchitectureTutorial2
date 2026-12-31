#!/usr/bin/env python3
"""Independent ASR on the exact encoded files; do not interpret differences as pronunciation errors."""
from __future__ import annotations
import argparse, os, re
from pathlib import Path
import batch_render as base
import screen_spoken_v2 as screen
require=base.require
def shard(batch,media,model,out):
    source=base.source_identity();require(re.fullmatch("0[0-6]",batch) and not out.exists(),"unrecognized batch or stale destination")
    doc=base.read_json(media/("batch-"+batch+".json"));ids=base.IDS[int(batch)*6:(int(batch)+1)*6]
    require(doc["ids"]==ids and doc["source"]==source,"mixed source for speech-screen batch");out.mkdir(parents=True)
    for item in doc["records"]:
        lid=item["id"];folder=media/lid
        rep=screen.recognize(folder/(lid+".mp4"),folder/(lid+".timing.json"),folder/(lid+".srt"),model)
        for ext,key in ((".mp4","video_sha256"),(".timing.json","timing_sha256"),(".srt","srt_sha256")):
            require(rep["inputs"][key]==item["files"][lid+ext]["sha256"],"ASR input different from actual export")
        require(rep["id"]==lid and rep["cue_count"]>0 and rep["human_listened"] is False and rep["actual_decoded_audio"] is True,
                "invalid ASR output")
        rep["render_source"]=source;base.write_json(out/(lid+".asr.json"),rep)
        print(lid,rep["cue_count"],rep["high_risk_cues"],flush=True)
def merge(reports,bundle,runid):
    source=base.source_identity();require(re.fullmatch(r"\d{7,16}",runid),"invalid run ID")
    idx=base.read_json(bundle/"videos/index.json");require(idx["render_source"]==source and idx["final_mandarin_caption_revision"],"wrong assembled edition")
    require(set(p.name for p in reports.iterdir())=={i+".asr.json" for i in base.IDS},"incomplete actual screening reports")
    counts={"films":0,"cues":0,"high_transcript_difference":0,"empty_transcripts":0};interesting=[]
    for item in idx["items"]:
        lid=item["id"];p=reports/(lid+".asr.json");r=base.read_json(p)
        import resume_identity as origins
        producer,producer_run=origins.identity(Path.cwd(),lid,source,int(runid))
        if origins.selection(Path.cwd()) is not None:
            require(item.get("actual_producer_source")==producer and item.get("actual_producer_run")==producer_run,
                    "ASR metadata cannot be reattributed to the assembly run")
        require(r["id"]==lid and r["render_source"]==producer and r["human_listened"] is False
                and r["actual_decoded_audio"] is True and r["screening_only"] is True
                and r["model_archive_sha256"]==screen.MODEL_SHA and r["cue_count"]==len(r["cues"])
                and r["high_risk_cues"]==sum(c["high_risk"] for c in r["cues"]),"incomplete actual spoken report")
        for ext,key in ((".mp4","video_sha256"),(".timing.json","timing_sha256"),(".srt","srt_sha256")):
            require(item["files"][lid+ext]["sha256"]==r["inputs"][key],"ASR report is for a different published asset")
        counts["films"]+=1;counts["cues"]+=r["cue_count"];counts["high_transcript_difference"]+=r["high_risk_cues"]
        counts["empty_transcripts"]+=sum(not c["recognized"].strip() for c in r["cues"])
        interesting.extend({"id":lid,"cue":c["cue"],"time":c["seek"],"expected":c["caption"],"recognized":c["recognized"]} for c in r["cues"] if c["high_risk"])
        item["machine_speech_screen"]={"sha256":base.digest(p),"cues":r["cue_count"],"high_text_difference_cues":r["high_risk_cues"]}
    require(counts["films"]==42 and counts["cues"]==973,"wrong final screen population")
    summary={"kind":"Independent automatic transcription of the final encoded films","counts":counts,
             "render_source":source,"run_id":int(runid),"artifact":"final-spoken-machine-review",
             "model":screen.MODEL,"model_archive_sha256":screen.MODEL_SHA,"human_listened":False,
             "limitations":"A transcript difference is a review hint, not a pronunciation error. Text matches cannot confirm tones or naturalness."}
    idx["machine_speech_review"]=summary;base.write_json(bundle/"videos/index.json",idx)
    base.write_json(reports/"summary.json",{**summary,"review_hints":interesting})
    with (bundle/"README.md").open("a",encoding="utf-8") as f:
        f.write("\n[本次实际视频的自动转写检查](https://github.com/tempforAI/ProjectArchitectureTutorial2/actions/runs/"+runid+
                ") 覆盖 42 集、973 句。差异用于定位复核，不是把识别输出当作正确读音。\n")
    print(counts,flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);q=p.add_subparsers(dest="action",required=True)
    s=q.add_parser("screen");s.add_argument("--batch",required=True);s.add_argument("--media",required=True,type=Path)
    s.add_argument("--model",required=True,type=Path);s.add_argument("--out",required=True,type=Path)
    t=q.add_parser("merge");t.add_argument("--reports",type=Path,required=True);t.add_argument("--bundle",type=Path,required=True)
    a=p.parse_args()
    if a.action=="screen":shard(a.batch,a.media,a.model,a.out)
    else:merge(a.reports,a.bundle,os.environ["GITHUB_RUN_ID"])
if __name__=="__main__":main()
