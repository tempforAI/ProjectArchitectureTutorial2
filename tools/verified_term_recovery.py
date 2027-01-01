"""Measured term-prefix recovery for one actual archived disputed group.
No synthesized source or delivered waveform changes. The old full strict
lexical gate, one uniquely evidenced reviewed alias, two independent acoustic
crops and the actual earlier token are all required.
"""
from __future__ import annotations
import numpy as np
from scipy.signal import resample_poly
from continuous_voice import acoustic_boundaries,need
from term_prefix_anchor import project_term_prefixes
def recover(x,rate,rows,aligner,terms,variants,hint):
    need(rate==24000 and hint["method"]=="reviewed-term-resample-16k" and len(rows)==2,"wrong explicitly reviewed acoustic scope")
    target=hint["cue"];term=hint["term"];j=next(i for i,r in enumerate(rows) if r["cue"]==target)
    need(j==1 and term in terms.get(target,[]) and len(hint["crop_starts"])==2 and len(set(hint["crop_starts"]))==2,"wrong actual reviewed term or crop plan")
    spelled=hint["spoken_variant"];need(rows[j]["speech"].startswith(spelled+" ") and rows[j]["caption"].startswith(term+" ") and rows[j]["speech"][len(spelled):]==rows[j]["caption"][len(term):],"reviewed alias not the exact existing caption/spoken source equivalence")
    scoped={term:(spelled,term)}
    n=len(x);obs=[]
    for start in [0]+hint["crop_starts"]:
        need(type(start) is int and 0<=start<n and (start==0 or start<.6*n),"invalid actual audio crop")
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
    return cuts,receipt
