"""Strict reviewed-term prefix lexical anchors for continuously generated audio.
This module never changes source narration or audio. A temporary alignment-only
reference may use a reviewed observed spelling, with uniquely matched neighboring
context and the actual first ASR token onset. No timestamp interpolation.
Only used for explicit inventoried term occurrences at internal cue beginnings.
"""
from __future__ import annotations
import copy,re,unicodedata,math
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',str(s)).casefold() if c.isalnum())
def need(q,msg):
 if not q:raise ValueError(msg)
def project_term_prefixes(rows,tokens,times,term_occurrences,variants,context_chars=4):
    """Return a temporary reference and auditable exact token anchors.

    term_occurrences maps actual cue number -> iterable of reviewed term names.
    variants maps those names -> explicitly reviewed equivalent spellings only.
    The raw ASR tokens and timestamps are NEVER changed; ambiguous or unsupported
    spellings get no projection, so the base strict alignment still decides.
    """
    need(len(tokens)==len(times)>0 and all(math.isfinite(t) for t in times) and all(a<=b for a,b in zip(times,times[1:])),'invalid actual ASR token timestamps')
    need(context_chars>=3,'not enough lexical context')
    projected=copy.deepcopy(rows);observations=[norm(v) for v in tokens]
    observed=''.join(observations);offsets=[];pos=0
    for t in observations:offsets.append(pos);pos+=len(t)
    anchors=[]
    for j,row in enumerate(rows):
        if j==0:continue # actual paragraph edge remains the zero sample; no inferred cut
        source=norm(row['speech']);left=norm(rows[j-1]['speech'])
        if len(left)<2:continue
        accepted=[]
        for term in term_occurrences.get(row['cue'],[]):
            names=sorted({norm(term),*(norm(v) for v in variants.get(term,()))},key=len,reverse=True)
            # A named term may be a reviewed Chinese spelling in the approved speech;
            # only an exact prefix match is eligible for an onset adjustment.
            prefix=next((v for v in names if source.startswith(v)),None)
            if prefix is None or not prefix:continue
            right=source[len(prefix):]
            # Exact neighboring context, not free-form approximate phonetic matching.
            if len(right)<3:continue
            before=left[-min(context_chars,len(left)):];after=right[:min(context_chars,len(right))]
            matches=[]
            for begin,t0 in enumerate(observations):
                if not t0:continue
                if not observed[:offsets[begin]].endswith(before):continue
                candidate=''
                for end in range(begin,min(len(tokens),begin+12)):
                    candidate+=observations[end]
                    if len(candidate)>max(map(len,names)):break
                    if not candidate:continue
                    if candidate in names and observed[offsets[begin]+len(candidate):].startswith(after):
                        matches.append((begin,end,candidate))
            # The actual phrase and both adjacent language anchors must be unique
            # in this observed paragraph. No best guess, no rescue through broad aliases.
            unique={(a,b,v) for a,b,v in matches}
            if len(unique)!=1:continue
            begin,end,variant=next(iter(unique))
            if variant==prefix:continue # no projection necessary for exact original term
            accepted.append({'cue':row['cue'],'term':term,'source_prefix':prefix,'observed_reviewed_variant':variant,
                'actual_token_indices':list(range(begin,end+1)), 'actual_tokens':list(tokens[begin:end+1]),
                'actual_token_onsets':[float(t) for t in times[begin:end+1]],'exact_left_context':before,
                'exact_right_context':after,'original_reference_units':source,'alignment_reference_units':variant+right})
        if len(accepted)!=1:continue
        anchor=accepted[0]
        # Text is projected only in a private copy passed to the aligner, never
        # in captions, source script, actual synthesized source, or raw token evidence.
        projected[j]['speech']=anchor['alignment_reference_units'];anchors.append(anchor)
    return projected,anchors

def align_with_term_anchors(base_align,rows,tokens,times,n,rate,*,audio,term_occurrences,variants,context_chars=4):
    """Use the existing strict aligner and its full lexical/acoustic gates unchanged.

    The only extra authority is an explicit, uniquely evidenced spelling equivalence
    at a reviewed cue prefix. Require the returned cut to equal the real term's first
    token onset; if the base aligner would cut after the name again, reject.
    """
    temporary,anchors=project_term_prefixes(rows,tokens,times,term_occurrences,variants,context_chars)
    cuts,receipt=base_align(temporary,tokens,times,n,rate,audio=audio)
    need(len(cuts)==len(rows) and len(receipt['boundary_evidence'])==len(rows),'wrong original cue inventory')
    positions={r['cue']:i for i,r in enumerate(rows)}
    for a in anchors:
        j=positions[a['cue']];boundary=round(a['actual_token_onsets'][0]*rate)
        need(cuts[j]==boundary,'alignment must begin at actual reviewed-term first token; cannot cut inside it')
        ev=receipt['boundary_evidence'][j]
        need(ev['cue']==a['cue'],'wrong cue evidence')
        ev['original_reference_units']=a['original_reference_units']
        ev['source']='actual reviewed-language term first token, uniquely bracketed by exact neighboring lexical context'
        ev['reviewed_term_prefix_anchor']=a
    receipt['reviewed_term_prefix_anchors']=anchors
    receipt['term_anchor_limitations']='Only explicitly inventoried equivalent spellings, not a pronunciation verdict. Actual ASR token onsets are estimates; no source or waveform changes.'
    return cuts,receipt
