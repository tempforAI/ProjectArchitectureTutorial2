"""Retain a verified prior candidate waveform for one successful lesson group.
Other native speech files are unavailable; replay their exact previous selected seeds
once, log actual hash comparisons, and send the result through normal whole-film QA.
Never label decoded AAC or re-rendered nonmatching PCM as archived original raw.
"""
import argparse,hashlib,json,os,re,sys,time,wave,zipfile,stat,subprocess
from pathlib import Path
import numpy as np
def need(x,msg):
 if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(p.read_bytes())
def read(p):return json.loads(p.read_text())
def native_json(z):
 if isinstance(z,np.generic):return z.item()
 if isinstance(z,np.ndarray):return z.tolist()
 raise TypeError('unexpected non-JSON type '+type(z).__name__)
def save(p,obj):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False,default=native_json)+'\n')
def pcm(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def wave16(p):
 need(p.is_file() and not p.is_symlink(),'unsafe wave')
 with wave.open(str(p),'rb') as f:
  need((f.getnchannels(),f.getsampwidth(),f.getframerate())==(1,2,24000),'wrong actual native wave format');return np.frombuffer(f.readframes(f.getnframes()),'<i2').copy()
def verify_zip(p,expected):
 need(p.stat().st_size==expected['zip_bytes'] and digest(p)==expected['zip_sha256'],'wrong exact official zip')
 z=zipfile.ZipFile(p);a=z.infolist();need(len(a)<80 and len(set(z.namelist()))==len(a) and sum(q.file_size for q in a)<80_000_000,'wrong actual archive inventory')
 for f in a:
  p=Path(f.filename);need(not p.is_absolute() and '..' not in p.parts and (f.external_attr>>16&0o170000) in (0,stat.S_IFREG,stat.S_IFDIR),'unsafe ZIP')
 return z
def prepare(conf,oldzip,pilotzip,proof_file,prior):
 c=conf;old=c['old'];cand=c['candidate'];need(c['schema']=='targeted-successful-lesson/1' and (cand['source_group_text_unchanged'] or c.get('spoken_spacing_change')) and c['other_groups']['one_actual_generation_per_other_group'],'unsupported targeted replay request')
 need(digest(proof_file)==cand['independent_proof_sha256'],'unbound actual independent candidate proof');prf=read(proof_file)
 need(prf['official_artifact']==cand['artifact'] and prf['source_run']==cand['run'] and prf['raw_pcm_sha256']==cand['raw_pcm_sha256'] and prf['used_pcm_sha256']==cand['used_pcm_sha256'] and prf['strict_reconstructed_cuts']==cand['strict_cuts'],'actual independent proof identity mismatch')
 need(prf['old_aac_clips_bound_to_original_mp4'] is True and prf['human_listened'] is False,'improper claim of original native speech')
 prior=Path(prior);prior.mkdir(parents=True,exist_ok=False);target=prior/'targeted';target.mkdir()
 with verify_zip(oldzip,old) as z:
  m=z.read('batch-'+old['batch']+'.json');need(sha(m)==old['batch_manifest_sha256'],'origin batch manifest differs');b=json.loads(m)
  need(b['source']==old['source'] and b['run']==old['run'] and b['complete'] is True and len(b['records'])==2 and {q['id'] for q in b['records']}=={old['companion'],old['lesson']},'origin batch membership invalid')
  for record in b['records']:
   lid=record['id'];d=prior/'complete'/lid if lid==old['companion'] else target/'original';d.mkdir(parents=True)
   need(len(record['files'])==8,'must retain exact origin eight-file record')
   for n,f in record['files'].items():
    by=z.read(lid+'/'+n);need(len(by)==f['bytes'] and sha(by)==f['sha256'],'origin official file digest differs '+n)
    (d/n).write_bytes(by)
 lid=old['lesson'];o=target/'original';pro=read(o/(lid+'.prosody.json'));tm=read(o/(lid+'.timing.json'));need(pro['audio_sample_count']==tm['total_samples'] and pro['timing_sha256']==digest(o/(lid+'.timing.json')),'old target actual clock differs')
 gs=pro['groups'];profiles=pro['actual_acoustic_profiles'];need(len(gs)==len(profiles)==old['group_count']==c['other_groups']['expected_new_actual_calls']+1,'old group inventory differs')
 g=gs[old['target_group']];v=profiles[old['target_group']];idx=old['target_group']
 need(g['cues']==v['cues']==old['target_cues'] and g['pcm16_sha256']==v['used_pcm_sha256']==old['old_target_used_pcm_sha256'] and v['raw_pcm_sha256']==old['old_target_raw_pcm_sha256'] and v['seed']==old['old_target_seed'] and g['capture_text_sha256']==old['old_target_capture_text_sha256'] and sha(g['text'].encode())==old['old_target_capture_text_sha256'],'wrong actual old selected target group')
 selected=tuple(a['seed'] for a in v['cadence_selection']['candidates'])
 spacing=c.get('spoken_spacing_change')
 if spacing:need(cand['source_group_text_unchanged'] is False and cand['seed']==old['old_target_seed'],'spacing trial must use same previously selected seed with different real input text')
 else:need(cand['source_group_text_unchanged'] is True and cand['seed'] not in selected,'unchanged-text candidate seed was already tried in the old producer')
 rows=[tm['lines'][n-1] for n in g['cues']];need(sha(json.dumps([a['speech'] for a in rows],ensure_ascii=False,separators=(',',':')).encode())==old['old_target_speech_inventory_sha256'],'old speech inventory changed')
 if spacing:
  # Only the one actually user-approved CQRS spelling and no change to letters,
  # words, punctuation, caption or any other cue is authorized in this mode.
  need(old['lesson']=='ch02-08-cqrs-event-sourcing' and old['target_cues']==[8,9,10,11] and spacing['cue']==9 and spacing['old']=='这种分工常写成 CQRS。' and spacing['new']=='这种分工常写成 C Q R S。' and spacing['caption']=='这种分工常写成 CQRS。','unreviewed spoken-only spacing change')
  need(spacing['old'].replace(' ','')==spacing['new'].replace(' ',''),'different source words')
  hit=[a for a in rows if a['cue']==spacing['cue']]
  need(len(hit)==1 and hit[0]['speech']==spacing['old'] and hit[0]['caption']==spacing['caption'],'old source spacing preimage differs')
  expected=[spacing['new'] if a['cue']==spacing['cue'] else a['speech'] for a in rows]
  need(''.join(expected)==spacing['candidate_input'] and sha(spacing['candidate_input'].encode())==spacing['candidate_capture_text_sha256'] and sha(json.dumps(expected,ensure_ascii=False,separators=(',',':')).encode())==spacing['candidate_speech_inventory_sha256'],'new actual candidate text proof differs')
  need(prf['candidate_capture_text_sha256']==spacing['candidate_capture_text_sha256'] and prf['candidate_speech_inventory_sha256']==spacing['candidate_speech_inventory_sha256'] and prf['actual_original_captions_unchanged'] and prf['exact_semantic_equivalence_whitespace_only'],'candidate real spacing proof differs')

 with verify_zip(pilotzip,cand) as z:
  for k,s in [('raw_file','raw_file_sha256'),('used_file','used_file_sha256')]:
   q=z.read(cand[k]);need(sha(q)==cand[s],'candidate actual WAV differs');(target/cand[k]).write_bytes(q)
 raw=wave16(target/cand['raw_file']);used=wave16(target/cand['used_file'])
 need(sha(raw.tobytes())==cand['raw_pcm_sha256'] and sha(used.tobytes())==cand['used_pcm_sha256'],'candidate real PCM differs')
 save(prior/'origin.json',{'engine':'qwen','origin_source':old['source'],'origin_run':old['run'],'origin_artifact':old['artifact'],'origin_zip_sha256':old['zip_sha256'],'replace_groups':[],'targeted_successful_lesson':lid,'candidate_actual_producer':cand})
 save(target/'request.json',c);(target/'independent-proof.json').write_bytes(proof_file.read_bytes())
 return prior
def render_with_replay(root,prior,model,align,asr,work,dist):
 import natural_voice as v, natural_revision as nr
 from adaptive_cadence import POLICY, units, profile as actual_profile
 import natural_voice_provider as preferred
 target=prior/'targeted';c=read(target/'request.json');old=c['old'];cand=c['candidate'];lid=old['lesson'];d=target/'original';pro=read(d/(lid+'.prosody.json'))
 groups=pro['groups'];profiles=pro['actual_acoustic_profiles'];audit=[]
 class TargetedEngine(v.Engine):
  def synth(self,text,ctx):
   need(ctx['id']==lid,'any other actual synthesis prohibited; companion must use original eight files')
   n=ctx['group'];need(n==len(audit) and n<len(groups),'unexpected group execution/repeated invocation')
   orig=groups[n];op=profiles[n]
   need(all(ctx[k]==orig[k]==op[k] for k in ('id','group','cues','scene')),'approved grouping changed')
   spacing=c.get('spoken_spacing_change') if n==old['target_group'] else None
   expected_capture=spacing['candidate_capture_text_sha256'] if spacing else orig['capture_text_sha256']
   expected_text=spacing['candidate_input'] if spacing else orig['text']
   need(ctx['capture_text_sha256']==sha(text.encode())==expected_capture and text==expected_text,'approved actual spoken source changed; no unauthorized new input')
   need(orig['text']==op['actual_synthesis_text'] and sha(orig['text'].encode())==orig['capture_text_sha256']==op['capture_text_sha256'],'old producer capture source differs')
   started=time.monotonic()
   if n==old['target_group']:
    rr=wave16(target/cand['raw_file']);seed=cand['seed'];rawf=rr.astype(np.float32)/32768;origin_kind='exact actual stock candidate raw from separate official pilot';numcalls=0
   else:
    seed=op['seed'];need(seed==op['cadence_selection']['selected_seed'] and seed in (20270101,20270102,20270103),'wrong prior actually selected seed')
    rawf,rate=self.worker(text,{**ctx,'seed':seed});need(rate==24000,'recreated group native rate changed');rr=pcm(rawf);origin_kind='new actual generation using same previously selected seed and unchanged complete group text';numcalls=1
   y,quiet=preferred.reduce_excess_quiet(rawf,24000);used=pcm(y);rs=sha(rr.tobytes());us=sha(used.tobytes())
   if not numcalls:
    need(rs==cand['raw_pcm_sha256'] and us==cand['used_pcm_sha256'] and np.array_equal(used,wave16(target/cand['used_file'])),'candidate actual retained PCM changed under pinned quiet policy')
   item=dict(group=n,cues=ctx['cues'],source_kind=origin_kind,old_raw_pcm_sha256=op['raw_pcm_sha256'],old_used_pcm_sha256=op['used_pcm_sha256'],new_raw_pcm_sha256=rs,new_used_pcm_sha256=us,actual_new_provider_calls=numcalls,selected_seed=seed,
       exact_raw_equal_to_old=(rs==op['raw_pcm_sha256']),exact_used_equal_to_old=(us==op['used_pcm_sha256']),retained_exact_candidate_pcm=(numcalls==0),human_listened=False)
   pa=actual_profile(rawf,24000,text,self.align,lexical=False)
   decision={'schema':'targeted-successful-lesson-source-bound-cadence/1','group':n,'cue_ids':ctx['cues'],'text_sha256':ctx['capture_text_sha256'],'policy':POLICY,'selected_seed':seed,'selected_raw_pcm16_sha256':rs,
         'candidates':[{'seed':seed,**pa,'actual_source_kind':origin_kind}],'outside_preferred_pace':not POLICY['preferred_min_units_per_second']<=pa['units_per_second']<=POLICY['preferred_max_units_per_second'],'extreme_pace_review':pa['source_units']>=POLICY['minimum_units_for_retry'] and not POLICY['review_min_units_per_second']<=pa['units_per_second']<=POLICY['review_max_units_per_second'],'human_listened':False}
   extra={'pause_reduction':quiet,'seed':seed,'preferred_provenance':self.model['reference'],'cadence_selection':decision,'targeted_successful_replay':item,'prior_actual_selected_seed':op['seed'],'prior_actual_cadence_selection':op['cadence_selection']}
   if numcalls==0:extra.update(retained_exact_prior_pcm=True,actual_prior_producer=cand) # exact previously synthesized CANDIDATE, not old issued lesson
   v.save_debug(self,text,ctx,rr,used,time.monotonic()-started if numcalls else 0.,quiet['removed_quiet_runs'],extra)
   audit.append(item);save(target/'replay-progress.json',audit)
   return used,24000
 # Existing entry point performs original strict actual timeline, animation, 37 QC,
 # independent actual ASR, route rendering, original captions, staging inventory.
 os.environ['NATURAL_PRIOR']=str(prior.resolve())
 os.environ['NATURAL_VOICE_BACKEND']='qwen';os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 # The actual production source_pairs must permanently include the exact approved
 # spoken mapping so subsequent verified()/assemble use the same canonical text.
 oldtm=read(d/(lid+'.timing.json'));spacing=c.get('spoken_spacing_change')
 expected=[(r['cue'],r['caption'],spacing['new'] if spacing and r['cue']==spacing['cue'] else r['speech'],r['scene'],r['beat']) for r in oldtm['lines']]
 if spacing:
  source=next(q for q in read(root/'course/lessons.json') if q['id']==lid)
  allrows=v.cv.cue_rows(source,v.source_pairs)
  need([(q['cue'],q['caption'],q['speech'],q['scene'],q['beat']) for q in allrows]==expected,'production source_pairs lacks exact approved CQRS-only spoken mapping, or changed other cue')
 v.make_engine=lambda model,align:TargetedEngine(model,align)
 nr.render(root,old['batch'],model,align,asr,work,dist)
 need(len(audit)==old['group_count'] and sum(q['actual_new_provider_calls'] for q in audit)==c['other_groups']['expected_new_actual_calls'] and [q['group'] for q in audit if q['retained_exact_candidate_pcm']]==[old['target_group']],'incorrect actual provider call inventory')
 # Verify 2.4 (or other paired lesson) exact byte identity, not merely same title.
 a=prior/'complete'/old['companion'];b=dist/old['companion'];need({p.name for p in a.iterdir()}=={p.name for p in b.iterdir()} and all(digest(p)==digest(b/p.name) for p in a.iterdir()),'unrelated completed companion changed')
 final=dist/lid;newpro=read(final/(lid+'.prosody.json'));need(newpro['new_actual_synthesis_calls']==c['other_groups']['expected_new_actual_calls'] and newpro['reused_exact_actual_paragraphs']==1,'wrong actual synthesized/reused counts')
 need(newpro['groups'][old['target_group']]['pcm16_sha256']==cand['used_pcm_sha256'],'delivered candidate group PCM differs')
 oldtm=read(d/(lid+'.timing.json'));tm=read(final/(lid+'.timing.json'));need(expected==[(r['cue'],r['caption'],r['speech'],r['scene'],r['beat']) for r in tm['lines']],'caption or unapproved spoken source changed')
 oldasr=read(d/(lid+'.asr.json'));newasr=read(final/(lid+'.asr.json'));qa=read(final/(lid+'.qa.json'));need(qa['passed'] is True and len(qa['checks'])==37 and all(qa['checks'].values()),'normal 37 whole-film checks not passed')
 changed=[x['group'] for x in audit if x['actual_new_provider_calls'] and not x['exact_used_equal_to_old']]
 report={'schema':'targeted-successful-lesson-render/1','source_group_text_unchanged':not bool(spacing),'source_group_caption_text_unchanged':True,'approved_spoken_spacing_change':spacing,'candidate_actual_retained':cand,'original_companion_eight_files_bitwise':True,'actual_other_groups':audit,'actual_new_voice_calls':sum(q['actual_new_provider_calls'] for q in audit),'exact_replayed_other_used_pcm_group_count':sum(q['actual_new_provider_calls'] and q['exact_used_equal_to_old'] for q in audit),'other_groups_with_real_new_pcm':changed,
         'other_groups_review_required':bool(changed),'no_claim_of_original_native_pcm_unless_sha_equal':True,'normal_whole_film_37_checks':True,'prior_high_ASR_cues':oldasr['high_review_count'],'new_high_ASR_cues':newasr['high_review_count'],'human_listened':False}
 save(target/'targeted-final-report.json',report)
 print(json.dumps({k:report[k] for k in ['actual_new_voice_calls','exact_replayed_other_used_pcm_group_count','other_groups_with_real_new_pcm','new_high_ASR_cues']},ensure_ascii=False),flush=True)
 return report
def independent_target_review(prior,dist,models,asrdir):
 import natural_voice_provider as provider,sherpa_onnx as so
 from continuous_voice import ParaformerAnchorAligner
 from scipy.signal import resample_poly
 c=read(prior/'targeted/request.json');k=c['verification'];lid=c['old']['lesson'];f=dist/lid;t=read(f/(lid+'.timing.json'));row=t['lines'][k['target_cue']-1]
 y=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-nostdin','-xerror','-i',str(f/(lid+'.mp4')),'-map','0:a:0','-ac','1','-ar','24000','-f','s16le','-']),'<i2')
 a=y[row['start_sample']:row['end_sample']].astype(np.float32)/32768;x=resample_poly(a,2,3).astype('float32');big=ParaformerAnchorAligner(models/'aligner',2);tokens,ts=big.observe(x,16000)
 small=so.OfflineRecognizer.from_paraformer(tokens=str(asrdir/'tokens.txt'),paraformer=str(asrdir/'model.int8.onnx'),num_threads=2);s=small.create_stream();s.accept_waveform(16000,x);small.decode_stream(s)
 W=models/'whisper-target';W.mkdir()
 for obj in k['whisper']['files']:provider.pull('https://huggingface.co/'+k['whisper']['repo']+'/resolve/'+k['whisper']['revision']+'/'+obj['name'],W/obj['name'],obj['bytes'],obj['bytes'],obj['sha256'])
 m=so.OfflineRecognizer.from_whisper(encoder=str(W/'base-encoder.int8.onnx'),decoder=str(W/'base-decoder.int8.onnx'),tokens=str(W/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2);w=m.create_stream();w.set_option('max_tokens_per_second','15');w.set_option('max_context_tokens','420');w.accept_waveform(16000,x);m.decode_stream(w)
 obs={'large':''.join(tokens),'small':s.result.text,'whisper':w.result.text}
 canonical=lambda t:''.join(v for v in t.casefold() if v.isalnum())
 flags={n:{'expected_form':any(canonical(v) in canonical(text) for v in k['expected_spoken_forms']),'disputed_form':any(canonical(v) in canonical(text) for v in k['disputed_forms'])} for n,text in obs.items()}
 passed=all(f['expected_form'] and not f['disputed_form'] for f in flags.values())
 save(prior/'targeted/targeted-final-word-actual-AAC.json',{'cue':row['cue'],'caption':row['caption'],'actual_mp4_sha256':digest(f/(lid+'.mp4')),'actual_final_AAC_start_end_samples':[row['start_sample'],row['end_sample']],'recognitions':obs,'flags':flags,'passed':passed,'human_listened':False})
 need(passed,'targeted candidate survived source generation but final AAC independent word check unresolved')
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','render','final-word']);p.add_argument('--request',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--origin-zip',type=Path);p.add_argument('--candidate-zip',type=Path);p.add_argument('--candidate-proof',type=Path);p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--models',type=Path);p.add_argument('--align',type=Path);p.add_argument('--asr',type=Path);p.add_argument('--work',type=Path);p.add_argument('--dist',type=Path);a=p.parse_args()
 if a.phase=='prepare':prepare(read(a.request),a.origin_zip,a.candidate_zip,a.candidate_proof,a.prior)
 elif a.phase=='render':render_with_replay(a.root.resolve(),a.prior,a.models,a.align,a.asr,a.work,a.dist)
 else:independent_target_review(a.prior,a.dist,a.models,a.asr)
if __name__=='__main__':main()

