"""Final one-cue same-voice candidate, original first five actual native cues preserved verbatim. No course or publication changes."""
from __future__ import annotations
import argparse,copy,hashlib,io,json,math,os,stat,subprocess,sys,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='8923960abefc8764d79b79293323ee4e1e0cfb2d'
CONFIG='96cc5577836987502c0c3553e9e70e3d2e02be39fbd005317682f0293c020bc1'
WHISPER_REPO='csukuangfj/sherpa-onnx-whisper-base';WHISPER_REV='bb53ee204431c90d314c1cc08d28d23e5b7927cc'
WHISPER_FILES=[('base-encoder.int8.onnx',29120534,'0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11'),('base-decoder.int8.onnx',130672026,'9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d'),('base-tokens.txt',816730,'b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')]
TERMS={'Postgres':'postgres','PostGIS':'postgis','PGVector':'pgvector'}
def need(v,msg):
 if not v:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(Path(p).read_bytes())
def compact(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()
def read(p):return json.loads(Path(p).read_text())
def native_json(v):
 if isinstance(v,np.generic):return v.item()
 if isinstance(v,np.ndarray):return v.tolist()
 raise TypeError('unknown non-JSON value '+type(v).__name__)
def dump(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False,default=native_json)+'\n')
def norm(v):return ''.join(c for c in str(v).casefold() if c.isalnum())
def pcm(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def wav(p,x):
 with wave.open(str(p),'wb') as w:w.setparams((1,2,24000,0,'NONE','not compressed'));w.writeframes(np.asarray(x,dtype='<i2').tobytes())
def pcm_bytes(b):
 with wave.open(io.BytesIO(b),'rb') as w:
  need((w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,24000),'wrong native WAV format')
  return np.frombuffer(w.readframes(w.getnframes()),'<i2').copy()
def exact_retain(raw,receipt,float_input=None):
 need(receipt['retained_audio_sample_exact'] is True and receipt['input_samples']==len(raw),'invalid actual quiet receipt')
 parts=[];p=0;y=raw.astype(np.float64)/32768 if float_input is None else np.asarray(float_input,dtype=np.float64)
 epsilon=(1/32768) if float_input is None else 1e-8
 for v in receipt['removed_quiet_runs']:
  a,b,lo,hi=v['raw_start_sample'],v['raw_end_sample'],v['removed_start_sample'],v['removed_end_sample']
  need(0<=p<=lo<hi<=b<=len(raw) and a<=lo and (b-a)%240==0,'unsafe quiet only interval')
  region=y[a:b];need(np.max(abs(region))<=10**(-38/20)+epsilon and np.max(np.sqrt(np.mean(region.reshape(-1,240)**2,axis=1)))<=10**(-48/20)+epsilon,'actual cut includes nonquiet signal')
  parts.append(raw[p:lo]);p=hi
 parts.append(raw[p:]);used=np.concatenate(parts)
 need(len(used)==receipt['output_samples'] and len(raw)-len(used)==receipt['removed_samples'],'wrong actual quiet sample receipt')
 return used
def profile(x):
 import parselmouth
 y=x.astype(np.float32)/32768;k=240;n=len(y)//k;need(n>0,'empty voice');f=y[:n*k].reshape(-1,k);q=np.sqrt(np.mean(f*f,axis=1))<10**(-38/20)
 z=np.flatnonzero(np.diff(np.r_[False,q,False]));gaps=[(int(b)-int(a))/100 for a,b in zip(z[::2],z[1::2]) if b-a>=16 and a>0 and b<n]
 pitch=parselmouth.Sound(y,sampling_frequency=24000).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520);f0=pitch.selected_array['frequency'];semi=12*np.log2(f0[f0>0]/440)
 return {'seconds':len(y)/24000,'quiet_fraction':float(q.mean()),'max_gap_seconds':max(gaps,default=0.0),'pauses_ge160ms':len(gaps),'F0_span_p90p10':float(np.ptp(np.quantile(semi,[.1,.9]))) if len(semi) else None}
def lex(ref,obs,cv):
 a=cv.norm(ref);b=cv.norm(obs.replace('@@',''));need(bool(a),'empty source')
 m,_,ed=cv.text_alignment(a,b) if b else ({},{},len(a));missing=[];start=None
 for i in range(len(a)+1):
  if i<len(a) and i not in m:
   if start is None:start=i
  elif start is not None:missing.append(a[start:i]);start=None
 repeats=[]
 for k in range(min(25,len(b)//2),7,-1):
  for i in range(len(b)-2*k+1):
   if b[i:i+k]==b[i+k:i+2*k] and b[i:i+2*k] not in a:repeats.append(b[i:i+2*k])
 return {'source_units':len(a),'matched_units':len(m),'coverage':len(m)/len(a),'edit':ed,'max_missing':max(map(len,missing),default=0),'missing':missing,'potential_extra_repeat':list(dict.fromkeys(repeats))}
def verify(r,z):
 need(z.stat().st_size==r['origin_zip_size'] and digest(z)==r['origin_zip_sha256'],'wrong official native original artifact')
 with zipfile.ZipFile(z) as f:
  ms=f.infolist();need(len(ms)==27 and len(f.namelist())==len(set(f.namelist())) and sum(v.file_size for v in ms)<18000000,'unexpected native ZIP')
  for v in ms:
   p=Path(v.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in v.filename and (v.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe archive path')
  pre=r['lesson']+'/group-012';b=f.read(pre+'.wav');m=f.read(pre+'.json');cad=f.read(pre+'.cadence.json')
 need(sha(b)==r['old_native_raw_wav_sha256'] and sha(m)==r['old_native_meta_sha256'] and sha(cad)==r['old_native_cadence_sha256'],'wrong exact original native waveform or metadata')
 q=json.loads(m);p=q['profile'];need(p['id']==r['lesson'] and p['group']==12 and p['scene']==r['scene'] and p['cues']==r['original_cues']==[49,50,51,52,53,54] and p['seed']==r['origin_seed03']==r['candidate_seed']==20270103 and p['cadence_selection']['explicit_same_voice_repair']['new_actual_calls']==1,'wrong actual native original seed03 provenance')
 x=pcm_bytes(b);y=exact_retain(x,p['pause_reduction']);need(sha(x.tobytes())==r['old_native_raw_pcm_sha256']==p['raw_pcm_sha256'] and sha(y.tobytes())==r['old_native_used_pcm_sha256']==q['used_pcm_sha256']==p['used_pcm_sha256'] and len(x)==r['old_native_raw_samples'] and len(y)==r['old_native_used_samples'],'wrong actual original native PCM')
 i=r['old_first_five_cues_preserved_samples'];need(r['old_native_strict_cuts']==[0,90120,204480,320160,532800,612960] and i==612960 and sha(y[:i].tobytes())==r['old_first_five_cues_used_PCM_sha256'] and sha(y[i:].tobytes())==r['old_last_cue_used_PCM_sha256'] and len(y)-i==r['old_last_cue_used_samples'],'original exact prefix / last cue slice identity differs')
 old=r['original_per_cue_speech'];cap=r['original_per_cue_caption']
 need(len(old)==len(cap)==6 and ''.join(old)==q['text']==p['actual_synthesis_text'] and sha(q['text'].encode())==r['original_capture_text_sha256'] and sha(compact(old))==r['original_per_cue_speech_sha256'] and old[-1]==r['original_target_speech'] and cap[-1]==r['original_target_caption'],'wrong original source caption/voice.')
 s=r['approved_candidate_speech'];need(s=='Postgres 的地理扩展叫 Post G I S，可以查附近门店和配送范围；向量扩展，P G Vector，可以找相似商品。' and sha(s.encode())==r['candidate_capture_text_sha256'] and sha(compact([s]))==r['candidate_inventory_sha256'],'not the approved natural equivalent final cue')
 return x,y
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--request',type=Path,required=True);ap.add_argument('--archive',type=Path,required=True);ap.add_argument('--source',type=Path);ap.add_argument('--models',type=Path);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--preflight-artifact-only',action='store_true');a=ap.parse_args()
 need(digest(a.request)==CONFIG,'wrong explicit fixed last-cue comparison request');r=read(a.request);need(r['source']==SOURCE and r['max_new_synthesis_calls']==1 and r['no_seed_sweep'] and r['prefix_native_exact_no_new_synthesis'] and r['no_publish'],'wrong scope')
 oldraw,oldused=verify(r,a.archive);i=r['old_first_five_cues_preserved_samples'];prefix=oldused[:i].copy();A=oldused[i:].copy();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 if a.preflight_artifact_only:
  dump(out/'native-A-and-prefix-preflight.json',{'request_sha256':CONFIG,'exact_original_prefix_pcm_sha256':sha(prefix.tobytes()),'exact_original_last_pcm_sha256':sha(A.tobytes()),'new_actual_calls':0,'no_synthesis':True,'source_checkout_not_checked':True});print('Actual old prefix and last cue native preflight passed, no synthesis.');return
 need(a.source and a.models,'missing fixed pinned source and model directory');source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable original provider source')
 sys.path.insert(0,str(source/'tools'));import natural_voice_provider as provider,natural_voice as voice,continuous_voice as cv
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 allrows=cv.cue_rows(next(x for x in read(source/'course/lessons.json') if x['id']==r['lesson']),voice.source_pairs);rr=[allrows[c-1] for c in r['original_cues']]
 need([v['speech'] for v in rr]==r['original_per_cue_speech'] and [v['caption'] for v in rr]==r['original_per_cue_caption'],'wrong original immutable source')
 row=dict(rr[-1]);row['speech']=r['approved_candidate_speech'];need(row['cue']==54 and row['caption']==r['original_target_caption'],'target caption altered')
 wav(out/'original-whole-group-native-raw.wav',oldraw);wav(out/'original-whole-group-native-used.wav',oldused);wav(out/'preserved-native-first-five-cues.wav',prefix);wav(out/'A-actual-native-last-cue54.wav',A)
 cfg=read(source/'course/preferred-erp-voice.json');provider.prepare(source,cfg,a.models);worker,_,speaker,alignpath,_=provider.create(source,cfg,a.models)
 aligner=voice.PreferredAligner(alignpath,source);aligner.lesson_id=r['lesson']
 try:
  ac,aprf=aligner.align(oldused.astype(np.float32)/32768,24000,rr);need(ac==r['old_native_strict_cuts'],'old original actual six-cue cuts not replayed')
 except BaseException:worker.close();raise
 ctx={'id':r['lesson'],'group':12,'scene':5,'cues':[54],'seed':r['candidate_seed'],'capture_text_sha256':r['candidate_capture_text_sha256']}
 try:rawf,sr=worker(r['approved_candidate_speech'],ctx)
 finally:worker.close()
 need(sr==24000 and speaker=='serena' and np.asarray(rawf).ndim==1 and np.isfinite(rawf).all(),'wrong actual fixed stock voice')
 raw=pcm(rawf);ed,pause=provider.reduce_excess_quiet(rawf,sr);used=pcm(ed);need(np.array_equal(exact_retain(raw,pause,rawf),used),'candidate used PCM not exactly quiet-only retained')
 combined=np.concatenate([prefix,used]);need(sha(combined[:i].tobytes())==r['old_first_five_cues_used_PCM_sha256'],'five-cue prefix changed')
 wav(out/'B-only-new-cue54-native-raw.wav',raw);wav(out/'B-only-new-cue54-native-used.wav',used);wav(out/'candidate-prefix-plus-B-used.wav',combined)
 cuts=proof=err=None
 try:
  cuts,proof=aligner.align(used.astype(np.float32)/32768,24000,[row]);need(cuts==[0] and len(proof['boundary_evidence'])==1 and proof['boundary_evidence'][0]['cue']==54,'one genuine complete cue required')
 except ValueError as e:err=str(e);cuts=None;proof=None
 dump(out/'native-prefix-and-last-cue-alignment.json',{'source':SOURCE,'request_sha256':CONFIG,'candidate_text_sha256':r['candidate_capture_text_sha256'],'candidate_inventory_sha256':r['candidate_inventory_sha256'],'six_original_cuts_replayed':ac,'old_group_used_pcm_sha256':sha(oldused.tobytes()),'preserved_first_five_cues_samples':i,'preserved_first_five_PCM_sha256':sha(prefix.tobytes()),'old_last_cue_PCM_sha256':sha(A.tobytes()),'new_actual_calls':1,'new_last_raw_pcm_sha256':sha(raw.tobytes()),'new_last_used_pcm_sha256':sha(used.tobytes()),'new_last_raw_samples':len(raw),'new_last_used_samples':len(used),'new_last_pause_receipt':pause,'new_last_cue_cuts':cuts,'new_last_alignment':proof,'new_alignment_error':err,'candidate_combined_used_pcm_sha256':sha(combined.tobytes()),'candidate_combined_samples':len(combined),'candidate_combined_is_two_native_spans_not_single_new_raw':True,'human_listened':False,'not_content_or_publication_approval':True})
 m=a.models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(m/'tokens.txt'),paraformer=str(m/'model.int8.onnx'),num_threads=2);wm=a.models/'whisper-base';wm.mkdir()
 for name,n,h in WHISPER_FILES:provider.pull('https://huggingface.co/'+WHISPER_REPO+'/resolve/'+WHISPER_REV+'/'+name,wm/name,n,n,h)
 def wh(language):return so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language=language,task='transcribe',num_threads=2)
 wzh=wh('zh');wen=wh('en')
 def hear(y,en=False):
  x=resample_poly(y.astype(np.float32)/32768,2,3).astype(np.float32);tok,ts=aligner.observe(x,16000);z=small.create_stream();z.accept_waveform(16000,x);small.decode_stream(z);w=wzh.create_stream();w.accept_waveform(16000,x);wzh.decode_stream(w);v={'large':''.join(tok),'small':z.result.text,'whisper_zh':w.result.text,'actual_large_tokens':tok,'actual_large_times':ts}
  if en:
   w=wen.create_stream();w.accept_waveform(16000,x);wen.decode_stream(w);v['whisper_en']=w.result.text
  return v
 ao=hear(A);bo=hear(used);terms={}
 # Observe the existing actual English name with unique large-ASR token span;
 # use the real local waveform for other recognizers, never invented timing.
 chars='';ix=[]
 for j,t in enumerate(bo['actual_large_tokens']):
  z=norm(t);chars+=z;ix.extend([j]*len(z))
 for title,name in TERMS.items():
  p=chars.find(name)
  if p<0 or chars.find(name,p+1)>=0:terms[title]={'actual_unique_native_term_anchor':False};continue
  a0,b0=ix[p],ix[p+len(name)-1];ts=bo['actual_large_times'];lo=max(0,round((float(ts[a0])-.12)*24000));hi=min(len(used),round((float(ts[b0+1])+.12 if b0+1<len(ts) else len(used)/24000)*24000))
  if hi-lo<4800:terms[title]={'actual_unique_native_term_anchor':False};continue
  actual=used[lo:hi];wav(out/f'B-native-actual-term-{title}.wav',actual);v=hear(actual,True)
  flags={'large':name in norm(bo['large']),'small':name in norm(bo['small']) or name in norm(v['small']),'whisper':name in norm(bo['whisper_zh']) or name in norm(v['whisper_zh']) or name in norm(v['whisper_en'])}
  terms[title]={'actual_unique_native_term_anchor':True,'actual_sample_range':[lo,hi],'actual_tokens':bo['actual_large_tokens'][a0:b0+1],'actual_onsets':ts[a0:b0+1],'actual_local_observations':v,'three_independent_name_flags':flags}
 def examples(s):
  q=norm(s).replace('門','门').replace('範圍','范围').replace('類','类').replace('尋','寻')
  return {'nearby_store_and_delivery':'附近门店' in q and '配送范围' in q,'similar_goods':'相似商品' in q}
 ex={k:examples(bo[k]) for k in ('large','small','whisper_zh')}
 example_ok=all(sum(bool(v[key]) for v in ex.values())>=2 for key in ('nearby_store_and_delivery','similar_goods'))
 coverage={k:lex(row['speech'],bo[k],cv) for k in ('large','small','whisper_zh')}
 content_ok=example_ok and all(coverage[k]['coverage']>=.82 and coverage[k]['max_missing']<8 for k in ('large','small')) and not (coverage['large']['potential_extra_repeat'] and coverage['small']['potential_extra_repeat'])
 terms_ok=set(terms)==set(TERMS) and all(q.get('actual_unique_native_term_anchor') and all(q['three_independent_name_flags'].values()) for q in terms.values())
 a0=profile(A);b0=profile(used);a0['units_per_s']=units(r['original_target_speech'])/a0['seconds'];b0['units_per_s']=units(row['speech'])/b0['seconds'];cadence_ok=2.8<=b0['units_per_s']<=6.1 and b0['max_gap_seconds']<=max(1.2,a0['max_gap_seconds']+.15)
 accept=cuts==[0] and terms_ok and content_ok and cadence_ok
 report={'source':SOURCE,'request_sha256':CONFIG,'new_actual_calls':1,'same_fixed_03':True,'preserved_prefix_sha256':sha(prefix.tobytes()),'preserved_prefix_samples':i,'old_last_native_used_sha256':sha(A.tobytes()),'candidate_last_raw_sha256':sha(raw.tobytes()),'candidate_last_used_sha256':sha(used.tobytes()),'candidate_last_samples':len(used),'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_inventory_sha256':r['candidate_inventory_sha256'],'candidate_speech_inventory_sha256':r['candidate_inventory_sha256'],'new_raw_pcm_sha256':sha(raw.tobytes()),'new_used_pcm_sha256':sha(used.tobytes()),'new_pause_receipt':pause,'new_strict_cuts':cuts,'candidate_combined_used_pcm_sha256':sha(combined.tobytes()),'candidate_combined_samples':len(combined),'candidate_combined_native_two_spans':True,'new_last_pause_receipt':pause,'new_last_strict_cuts':cuts,'new_last_alignment':proof,'new_alignment_error':err,'old_actual_last_ASR':ao,'new_actual_last_ASR':bo,'new_actual_name_evidence':terms,'new_actual_examples':ex,'source_coverage':coverage,'all_three_actual_name_evidence_ok':terms_ok,'both_actual_business_examples_and_content_ok':content_ok,'old_last_cadence':a0,'new_last_cadence':b0,'cadence_ok':cadence_ok,'final_one_cue_candidate_accepted':accept,'human_listened':False,'no_publication':True}
 dump(out/'actual-final-cue54-contrast.json',report)
 print(json.dumps({k:report[k] for k in ['new_last_strict_cuts','new_alignment_error','new_actual_name_evidence','new_actual_examples','source_coverage','all_three_actual_name_evidence_ok','both_actual_business_examples_and_content_ok','cadence_ok','final_one_cue_candidate_accepted']},ensure_ascii=False,allow_nan=False,default=native_json),flush=True)
 need(accept,'final one real same-voice cue54 did not satisfy actual name/content/cadence gates; evidence retained, no further seed')
if __name__=='__main__':main()
