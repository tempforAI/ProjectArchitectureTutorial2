"""Capture the fixed Kokoro text frontend's actual lexical matches per reviewed cue.
Context evidence does not prove human listening, prosody or the audio waveform's perceived tone.
"""
from __future__ import annotations
import argparse,json,re,subprocess,sys,tempfile
from pathlib import Path
import full_revision as fr
import batch_render as base
SUSPECT=set("重行得长调为藏传应还结解强量乐角处朝背转数")
MARK="山顶"
def read_cases(root,ids):
    voice=fr.configure_voice(root)
    lessons=base.read_json(root/"course/lessons.json")
    cases=[]
    for l in lessons:
        if l["id"] not in ids:continue
        for n,(si,bi,cap,speech) in enumerate(fr.content_pairs(l),1):
            if not speech.endswith(("。","？","；","！","?",";","!")):speech+="。"
            if MARK in speech:raise ValueError("ambiguous lexical delimiter")
            cases.append({"id":l["id"],"cue":n,"scene":si,"beat":bi,"caption":cap,"speech":speech})
    return cases,voice
def emit(root,model,ids):
    import sherpa_onnx as sk
    cases,voice=read_cases(root,ids)
    k=sk.OfflineTtsKokoroModelConfig(model=str(model/"model.int8.onnx"),voices=str(model/"voices.bin"),tokens=str(model/"tokens.txt"),lexicon=str(voice.lecture_english_lexicon(model))+","+str(voice.lecture_lexicon(model)))
    t=sk.OfflineTts(sk.OfflineTtsConfig(model=sk.OfflineTtsModelConfig(kokoro=k,num_threads=1,debug=True)))
    for start in range(0,len(cases),60):
        phrase="啊。"+"".join(MARK+"。"+c["speech"] for c in cases[start:start+60])
        t.generate(text=phrase,sid=14,speed=1.,callback=lambda samples,progress:0)
def parse(path):
    rows=[];cur=None;previous=""
    for line in path.open(encoding="utf-8",errors="strict"):
        if "Generate:506 Split it into" in line:cur=None;previous="";continue
        m=re.search(r"Lexicon matched: '([^']+)' -> '([^']*)'",line)
        if not m:continue
        w,ph=m[1],m[2].strip()
        if w=="顶" and previous=="山":
            if cur is not None:
                if cur[-1][0]!="山":raise ValueError("lexicon marker broken")
                cur.pop()
            cur=[];rows.append(cur);previous="";continue
        if cur is not None:cur.append((w,ph))
        previous=w
    return rows
def scan(root,model,ids,out):
    cases,voice=read_cases(root,ids)
    with tempfile.TemporaryDirectory(prefix="full-frontend-") as d:
        path=Path(d)/"frontend.log"
        with path.open("wb") as f:
            subprocess.run([sys.executable,str(Path(__file__).resolve()),"--root",str(root),"--model",str(model),"--ids",*ids,"--emit"],stdout=f,stderr=f,check=True,timeout=900)
        rows=parse(path)
        skipped=[line.strip() for line in path.open(encoding="utf-8",errors="strict") if "OOV word skipped" in line or "OOV character skipped" in line]
        if skipped:
            print(json.dumps({"actual_frontend_skipped_words":skipped[:100],"count":len(skipped)},ensure_ascii=False))
            raise ValueError("fixed model silently skipped words; repair speech frontend before rendering")
    if len(cases)!=len(rows):raise ValueError(f"frontend cue count {len(rows)} differs from {len(cases)}")
    result=[];unmatched=[];override_positions=0;han_deltas=[];han_checks=[]
    for c,r in zip(cases,rows):
        actual_words=[w for w,p in r]
        han=lambda x:"".join(re.findall(r"[\u3400-\u9fff]",x))
        expected_han=han(c["speech"]);actual_han=han("".join(actual_words))
        # Compare actual model lexicon matches with the normalized source. Arabic
        # digits can add spoken numeral tokens but never excuse missing Han text.
        it=iter(actual_han);subsequence=all(any(v==a for v in it) for a in expected_han)
        covered=(expected_han==actual_han) or (subsequence and bool(re.search(r"[0-9]",c["speech"])))
        han_checks.append(covered)
        if expected_han!=actual_han:
            delta={"id":c["id"],"cue":c["cue"],"text":c["speech"],"expected":expected_han,"actual":actual_han,"all_expected_present":covered}
            if covered:han_deltas.append(delta)
            else:raise ValueError("fixed frontend lost or changed Chinese characters: "+json.dumps(delta,ensure_ascii=False))
        target=[{"word":w,"phones":p} for w,p in r if any(x in SUSPECT for x in w)]
        used=[{"word":w,"phones":p} for w,p in r if w in voice.OVERRIDES]
        for w,p in r:
            if w in voice.OVERRIDES:
                expected=voice.OVERRIDES[w]
                if p!=expected:raise ValueError("configured contextual phonemes do not match actual frontend: "+w)
                override_positions+=1
        for word,phones in voice.OVERRIDES.items():
            if word in c["speech"] and word not in actual_words:
                # Overlapping dictionary words may be valid; retain for editorial review.
                unmatched.append({"id":c["id"],"cue":c["cue"],"word":word,"speech":c["speech"],"observed":[[w,p] for w,p in r if any(ch in word for ch in w)]})
        result.append({**c,"polyphone_tokens":target,"reviewed_dictionary_tokens":used})
    base.write_json(out,{"schema":1,"model_sha256":base.MODEL_SHA256,"all_cues":len(cases),"actual_oov_words_or_characters":len(skipped),"all_expected_han_covered":len(han_checks)==len(cases) and all(han_checks),"matched_contextual_override_positions":override_positions,"han_numeric_normalizations":han_deltas,"unmatched_possible_overlapping_overrides":unmatched,"human_listened":False,"method":"fixed frontend dictionary trace, not human pronunciation quality","cues":result})
    print(json.dumps({"cues":len(cases),"matched_contextual_override_positions":override_positions,"possible_overlapping_overrides":len(unmatched)},ensure_ascii=False))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--model",type=Path,required=True);p.add_argument("--ids",nargs="+",required=True);p.add_argument("--out",type=Path);p.add_argument("--emit",action="store_true")
    a=p.parse_args()
    if a.emit:emit(a.root.resolve(),a.model,a.ids)
    else:scan(a.root.resolve(),a.model,a.ids,a.out)
if __name__=="__main__":main()
