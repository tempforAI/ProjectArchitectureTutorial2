"""One actual native Redis term comparison; no repository/source/publication writes."""
from __future__ import annotations
import argparse,copy,hashlib,io,json,math,os,stat,subprocess,sys,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='2d358f795d602296666d5dd2a6ed7ee91c5c0ba9'
CONFIG='d8c54e8897513e5771182788be5f4452c45feb1608549bb40ed69eb14d4c7413'
WHISPER_REPO='csukuangfj/sherpa-onnx-whisper-base';WHISPER_REV='bb53ee204431c90d314c1cc08d28d23e5b7927cc'
WHISPER_FILES=[('base-encoder.int8.onnx',29120534,'0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11'),('base-decoder.int8.onnx',130672026,'9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d'),('base-tokens.txt',816730,'b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')]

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
def safezip(z,count,limit):
 members=z.infolist();need(len(members)==count and len(z.namelist())==len(set(z.namelist())) and sum(v.file_size for v in members)<limit,'unexpected official ZIP inventory')
 for v in members:
  p=Path(v.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in v.filename and (v.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe ZIP')
def verify(r,rawzip,delivered):
 need(rawzip.stat().st_size==r['native_origin_zip_size'] and digest(rawzip)==r['native_origin_zip_sha256'] and delivered.stat().st_size==r['current_actual_zip_size'] and digest(delivered)==r['current_actual_zip_sha256'],'incorrect official archive source')
 lid=r['lesson'];prefix=lid+'/group-012'
 with zipfile.ZipFile(rawzip) as z:
  safezip(z,82,60000000);rawb=z.read(prefix+'.wav');metab=z.read(prefix+'.json')
 need(sha(rawb)==r['old_raw_wav_sha256'] and sha(metab)==r['old_meta_sha256'],'wrong specific actual native raw')
 j=json.loads(metab);p=j['profile'];need(p['id']==lid and p['group']==r['group']==12 and p['scene']==r['scene'] and p['cues']==r['cues']==[64,65,66,67,68,69] and p['seed']==r['old_selected_seed']==r['candidate_seed']==20270101 and [v['seed'] for v in p['cadence_selection']['candidates']]==r['old_known_attempted_seeds']==[20270101],'wrong original actual group/seed')
 x=pcm_bytes(rawb);u=exact_retain(x,p['pause_reduction']);need(sha(x.tobytes())==p['raw_pcm_sha256']==r['old_raw_pcm_sha256'] and sha(u.tobytes())==p['used_pcm_sha256']==j['used_pcm_sha256']==r['old_used_pcm_sha256'] and len(x)==p['raw_samples']==r['old_raw_samples'] and len(u)==p['samples']==r['old_used_samples'],'wrong actual native used PCM')
 with zipfile.ZipFile(delivered) as z:
  safezip(z,17,19000000);batch=z.read('batch-09.json');m=json.loads(batch);need(sha(batch)==r['current_actual_batch_manifest_sha256'] and m['source']==SOURCE and m['run']==r['current_actual_run'] and m['complete'] is True,'wrong actual completed recovery producer')
  q=next(v for v in m['records'] if v['id']==lid);need(q['files']==r['current_actual_lesson_files'],'current actual record changed')
  for name,proof in q['files'].items():
   v=z.read(lid+'/'+name);need(len(v)==proof['bytes'] and sha(v)==proof['sha256'],'recovered actual file changed')
  t=json.loads(z.read(lid+'/'+lid+'.timing.json'));pr=json.loads(z.read(lid+'/'+lid+'.prosody.json'))
 g=pr['groups'][12];gp=pr['actual_acoustic_profiles'][12];orig=[v for v in t['lines'] if v['paragraph']==12]
 need(g['cues']==gp['cues']==p['cues'] and gp['raw_pcm_sha256']==p['raw_pcm_sha256'] and gp['used_pcm_sha256']==p['used_pcm_sha256']==g['pcm16_sha256'],'current final Redis actual group not same native old')
 need([v['start_sample']-g['start_sample'] for v in orig]==r['old_actual_cuts'] and [v['caption'] for v in orig]==r['exact_original_per_cue_caption'] and [v['speech'] for v in orig]==r['exact_original_per_cue_speech'],'current actual cue clock/source not bound')
 old=r['exact_original_per_cue_speech'];new=r['candidate_per_cue_speech'];ch=r['changed_cue_only']
 need(len(old)==len(new)==6 and [i for i,(v,w) in enumerate(zip(old,new)) if v!=w]==[5] and ch['old']==old[-1]=='需要平滑些，就改用滑动窗口或令牌桶。' and ch['new']==new[-1]=='需要平滑些，就改用滑动窗口或令牌桶算法。' and ch['caption_unchanged']==orig[-1]['caption'] and ch['only_explanatory_algorithm_word_added'] is True,'wrong scoped explanatory term change')
 need(new[-1]==old[-1][:-1]+'算法。' and ''.join(old)==j['text']==r['exact_original_input'] and sha(j['text'].encode())==p['capture_text_sha256']==r['original_capture_text_sha256'] and ''.join(new)==r['exact_candidate_input'] and sha(r['exact_candidate_input'].encode())==r['candidate_capture_text_sha256'] and sha(compact(old))==r['original_speech_inventory_sha256'] and sha(compact(new))==r['candidate_speech_inventory_sha256'],'wrong exact text inventory or added concepts')
 return x,u
def term_flags(obs):
 s=norm(obs).replace('滑動','滑动').replace('令排頭','令排头').replace('另排頭','另排头')
 return {'correct_token_bucket':'令牌桶' in s,'incorrect_head_variant':any(x in s for x in ('令排头','另排头','令牌头','另牌头')),'sliding_window':'滑动窗口' in s}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--request',required=True,type=Path);ap.add_argument('--raw',required=True,type=Path);ap.add_argument('--delivered',required=True,type=Path);ap.add_argument('--source',type=Path);ap.add_argument('--models',type=Path);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--preflight-artifact-only',action='store_true');a=ap.parse_args()
 need(digest(a.request)==CONFIG,'wrong exact reviewed request');r=read(a.request);need(r['source']==SOURCE and r['max_new_actual_calls']==1 and r['no_seed_sweep'] and r['no_source_or_caption_edits'] and r['no_publish'],'wrong authorized scope')
 oldraw,oldused=verify(r,a.raw,a.delivered);out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 if a.preflight_artifact_only:
  dump(out/'artifact-only-preflight.json',{'request_sha256':CONFIG,'old_raw_pcm_sha256':sha(oldraw.tobytes()),'old_used_pcm_sha256':sha(oldused.tobytes()),'candidate_input_sha256':r['candidate_capture_text_sha256'],'source_checkout_not_checked':True,'new_actual_calls':0,'not_synthesis_or_approval':True});print('Actual native A and final recovered media preflight verified. No synthesis.');return
 need(a.source is not None and a.models is not None,'missing pinned source/provider models');source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable current provider source')
 sys.path.insert(0,str(source/'tools'));import natural_voice_provider as provider,natural_voice as voice,continuous_voice as cv
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 l=next(v for v in read(source/'course/lessons.json') if v['id']==r['lesson']);rr=cv.cue_rows(l,voice.source_pairs);oldrows=[rr[i-1] for i in r['cues']]
 need([v['caption'] for v in oldrows]==r['exact_original_per_cue_caption'] and [v['speech'] for v in oldrows]==r['exact_original_per_cue_speech'],'source differs from actual old')
 rows=copy.deepcopy(oldrows);rows[-1]['speech']=r['changed_cue_only']['new'];need([v['caption'] for v in rows]==r['exact_original_per_cue_caption'] and [v['speech'] for v in rows]==r['candidate_per_cue_speech'],'changed another subtitle/cue')
 wav(out/'A-original-native-raw.wav',oldraw);wav(out/'A-original-native-used.wav',oldused)
 cfg=read(source/'course/preferred-erp-voice.json');provider.prepare(source,cfg,a.models);worker,_,speaker,alignpath,_=provider.create(source,cfg,a.models)
 aligner=voice.PreferredAligner(alignpath,source);aligner.lesson_id=r['lesson']
 def strict(x,rr):
  cuts,proof=aligner.align(x.astype(np.float32)/32768,24000,rr)
  need(len(cuts)==len(rr)==len(proof['boundary_evidence'])==6 and cuts[0]==0 and all(a<b for a,b in zip(cuts,cuts[1:])) and cuts[-1]<len(x),'six actual complete cue anchors required')
  return cuts,proof
 try:ac,aprf=strict(oldused,oldrows);need(ac==r['old_actual_cuts'],'actual prior strict clock differs from verified delivered media')
 except BaseException:worker.close();raise
 ctx=dict(id=r['lesson'],group=r['group'],scene=r['scene'],cues=r['cues'],capture_text_sha256=r['candidate_capture_text_sha256'],seed=r['candidate_seed'])
 try:rawf,sr=worker(r['exact_candidate_input'],ctx)
 finally:worker.close()
 need(sr==24000 and speaker=='serena' and np.asarray(rawf).ndim==1 and np.isfinite(rawf).all(),'wrong original preferred stock voice')
 br=pcm(rawf);e,pause=provider.reduce_excess_quiet(rawf,sr);bu=pcm(e);need(np.array_equal(exact_retain(br,pause,rawf),bu),'retained B PCM not exact')
 wav(out/'B-same-original-seed-raw.wav',br);wav(out/'B-same-original-seed-used.wav',bu);bc=bprf=err=None
 try:bc,bprf=strict(bu,rows)
 except ValueError as e:err=str(e)
 dump(out/'native-and-alignment.json',{'source':SOURCE,'request_sha256':CONFIG,'old_actual_native_raw_sha256':sha(oldraw.tobytes()),'old_actual_native_used_sha256':sha(oldused.tobytes()),'new_actual_native_raw_sha256':sha(br.tobytes()),'new_actual_native_used_sha256':sha(bu.tobytes()),'new_actual_calls':1,'new_pause_receipt':pause,'old_strict_cuts':ac,'old_alignment':aprf,'new_strict_cuts':bc,'new_alignment':bprf,'new_alignment_error':err,'not_content_or_release_approval':True,'human_listened':False})
 def clips(x,rr,cuts,letter):
  result={}
  if cuts:
   for v,lo,hi in zip(rr,cuts,cuts[1:]+[len(x)]):
    y=x[lo:hi];result[v['cue']]=y;wav(out/f'{letter}-actual-cue-{v["cue"]}.wav',y)
  return result
 A=clips(oldused,oldrows,ac,'A');B=clips(bu,rows,bc,'B')
 m=a.models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(m/'tokens.txt'),paraformer=str(m/'model.int8.onnx'),num_threads=2);wm=a.models/'whisper-base';wm.mkdir()
 for name,n,h in WHISPER_FILES:provider.pull('https://huggingface.co/'+WHISPER_REPO+'/resolve/'+WHISPER_REV+'/'+name,wm/name,n,n,h)
 wh=so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2)
 def hear(x):
  v=resample_poly(x.astype(np.float32)/32768,2,3).astype(np.float32);tok,ts=aligner.observe(v,16000);s=small.create_stream();s.accept_waveform(16000,v);small.decode_stream(s);w=wh.create_stream();w.accept_waveform(16000,v);wh.decode_stream(w)
  return {'large':''.join(tok),'small':s.result.text,'whisper':w.result.text,'actual_tokens':tok,'actual_onsets':ts}
 def peru(rr,clips):
  d={}
  for q in rr:
   if q['cue'] in clips:
    v=hear(clips[q['cue']]);d[q['cue']]={'source':q['speech'],'obs':v,'lexical':{k:lex(q['speech'],v[k],cv) for k in ('large','small','whisper')}}
  return d
 AA=peru(oldrows,A);BB=peru(rows,B)
 oldflags={k:term_flags(AA[69]['obs'][k]) for k in ('large','small','whisper')};newflags={k:term_flags(BB[69]['obs'][k]) for k in ('large','small','whisper')} if 69 in BB else {}
 # Actual six cue word coverage and critical rate/numeric concepts must remain.
 def aggregate(d,k):return sum(x['lexical'][k]['matched_units'] for x in d.values())/max(1,sum(x['lexical'][k]['source_units'] for x in d.values()))
 before={k:aggregate(AA,k) for k in ('large','small','whisper')};after={k:aggregate(BB,k) for k in before} if BB else {};low=[];rep=[]
 for cue,q in BB.items():
  x,y=q['lexical']['large'],q['lexical']['small']
  if min(x['coverage'],y['coverage'])<.78 or all(v['max_missing']>=8 for v in (x,y)):low.append(cue)
  if x['potential_extra_repeat'] and y['potential_extra_repeat']:rep.append(cue)
 def numeric_concepts(obs):
  v=norm(obs).replace('計','计').replace('數','数').replace('個','个').replace('裡','里')
  return (('十秒' in v or '10秒' in v) and ('五次' in v or '5次' in v))
 def atom(obs):
  s=norm(obs);return ('原子加一' in s or '原子加1' in s)
 critical_ok=64 in BB and 65 in BB and sum(numeric_concepts(BB[64]['obs'][k]) for k in ('large','small','whisper'))>=2 and sum(atom(BB[65]['obs'][k]) for k in ('large','small','whisper'))>=2
 # If all three actual complete-cue recognizers support the core term and
 # neighboring concept, no extra ambiguous localized ASR is needed.
 term_ok=bool(newflags) and all(v['correct_token_bucket'] and not v['incorrect_head_variant'] for v in newflags.values()) and sum(v['sliding_window'] for v in newflags.values())>=2
 x0=profile(oldused);x1=profile(bu);x0['units_per_s']=units(r['exact_original_input'])/x0['seconds'];x1['units_per_s']=units(r['exact_candidate_input'])/x1['seconds'];cadence_ok=2.8<=x1['units_per_s']<=6.1 and x1['max_gap_seconds']<=max(1.2,x0['max_gap_seconds']+.15)
 content_ok=len(BB)==6 and critical_ok and all(after.get(k,0)>=max(.86,before[k]-.025) for k in ('large','small')) and not low and not rep
 improved=bc is not None and term_ok and content_ok and cadence_ok and sum(v['incorrect_head_variant'] and not v['correct_token_bucket'] for v in oldflags.values())>=2
 report={'source':SOURCE,'request_sha256':CONFIG,'current_original_run':r['current_actual_run'],'native_origin_run':r['native_origin_run'],'actual_native_A_validated':True,'old_actual_native_used_sha256':sha(oldused.tobytes()),'new_actual_native_raw_sha256':sha(br.tobytes()),'new_actual_native_used_sha256':sha(bu.tobytes()),'new_actual_calls':1,'candidate_same_original_seed':r['candidate_seed'],'new_candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'new_raw_pcm_sha256':sha(br.tobytes()),'new_used_pcm_sha256':sha(bu.tobytes()),'new_pause_receipt':pause,'old_strict_cuts':ac,'new_strict_cuts':bc,'new_alignment':bprf,'new_alignment_error':err,'old_actual_per_cue_ASR':AA,'new_actual_per_cue_ASR':BB,'old_target_flags':oldflags,'new_target_flags':newflags,'aggregate_old_coverage':before,'aggregate_new_coverage':after,'critical_rate_and_atomic_counter_concepts_ok':critical_ok,'low_content_cues':low,'potential_repeat_cues':rep,'all_six_content_ok':content_ok,'old_cadence':x0,'new_cadence':x1,'cadence_ok':cadence_ok,'three_recognizer_actual_term_improved':improved,'human_listened':False,'no_publish':True}
 dump(out/'actual-contrast.json',report);print(json.dumps({k:report[k] for k in ['new_strict_cuts','new_alignment_error','old_target_flags','new_target_flags','aggregate_old_coverage','aggregate_new_coverage','critical_rate_and_atomic_counter_concepts_ok','all_six_content_ok','cadence_ok','three_recognizer_actual_term_improved']},ensure_ascii=False,allow_nan=False,default=native_json),flush=True)
 need(improved,'one actual native same-voice candidate failed strict term/content/clock/cadence criteria; preserve actual files without replacement')
if __name__=='__main__':main()
