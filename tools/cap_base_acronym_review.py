"""Bounded actual stock-Serena A/B contrast; never edits course or publishes.
A = exact original delivered AAC decode, not native raw; B = one real full paragraph
with the single approved whitespace-only acronym change. The fixed explicit request
and source are required; failing candidates are retained for inspection, never accepted.
"""
from __future__ import annotations
import argparse,copy,hashlib,json,math,os,re,stat,subprocess,sys,wave,zipfile,io,time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='883bf9118264eef778dcd18ea8037901f261b315'
REQUEST_SHA='8a7a692256449ce486f56a8f5be5cf7e1a6194197797291487e3667bb76e2d1f'
WHISPER_REPO='csukuangfj/sherpa-onnx-whisper-base';WHISPER_REV='bb53ee204431c90d314c1cc08d28d23e5b7927cc'
WHISPER_FILES=[('base-encoder.int8.onnx',29120534,'0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11'),('base-decoder.int8.onnx',130672026,'9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d'),('base-tokens.txt',816730,'b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')]
def need(q,msg):
 if not q:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(Path(p).read_bytes())
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def read(p):return json.loads(Path(p).read_text())
def native_json(x):
 # Convert only NumPy scalar/arrays to JSON-compatible native values; never
 # suppress NaN/Inf or encode an unknown object as a bogus successful receipt.
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,np.ndarray):return x.tolist()
 raise TypeError('not JSON serializable: '+type(x).__name__)
def dump(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False,default=native_json)+'\n')
def pcm(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def wav(p,x):
 with wave.open(str(p),'wb') as f:f.setparams((1,2,24000,0,'NONE','not compressed'));f.writeframes(np.asarray(x,dtype='<i2').tobytes())
def flags(s,term):
 v=''.join(c for c in str(s).casefold() if c.isalnum())
 wrong={'CAP':('cip','cep','cpp'),'BASE':('vss','css','fess','fiss','assas')}[term]
 return {'correct_target':term.casefold() in v,'incorrect_target':any(x in v for x in wrong)}
def profile(x):
 import parselmouth
 y=np.asarray(x,dtype=np.float32)/32768;step=240;n=len(y)//step
 need(n>0,'empty audio');fr=y[:n*step].reshape(-1,step);rms=np.sqrt(np.mean(fr*fr,axis=1))
 p=parselmouth.Sound(y,sampling_frequency=24000).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520)
 f=p.selected_array['frequency'];v=f>0;st=12*np.log2(f[v]/440);q=rms<10**(-38/20)
 z=np.flatnonzero(np.diff(np.r_[False,q,False]));gaps=[(int(b)-int(a))/100 for a,b in zip(z[::2],z[1::2]) if b-a>=16 and a>0 and b<n]
 return {'seconds':len(y)/24000,'quiet_fraction':float(q.mean()),'gaps_ge160ms':len(gaps),'median_gap_seconds':float(np.median(gaps)) if gaps else 0.0,'max_gap_seconds':max(gaps,default=0.0),'F0_span_p90p10_semitones':float(np.ptp(np.quantile(st,[.1,.9]))) if len(st) else None}
def lex(ref,observed,cv):
 a=cv.norm(ref);b=cv.norm(observed.replace('@@',''))
 need(bool(a),'empty reference')
 if b:m,_,e=cv.text_alignment(a,b)
 else:m={};e=len(a)
 miss=[];start=None
 for i in range(len(a)+1):
  if i<len(a) and i not in m:
   if start is None:start=i
  elif start is not None:
   miss.append(a[start:i]);start=None
 repeat=[]
 for n in range(min(25,len(b)//2),7,-1):
  for j in range(len(b)-2*n+1):
   if b[j:j+n]==b[j+n:j+2*n] and b[j:j+2*n] not in a:repeat.append(b[j:j+2*n])
 return {'source_units':len(a),'matched_units':len(m),'coverage':len(m)/len(a),'raw_edits':e,'largest_unmatched_span':max(map(len,miss),default=0),'unmatched_source':miss,'potential_out_of_source_repeat':list(dict.fromkeys(repeat))}
def verify_archive(r,archive):
 need(archive.stat().st_size==r['origin_zip_size'] and digest(archive)==r['origin_zip_sha256'],'wrong original immutable artifact')
 lid=r['lesson'];prefix=lid+'/'
 with zipfile.ZipFile(archive) as z:
  entries=z.infolist();need(len(entries)==17 and len(set(z.namelist()))==len(entries) and sum(q.file_size for q in entries)<25000000,'unexpected archive inventory')
  for q in entries:
   p=Path(q.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in q.filename and (q.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe ZIP')
  raw=z.read('batch-15.json');need(sha(raw)==r['batch_manifest_sha256'],'wrong original batch manifest');batch=json.loads(raw)
  need(batch['source']==r['batch_source'] and batch['run']==r['batch_run'] and batch['complete'] is True,'wrong completed producer')
  rec=next(x for x in batch['records'] if x['id']==lid)
  need(rec['source']==r['origin_source'] and rec['run']==r['origin_run'] and rec['files']==r['expected_old_artifact_files'],'wrong producer lesson inventory')
  for name,proof in rec['files'].items():
   data=z.read(prefix+name);need(len(data)==proof['bytes'] and sha(data)==proof['sha256'],'changed actual delivered lesson '+name)
  return rec,json.loads(z.read(prefix+lid+'.timing.json')),json.loads(z.read(prefix+lid+'.prosody.json')),z.read(prefix+lid+'.mp4')
def verify_input(r,t,pr,rec):
 need(t['sample_rate']==24000 and pr['timing_sha256']==rec['files'][r['lesson']+'.timing.json']['sha256'],'original actual timing not bound')
 g=pr['groups'][r['group']];gp=pr['actual_acoustic_profiles'][r['group']];orig=[t['lines'][i-1] for i in r['cues']]
 need(g['cues']==gp['cues']==r['cues'] and g['group']==gp['group']==r['group'] and g['scene']==gp['scene']==r['scene'],'wrong group identity')
 need([g['start_sample'],g['end_sample']]==r['old_group_samples'] and g['pcm16_sha256']==gp['used_pcm_sha256']==r['old_pcm_sha256'] and gp['raw_pcm_sha256']==r['old_raw_pcm_sha256_receipt'] and gp['raw_samples']==r['old_raw_samples_receipt'] and gp['samples']==r['old_used_samples'],'wrong archived native PCM receipt')
 need(gp['seed']==gp['cadence_selection']['selected_seed']==r['old_selected_seed']==r['candidate_seed'] and sorted(x['seed'] for x in gp['cadence_selection']['candidates'])==r['old_attempted_seeds'],'wrong known original seed')
 need(g['text']==r['exact_original_input'] and sha(g['text'].encode())==r['capture_text_sha256'],'wrong original actual capture text')
 old=[x['speech'] for x in orig];new=r['candidate_per_cue_speech'];ix=r['cues'].index(r['target_cue']);change=r['approved_trial_spoken_change_only']
 need(old==r['exact_original_per_cue_speech'] and [x['caption'] for x in orig]==r['exact_original_per_cue_caption'] and sha(compact(old))==r['source_speech_inventory_sha256'],'original cue inventory differs')
 need(len(old)==len(new)==len(r['cues']) and [i for i,(a,b) in enumerate(zip(old,new)) if a!=b]==[ix] and change['cue']==r['target_cue'] and change['old']==old[ix] and change['new']==new[ix] and change['caption_unchanged']==orig[ix]['caption'],'change scope differs from the only authorized cue')
 need((r['term'],r['group'],r['target_cue'],r['candidate_seed']) in (('CAP',2,11,20270101),('BASE',9,45,20270102)) and change['old'].count(r['term'])==1 and change['new']==change['old'].replace(r['term'],' '.join(r['term'])) and change['old'].replace(' ','')==change['new'].replace(' ','') and change['whitespace_only_and_same_normalized_words'] is True,'not exact permitted acronym whitespace change')
 need(''.join(old)==r['exact_original_input'] and ''.join(new)==r['exact_candidate_input'] and sha(compact(new))==r['candidate_speech_inventory_sha256'] and sha(r['exact_candidate_input'].encode())==r['candidate_capture_text_sha256'] and r['capture_text_sha256']!=r['candidate_capture_text_sha256'],'wrong candidate binding')
 need([orig[ix]['start_sample'],orig[ix]['end_sample']]==r['old_cue_samples'],'wrong original actual cue clock')
 return orig,ix
def main():
 ag=argparse.ArgumentParser();ag.add_argument('--request',type=Path,required=True);ag.add_argument('--term',choices=['CAP','BASE'],required=True);ag.add_argument('--source',type=Path);ag.add_argument('--archive',type=Path,required=True);ag.add_argument('--native-evidence-zip',type=Path,required=True);ag.add_argument('--models',type=Path);ag.add_argument('--out',type=Path,required=True);ag.add_argument('--preflight-artifact-only',action='store_true');a=ag.parse_args()
 need(digest(a.request)==REQUEST_SHA,'wrong explicit reviewed request')
 doc=read(a.request);need(doc['total_new_synthesis_call_limit']==2 and doc['only_one_per_group'] is True and set(doc['terms'])=={'CAP','BASE'},'wrong explicit two-group scope');r=doc['terms'][a.term];need(r['term']==a.term and r['source']==SOURCE and r['trial_max_synthesis_calls']==1 and r['old_delivery_aac_not_raw'] is True and r['old_full_raw_available'] is True and r['must_not_publish_candidate'] is True,'invalid fixed scope')
 rec,t,pr,mp4=verify_archive(r,a.archive);orig,ix=verify_input(r,t,pr,rec)
 need(a.native_evidence_zip.stat().st_size==r['native_evidence_zip_size'] and digest(a.native_evidence_zip)==r['native_evidence_zip_sha256'],'wrong native evidence artifact')
 with zipfile.ZipFile(a.native_evidence_zip) as z:
  entries=z.infolist();need(len(entries)==73 and len(set(z.namelist()))==len(entries) and sum(q.file_size for q in entries)<100000000,'unexpected archived diagnostic inventory')
  for q in entries:
   name=Path(q.filename);need(not name.is_absolute() and '..' not in name.parts and chr(92) not in q.filename and (q.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe archive entry')
  rawpath=f"{r['lesson']}/group-{r['group']:03d}.wav";metapath=rawpath.replace('.wav','.json')
  wb=z.read(rawpath);mb=z.read(metapath)
  need(sha(wb)==r['native_original_group_wav_sha256'] and sha(mb)==r['native_original_group_meta_sha256'],'old official raw/meta differs')
  m=json.loads(mb)
  with wave.open(io.BytesIO(wb)) as w:
   need((w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,24000),'old native PCM format')
   old_native_raw=np.frombuffer(w.readframes(w.getnframes()),'<i2').copy()
  need(sha(old_native_raw.tobytes())==r['old_raw_pcm_sha256_receipt']==m['profile']['raw_pcm_sha256'] and m['used_pcm_sha256']==r['old_pcm_sha256'],'old targeted actual raw and used receipt mismatch')
  old_native_receipt=m['profile']['pause_reduction']
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 if a.preflight_artifact_only:
  dump(out/'artifact-only-preflight.json',{'source':SOURCE,'source_checkout_not_checked':True,'archive_verified':True,'exact_request_sha256':REQUEST_SHA,'group':r['group'],'cues':r['cues'],'target_cue':r['target_cue'],'new_actual_calls':0,'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'not_approval_or_synthesis':True})
  print('Artifact-only exact scope verified; no engine/model setup or synthesis.');return
 need(a.source is not None and a.models is not None,'missing pinned source or model workspace')
 source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable provider source checkout')
 sys.path.insert(0,str(source/'tools'));import natural_voice_provider as provider,natural_voice as voice,continuous_voice as cv
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 l=next(x for x in read(source/'course/lessons.json') if x['id']==r['lesson']);allrows=cv.cue_rows(l,voice.source_pairs);oldrows=[allrows[i-1] for i in r['cues']]
 need([(v['cue'],v['caption'],v['speech']) for v in oldrows]==[(v['cue'],v['caption'],v['speech']) for v in orig],'immutable source differs from actual original')
 rows=copy.deepcopy(oldrows);rows[ix]['speech']=r['approved_trial_spoken_change_only']['new']
 need([v['caption'] for v in rows]==r['exact_original_per_cue_caption'] and [v['speech'] for v in rows]==r['candidate_per_cue_speech'] and cv.norm(r['exact_original_input'])==cv.norm(r['exact_candidate_input']),'candidate changed original caption/concepts')
 f=out/'old-source-delivery-transient.mp4';f.write_bytes(mp4)
 old=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-nostdin','-xerror','-i',str(f),'-map','0:a:0','-ac','1','-ar','24000','-f','s16le','-']),'<i2')
 need(abs(len(old)-t['total_samples'])<.12*24000,'old actual AAC decode clock differs')
 st,en=r['old_group_samples'];oldgroup=old[st:en];wav(out/'A-actual-original-AAC-delivery-group.wav',oldgroup)
 oldclips={}
 for q in orig:
  cue=q['cue'];y=old[q['start_sample']:q['end_sample']];oldclips[cue]=y;wav(out/f'A-actual-original-AAC-cue{cue}.wav',y)
 f.unlink() # transient copy only; original official artifact remains immutable.
 old_actual,old_q=provider.reduce_excess_quiet(old_native_raw.astype(np.float32)/32768,24000);old_native_used=pcm(old_actual)
 need(old_q==old_native_receipt and sha(old_native_used.tobytes())==r['old_pcm_sha256'],'old native raw to used reconstruction differs')
 wav(out/'A-actual-native-raw-group.wav',old_native_raw);wav(out/'A-actual-native-used-group.wav',old_native_used)
 cfg=read(source/'course/preferred-erp-voice.json');provider.prepare(source,cfg,a.models)
 worker,_,speaker,alignpath,_=provider.create(source,cfg,a.models)
 ctx=dict(id=r['lesson'],group=r['group'],scene=r['scene'],cues=r['cues'],capture_text_sha256=r['candidate_capture_text_sha256'],seed=r['candidate_seed'])
 # Exactly one actual call, no retry or alternate seed. Changed only reviewed spaces.
 tick=time.monotonic()
 try:rawf,sr=worker(r['exact_candidate_input'],ctx)
 finally:worker.close()
 actual_compute_seconds=time.monotonic()-tick
 need(sr==24000 and speaker=='serena' and np.asarray(rawf).ndim==1 and np.isfinite(rawf).all(),'wrong actual fixed stock voice/rate')
 raw=pcm(rawf);edited,receipt=provider.reduce_excess_quiet(rawf,sr);used=pcm(edited)
 need(receipt['retained_audio_sample_exact'] is True and receipt['input_samples']==len(raw) and receipt['output_samples']==len(used) and len(raw)-len(used)==receipt['removed_samples'],'wrong actual quiet-only reduction receipt')
 # Verify retained native PCM exactly, and each removed original raw float run is below both policy thresholds.
 parts=[];pos=0;xf=np.asarray(rawf,dtype=np.float64)
 for q in receipt['removed_quiet_runs']:
  a0,b0=q['raw_start_sample'],q['raw_end_sample'];lo,hi=q['removed_start_sample'],q['removed_end_sample']
  need(0<=pos<=lo<hi<=b0<=len(raw) and a0<=lo and (b0-a0)%240==0,'unsafe quiet interval')
  v=xf[a0:b0];need(np.max(abs(v))<=10**(-38/20)+1e-8 and np.max(np.sqrt(np.mean(v.reshape(-1,240)**2,axis=1)))<=10**(-48/20)+1e-8,'nonquiet deletion would change speech')
  parts.append(raw[pos:lo]);pos=hi
 parts.append(raw[pos:]);need(np.array_equal(np.concatenate(parts),used),'retained PCM not exact')
 wav(out/'B-same-seed-candidate-raw.wav',raw);wav(out/'B-same-seed-candidate-used.wav',used)
 aligner=voice.PreferredAligner(alignpath,source);aligner.lesson_id=r['lesson']
 cuts=proof=failure=None;newclips={}
 try:
  cuts,proof=aligner.align(used.astype(np.float32)/32768,sr,rows)
  need(len(cuts)==len(rows)==len(proof['boundary_evidence'])==len(r['cues']) and cuts[0]==0 and all(a0<b0 for a0,b0 in zip(cuts,cuts[1:])) and cuts[-1]<len(used),'every real measured cue boundary required')
  for q,a0,b0 in zip(rows,cuts,cuts[1:]+[len(used)]):
   y=used[a0:b0];newclips[q['cue']]=y;wav(out/f'B-same-seed-candidate-cue{q["cue"]}.wav',y)
 except ValueError as e:
  cuts=None;proof=None;newclips={};failure=str(e)
 dump(out/'actual-native-and-alignment.json',{'request_sha256':REQUEST_SHA,'source':SOURCE,'lesson':r['lesson'],'group':r['group'],'seed':r['candidate_seed'],'new_actual_calls':1,'actual_compute_seconds':actual_compute_seconds,'new_raw_pcm_sha256':sha(raw.tobytes()),'new_used_pcm_sha256':sha(used.tobytes()),'new_raw_samples':len(raw),'new_used_samples':len(used),'new_pause_receipt':receipt,'new_actual_strict_cuts':cuts,'new_strict_cuts':cuts,'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'new_alignment':proof,'new_alignment_failure':failure,'human_listened':False,'not_content_or_publication_acceptance':True,'independent_success':False})
 # Actual recognizers are fixed, independent, and never prompted with the expected word.
 m=a.models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(m/'tokens.txt'),paraformer=str(m/'model.int8.onnx'),num_threads=2)
 wm=a.models/'whisper-base';wm.mkdir()
 for name,n,h in WHISPER_FILES:provider.pull('https://huggingface.co/'+WHISPER_REPO+'/resolve/'+WHISPER_REV+'/'+name,wm/name,n,n,h)
 whis=so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2)
 enwhis=so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language='en',task='transcribe',num_threads=2)
 def hear(clip,english=False):
  v=resample_poly(clip.astype(np.float32)/32768,2,3).astype(np.float32)
  tok,ts=aligner.observe(v,16000);s=small.create_stream();s.accept_waveform(16000,v);small.decode_stream(s)
  recognizer=enwhis if english else whis;w=recognizer.create_stream();w.set_option('max_tokens_per_second','15');w.set_option('max_context_tokens','420');w.accept_waveform(16000,v);recognizer.decode_stream(w)
  return {'large':''.join(tok),'small':s.result.text,'whisper':w.result.text,'actual_large_tokens':tok,'actual_large_times':ts}
 # Whole-group ASR can truncate; use measured actual per-cue recognition for
 # acceptance, plus recorded whole context as diagnostic only.
 Awhole=hear(oldgroup);Bwhole=hear(used);A={};B={}
 for oldrow,newrow in zip(oldrows,rows,strict=True):
  cue=oldrow['cue'];aa=hear(oldclips[cue]);A[cue]={'observed':aa,'source':oldrow['speech'],'lexical':{k:lex(oldrow['speech'],aa[k],cv) for k in ('large','small','whisper')}}
  if cue in newclips:
   bb=hear(newclips[cue]);B[cue]={'observed':bb,'source':newrow['speech'],'lexical':{k:lex(newrow['speech'],bb[k],cv) for k in ('large','small','whisper')}}
 target=r['target_cue'];old_flags={k:flags(A[target]['observed'][k],r['term']) for k in ('large','small','whisper')};new_flags={k:flags(B[target]['observed'][k],r['term']) for k in ('large','small','whisper')} if target in B else {}
 def total_coverage(d,k):
  return sum(v['lexical'][k]['matched_units'] for v in d.values())/max(1,sum(v['lexical'][k]['source_units'] for v in d.values()))
 before={k:total_coverage(A,k) for k in ('large','small','whisper')};after={k:total_coverage(B,k) for k in ('large','small','whisper')} if B else {}
 low=[];repeat=[]
 for cue,v in B.items():
  aa=v['lexical']['large'];bb=v['lexical']['small']
  if min(aa['coverage'],bb['coverage'])<.78 or all(x['largest_unmatched_span']>=8 for x in (aa,bb)):low.append(cue)
  if aa['potential_out_of_source_repeat'] and bb['potential_out_of_source_repeat']:repeat.append(cue)
 a0=profile(oldgroup);b0=profile(used);a0['source_units_per_second']=units(r['exact_original_input'])/a0['seconds'];b0['source_units_per_second']=units(r['exact_candidate_input'])/b0['seconds']
 cadence_ok=2.8<=b0['source_units_per_second']<=6.1 and b0['max_gap_seconds']<=max(1.2,a0['max_gap_seconds']+.15)
 coverage_ok=len(B)==len(rows) and all(after.get(k,0)>=max(.86,before[k]-.025) for k in ('large','small')) and not low and not repeat
 # Independent cue-wise coverage guards important logical negations and conditions.
 def chinese_normal(s):return ''.join(c for c in s.casefold() if c.isalnum()).replace('響','响').replace('應','应').replace('絕','绝').replace('諾','诺').replace('這','这').replace('個','个').replace('關','关').replace('單','单').replace('間','间').replace('狀','状').replace('態','态').replace('無','无').replace('補','补').replace('齊','齐').replace('賬','账').replace('終','终').replace('併','并').replace('續','续').replace('復','复').replace('線','线').replace('為','为').replace('總','总').replace('後','后').replace('邊','边').replace('門','门').replace('節','节').replace('點','点').replace('請','请').replace('達','达').replace('還','还').replace('該','该').replace('條','条').replace('統','统').replace('顯','显').replace('機','机').replace('務','务').replace('問','问').replace('題','题')
 critical={'CAP':{11:['请求到达','工作的节点','有效响应'],12:['拒绝交易','不能算'],13:['不是一个问题']},'BASE':{41:['下单','不重要的推荐','基本可用'],42:['付款确认中','中间状态'],43:['漏送的事件补齐','总账','最终一致'],44:['更新停了','通信恢复了','合并能持续工作','一个都不能少'],45:['思路']}}[r['term']]
 critical_checks={}
 for cue,terms in critical.items():
  v=B.get(cue,{}).get('observed',{});critical_checks[cue]={phrase:sum(phrase in chinese_normal(v.get(k,'')) for k in ('large','small','whisper')) for phrase in terms}
 semantic_ok=all(v>=2 for q in critical_checks.values() for v in q.values())
 # Isolate only the actual target term based on observed token timestamps; never derive a word time from text length.
 # For CAP its initial consonant can precede the first ASR token; preserve the brief actual leading context.
 isolated=None
 if target in B:
  q=B[target]['observed'];toks=q['actual_large_tokens'];times=q['actual_large_times'];wanted=r['term'].casefold();matches=[]
  for i in range(len(toks)):
   for j in range(i+1,min(len(toks),i+5)+1):
    if ''.join(cv.norm(x) for x in toks[i:j])==wanted:matches.append((i,j))
  if matches:
   i,j=matches[0];lo=max(0,round((times[i]-.16)*sr));hi=min(len(newclips[target]),round((times[j]-.02)*sr)) if j<len(times) else len(newclips[target]);need(0<=lo<hi<=len(newclips[target]),'bad actual observed acronym time');v=newclips[target][lo:hi];wav(out/'B-isolated-actual-target.wav',v);o=hear(v,english=True);isolated={'actual_sample_range_in_cue':[lo,hi],'actual_wav_sha256':digest(out/'B-isolated-actual-target.wav'),'observed':o,'flags':{k:flags(o[k],r['term']) for k in ('large','small','whisper')}}
 isolated_ok=bool(isolated) and isolated['flags']['whisper']['correct_target'] and not isolated['flags']['whisper']['incorrect_target']
 improved=cuts is not None and all(v['incorrect_target'] and not v['correct_target'] for v in old_flags.values()) and bool(new_flags) and all(v['correct_target'] and not v['incorrect_target'] for v in new_flags.values()) and cadence_ok and coverage_ok and semantic_ok and isolated_ok
 report={'schema':'one-actual-group-spoken-acronym-contrast-result/1','source':SOURCE,'request_sha256':REQUEST_SHA,'origin_run':r['origin_run'],'origin_artifact':r['origin_artifact'],'origin_zip_sha256':r['origin_zip_sha256'],'lesson':r['lesson'],'group':r['group'],'cues':r['cues'],'target_cue':target,'old_original_pcm_receipt_only':r['old_pcm_sha256'],'old_comparison_is_actual_decoded_AAC_not_native_PCM':True,'old_exact_native_pcm_separately_reconstructed':True,'old_native_used_pcm_sha256':sha(old_native_used.tobytes()),'actual_compute_seconds':actual_compute_seconds,'old_capture_text_sha256':r['capture_text_sha256'],'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'old_selected_seed':r['old_selected_seed'],'same_seed_candidate':r['candidate_seed'],'seed':r['candidate_seed'],'new_actual_calls':1,'new_actual_synthesis_calls':1,'speaker':speaker,'new_raw_pcm_sha256':sha(raw.tobytes()),'new_used_pcm_sha256':sha(used.tobytes()),'new_raw_samples':len(raw),'new_used_samples':len(used),'new_pause_receipt':receipt,'new_actual_strict_cuts':cuts,'new_strict_cuts':cuts,'new_alignment':proof,'new_alignment_failure':failure,'old_actual_group_ASR':Awhole,'new_actual_group_ASR':Bwhole,'old_per_cue':A,'new_per_cue':B,'old_target_flags':old_flags,'new_target_flags':new_flags,'old_per_cue_coverage':before,'new_per_cue_coverage':after,'low_or_materially_missing_cues':low,'possible_repeated_cues':repeat,'coverage_ok':coverage_ok,'old_actual_cadence':a0,'new_actual_cadence':b0,'cadence_ok':cadence_ok,'three_recognizer_actual_acronym_improved':improved,'independent_success':improved,'term':r['term'],'critical_semantic_checks':critical_checks,'critical_semantic_ok':semantic_ok,'isolated_actual_target':isolated,'isolated_actual_english_ok':isolated_ok,'no_published_replacement':True,'human_listened':False,'limitation':'A is official delivery AAC decode, not original raw. B is one exact new actual paragraph candidate; no whole-lesson or human-listening certification.'}
 dump(out/'actual-contrast.json',report);dump(out/'actual-native-and-alignment.json',report)
 print(json.dumps({k:report[k] for k in ['new_actual_calls','new_actual_strict_cuts','new_alignment_failure','old_target_flags','new_target_flags','old_per_cue_coverage','new_per_cue_coverage','low_or_materially_missing_cues','possible_repeated_cues','cadence_ok','critical_semantic_checks','critical_semantic_ok','isolated_actual_english_ok','three_recognizer_actual_acronym_improved']},ensure_ascii=False,allow_nan=False,default=native_json),flush=True)
 need(improved,'actual one-group candidate failed strict acronym, cue, coverage or cadence comparison; preserve diagnostics only')
if __name__=='__main__':main()
