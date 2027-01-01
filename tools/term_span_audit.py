"""Locate reviewed named terms as actual contiguous ASR token spans in real cue audio clocks.
Separates spelling evidence, context evidence, clock coverage, and missing/ambiguous
recognition from human pronunciation judgement. Does not change synchronized media.
"""
from __future__ import annotations
import math
from term_prefix_anchor import norm
def audit_term_span(rows,group,term_cue,term,variants,rate=24000,context_chars=4):
    """rows ordered actual final timing rows for *one* paragraph.
    group contains real token_timestamps and actual start/end sample range.
    Explicit inventory supplies one term in one cue; no fuzzy guessed variants.
    """
    if context_chars<3 or rate<=0:raise ValueError('invalid anchor settings')
    names=sorted({norm(term),*(norm(v) for v in variants.get(term,()))},key=len,reverse=True)
    if not all(names):raise ValueError('invalid known term spelling')
    row=next((r for r in rows if r['cue']==term_cue),None)
    if row is None:raise ValueError('term cue is not in paragraph')
    j=rows.index(row);part=norm(row['speech']);source=''.join(norm(r['speech']) for r in rows)
    preceding=sum(len(norm(r['speech'])) for r in rows[:j])
    literals=[]
    for name in names:
        pos=part.find(name)
        while pos>=0:
            literals.append((pos,pos+len(name),name));pos=part.find(name,pos+1)
    # Keep maximal overlapping actual source term spellings, never arbitrarily choose.
    unique=[v for v in literals if not any(q[0]<=v[0] and q[1]>=v[1] and q[1]-q[0]>v[1]-v[0] for q in literals)]
    if len(set(unique))!=1:return {'cue':term_cue,'term':term,'review':'original_spoken_name_not_uniquely_located','source_spellings':unique,'human_listened':False}
    a,b,spelling=unique[0];a+=preceding;b+=preceding
    left=source[max(0,a-context_chars):a];right=source[b:b+context_chars]
    records=group['token_timestamps'];tokens=[str(q['token']) for q in records];times=[float(q['onset']) for q in records]
    if len(tokens)!=len(times) or not tokens or not all(math.isfinite(t) and 0<=t<(group['end_sample']-group['start_sample'])/rate+.04 for t in times) or not all(x<=y for x,y in zip(times,times[1:])):raise ValueError('invalid actual ASR word timestamps')
    ts=[norm(t) for t in tokens];seen=''.join(ts);offs=[];pos=0
    for t in ts:offs.append(pos);pos+=len(t)
    candidates=[]
    for start,t in enumerate(ts):
        if not t:continue
        current=''
        for last in range(start,min(len(ts),start+16)):
            current+=ts[last]
            if len(current)>max(map(len,names)):break
            if current not in names:continue
            start_char=offs[start];end_char=start_char+len(current)
            left_ok=bool(left and seen[:start_char].endswith(left)) or (not left and start_char==0)
            right_ok=bool(right and seen[end_char:].startswith(right)) or (not right and end_char==len(seen))
            ss=group['start_sample']+round(times[start]*rate);ee=group['start_sample']+round(times[last]*rate)
            pos_state='inside_current_cue' if row['start_sample']<=ss<=ee<row['end_sample'] else 'actual_token_onsets_cross_or_outside_cue'
            candidates.append({'spelling':current,'actual_tokens':tokens[start:last+1],'actual_onsets':times[start:last+1],'token_indices':[start,last],'absolute_onset_samples':[ss,ee],'left_context_exact':left_ok,'right_context_exact':right_ok,'clock_state':pos_state})
    anchored=[q for q in candidates if q['left_context_exact'] and q['right_context_exact']]
    review='no_recognized_known_spelling' if not candidates else 'ambiguous_or_context_mismatch'
    if len(anchored)==1:review='actual_term_onsets_within_cue' if anchored[0]['clock_state']=='inside_current_cue' else 'confirmed_actual_token_clock_mismatch'
    else:
        within=[q for q in candidates if q['clock_state']=='inside_current_cue']
        if len(within)==1:review='known_spelling_inside_cue_context_not_fully_verified'
    return {'cue':term_cue,'term':term,'source_spoken_spelling':spelling,'source_left_context':left,'source_right_context':right,'cue_sample_range':[row['start_sample'],row['end_sample']],'candidates':candidates,'unique_context_anchored_candidate':anchored[0] if len(anchored)==1 else None,'review':review,'human_listened':False}
