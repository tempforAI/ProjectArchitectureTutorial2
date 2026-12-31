#!/usr/bin/env python3
"""Reproduce old/new KOKORO dictionary-phone comparison for all published utterances.
This is a word-pronunciation test, not a test of human listening or of expressive prosody.
Model weights are not shipped; use the SHA-256-pinned batch_render.model extraction.
"""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import argparse, json, os, re, subprocess, sys, tempfile
import batch_render as base
req=base.require
def read_cases(upstream):
    cases=[]
    for lid in base.IDS:
        t=base.read_json(upstream/"videos"/lid/(lid+".timing.json"))
        req(t["id"]==lid and t["model"]==base.MODEL and t["speaker"]==14,"unexpected timing identity")
        cases.extend({"id":lid,"cue":i,"speech":c["speech"]} for i,c in enumerate(t["lines"],1))
    req(len(cases)==973 and not any("山顶" in c["speech"] for c in cases),"unusable comparison marker or missing utterances")
    return cases
def scan(model,report,cases,fixed):
    import sherpa_onnx as sk
    import voice
    if fixed:
        req(set(report["overrides"]).isdisjoint(voice.OVERRIDES),"overlap with an existing override")
        voice.OVERRIDES.update(report["overrides"])
    k=sk.OfflineTtsKokoroModelConfig(model=str(model/"model.int8.onnx"),voices=str(model/"voices.bin"),
        tokens=str(model/"tokens.txt"),lexicon=str(model/"lexicon-us-en.txt")+","+str(voice.lecture_lexicon(model)))
    t=sk.OfflineTts(sk.OfflineTtsConfig(model=sk.OfflineTtsModelConfig(kokoro=k,num_threads=1,debug=True)))
    for start in range(0,len(cases),100):
        # The sentinel and punctuation separate utterances; only dictionary word phones are collected.
        req(all(c["speech"].endswith(("。","？","；")) for c in cases[start:start+100]),"unclear utterance end")
        phrase="啊。"+"".join("山顶。"+c["speech"] for c in cases[start:start+100])
        t.generate(text=phrase,sid=14,speed=1.,callback=lambda samples,progress:0)
def parse(p):
    rows=[];cur=None;previous=""
    for line in p.open(encoding="utf-8",errors="strict"):
        if "Generate:506 Split it into" in line:cur=None;previous="";continue
        m=re.search(r"Lexicon matched: '([^']+)' -> '([^']*)'",line)
        if not m:continue
        w,ph=m[1],m[2].strip()
        if w=="顶" and previous=="山":
            if cur is not None:
                req(cur[-1][0]=="山","sentinel split");cur.pop()
            cur=[];rows.append(cur);previous="";continue
        if cur is not None:cur.append((w,ph))
        previous=w
    return rows
def audit(cases,old,new,review,expected,out):
    req(len(cases)==len(old)==len(new)==973,"wrong number of phoneme traces")
    changes=defaultdict(list)
    for row in review["items"]:changes[(row["id"],row["cue"])].append(row)
    flat=lambda seg:" ".join(v for _,v in seg)
    actual=[]
    for c,b,f in zip(cases,old,new):
        key=(c["id"],c["cue"]);wanted=changes.get(key,());target=list(b)
        for x in wanted:
            req(c["speech"]==x["speech"],"immutable utterance evidence differs")
            bits=[tuple(t) for t in x["original_tokens"]]
            hits=[i for i in range(len(target)) if target[i:i+len(bits)]==bits]
            req(len(hits)==1,"old dictionary token group is missing or ambiguous: "+str(key))
            v=(x["proposed_word"],x["proposed_phones"]);req(v in f,"not using the required revised phrase: "+str(key))
            i=hits[0];target[i:i+len(bits)]=[v]
        ob,nb=flat(b),flat(f)
        req(flat(target)==nb and (ob!=nb)==bool(wanted),"off-target lexicon-phone change: "+str(key))
        if wanted:actual.append({"id":key[0],"cue":key[1],"spans":[x["span"] for x in wanted],"old_phones":ob,"new_phones":nb})
    independent=[{k:x[k] for k in ("id","cue","spans","old_phones","new_phones")} for x in expected["items"]]
    req(actual==independent and expected.get("exact_old_new_delta_match") is True
        and expected["unplanned_phone_differences"]==[],"replayed actual word phones differ from independent all-course evidence")
    result={"model_archive_sha256":base.MODEL_SHA256,"all_utterances":len(cases),"changed_utterances":len(actual),
            "changed_word_positions":sum(len(x["spans"]) for x in actual),"unchanged_utterances":len(cases)-len(actual),
            "different_from_independent_evidence":0,"human_listening_verified":False}
    if out:base.write_json(out,result)
    print(json.dumps(result,sort_keys=True),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--upstream",required=True,type=Path);p.add_argument("--model",required=True,type=Path)
    p.add_argument("--review",type=Path,default=Path("course/pronunciation-decisions.json"))
    p.add_argument("--evidence",type=Path,default=Path("course/phoneme-comparison.json"));p.add_argument("--out",type=Path)
    p.add_argument("--emit",choices=("before","after"),help=argparse.SUPPRESS);a=p.parse_args();cases=read_cases(a.upstream);review=base.read_json(a.review)
    if a.emit:scan(a.model,review,cases,a.emit=="after");return
    with tempfile.TemporaryDirectory(prefix="spoken-phones-") as folder:
        logs=[]
        for mode in ("before","after"):
            file=Path(folder)/(mode+".txt")
            with file.open("wb") as stream:
                subprocess.run([sys.executable,str(Path(__file__).resolve()),"--upstream",str(a.upstream),"--model",str(a.model),
                    "--review",str(a.review),"--emit",mode],stdin=subprocess.DEVNULL,stdout=stream,stderr=stream,check=True,timeout=500)
            logs.append(parse(file))
        audit(cases,*logs,review,base.read_json(a.evidence),a.out)
if __name__=="__main__":main()
