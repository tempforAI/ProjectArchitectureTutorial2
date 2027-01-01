"""Continuous stock Mandarin voice, real paragraph timestamps, exact original captions."""
from __future__ import annotations
import atexit, hashlib, json, os, re, struct, subprocess, sys, time, wave
from pathlib import Path
import numpy as np
import full_revision as fr
import continuous_voice as cv
import batch_render as base
MODEL={
    "name":"Qwen3-TTS-12Hz-1.7B-CustomVoice",
    "implementation":"ServeurpersoCom/qwentts.cpp",
    "implementation_commit":"f7e9ad57e01b2fb6a3f55785d683e09a19cc0153",
    "ggml_commit":"9b044a1dabb929ba14444fab3fdff5ddebe067ee",
    "quantization_revision":"b7ee2e8c7459c3bea99da23e3d178125a7d1713c",
    "talker_sha256":"cc328834a631bc08bf9f43e62fa23f8a1383d9b429864ce6690cfb172077fc4a",
    "codec_sha256":"1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94",
    "stock_speaker":"serena","seed":20270101,"rate":24000,"voice_cloning":False,
    "style":"Natural, clear Mandarin explaining a practical example to a colleague, with meaningful phrasing and natural questions, not a recitation.",
}
def source_pairs(beat):
    # Keep punctuation and English names in raw reviewed text; old Kokoro's
    # engineering-specific phonetic substitutions are not automatically valid here.
    a=fr.lines(beat["say"]);b=fr.lines(beat.get("speech",beat["say"]))
    cv.need(len(a)==len(b)>0,"caption and approved spoken source diverge")
    return list(zip(a,b))
def timing_check(lesson,tm):
    wanted=[(r["scene"],r["beat"],r["caption"],r["speech"]) for r in cv.cue_rows(lesson,source_pairs)]
    actual=[(r["scene"],r["beat"],r["caption"],r["speech"]) for r in tm["lines"]]
    cv.need(wanted==actual,lesson["id"]+" original caption/spoken source no longer exact")
    return len(actual)
def read_exact(stream,n):
    blocks=[]
    while n:
        chunk=stream.read(n)
        cv.need(chunk is not None and len(chunk)>0,"TTS process ended before exact PCM frame")
        blocks.append(chunk);n-=len(chunk)
    return b"".join(blocks)
def quiet_profile(pcm):
    x=pcm.astype(np.float32)/32768
    hop=240;nn=len(x)//hop
    rms=np.sqrt(np.mean(x[:nn*hop].reshape(-1,hop)**2,axis=1))
    quiet=rms<.008;changes=np.flatnonzero(np.diff(np.r_[False,quiet,False]))
    spans=[(int(a),int(b)) for a,b in zip(changes[::2],changes[1::2]) if b-a>=16]
    internal=[(b-a)/100 for a,b in spans if a>0 and b<nn]
    return {"internal_pause_count_ge_160ms":len(internal),"internal_pauses_seconds":internal,"max_internal_pause_seconds":max(internal,default=0),
            "leading_quiet_seconds":next(((b-a)/100 for a,b in spans if a==0),0),
            "trailing_quiet_seconds":next(((b-a)/100 for a,b in spans if b==nn),0),
            "rms_dbfs":20*float(np.log10(max(1e-10,float(np.sqrt(np.mean(x*x))))))}
class Engine:
    def __init__(self,model,align):
        m=Path(model)
        talk=m/"qwen-talker-1.7b-customvoice-Q4_K_M.gguf";codec=m/"qwen-tokenizer-12hz-Q8_0.gguf"
        cv.need(base.digest(talk)==MODEL["talker_sha256"] and base.digest(codec)==MODEL["codec_sha256"],"incorrect pinned weight bytes")
        self.align=cv.ParaformerAnchorAligner(align,threads=2);self.proc=subprocess.Popen([str(m/"build/natural-voice"),str(talk),str(codec),"serena"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None)
        atexit.register(self.close);self.stats=[]
    def close(self):
        proc=self.proc
        if proc.poll() is None:
            proc.stdin.close()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)
    def synth(self,text,ctx):
        # Raw quoted speech retains its actual syntactic boundary. Only line
        # breaks are normalized for the framed persistent worker.
        text=text.replace("\n"," ").strip()
        cv.need(text and len(text.encode())<=2200,"paragraph outside bounded worker input")
        start=time.monotonic();self.proc.stdin.write(text.encode()+b"\n");self.proc.stdin.flush()
        h=read_exact(self.proc.stdout,8);cv.need(h[:4]==b"QPCM","invalid worker PCM frame")
        n=struct.unpack("<I",h[4:])[0];cv.need(2400<=n<=2170000,"invalid bounded waveform size")
        x=np.frombuffer(read_exact(self.proc.stdout,n*2),dtype="<i2").copy()
        elapsed=time.monotonic()-start
        q=quiet_profile(x);cv.need(q["rms_dbfs"]>-45,"silent synthetic paragraph")
        self.stats.append({**ctx,"samples":n,"seconds":n/24000,"compute_seconds":elapsed,"rtf":elapsed/(n/24000),**q})
        # Preserve actual uncut paragraph even if downstream alignment fails.
        proof=self.debug/("group-%03d.wav"%ctx["group"])
        with wave.open(str(proof),"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(x.astype("<i2").tobytes())
        base.write_json(proof.with_suffix(".json"),{"text":text,"profile":self.stats[-1],"wav_sha256":base.digest(proof)})
        print(json.dumps({"id":ctx["id"],"group":ctx["group"],"seconds":n/24000,"rtf":round(elapsed/(n/24000),3),"pause_count":q["internal_pause_count_ge_160ms"]}),flush=True)
        return x,24000
def make_engine(model,align):return Engine(model,align)
def narrate(lesson,engine,work):
    work=Path(work);engine.stats=[];engine.debug=work.parent/"paragraph-evidence"/lesson["id"];engine.debug.mkdir(parents=True,exist_ok=False)
    report=cv.narrate(lesson,engine.synth,engine.align,work,model=MODEL,speaker=MODEL["stock_speaker"],pair_fn=source_pairs,target=112,cap=165,max_cues=8)
    lid=lesson["id"];p=work/"timing.json";tm=base.read_json(p)
    tm["alignment_method"]=cv.BASIS;tm["alignment_uncertainty"]="Estimated lexical token onsets from actual audio, not exact separate synthesis boundaries; ambiguous alignments fail."
    base.write_json(p,tm)
    cv.need(timing_check(lesson,tm)==report["all_cues"] and report["all_cues_aligned"] is True and len(engine.stats)==report["synthesis_calls"],"incomplete actual paragraph production")
    # Retain each real phonetic timestamp receipt, measured pause profile, and
    # actual WAV/timing digest. No fabricated listening or quality score.
    pros={"schema":"v2-continuous-narration-evidence/1","id":lid,"model":MODEL,
        "cue_count":report["all_cues"],"synthetic_calls":report["synthesis_calls"],"continuous_multicue_paragraphs":report["groups_with_multiple_cues"],
        "inserted_sentence_silence_samples":0,"per_cue_audio_trimming":False,"audio_sample_count":report["total_samples"],
        "pcm_sha256":base.digest(work/"speech.wav"),"wav_pcm16_sha256":report["wav_pcm16_sha256"],"timing_sha256":base.digest(p),
        "all_alignment_checks_passed":True,"human_listening_verified":False,"alignment_basis":report["alignment_basis"],"aligner_hashes":report["aligner_hashes"],
        "groups":report["groups"],"actual_acoustic_profiles":engine.stats,"limitations":["ASR timing and homophone anchors do not verify tone or human naturalness.","Actual provider generated complete semantic paragraphs without any inserted per-caption silence or cue-level trim."]}
    base.write_json(work/(lid+".prosody.json"),pros)
    (work/(lid+".speech.json")).unlink()
