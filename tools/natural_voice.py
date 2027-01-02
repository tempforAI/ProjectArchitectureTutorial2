"""Continuous stock Mandarin voice, real paragraph timestamps, exact original captions."""
from __future__ import annotations
import atexit, hashlib, json, os, re, struct, subprocess, sys, time, wave
from pathlib import Path
import numpy as np
import full_revision as fr
import continuous_voice as cv
import batch_render as base
import natural_voice_provider as preferred
LEGACY_COMPARISON_MODEL={
    "name":"Qwen3-TTS-12Hz-1.7B-CustomVoice",
    "implementation":"ServeurpersoCom/qwentts.cpp",
    "implementation_commit":"f7e9ad57e01b2fb6a3f55785d683e09a19cc0153",
    "ggml_commit":"9b044a1dabb929ba14444fab3fdff5ddebe067ee",
    "quantization_revision":"b7ee2e8c7459c3bea99da23e3d178125a7d1713c",
    "talker_sha256":"cc328834a631bc08bf9f43e62fa23f8a1383d9b429864ce6690cfb172077fc4a",
    "codec_sha256":"1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94",
    "stock_speaker":"serena","seed":20270101,"rate":24000,"voice_cloning":False,
    "style":"用自然标准普通话。你在和坐在对面的同事解释一个真实业务例子，说得清楚、亲切。按意思连贯地讲，轻重有别，问句自然，不要朗诵或字字用力。只读所给文字，不添加稿中没有的语气词。",
    "long_pause_policy":"Only internal near-silence >0.90s, no voiced F0, retaining native edges and >0.60s of pause; no added silence or respeed.",
}
TERM_REPAIRS={
    "Java 的测试禁止核心引用数据库和框架。":"加瓦 语言的测试规则，可以禁止核心引用数据库和框架。",
    "Python 的导入规则还能禁止两个适配器互相牵连。":"派森 语言的导入规则，还能禁止两个适配器互相牵连。",
}
def source_pairs(beat):
    # Keep punctuation and English names in raw reviewed text; old Kokoro's
    # engineering-specific phonetic substitutions are not automatically valid here.
    a=fr.lines(beat["say"]);b=fr.lines(beat.get("speech",beat["say"]))
    cv.need(len(a)==len(b)>0,"caption and approved spoken source diverge")
    # A narrow, actual dual-ASR-disputed transition from this very course.
    b=["外面两层标签，是 SOAP 的信封和正文，里面是办业务要填的字段。" if t=="外面两层标签示意 SOAP 信封和正文，里面是办业务要填的字段。" else t for t in b]
    policy=os.environ.get("NATURAL_TERM_REPAIR")
    if policy=="d-cn-demonstrated":b=[TERM_REPAIRS.get(t,t) for t in b]
    elif policy=="preferred-erp-v3":
        # Match the actual user-preferred V3 ERP delivery; older Kokoro
        # spellings are not generally carried into the Qwen voice.
        def spoken(t):
            # Exactly one observed three-recognizer CQQS -> CQRS improvement
            # from official single actual trial 53215336137. Original caption,
            # source lesson JSON and normalized words remain unchanged.
            if t=="这种分工常写成 CQRS。":t="这种分工常写成 C Q R S。"
            # Actual native independent review 53218512108 accepted all three
            # tones of the token-bucket name; the two explanatory characters
            # distinguish the word without changing the original caption.
            if t=="需要平滑些，就改用滑动窗口或令牌桶。":t="需要平滑些，就改用滑动窗口或令牌桶算法。"
            # The independently reviewed 53220569366 actual retained cue makes the name and both extensions clear; preserve the original caption.
            if t=="PostgreSQL 的地理扩展 Post G I S 能查附近门店和配送范围，向量扩展 P G Vector 能找相似商品。":t="Postgres 的地理扩展叫 Post G I S，可以查附近门店和配送范围；向量扩展，P G Vector，可以找相似商品。"
            # Official independent zero-new-synthesis sample-copy review 53221913486: exact one SOA acronym, original caption unchanged.
            if t=="这个思路缩写为 SOA，并不要求大家都经过同一个地方。":t="这个思路缩写为 S O A，并不要求大家都经过同一个地方。"
            # Two independently reviewed one-take acronym-only spacing fixes, official 53222854735; original captions and business meaning unchanged.
            if t=="CAP 里的可用有个严格的含义：请求到达还在工作的节点，就应得到该操作的有效响应。":t="C A P 里的可用有个严格的含义：请求到达还在工作的节点，就应得到该操作的有效响应。"
            if t=="这三点合在一起，就是常说的 BASE 思路。":t="这三点合在一起，就是常说的 B A S E 思路。"
            t=t.translate(str.maketrans("","","“”‘’「」『』"))
            t=re.sub(r"(?<![A-Za-z])X\\s+M\\s+L(?![A-Za-z])","XML",t)
            t=re.sub(r"(?<![A-Za-z])SOAP(?![A-Za-z])","S O A P",t)
            return re.sub(r"(?<![A-Za-z])Redis(?![A-Za-z])","R E D I S",t)
        b=[spoken(t) for t in b]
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
def trim_abnormal_silence(raw):
    """Conservative actual-waveform treatment, never word-level trimming or tempo scaling."""
    import parselmouth
    sr=24000;hop=240
    x=raw.astype(np.float32)/32768
    pitch=parselmouth.Sound(x,sampling_frequency=sr).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520)
    f0=pitch.selected_array["frequency"];ts=pitch.xs()
    frames=x[:len(x)//hop*hop].reshape(-1,hop)
    low=(np.sqrt(np.mean(frames*frames,axis=1))<10**(-42/20)) & (np.max(np.abs(frames),axis=1)<.035)
    changes=np.flatnonzero(np.diff(np.r_[False,low,False]));ranges=[]
    for a,b in zip(changes[::2],changes[1::2]):
        sec=(b-a)*.01
        if a==0 or b==len(low) or sec<=.90:continue
        if np.any(f0[(ts>=a*.01+.08)&(ts<=b*.01-.08)]>0):continue
        keep=.60+.20*(sec-.9);remove=round((sec-keep)*sr)
        if remove<.12*sr:continue
        start=round((a+b)*hop/2-remove/2);end=start+remove
        if start<a*hop+.20*sr or end>b*hop-.20*sr:continue
        ranges.append((start,end,a*hop,b*hop))
    parts=[];pos=0;edits=[];cross=round(.008*sr)
    for start,end,a,b in ranges:
        cv.need(start-cross>=pos and start-cross>=a and end+cross<=b,"unsafe quiet interval")
        parts.append(raw[pos:start-cross])
        blend=np.rint(raw[start-cross:start].astype(np.float32)*np.linspace(1,0,cross)+raw[end:end+cross].astype(np.float32)*np.linspace(0,1,cross)).astype("<i2")
        parts.append(blend);pos=end+cross
        edits.append({"original_start":a/sr,"original_end":b/sr,"removed_seconds":(end-start+cross)/sr,
                      "maximum_removed_pcm":int(np.max(np.abs(raw[start-cross:end+cross].astype(np.int32)))),"unvoiced_verified":True})
    parts.append(raw[pos:]);return np.concatenate(parts),edits
def save_debug(engine,text,ctx,raw,used,elapsed,edits,extra=None):
    q=quiet_profile(used);cv.need(q["rms_dbfs"]>-45,"silent synthesized paragraph")
    profile={**ctx,"actual_synthesis_text":text,"raw_pcm_sha256":hashlib.sha256(raw.astype("<i2").tobytes()).hexdigest(),"used_pcm_sha256":hashlib.sha256(used.astype("<i2").tobytes()).hexdigest(),"raw_samples":len(raw),"samples":len(used),"seconds":len(used)/24000,"compute_seconds":elapsed,"rtf":elapsed/(len(used)/24000),
             "raw_acoustic_profile":quiet_profile(raw),"actual_acoustic_profile":q,"bounded_silence_edits":edits,**(extra or {})}
    engine.stats.append(profile)
    proof=engine.debug/("group-%03d.wav"%ctx["group"])
    with wave.open(str(proof),"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(raw.astype("<i2").tobytes())
    base.write_json(proof.with_suffix(".json"),{"text":text,"profile":profile,"raw_wav_sha256":base.digest(proof),"used_pcm_sha256":hashlib.sha256(used.astype("<i2").tobytes()).hexdigest()})
    print(json.dumps({"id":ctx["id"],"group":ctx["group"],"seconds":len(used)/24000,"rtf":round(profile["rtf"],3),"pause_edits":len(edits)}),flush=True)
def use_approved_pilot(engine,text,ctx,p,origin,added):
    """Use an already synthesized and independently approved single actual
    paragraph. The new speech is precisely authorized by the actual trial;
    no second generation, no decoded-AAC masquerading as native waveform.
    """
    from adaptive_cadence import POLICY,profile,violation
    folder=p/"approved-candidates"/ctx["id"];prefix="group-%03d"%ctx["group"]
    raw_file=folder/(prefix+".wav");used_file=folder/(prefix+".used.wav");report_file=folder/(prefix+".report.json")
    cv.need(text==added["candidate_input"] and ctx["capture_text_sha256"]==added["candidate_capture_text_sha256"] and ctx["cues"]==added["cues"] and all(x.is_file() and not x.is_symlink() for x in (raw_file,used_file,report_file)) and base.digest(raw_file)==added["raw_wav_sha256"] and base.digest(used_file)==added["used_wav_sha256"] and base.digest(report_file)==added["report_sha256"],"approved native pilot does not match actual current paragraph")
    report=base.read_json(report_file)
    cv.need(report[added["success_field"]] is True and report["new_strict_cuts"]==added["strict_cuts"] and report["new_raw_pcm_sha256"]==added["raw_pcm16_sha256"] and report["new_used_pcm_sha256"]==added["used_pcm_sha256"] and report["candidate_capture_text_sha256"]==ctx["capture_text_sha256"],"approved actual candidate report differs")
    def read_wave(path):
        with wave.open(str(path),"rb") as w:
            cv.need((w.getframerate(),w.getnchannels(),w.getsampwidth())==(24000,1,2),"wrong actual native candidate format")
            return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").copy()
    raw=read_wave(raw_file);old_used=read_wave(used_file);f=raw.astype(np.float32)/32768
    edited,receipt=preferred.reduce_excess_quiet(f,24000);used=pcm16(edited)
    cv.need(hashlib.sha256(raw.tobytes()).hexdigest()==added["raw_pcm16_sha256"] and hashlib.sha256(used.tobytes()).hexdigest()==added["used_pcm_sha256"] and np.array_equal(used,old_used) and receipt==report["new_pause_receipt"],"actual proven quiet-only candidate waveform changed on replay")
    val={"seed":added["seed"],**profile(f,24000,text,engine.align,False),"kind":"actual independently accepted native pilot retained"}
    cv.need(val["raw_pcm16_sha256"]==added["raw_pcm16_sha256"] and val["candidate_pcm16_sha256"]==added["used_pcm_sha256"],"exact actual retained candidate profile differs")
    decision={"schema":"actual-cadence-selection/1","group":ctx["group"],"cue_ids":ctx["cues"],"text_sha256":ctx["capture_text_sha256"],"policy":POLICY,"selected_seed":added["seed"],"selected_raw_pcm16_sha256":added["raw_pcm16_sha256"],"candidates":[val],"outside_preferred_pace":violation(val["units_per_second"])>0,"extreme_pace_review":val["source_units"]>=POLICY["minimum_units_for_retry"] and not POLICY["review_min_units_per_second"]<=val["units_per_second"]<=POLICY["review_max_units_per_second"],"approved_exact_same_voice_native_candidate":{"actual_independent_pilot":added,"new_actual_calls":0},"human_listened":False}
    save_debug(engine,text,ctx,raw,used,0.0,receipt["removed_quiet_runs"],{"pause_reduction":receipt,"seed":added["seed"],"preferred_provenance":engine.model["reference"],"cadence_selection":decision,"actual_prior_producer":added,"retained_exact_prior_pcm":True,"reused_independently_approved_actual_pilot":True,**({"native_processed_excerpt_not_new_raw":True,"native_composite_is_not_single_provider_take":True,"native_composite_exact_review":added["native_composite"]} if added.get("native_composite") else {})})
    return used,24000
def exact_semantic_prefix(engine,text,ctx,p,origin,split):
    """Use precisely the already-verified native first five cues. The exposed
    raw for this subparagraph is an actual retained native excerpt, not a new
    whole provider call or the original unedited full raw WAV.
    """
    from adaptive_cadence import POLICY,units,violation
    spec=[q for q in origin["supplemental_paragraphs"] if q["id"]==ctx["id"] and q["group"]==split["original_group"]]
    cv.need(len(spec)==1 and ctx["cues"]==split["prefix_cues"] and ctx["capture_text_sha256"]==split["prefix_capture_text_sha256"] and hashlib.sha256(text.encode()).hexdigest()==split["prefix_capture_text_sha256"],"exact original native prefix requested source differs")
    added=spec[0];target=p/"supplemental"/ctx["id"]/("group-%03d.wav"%split["original_group"]);meta=target.with_suffix(".json");pr=base.read_json(meta)
    cv.need(base.digest(meta)==added["meta_sha256"] and base.digest(target)==added["raw_wav_sha256"] and pr["used_pcm_sha256"]==split["original_full_used_pcm_sha256"] and pr["text"]==text+split["original_spoken_cue"],"original native prefix complete text or waveform evidence differs")
    with wave.open(str(target),"rb") as w:
        cv.need((w.getframerate(),w.getnchannels(),w.getsampwidth())==(24000,1,2),"wrong original native full paragraph format")
        raw=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").copy()
    cv.need(hashlib.sha256(raw.tobytes()).hexdigest()==added["raw_pcm16_sha256"],"original native full waveform hash differs")
    y,q=preferred.reduce_excess_quiet(raw.astype(np.float32)/32768,24000);full=pcm16(y)
    cv.need(q==pr["profile"]["pause_reduction"] and hashlib.sha256(full.tobytes()).hexdigest()==split["original_full_used_pcm_sha256"],"actual full prior quiet-only processed waveform differs")
    used=full[:split["prefix_samples"]].copy();actual_sha=hashlib.sha256(used.tobytes()).hexdigest()
    cv.need(len(used)==split["prefix_samples"] and actual_sha==split["prefix_used_pcm_sha256"],"exact retained first five actual cue bytes differ")
    # Do not apply quiet removal a second time across a new semantic edge.
    pace=units(text)/(len(used)/24000);seed=pr["profile"]["seed"]
    val={"seed":seed,"source_units":units(text),"edited_seconds":len(used)/24000,"units_per_second":pace,"raw_pcm16_sha256":actual_sha,"candidate_pcm16_sha256":actual_sha,"pause_samples_removed":0,"kind":"actual exact prefix of already processed native waveform, no new synthesis"}
    decision={"schema":"actual-cadence-selection/1","group":ctx["group"],"cue_ids":ctx["cues"],"text_sha256":ctx["capture_text_sha256"],"policy":POLICY,"selected_seed":seed,"selected_raw_pcm16_sha256":actual_sha,"candidates":[val],"outside_preferred_pace":violation(pace)>0,"extreme_pace_review":val["source_units"]>=POLICY["minimum_units_for_retry"] and not POLICY["review_min_units_per_second"]<=pace<=POLICY["review_max_units_per_second"],"human_listened":False,"actual_source_prefix_preserved":True,"no_further_quiet_removal":True}
    receipt={"policy":preferred.PAUSE_POLICY,"input_samples":len(used),"output_samples":len(used),"removed_samples":0,"removed_quiet_runs":[],"retained_audio_sample_exact":True,"scope":"actual already processed native prefix, not a fresh original provider waveform"}
    save_debug(engine,text,ctx,used,used,0.0,[],{"pause_reduction":receipt,"seed":seed,"preferred_provenance":engine.model["reference"],"cadence_selection":decision,"retained_exact_prior_pcm":True,"actual_prior_producer":added,"native_processed_excerpt_not_new_raw":True,"exact_semantic_split":split})
    return used,24000
def exact_prefix_alignment(lid,x,rate,rows):
    if not os.environ.get("NATURAL_PRIOR"):return None
    p=Path(os.environ["NATURAL_PRIOR"]);origin=base.read_json(p/"origin.json");split=origin.get("semantic_split")
    if not split or lid!=split["id"] or [r["cue"] for r in rows]!=split["prefix_cues"]:return None
    pcm=pcm16(x);proofpath=p/"semantic-prefix-proof.json";spec=split["prefix_alignment_proof"]
    cv.need(rate==24000 and len(pcm)==split["prefix_samples"] and hashlib.sha256(pcm.tobytes()).hexdigest()==split["prefix_used_pcm_sha256"] and proofpath.is_file() and base.digest(proofpath)==spec["receipt_sha256"],"archived exact measured native prefix alignment does not correspond to current PCM")
    source=base.read_json(proofpath)
    cv.need(source["old_native_used_sha256"]==split["original_full_used_pcm_sha256"] and source["old_strict_cuts"]==split["actual_original_prefix_cuts"]+[split["prefix_samples"]],"original whole actual prefix clock differs")
    words=[t for t in source["old_strict_alignment"]["token_timestamps"] if t["onset"]<len(x)/rate]
    cuts,proof=cv.acoustic_boundaries(rows,[t["token"] for t in words],[t["onset"] for t in words],len(x),rate,audio=x)
    cv.need(cuts==split["actual_original_prefix_cuts"] and all(e["lexical_or_homophone_matched_units"]==e["reference_units"] for e in proof["boundary_evidence"]),"previous real full-window token prefix no longer passes original strict acoustic gate")
    proof["exact_native_prefix_clock_revalidated"]={"prior_actual_alignment_producer":spec,"original_full_native_used_pcm_sha256":split["original_full_used_pcm_sha256"],"exact_current_prefix_pcm_sha256":split["prefix_used_pcm_sha256"],"no_new_audio_samples":True,"original_full_actual_token_prefix":True,"human_listened":False}
    return cuts,proof
def previous_raw(engine,text,ctx):
    """Re-use only the exact official prior paragraph with the same spoken input and cue group."""
    prior=os.environ.get("NATURAL_PRIOR")
    if not prior:return None
    p=Path(prior);origin=base.read_json(p/"origin.json")
    split=origin.get("semantic_split")
    if split and ctx["id"]==split["id"] and ctx["group"]==split["prefix_group"]:return exact_semantic_prefix(engine,text,ctx,p,origin,split)
    pilots=[a for a in origin.get("approved_candidate_paragraphs",[]) if a["id"]==ctx["id"] and a["group"]==ctx["group"]]
    cv.need(len(pilots)<=1,"ambiguous previously approved exact candidate")
    if pilots:return use_approved_pilot(engine,text,ctx,p,origin,pilots[0])
    additions=[a for a in origin.get("supplemental_paragraphs",[]) if a["id"]==ctx["id"] and a["group"]==ctx["group"]]
    cv.need(len(additions)<=1,"ambiguous supplemental actual paragraph")
    added=additions[0] if additions else None
    target=p/("supplemental" if added else "raw")/ctx["id"]/("group-%03d.wav"%ctx["group"]);meta=target.with_suffix(".json")
    if added:cv.need(target.is_file() and meta.is_file() and base.digest(target)==added["raw_wav_sha256"] and base.digest(meta)==added["meta_sha256"] and added["cues"]==ctx["cues"],"missing or changed explicitly supplemented native PCM")
    if not target.exists() and not meta.exists():return None
    cv.need(target.is_file() and meta.is_file() and not target.is_symlink() and not meta.is_symlink(),"incomplete actual prior paragraph")
    info=base.read_json(meta);profile=info["profile"]
    replace=[v for v in origin.get("replace_groups",[]) if v["id"]==ctx["id"] and v["group"]==ctx["group"]]
    if replace:
        cv.need(len(replace)==1 and replace[0]["reason"].strip() and replace[0]["old_raw_sha256"]==info["raw_wav_sha256"]==base.digest(target),"unverified explicit replacement of prior actual audio")
        print(json.dumps({"id":ctx["id"],"group":ctx["group"],"explicit_real_prior_replacement":replace[0]["reason"],"actual_prior_raw_sha256":info["raw_wav_sha256"]},ensure_ascii=False),flush=True)
        if "saved_alternate" in replace[0]:return reuse_saved_alternate(engine,text,ctx,p,origin,target,meta,info,replace[0])
        return None
    cv.need(info["text"]==text and all(profile[k]==ctx[k] for k in ("id","group","cues","scene","capture_text_sha256")),"prior actual paragraph text or group changed; not reusing incorrect media")
    cv.need(base.digest(target)==info["raw_wav_sha256"],"prior actual raw WAV hash mismatch")
    with wave.open(str(target),"rb") as w:
        cv.need(w.getframerate()==24000 and w.getnchannels()==1 and w.getsampwidth()==2,"prior raw waveform format differs")
        raw=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").copy()
    cv.need(len(raw)==profile["raw_samples"],"prior actual raw sample count differs")
    if origin["engine"]=="qwen" and "pause_reduction" in profile:
        edited,pauses=preferred.reduce_excess_quiet(raw.astype(np.float32)/32768,24000)
        used=pcm16(edited);edits=pauses["removed_quiet_runs"]
        cv.need(pauses==profile["pause_reduction"],"exact preferred pause receipt changed")
    else:used,edits=trim_abnormal_silence(raw) if origin["engine"]=="qwen" else (raw,[])
    cv.need(len(used)==profile["samples"] and hashlib.sha256(used.astype("<i2").tobytes()).hexdigest()==info["used_pcm_sha256"],"prior actual delivered PCM changed")
    extra={"actual_prior_producer":origin,"retained_exact_prior_pcm":True,"original_compute_seconds":profile["compute_seconds"]}
    if "pause_reduction" in profile:extra.update(pause_reduction=profile["pause_reduction"],seed=profile["seed"],preferred_provenance=profile["preferred_provenance"],cadence_selection=profile.get("cadence_selection"))
    if origin.get("origin_kind")=="targeted":extra["carried_actual_group_provenance"]={"immediate_previous_actual_producer":profile.get("actual_prior_producer"),"previous_targeted_actual_native_replay":profile.get("targeted_successful_replay"),"previous_actual_selected_seed":profile.get("seed")}
    if added:
        cv.need(info["used_pcm_sha256"]==added["used_pcm_sha256"] and profile["raw_pcm_sha256"]==added["raw_pcm16_sha256"],"supplemental exact delivered PCM receipt changed")
        extra["actual_supplemental_paragraph_producer"]=added
    if "wrapped_phone_tokens" in profile:extra.update(wrapped_phone_tokens=profile["wrapped_phone_tokens"],frontend=profile["frontend"])
    save_debug(engine,text,ctx,raw,used,0.0,edits,extra)
    return used,24000
def reuse_saved_alternate(engine,text,ctx,p,origin,target,meta,info,plan):
    """Select the real already recorded alternate of this exact failed group.
    Its original candidate hash, recomputed pause processing and earlier failure
    receipt are verified. A new synthesis call is never counted or made here.
    """
    from adaptive_cadence import POLICY,violation
    prof=info["profile"];failed=target.parent/"alignment-failures.json";spec=plan["saved_alternate"];seed=spec["seed"]
    cv.need(origin["engine"]=="qwen" and plan["cues"]==ctx["cues"] and info["text"]==text and all(prof[k]==ctx[k] for k in ("id","group","cues","scene","capture_text_sha256")) and base.digest(meta)==plan["old_meta_sha256"] and failed.is_file() and not failed.is_symlink() and base.digest(failed)==plan["failure_sha256"],"saved alternate source or exact failure receipt differs")
    report=base.read_json(failed);hits=[a for a in report["failures"] if a["id"]==ctx["id"] and a["group"]==ctx["group"] and a["cues"]==ctx["cues"] and a["capture_text_sha256"]==ctx["capture_text_sha256"] and a["actual_samples"]==prof["samples"] and a["error"]==plan["original_failure"]]
    cv.need(report["id"]==ctx["id"] and report["all_aligned"] is False and len(hits)==1 and plan["reason"].strip(),"saved alternate was not requested for this exact actual failure")
    cad=prof["cadence_selection"];oldseed=cad["selected_seed"]
    cv.need(oldseed!=seed and oldseed==prof["seed"] and cad["selected_raw_pcm16_sha256"]==prof["raw_pcm_sha256"],"saved alternate is not another actual prior take")
    proven=[a for a in cad["candidates"] if a["seed"]==seed]
    cv.need(len(proven)==1 and proven[0]["raw_pcm16_sha256"]==spec["raw_pcm16_sha256"] and proven[0]["candidate_pcm16_sha256"]==spec["used_pcm_sha256"],"alternate acoustic hashes not in prior actual cadence receipt")
    alt=target.parent/("candidate-group-%03d-%d.wav"%(ctx["group"],seed))
    cv.need(alt.is_file() and not alt.is_symlink() and base.digest(alt)==spec["wav_sha256"],"archived alternate real WAV differs")
    with wave.open(str(alt),"rb") as w:
        cv.need((w.getframerate(),w.getnchannels(),w.getsampwidth())==(24000,1,2),"saved alternate native format differs")
        raw=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").copy()
    cv.need(hashlib.sha256(raw.tobytes()).hexdigest()==spec["raw_pcm16_sha256"],"saved alternate actual PCM differs")
    edited,receipt=preferred.reduce_excess_quiet(raw.astype(np.float32)/32768,24000);used=pcm16(edited);val=proven[0]
    cv.need(hashlib.sha256(used.tobytes()).hexdigest()==spec["used_pcm_sha256"] and len(used)==round(val["edited_seconds"]*24000) and receipt["removed_samples"]==val["pause_samples_removed"],"saved alternate exact retained pause PCM differs")
    decision={**cad,"selected_seed":seed,"selected_raw_pcm16_sha256":spec["raw_pcm16_sha256"],"outside_preferred_pace":violation(val["units_per_second"])>0,
        "extreme_pace_review":val["source_units"]>=POLICY["minimum_units_for_retry"] and not POLICY["review_min_units_per_second"]<=val["units_per_second"]<=POLICY["review_max_units_per_second"],
        "explicit_saved_alternate_repair":{"actual_prior_run":origin["origin_run"],"actual_prior_artifact":origin["diagnostic"]["id"],"prior_selected_seed":oldseed,"exact_request":plan,"new_actual_calls":0}}
    # Keep the prior selected raw as separately identified authentic historical
    # alternate in case this re-anchoring fails again; never silently relabel it.
    archive=engine.debug/("candidate-group-%03d-%d.wav"%(ctx["group"],oldseed))
    cv.need(not archive.exists(),"old actual counterpart would be overwritten");archive.write_bytes(target.read_bytes())
    cv.need(base.digest(archive)==plan["old_raw_sha256"],"retained counterpart WAV corrupt")
    save_debug(engine,text,ctx,raw,used,0.0,receipt["removed_quiet_runs"],{"pause_reduction":receipt,"seed":seed,"preferred_provenance":prof["preferred_provenance"],"cadence_selection":decision,"actual_prior_producer":origin,"retained_exact_prior_pcm":True,"reused_saved_actual_alternate":True,"original_compute_seconds":prof["compute_seconds"]})
    return used,24000
def pcm16(a):return np.rint(np.clip(a,-1,32767/32768)*32768).astype("<i2")
def recovery_hint(lid,x,rate,rows,error):
    from resegment_alignment import archived_hint
    p=Path(os.environ["NATURAL_PRIOR"]);origin=base.read_json(p/"origin.json")
    candidates=[v for v in origin.get("resegment_hints",[]) if v["id"]==lid and v["cues"]==[r["cue"] for r in rows] and v["original_error"]==error]
    if not candidates:return None
    cv.need(len(candidates)==1,"ambiguous request-bound actual failure locator")
    v=candidates[0];d=p/"raw"/lid
    wav=d/("group-%03d.wav"%v["group"]);meta=wav.with_suffix(".json");failed=d/"alignment-failures.json"
    cv.need(all(f.is_file() and not f.is_symlink() for f in (wav,meta,failed)) and base.digest(wav)==v["old_raw_sha256"] and base.digest(meta)==v["old_meta_sha256"] and base.digest(failed)==v["failure_sha256"],"actual prior failure locator bytes differ")
    j=base.read_json(meta);report=base.read_json(failed)
    cv.need(j["raw_wav_sha256"]==v["old_raw_sha256"] and j["used_pcm_sha256"]==v["used_pcm_sha256"] and j["profile"]["cues"]==v["cues"] and report["id"]==lid and report["all_aligned"] is False,"actual prior waveform/failed cue inventory differs")
    fs=[f for f in report["failures"] if f["id"]==lid and f["group"]==v["group"] and f["cues"]==v["cues"] and f["error"]==error and f["capture_text_sha256"]==j["profile"]["capture_text_sha256"]]
    cv.need(len(fs)==1 and fs[0]["actual_samples"]==j["profile"]["samples"] and v["target_cue"] in v["cues"],"actual prior exact failure differs")
    hint=archived_hint(x,rate,rows,{v["used_pcm_sha256"]:(v["cues"],v["speech_inventory_sha256"],v["target_cue"],origin["diagnostic"]["id"],origin["origin_run"])})
    if hint is not None:
        hint.update(old_raw_sha256=v["old_raw_sha256"],old_meta_sha256=v["old_meta_sha256"],failure_sha256=v["failure_sha256"],observed_original_error=error,method=v.get("method","strict-overlap"))
        if hint["method"]=="reviewed-term-resample-16k":hint.update(term=v["term"],spoken_variant=v["spoken_variant"],crop_starts=v["crop_starts"],expected_early_sample=v["expected_early_sample"],used_pcm_sha256=v["used_pcm_sha256"],archived_cloud_clock=v.get("archived_cloud_clock"))
    return hint
def verified_candidate_clock(lid,x,rate,rows):
    # Only an exact already-approved actual native paragraph's recorded strict
    # word timestamps may be replayed. Re-run the same strict acoustic boundary
    # gate on the identical PCM and exact current row text: no interpolation,
    # newly invented word onset or lower recognition threshold.
    if not os.environ.get("NATURAL_PRIOR"):return None
    p=Path(os.environ["NATURAL_PRIOR"]);origin=base.read_json(p/"origin.json")
    candidates=[v for v in origin.get("approved_candidate_paragraphs",[]) if v["id"]==lid and v["cues"]==[r["cue"] for r in rows]]
    cv.need(len(candidates)<=1,"ambiguous exact verified candidate acoustic receipt")
    if not candidates:return None
    a=candidates[0];path=p/"approved-candidates"/lid/("group-%03d.report.json"%a["group"]);proof=base.read_json(path)
    cv.need(base.digest(path)==a["report_sha256"] and proof[a["success_field"]] is True and rate==24000 and hashlib.sha256(pcm16(x).tobytes()).hexdigest()==a["used_pcm_sha256"]==proof["new_used_pcm_sha256"] and hashlib.sha256("".join(r["speech"] for r in rows).encode()).hexdigest()==a["candidate_capture_text_sha256"] and proof["new_strict_cuts"]==a["strict_cuts"],"independent verified candidate clock not tied to current real native waveform and cue text")
    prior=proof.get("new_alignment") or proof.get("new_actual_alignment") or proof.get("new_strict_alignment")
    if not prior:return None
    words=prior["token_timestamps"]
    cuts,replayed=cv.acoustic_boundaries(rows,[t["token"] for t in words],[t["onset"] for t in words],len(x),rate,audio=x)
    cv.need(cuts==a["strict_cuts"] and len(replayed["boundary_evidence"])==len(rows),"archived independently strict verified actual native candidate did not revalidate")
    replayed["exact_archived_verified_candidate_clock"]={"run":a["run"],"artifact":a["artifact"]["id"],"report_sha256":a["report_sha256"],"actual_used_native_pcm_sha256":a["used_pcm_sha256"],"actual_original_token_clock_rechecked":True,"human_listened":False}
    return cuts,replayed
class PreferredAligner(cv.ParaformerAnchorAligner):
    def __init__(self,align,root):
        super().__init__(align,threads=2);self.inventory=base.read_json(root/"course/natural-technical-audit.json")["items"];self.lesson_id=None
    def align(self,x,rate,rows):
        retained=exact_prefix_alignment(self.lesson_id,x,rate,rows)
        if retained is not None:return retained
        approved=verified_candidate_clock(self.lesson_id,x,rate,rows)
        if approved is not None:return approved
        from term_prefix_anchor import align_with_term_anchors
        from natural_audit import TERMS
        terms={v["cue"]:v["terms"] for v in self.inventory if v["id"]==self.lesson_id}
        # Same exact native TiDB waveform had two real independent agreeing
        # observations and two prior successful actual boundaries; do not
        # gamble on another runner's floating recognition variability.
        if os.environ.get("NATURAL_PRIOR"):
            origin=base.read_json(Path(os.environ["NATURAL_PRIOR"])/"origin.json")
            archived=[v for v in origin.get("resegment_hints",[]) if v["id"]==self.lesson_id and v["cues"]==[r["cue"] for r in rows] and v.get("archived_cloud_clock")]
            cv.need(len(archived)<=1,"ambiguous exact recorded actual word clock")
            if archived:
                hint=recovery_hint(self.lesson_id,x,rate,rows,archived[0]["original_error"])
                cv.need(hint is not None and hint.get("archived_cloud_clock"),"exact archived native word evidence not on original failed waveform")
                from verified_term_recovery import recover
                return recover(x,rate,rows,self,terms,TERMS,hint)
        tokens,times=self.observe(x,rate)
        # Explicitly recognized equivalents, with exact left/right context and
        # actual BPE token onset. This is alignment evidence, never pronunciation proof.
        try:return align_with_term_anchors(cv.acoustic_boundaries,rows,tokens,times,len(x),rate,audio=x,term_occurrences=terms,variants=TERMS)
        except ValueError as error:
            # For a verified recovery only, attempt shared measured real-audio
            # overlapping windows. No fixed/interpolated cue boundary.
            if not os.environ.get("NATURAL_PRIOR"):raise
            m=re.search(r"\bcue ([0-9]+)$",str(error));hint=None
            if m:target=int(m[1])
            else:
                # A known original unnamed error is not authority to choose a
                # convenient cut. Only a request-bound actual prior WAV, original
                # error, exact cues/text and PCM can nominate a disputed cue.
                # The whole original gates still have to pass on two real decodes.
                hint=recovery_hint(self.lesson_id,x,rate,rows,str(error))
                if hint is None:raise
                target=hint["cue"]
            idx=next((i for i,r in enumerate(rows) if r["cue"]==target),None)
            if idx is None:raise
            if hint and hint["method"]=="reviewed-term-resample-16k":
                from verified_term_recovery import recover
                return recover(x,rate,rows,self,terms,TERMS,hint)
            from retry_window_alignment import repair_one
            from resegment_alignment import resegment
            local_error="not an internal cut"
            if idx and hint is None:
                try:return repair_one(x,rate,rows,tokens,times,idx,self)
                except ValueError as e:local_error=str(e)
            cuts,receipt=resegment(x,rate,rows,target,self)
            receipt["strict_overlap_redecode"]["failed_original_full_pass"]=str(error)
            receipt["strict_overlap_redecode"]["failed_standard_local_retry"]=local_error
            if hint is not None:receipt["strict_overlap_redecode"]["archived_failed_cue_locator"]=hint
            return cuts,receipt
def explicit_replacement(text,ctx):
    prior=os.environ.get("NATURAL_PRIOR")
    if not prior:return None
    p=Path(prior);origin=base.read_json(p/"origin.json")
    candidates=[r for r in origin.get("replace_groups",[]) if r["id"]==ctx["id"] and r["group"]==ctx["group"] and "explicit_unused_seed" in r]
    if not candidates:return None
    cv.need(len(candidates)==1,"ambiguous explicitly requested real group")
    r=candidates[0];d=p/"raw"/ctx["id"];wav=d/("group-%03d.wav"%ctx["group"]);meta=wav.with_suffix(".json");failed=d/"alignment-failures.json"
    cv.need(all(f.is_file() and not f.is_symlink() for f in (wav,meta,failed)) and base.digest(wav)==r["old_raw_sha256"] and base.digest(meta)==r["old_meta_sha256"] and base.digest(failed)==r["failure_sha256"],"explicit replacement not bound to actual prior raw and failure bytes")
    j=base.read_json(meta);prof=j["profile"];err=base.read_json(failed)
    cv.need(j["text"]==text and r["cues"]==ctx["cues"] and all(prof[k]==ctx[k] for k in ("id","group","cues","scene","capture_text_sha256")) and j["raw_wav_sha256"]==r["old_raw_sha256"] and err["id"]==ctx["id"] and err["all_aligned"] is False,"explicit replacement original group differs")
    report=[a for a in err["failures"] if a["id"]==ctx["id"] and a["group"]==ctx["group"] and a["cues"]==ctx["cues"] and a["capture_text_sha256"]==ctx["capture_text_sha256"] and a["actual_samples"]==prof["samples"] and a["error"]==r["original_failure"]]
    cv.need(len(report)==1 and r["reason"].strip(),"explicit replacement does not identify the recorded actual failure")
    cad=prof["cadence_selection"];history=cad.get("prior_attempts",[])+cad["candidates"];seeds={a["seed"] for a in history}
    cv.need(cad["selected_seed"]==prof["seed"] and cad["selected_raw_pcm16_sha256"]==prof["raw_pcm_sha256"] and seeds<={20270101,20270102,20270103} and r["explicit_unused_seed"] in {20270101,20270102,20270103}-seeds,"must use a genuinely unused fixed stock-voice seed, not blindly regenerate")
    return r,history,origin
def explicit_take(raw_take,aligner,text,ctx,path,plan):
    from adaptive_cadence import POLICY,profile,violation
    r,history,origin=plan;seed=r["explicit_unused_seed"]
    raw,rate=raw_take(text,{**ctx,"seed":seed});candidate={"seed":seed,**profile(raw,rate,text,aligner,False),"kind":"explicit one new same-stock-voice take"}
    cv.need(candidate["raw_pcm16_sha256"] not in {h["raw_pcm16_sha256"] for h in history},"new explicit waveform identical to disqualified prior take")
    report={"schema":"actual-cadence-selection/1","group":ctx["group"],"cue_ids":ctx["cues"],"text_sha256":ctx["capture_text_sha256"],"policy":POLICY,"selected_seed":seed,"selected_raw_pcm16_sha256":candidate["raw_pcm16_sha256"],"candidates":[candidate],"prior_attempts":history,
        "explicit_same_voice_repair":{"actual_prior_run":origin["origin_run"],"actual_prior_artifact":origin["diagnostic"]["id"],"exact_failure_request":r,"new_actual_calls":1,"no_other_groups_regenerated":True},
        "outside_preferred_pace":violation(candidate["units_per_second"])>0,"extreme_pace_review":candidate["source_units"]>=POLICY["minimum_units_for_retry"] and not POLICY["review_min_units_per_second"]<=candidate["units_per_second"]<=POLICY["review_max_units_per_second"],
        "human_listened":False,"limitations":"A genuinely new same-voice whole paragraph, not a verified delivery until stringent actual alignment and independent cue recognition pass; no subjective hearing claim."}
    cv.need(not path.exists(),"refusing to overwrite explicit actual replacement evidence")
    base.write_json(path,report);return raw,rate
class Engine:
    def __init__(self,model,align):
        root=Path(__file__).resolve().parent.parent;cfg=base.read_json(root/"course/preferred-erp-voice.json");preferred.validate_lock(cfg)
        m=Path(model)
        self.worker,_,self.speaker,actual_align,_=preferred.create(root,cfg,m)
        cv.need(Path(align).resolve()==actual_align.resolve(),"wrong selected actual timestamp model path")
        self.align=PreferredAligner(actual_align,root)
        from adaptive_cadence import POLICY
        cv.need(cfg["cadence_policy"]==POLICY,"unverified extreme-cadence policy")
        self.model={**cfg["provider"],"pause_policy":cfg["pause_policy"],"grouping":cfg["grouping"],"reference":cfg["reference"],"pronunciation_policy":cfg["pronunciation_policy"],"cadence_policy":cfg["cadence_policy"],"redis_reference":cfg["redis_reference"],"redis_group_seed":20270102}
        self.grouping=cfg["grouping"];self.stats=[]
    def close(self):self.worker.close()
    def synth(self,text,ctx):
        text=text.strip();cv.need(text and len(text.encode())<=2200,"paragraph outside bounded worker input")
        replacement=explicit_replacement(text,ctx)
        cached=previous_raw(self,text,ctx)
        if cached is not None:return cached
        # User-preferred ERP default seed remains identical. The shared
        # adaptive code tries a fixed alternative only for a measured severe
        # pace outlier and accepts no candidate with material lexical loss.
        from adaptive_cadence import choose
        actual_takes={}
        def raw_take(t,c):
            x,r=self.worker(t,c);actual_takes[c["seed"]]=(pcm16(x),r);return x,r
        cadence_path=self.debug/("group-%03d.cadence.json"%ctx["group"])
        started=time.monotonic()
        rawf,rate=explicit_take(raw_take,self.align,text,ctx,cadence_path,replacement) if replacement else choose(raw_take,self.align,text,ctx,cadence_path)
        elapsed=time.monotonic()-started
        decision=base.read_json(cadence_path);seed=decision["selected_seed"]
        cv.need(rate==24000 and len(actual_takes)==len(decision["candidates"]),"incorrect stock voice rate or candidate count")
        edited,receipt=preferred.reduce_excess_quiet(rawf,rate)
        raw=pcm16(rawf);used=pcm16(edited)
        cv.need(hashlib.sha256(raw.tobytes()).hexdigest()==decision["selected_raw_pcm16_sha256"],"selected actual cadence waveform differs")
        # Preserve any alternate real take locally as separate evidence, never
        # mix parts of different synthesized utterances.
        if len(actual_takes)>1:
            for cand,(a,r) in actual_takes.items():
                if cand==seed:continue
                p=self.debug/("candidate-group-%03d-%d.wav"%(ctx["group"],cand))
                with wave.open(str(p),"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(r);w.writeframes(a.tobytes())
        save_debug(self,text,ctx,raw,used,elapsed,receipt["removed_quiet_runs"],
                   {"pause_reduction":receipt,"seed":seed,"preferred_provenance":self.model["reference"],"cadence_selection":decision})
        return used,24000
    def groups(self,rows,**kwargs):return cv.group_plan(rows,**kwargs)
class ReplayEngine(Engine):
    """Origin-verified, zero-new-model-call rendering of saved actual waveforms."""
    def __init__(self,model,align):
        cv.need(os.environ.get("NATURAL_PRIOR") and os.environ.get("NATURAL_REPLAY_ONLY")=="1","replay-only must be explicitly proven")
        p=Path(os.environ["NATURAL_PRIOR"]);origin=base.read_json(p/"origin.json")
        cv.need(origin["engine"]=="qwen" and origin.get("replay_only") is True and all("saved_alternate" in r for r in origin.get("replace_groups",[])),"replay-only cannot synthesize missing or new requested takes")
        root=Path(__file__).resolve().parent.parent;cfg=base.read_json(root/"course/preferred-erp-voice.json");preferred.validate_lock(cfg)
        self.speaker=cfg["provider"]["speaker"];self.align=PreferredAligner(Path(align),root)
        from adaptive_cadence import POLICY
        cv.need(cfg["cadence_policy"]==POLICY,"unverified extreme-cadence policy")
        self.model={**cfg["provider"],"pause_policy":cfg["pause_policy"],"grouping":cfg["grouping"],"reference":cfg["reference"],"pronunciation_policy":cfg["pronunciation_policy"],"cadence_policy":cfg["cadence_policy"],"redis_reference":cfg["redis_reference"],"redis_group_seed":20270102}
        self.grouping=cfg["grouping"];self.stats=[]
    def close(self):pass
    def groups(self,rows,**kwargs):
        p=Path(os.environ["NATURAL_PRIOR"]);origin=base.read_json(p/"origin.json");split=origin.get("semantic_split")
        if not split or self.align.lesson_id!=split["id"]:
            candidates=[a for a in origin.get("approved_candidate_paragraphs",[]) if a["id"]==self.align.lesson_id and not a.get("split_final_cue")]
            if not candidates:return cv.group_plan(rows,**kwargs)
            changed={a["changed_cue"]:a for a in candidates}
            cv.need(len(changed)==len(candidates),"ambiguous reviewed actual spoken override")
            for r in rows:
                if r["cue"] in changed:cv.need(r["speech"]==changed[r["cue"]]["new_spoken_cue"],"approved current spoken source not persisted")
            baseline=[{**r,"speech":changed[r["cue"]]["original_spoken_cue"] if r["cue"] in changed else r["speech"]} for r in rows]
            oldgroups=cv.group_plan(baseline,**kwargs);bycue={r["cue"]:r for r in rows}
            cv.need(all(a["group"]<len(oldgroups) and [r["cue"] for r in oldgroups[a["group"]]]==a["cues"] for a in candidates),"reviewed native group does not match original grouping")
            return [[bycue[r["cue"]] for r in g] for g in oldgroups]
        baseline=[{**r,"speech":split["original_spoken_cue"] if r["cue"]==split["suffix_cues"][0] else r["speech"]} for r in rows]
        planned=cv.group_plan(baseline,**kwargs);bycue={r["cue"]:r for r in rows}
        cv.need(split["original_group"]<len(planned) and [r["cue"] for r in planned[split["original_group"]]]==split["original_cues"] and split["original_group"]==len(planned)-1 and bycue[split["suffix_cues"][0]]["speech"]==split["new_spoken_cue"],"exact original last native group did not match approved semantic split")
        # The original complete source grouping is fixed; only its final
        # already-measured semantic cue becomes a separate natural paragraph.
        result=[]
        for i,group in enumerate(planned):
            if i==split["original_group"]:
                result.append([bycue[c] for c in split["prefix_cues"]]);result.append([bycue[c] for c in split["suffix_cues"]])
            else:result.append([bycue[r["cue"]] for r in group])
        cv.need([r["cue"] for g in result for r in g]==[r["cue"] for r in rows],"semantic split changed original complete cue inventory")
        return result
    def synth(self,text,ctx):
        text=text.strip();cached=previous_raw(self,text,ctx)
        cv.need(cached is not None,"replay-only exact archived paragraph missing; new synthesis forbidden")
        return cached
class MergedKokoro:
    def __init__(self,model,align):
        import sherpa_onnx as sk
        import voice
        from kokoro_budget import PinnedLexiconBudget
        self.sk=sk;self.voice=fr.configure_voice(Path(__file__).resolve().parent.parent);self.align=cv.ParaformerAnchorAligner(align,threads=2)
        p=Path(model);zh=voice.lecture_lexicon(p);en=voice.lecture_english_lexicon(p)
        self.budget=PinnedLexiconBudget(p,zh,en)
        k=sk.OfflineTtsKokoroModelConfig(model=str(p/"model.int8.onnx"),voices=str(p/"voices.bin"),tokens=str(p/"tokens.txt"),lexicon=str(en)+","+str(zh))
        self.scale=float(os.environ.get("NATURAL_KOKORO_SCALE",".65"));cv.need(self.scale in {.65,1.0},"unverified native pause setting")
        c=sk.OfflineTtsConfig(model=sk.OfflineTtsModelConfig(kokoro=k,num_threads=2),max_num_sentences=1,silence_scale=self.scale)
        cv.need(c.validate(),"invalid fixed merged Kokoro engine");self.engine=sk.OfflineTts(c);self.stats=[];self.speaker=14
        self.model={"name":base.MODEL,"archive_sha256":base.MODEL_SHA256,"stock_speaker":14,"rate":24000,"voice_cloning":False,"silence_scale":self.scale,"speed":1.0,"merge_min_words":200,"merge_max_words":200,"max_wrapped_phones":480}
    def normalize(self,text):
        # Quote boundary retained as a lexical space instead of turning said
        # "tomorrow" into the unrelated verb "说明".
        return self.voice.terms(text.translate(str.maketrans({c:" " for c in "“”‘’「」『』"})))
    def groups(self,rows,**kwargs):
        # Balance semantic groups first, then conservatively split only at
        # intact original cues using the fixed model's phone count.
        out=[]
        # Preserve the same tested semantic grouping when a narrow spoken
        # name is clarified; captions and grouping boundaries stay fixed.
        inv={v:k for k,v in TERM_REPAIRS.items()}
        baseline=[{**r,"speech":inv.get(r["speech"],r["speech"])} for r in rows]
        bycue={r["cue"]:r for r in rows}
        for old_group in cv.group_plan(baseline,**kwargs):
            group=[bycue[r["cue"]] for r in old_group]
            cur=[]
            for row in group:
                trial=cur+[row];text=self.normalize("".join(r["speech"] for r in trial))
                n=self.budget.count(text)
                if n>480:
                    cv.need(cur,"single unchanged cue over fixed-model phone budget");out.append(cur);cur=[row]
                    cv.need(self.budget.count(self.normalize(row["speech"]))<=480,"single cue over budget")
                else:cur=trial
            if cur:out.append(cur)
        cv.need([r["cue"] for g in out for r in g]==[r["cue"] for r in rows],"phoneme budget lost a cue")
        return out
    def synth(self,text,ctx):
        actual=self.normalize(text);n=self.budget.count(actual);cv.need(n<=480,"fixed model token budget exceeded")
        cached=previous_raw(self,actual,ctx)
        if cached is not None:return cached
        g=self.sk.GenerationConfig();g.sid=14;g.speed=1.0;g.silence_scale=self.scale
        g.extra={"min_words_in_sentence":"200","max_words_in_sentence":"200","debug":"1"}
        started=time.monotonic();a=self.engine.generate(actual,g);elapsed=time.monotonic()-started
        x=np.asarray(a.samples,dtype=np.float32)
        cv.need(a.sample_rate==24000 and len(x)>2400 and np.isfinite(x).all(),"invalid actual merged Kokoro waveform")
        raw=np.rint(np.clip(x,-.999,.999)*32767).astype("<i2")
        save_debug(self,actual,ctx,raw,raw,elapsed,[],{"wrapped_phone_tokens":n,"frontend":self.budget.trace(actual)})
        return raw,24000
def make_engine(model,align):
    name=os.environ.get("NATURAL_VOICE_BACKEND","qwen")
    cv.need(name in {"qwen","kokoro"},"unrecognized explicitly selected voice engine")
    if os.environ.get("NATURAL_REPLAY_ONLY")=="1":
        cv.need(name=="qwen","only preferred fixed voice may replay saved audio")
        return ReplayEngine(model,align)
    return Engine(model,align) if name=="qwen" else MergedKokoro(model,align)
def narrate(lesson,engine,work):
    work=Path(work);engine.stats=[];engine.debug=work.parent/"paragraph-evidence"/lesson["id"];engine.debug.mkdir(parents=True,exist_ok=False)
    if isinstance(engine,Engine):engine.align.lesson_id=lesson["id"]
    g=getattr(engine,"grouping",{"target":112,"cap":165,"max_cues":8})
    try:report=cv.narrate(lesson,engine.synth,engine.align,work,model=engine.model,speaker=engine.speaker,pair_fn=source_pairs,target=g["target"],cap=g["cap"],max_cues=g["max_cues"],group_fn=engine.groups)
    except ValueError:
        failure=work/(lesson["id"]+".alignment-failure.json")
        if failure.is_file():base.write_json(engine.debug/"alignment-failures.json",base.read_json(failure))
        raise
    lid=lesson["id"];p=work/"timing.json";tm=base.read_json(p)
    tm["alignment_method"]=cv.BASIS;tm["alignment_uncertainty"]="Estimated lexical token onsets from actual audio, not exact separate synthesis boundaries; ambiguous alignments fail."
    base.write_json(p,tm)
    cv.need(timing_check(lesson,tm)==report["all_cues"] and report["all_cues_aligned"] is True and len(engine.stats)==report["synthesis_calls"],"incomplete actual paragraph production")
    # Retain each real phonetic timestamp receipt, measured pause profile, and
    # actual WAV/timing digest. No fabricated listening or quality score.
    pros={"schema":"v2-continuous-narration-evidence/1","id":lid,"model":engine.model,
        "cue_count":report["all_cues"],"synthetic_calls":report["synthesis_calls"],"continuous_multicue_paragraphs":report["groups_with_multiple_cues"],
        "new_actual_synthesis_calls":sum(len((x.get("cadence_selection") or {}).get("candidates",[0])) for x in engine.stats if not x.get("retained_exact_prior_pcm",False)),"reused_exact_actual_paragraphs":sum(x.get("retained_exact_prior_pcm",False) for x in engine.stats),
        "inserted_sentence_silence_samples":0,"per_cue_audio_trimming":False,"audio_sample_count":report["total_samples"],
        "pcm_sha256":base.digest(work/"speech.wav"),"wav_pcm16_sha256":report["wav_pcm16_sha256"],"timing_sha256":base.digest(p),
        "all_alignment_checks_passed":True,"human_listening_verified":False,"alignment_basis":report["alignment_basis"],"aligner_hashes":report["aligner_hashes"],
        "groups":report["groups"],"actual_acoustic_profiles":engine.stats,"limitations":["ASR timing and homophone anchors do not verify tone or human naturalness.","Actual provider generated complete semantic paragraphs without any inserted per-caption silence or cue-level trim; any bounded near-silence edits are separately measured."]}
    base.write_json(work/(lid+".prosody.json"),pros)
    (work/(lid+".speech.json")).unlink()
