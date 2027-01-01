"""Objective whole-film speech quality screening. Never equate machine scores with ears."""
from __future__ import annotations
import json, math, re, subprocess, unicodedata
from pathlib import Path
import numpy as np
import batch_render as base
TERMS={
    "Java":("java","加瓦","加哇","爪哇"),"Python":("python","派森","派逊"),
    "JSON":("json","jason"),"XML":("xml",),"SOAP":("soap","sop"),
    "Redis":("redis","瑞迪斯","瑞德斯","瑞地斯"),"Kafka":("kafka","卡夫卡"),
    "MySQL":("mysql",),"PostgreSQL":("postgresql","postgres"),"RabbitMQ":("rabbitmq",),
    "RocketMQ":("rocketmq",),"Nginx":("nginx","enginex"),"Kubernetes":("kubernetes","k8s","k八s"),
    "Docker":("docker",),"Elasticsearch":("elasticsearch",),"MongoDB":("mongodb",),
    "ZooKeeper":("zookeeper",),"OpenTelemetry":("opentelemetry",),
}
def norm(x):return "".join(c for c in unicodedata.normalize("NFKC",x).casefold() if c.isalnum())
def decode(p):
    a=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(p),"-map","0:a:0","-ar","24000","-ac","1","-f","s16le","-"],timeout=300)
    return np.frombuffer(a,dtype="<i2").astype(np.float32)/32768
def stats(a):
    import parselmouth
    rate=24000;hop=240;seconds=len(a)/rate;frames=a[:len(a)//hop*hop].reshape(-1,hop)
    rms=np.sqrt(np.mean(frames*frames,axis=1));quiet=rms<10**(-38/20)
    transitions=np.flatnonzero(np.diff(np.r_[False,quiet,False]))
    intervals=[(int(x),int(y)) for x,y in zip(transitions[::2],transitions[1::2]) if y-x>=16 and x>0 and y<len(quiet)]
    p=parselmouth.Sound(a,sampling_frequency=rate).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520)
    f=p.selected_array["frequency"];t=p.xs();voiced=f>0;semi=np.full_like(f,np.nan);semi[voiced]=12*np.log2(f[voiced]/440)+69
    resets=[]
    for x,y in intervals:
        before=semi[(t>=x/100-.22)&(t<x/100)&voiced];after=semi[(t>y/100)&(t<=y/100+.22)&voiced]
        if len(before)>2 and len(after)>2:resets.append(float(np.median(after)-np.median(before)))
    gaps=[(y-x)/100 for x,y in intervals]
    long=[{"start":x/100,"end":y/100,"seconds":(y-x)/100} for x,y in intervals if y-x>=120]
    return {"seconds":seconds,"internal_quiet_pauses_ge160ms":len(gaps),"pauses_per_minute":len(gaps)*60/seconds,
            "pause_median_seconds":float(np.median(gaps)) if gaps else 0,"longest_internal_pause_seconds":max(gaps,default=0),
            "internal_pauses_ge1_2s":long,"audio_quiet_fraction":float(np.mean(quiet)),
            "voiced_fraction":float(np.mean(voiced)),"pitch_p10_p90_span_semitones":float(np.nanpercentile(semi,90)-np.nanpercentile(semi,10)) if voiced.any() else None,
            "pitch_reset_median_semitones":float(np.median(resets)) if resets else None,
            "pitch_reset_evidence_count":len(resets)}
def term_audit(root,lid,tm,pros,screen):
    inventory=base.read_json(root/"course/natural-technical-audit.json")
    results=[]
    for item in [x for x in inventory["items"] if x["id"]==lid]:
        line=tm["lines"][item["cue"]-1]
        base.require(line["caption"]==item["caption"],"technical audit cue changed")
        g=pros["groups"][line["paragraph"]]
        a=(line["start_sample"]-g["start_sample"])/24000;b=(line["end_sample"]-g["start_sample"])/24000
        tokens=[x["token"] for x in g["token_timestamps"] if a-.040<=x["onset"]<=b+.040]
        primary="".join(tokens).replace("@@","")
        independent=screen["cues"][item["cue"]-1]["recognized"]
        from term_span_audit import audit_term_span
        rows=[r for r in tm["lines"] if r["paragraph"]==line["paragraph"]]
        for term in item["terms"]:
            span=audit_term_span(rows,g,item["cue"],term,TERMS)
            variants=tuple(norm(x) for x in TERMS.get(term,(term,)))
            detected=[any(v in norm(value) for v in variants) for value in (primary,independent)]
            results.append({"cue":item["cue"],"term":term,"caption":item["caption"],"actual_timestamp_recognition":primary,
                            "actual_independent_recognition":independent,"recognized_variant_evidence":detected,"actual_term_span":span,
                            "review_state":"both_have_variant" if all(detected) else "one_has_variant" if any(detected) else "needs_content_or_pronunciation_review"})
    return results
def polyphone_audit(root,lid,pros):
    inventory=root/"course/natural-polyphone-audit.json"
    if not inventory.is_file():return None
    expected={x["word"]:x["expected_phone_tokens"] for x in base.read_json(inventory)["items"] if any(p["id"]==lid for p in x["positions"])}
    items=[]
    if not any(p.get("frontend") is not None for p in pros["actual_acoustic_profiles"]):
        # The selected Qwen voice has no exposed fixed contextual phoneme trace.
        # Flag actual lexical matches from its real speech instead of importing
        # old Kokoro dictionary decisions and pretending to verify tone.
        for profile,g in zip(pros["actual_acoustic_profiles"],pros["groups"],strict=True):
            text=profile.get("actual_synthesis_text","")
            recognized=norm("".join(t["token"].replace("@@","") for t in g["token_timestamps"]))
            for word in expected:
                n=text.count(word)
                if n:items.append({"group":profile["group"],"word":word,"literal_context_positions":n,"actual_timestamp_recognized_count":recognized.count(word),"review_state":"lexical_context_detected" if recognized.count(word)>=n else "review_context_not_exactly_recognized"})
        return {"frontend_phoneme_trace_available":False,"items":items,"method":"Actual contextual Mandarin recognition only; selected stock Qwen voice has no fixed lexicon trace. Does not verify tones or subjective listening."}
    for profile in pros["actual_acoustic_profiles"]:
        front=profile.get("frontend")
        if front is None:continue
        text=profile.get("actual_synthesis_text","")
        matches=front["lexicon_matches"]
        for word,phones in expected.items():
            n=text.count(word)
            if not n:continue
            exact=[p for w,p in matches if w==word];expanded=[{"word":w,"phones":p} for w,p in matches if w!=word and word in w]
            items.append({"group":profile["group"],"word":word,"literal_context_positions":n,"expected_phones":phones,
              "exact_frontend_matches":exact,"longer_context_matches":expanded,
              "exact_expected_count":sum(x==phones for x in exact),
              "review_state":"all_literal_positions_have_exact_expected_frontend_mapping" if len(exact)==n and all(x==phones for x in exact) else "review_overlapping_or_unmatched_context"})
    return {"items":items,"method":"Pinned independently validated lexicon phone budget for actual model input; longer lexical tokens may intentionally supersede substrings. This is not evidence that human listeners heard the actual tone correctly."}
def audit(root,lid,folder):
    folder=Path(folder);p=folder/(lid+".prosody.json");pros=base.read_json(p)
    tm=base.read_json(folder/("timing.json" if (folder/"timing.json").is_file() else lid+".timing.json"));screen=base.read_json(folder/(lid+".asr.json"))
    old=root/"videos"/lid/(lid+".mp4");new=folder/(lid+".mp4")
    base.require(old.is_file() and new.is_file(),"missing baseline or actual final audio")
    before=stats(decode(old));after=stats(decode(new));terms=term_audit(root,lid,tm,pros,screen)
    suspicious=[]
    for g in pros["groups"]:
        source=norm(g["text"]);observed=norm("".join(t["token"].replace("@@","") for t in g["token_timestamps"]))
        extras={c:observed.count(c)-source.count(c) for c in "嗯呃哼啊诶唉" if observed.count(c)>source.count(c)}
        repeats=[m.group(0) for m in re.finditer(r"([\u3400-\u9fff])\1{2,}",observed) if m.group(0) not in source]
        if extras or repeats:suspicious.append({"group":g["group"],"cues":g["cues"],"possible_unwritten_fillers":extras,"possible_unwritten_repeats":repeats})
    pros["whole_film_objective_screen"]={"contextual_polyphone_frontend_audit":polyphone_audit(root,lid,pros),"possible_added_fillers_or_repeats":suspicious,"old_actual_mp4_sha256":base.digest(old),"new_actual_mp4_sha256":base.digest(new),"old":before,"new":after,
        "actual_technical_term_recognition":terms,"limitations":"Acoustic measures compare actual decoded films, not naturalness or voice taste. Recognizer matches cannot verify tone, accent, or English pronunciation. A missing recognized variant is a review flag, not conclusive mispronunciation. No human listening asserted."}
    base.write_json(p,pros)
    print(json.dumps({"id":lid,"old_seconds":before["seconds"],"new_seconds":after["seconds"],"old_pitch_reset":before["pitch_reset_median_semitones"],"new_pitch_reset":after["pitch_reset_median_semitones"],"long_pauses":len(after["internal_pauses_ge1_2s"]),"term_review":sum(x["review_state"]=="needs_content_or_pronunciation_review" for x in terms)},ensure_ascii=False),flush=True)
