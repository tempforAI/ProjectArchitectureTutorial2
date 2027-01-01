#!/usr/bin/env python3
"""Aggregate actual rendered-course cadence and pronunciation screening evidence.
No scores are converted into a subjective naturalness verdict or hearing claim."""
from __future__ import annotations
import argparse, json, statistics
from pathlib import Path
import batch_render as base
def avg(v):return round(statistics.mean(v),4) if v else None
def med(v):return round(statistics.median(v),4) if v else None
def report(root):
    root=Path(root);rows=[];terms=[];poly=[];unmeasured=[];suspects=[];extremes=[];calls=0
    for lid in base.IDS:
        folder=root/"videos"/lid
        if not folder.is_dir():folder=root/lid
        path=folder/(lid+".prosody.json")
        if not path.is_file():unmeasured.append(lid);continue
        p=base.read_json(path);scr=p.get("whole_film_objective_screen")
        if not scr:unmeasured.append(lid);continue
        qa=base.read_json(folder/(lid+".qa.json"));after=scr["new"];before=scr["old"]
        row={"id":lid,"old_seconds":before["seconds"],"new_seconds":after["seconds"],"cue_count":p["cue_count"],"actual_paragraph_groups":p["synthetic_calls"],"old_pause_rate":before["pauses_per_minute"],"new_pause_rate":after["pauses_per_minute"],
             "old_reset":before["pitch_reset_median_semitones"],"new_reset":after["pitch_reset_median_semitones"],"old_pitch_span":before["pitch_p10_p90_span_semitones"],"new_pitch_span":after["pitch_p10_p90_span_semitones"],"old_longest_pause":before["longest_internal_pause_seconds"],"new_longest_pause":after["longest_internal_pause_seconds"],
             "actual_long_pauses":after["internal_pauses_ge1_2s"],"all_measured_checks_passed":qa["passed"]}
        rows.append(row)
        terms.extend({**x,"id":lid} for x in scr.get("actual_technical_term_recognition",[]))
        p_audit=scr.get("contextual_polyphone_frontend_audit") or {};poly.extend({**x,"id":lid} for x in p_audit.get("items",[]))
        suspects.extend({**x,"id":lid} for x in scr.get("possible_added_fillers_or_repeats",[]))
        for g in p["actual_acoustic_profiles"]:
            cad=g.get("cadence_selection") or {};calls+=len(cad.get("candidates",[0]))
            if cad.get("extreme_pace_review"):extremes.append({"id":lid,"group":g["group"],"selected":cad["selected_seed"],"candidates":cad["candidates"]})
    review=[x for x in terms if x["review_state"]=="needs_content_or_pronunciation_review" or x.get("actual_term_span",{}).get("review")=="confirmed_actual_token_clock_mismatch"]
    return {"actual_measured_lessons":len(rows),"not_yet_measured":unmeasured,"actual_total_cues":sum(x["cue_count"] for x in rows),"actual_total_paragraph_groups":sum(x["actual_paragraph_groups"] for x in rows),"actual_candidate_takes_including_extreme_retry":calls,
            "old_total_seconds":sum(x["old_seconds"] for x in rows),"new_total_seconds":sum(x["new_seconds"] for x in rows),"median_old_pause_rate":med([x["old_pause_rate"] for x in rows]),"median_new_pause_rate":med([x["new_pause_rate"] for x in rows]),
            "median_old_reset":med([x["old_reset"] for x in rows if x["old_reset"] is not None]),"median_new_reset":med([x["new_reset"] for x in rows if x["new_reset"] is not None]),
            "actual_technical_positions_reviewed_by_machine":len(terms),"technical_review_items":review,"contextual_mandarin_lexical_audit":poly,"possible_added_filler_or_repetition":suspects,"extreme_pace_groups":extremes,"actual_lesson_profiles":rows,
            "reference":{"actual_user_preferred_erp_wav_sha256":"4adb084d02f0e317984048ad7620104fb215ae3bf91323a32de8f732e39530da","seconds":45.111,"actual_user_preference":True,"note":"The preferred sample itself has 21 quiet pauses >=160ms (27.93/min), median 0.61s, longest 0.84s, F0 span 11.10 and median reset 4.71 semitones. More or fewer pauses alone are not a naturalness score."},"human_listening_verified":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--media",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    x=report(a.media);base.write_json(a.out,x);print(json.dumps({k:v for k,v in x.items() if k not in ("actual_lesson_profiles","technical_review_items","contextual_mandarin_lexical_audit","possible_added_filler_or_repetition","extreme_pace_groups")},ensure_ascii=False))
