"""Measured term-prefix recovery for one actual archived disputed group.
No synthesized source or delivered waveform changes. The old full strict
lexical gate, one uniquely evidenced reviewed alias, two independent acoustic
crops and the actual earlier token are all required.
"""
from __future__ import annotations
import hashlib,json
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from continuous_voice import acoustic_boundaries,need
from term_prefix_anchor import project_term_prefixes
def observed_windows(x,rate,rows,hint):
    # The same official raw native 439680 samples were independently read in
    # two real cloud processes. All three common acoustic token arrays agree
    # byte-for-byte; the second read provides an extra confirming window,
    # plus two honestly retained unsuccessful observations. Replay the real
    # word evidence and the original strict gate, never guess from captions.
    spec=hint.get("archived_cloud_clock")
    if not spec:return None,None
    need(hint["term"]=="TiDB" and hint["cue"]==48 and [r["cue"] for r in rows]==[47,48] and len(x)==439680 and rate==24000,"wrong exact archived TiDB scope")
    pcm=np.rint(np.asarray(x,dtype=np.float64)*32768).clip(-32768,32767).astype("<i2").tobytes()
    digest=hashlib.sha256(pcm).hexdigest()
    need(digest==hint.get("used_pcm_sha256")=="c56124eb36644692027c217b6ca69b1d0faa640a3144e78dc22f7ba1b2340615","wrong actual archived native word clock PCM")
    expected_paths=["course/natural-clock-evidence/mysql-tidb-observed-first.json","course/natural-clock-evidence/mysql-tidb-projected-first.json","course/natural-clock-evidence/mysql-tidb-observed-independent-second.json"]
    need([a["path"] for a in spec]==expected_paths,"wrong explicitly recorded two actual independent observation sources")
    root=Path(__file__).resolve().parent.parent;values=[]
    for a in spec:
        path=root/a["path"];raw=path.read_bytes()
        need(hashlib.sha256(raw).hexdigest()==a["sha256"],"actual archived clock evidence bytes differ")
        values.append(json.loads(raw))
    old,projected,new=values;source=[r["speech"] for r in rows]
    need(old["used_pcm_sha256"]==projected["original_used_pcm_sha256"]==new["used_pcm_sha256"]==digest and old["source_rows"]==new["source"]==source and old["exact_speech_inventory_sha256"]==new["speech_inventory_sha256"]=="54e0f0097e6bc0fd777dae547bef307c79bd0a0b05b6cfec1ebf52db51e2e829" and new["raw_wav_sha256"]==hint["old_raw_sha256"] and new["artifact"]==18434157955 and all(v["human_listened"] is False for v in values) and new["new_synthesis"]==0,"actual independent cloud evidence not bound to exact raw native/source")
    before={v["window"][0]:v for v in old["observations"]};after={v["window"][0]:v for v in new["actual_observations"]}
    need(set(before)=={0,96000,48000} and set(after)=={0,96000,48000,24000,72000,120000} and all(before[k]["actual_tokens"]==after[k]["actual_tokens"] and before[k]["actual_onsets"]==after[k]["absolute_onsets"] for k in before),"actual repeated independent token observations do not agree")
    need(all(after[k]["unique_exact_context_anchor"] is True for k in (0,96000,48000,24000)) and all(after[k]["unique_exact_context_anchor"] is False for k in (72000,120000)) and projected["cuts"]==new["full_projected_strict_cuts"]==[0,235440] and projected["base_proof"]==new["full_projected_strict_evidence"],"actual archive original strict clock or unsuccessful crop evidence differs")
    out=[]
    for k in (0,96000,48000,24000):
        q=after[k]
        need(q["window"]==[k,len(x)] and q["anchor_samples"][0]==hint["expected_early_sample"]==235200 and q["anchor_tokens"]==["ti@@","d","b"] and q["left"]==["的","库","和","表"] and q["right"]==["本","身","就","是"],"archived independent actual term/context evidence differs")
        out.append((k,q["actual_tokens"],q["absolute_onsets"]))
    evidence={"schema":"two-independent-real-cloud-word-observation-replay/1","source_files":spec,"exact_current_used_pcm_sha256":digest,"independent_processes":2,"three_common_actual_token_arrays_equal":True,"additional_confirming_crop_samples":24000,"unsuccessful_actual_crops_retained_samples":[72000,120000],"source_native_artifact":new["artifact"],"human_listened":False}
    return out,evidence

def recover(x,rate,rows,aligner,terms,variants,hint):
    need(rate==24000 and hint["method"]=="reviewed-term-resample-16k" and len(rows)==2,"wrong explicitly reviewed acoustic scope")
    target=hint["cue"];term=hint["term"];j=next(i for i,r in enumerate(rows) if r["cue"]==target)
    need(j==1 and term in terms.get(target,[]) and len(hint["crop_starts"])==2 and len(set(hint["crop_starts"]))==2,"wrong actual reviewed term or crop plan")
    spelled=hint["spoken_variant"];need(rows[j]["speech"].startswith(spelled+" ") and rows[j]["caption"].startswith(term+" ") and rows[j]["speech"][len(spelled):]==rows[j]["caption"][len(term):],"reviewed alias not the exact existing caption/spoken source equivalence")
    scoped={term:(spelled,term)}
    n=len(x);obs=[]
    recorded,archived_evidence=observed_windows(x,rate,rows,hint)
    actual_windows=recorded if recorded is not None else [(start,None,None) for start in [0]+hint["crop_starts"]]
    for start,tt,ts in actual_windows:
        need(type(start) is int and 0<=start<n and (start==0 or start<.6*n),"invalid actual audio crop")
        if tt is None:
            y=resample_poly(np.asarray(x[start:],dtype=np.float32),2,3).astype(np.float32)
            tt,ts=aligner.observe(y,16000);ts=[float(t)+start/rate for t in ts]
        temporary,anchors=project_term_prefixes(rows,tt,ts,{target:[term]},scoped)
        need(len(anchors)==1 and anchors[0]["cue"]==target and anchors[0]["term"]==term,"real crop lacks unique reviewed alias and exact adjacent context")
        a=anchors[0];on=round(a["actual_token_onsets"][0]*rate)
        need(start+round(.2*rate)<on<n-round(.2*rate),"reviewed target onset near unstable crop edge")
        obs.append({"window_samples":[start,n],"token_timestamps":[{"token":t,"onset":u} for t,u in zip(tt,ts)],"anchor":a,"actual_first_token_sample":on})
        if start==0:
            cuts,receipt=acoustic_boundaries(temporary,tt,ts,n,rate,audio=x)
    a=obs[0]["anchor"];first=obs[0]["actual_first_token_sample"];ev=receipt["boundary_evidence"][j];later=cuts[j]
    need(all(v["anchor"]["observed_reviewed_variant"]==a["observed_reviewed_variant"] and v["anchor"]["actual_tokens"]==a["actual_tokens"] and v["anchor"]["exact_left_context"]==a["exact_left_context"] and v["anchor"]["exact_right_context"]==a["exact_right_context"] and abs(v["actual_first_token_sample"]-first)<=round(.02*rate) for v in obs[1:]),"independent crops do not corroborate actual earliest term onset")
    need(first==hint["expected_early_sample"] and 0<later-first<=round(.02*rate) and ev["original_lexical_anchor_sample"]==first and ev["voicing_onset_sample"]==later and ev["measured_preceding_quiet_ms"]>=150 and ev["first_match"]==0 and ev["last_match"]==ev["reference_units"]-1 and ev["lexical_or_homophone_matched_units"]==ev["reference_units"],"actual strict base clock did not prove the recorded early lexical onset")
    # Starting at the earlier real token avoids losing a faint initial consonant.
    # The original sample timeline is unchanged; this is exactly one 10ms repair
    # with the independent observations, never interpolated or hardcoded by caption length.
    need(cuts[j-1]+round(.15*rate)<first and n-first>=round(.15*rate),"actual conservative boundary invalid")
    cuts[j]=first;ev.update(original_reference_units=a["original_reference_units"],source="actual earlier reviewed-term first token with two independent crop confirmations; conservative before measured RMS onset",boundary_sample=first,reviewed_term_prefix_anchor=a,conservative_early_term_clock={"original_base_cut":later,"accepted_earlier_real_token":first,"delta_samples":later-first})
    receipt["reviewed_term_prefix_anchors"]=[a]
    receipt["strict_resampled_term_recovery"]={"schema":"actual-reviewed-term-crop-recovery/1","archived_hint":hint,"actual_observations":obs,"unchanged_pcm":True,"all_original_base_lexical_gates_passed":True,"human_listened":False}
    if archived_evidence is not None:receipt["strict_resampled_term_recovery"]["independent_recorded_clock_revalidated"]=archived_evidence
    return cuts,receipt
