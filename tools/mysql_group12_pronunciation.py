"""One real native-A/B stock Serena technical-name comparison. No artifact publication.
A = actually generated original seed03 RAW, exactly reconstructed used PCM.
B = same seed, same six cues, only punctuation/letter spacing in cue54. One call.
"""
from __future__ import annotations
import argparse,copy,hashlib,io,json,math,os,stat,subprocess,sys,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='8923960abefc8764d79b79293323ee4e1e0cfb2d'
CONFIG='112e323098c5f04e52e5f8c293780b9db2091aff55a8ed38d4e702042394221e'
WHISPER_REPO='csukuangfj/sherpa-onnx-whisper-base';WHISPER_REV='bb53ee204431c90d314c1cc08d28d23e5b7927cc'
WHISPER_FILES=[('base-encoder.int8.onnx',29120534,'0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11'),('base-decoder.int8.onnx',130672026,'9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d'),('base-tokens.txt',816730,'b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')]
TERMS={'PostgreSQL':'postgresql','PostGIS':'postgis','PGVector':'pgvector'}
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
def verify_origin(r,z):
 need(z.stat().st_size==r['origin_zip_size'] and digest(z)==r['origin_zip_sha256'],'wrong official immutable native artifact')
 with zipfile.ZipFile(z) as f:
  members=f.infolist();need(len(members)==27 and len(f.namelist())==len(set(f.namelist())) and sum(x.file_size for x in members)<18000000,'wrong actual archive inventory')
  for v in members:
   p=Path(v.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in v.filename and (v.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe native archive path')
  prefix=r['lesson']+'/group-012';b=f.read(prefix+'.wav');meta=f.read(prefix+'.json');cad=f.read(prefix+'.cadence.json')
 need(sha(b)==r['old_raw_wav_sha256'] and sha(meta)==r['old_meta_sha256'] and sha(cad)==r['old_cadence_sha256'],'wrong specific native take or original metadata')
 j=json.loads(meta);p=j['profile'];need(p['id']==r['lesson'] and p['group']==r['group'] and p['cues']==r['cues'] and p['scene']==r['scene'] and p['seed']==r['old_selected_seed']==r['candidate_seed']==20270103,'wrong actual new original seed03 input scope')
 need(p['cadence_selection']['selected_seed']==20270103 and p['cadence_selection']['explicit_same_voice_repair']['new_actual_calls']==1 and [x['seed'] for x in p['cadence_selection']['prior_attempts']]==[20270101,20270102],'wrong actual seed03 provenance')
 need(j['text']==r['exact_original_input']==p['actual_synthesis_text'] and sha(j['text'].encode())==r['original_capture_text_sha256']==p['capture_text_sha256'],'wrong original exact synthesis text')
 raw=pcm_bytes(b);used=exact_retain(raw,p['pause_reduction'])
 need(sha(raw.tobytes())==p['raw_pcm_sha256']==r['old_raw_pcm_sha256'] and len(raw)==p['raw_samples']==r['old_raw_samples'] and sha(used.tobytes())==p['used_pcm_sha256']==j['used_pcm_sha256']==r['old_used_pcm_sha256'] and len(used)==p['samples']==r['old_used_samples'],'failed actual raw/used PCM identity')
 old=r['exact_original_per_cue_speech'];new=r['candidate_per_cue_speech'];chg=r['changed_cue_only']
 need(len(old)==len(new)==len(r['cues'])==6 and r['cues']==[49,50,51,52,53,54] and r['target_cue']==54 and [i for i,(a,b) in enumerate(zip(old,new)) if a!=b]==[5],'unexpected change to other five cues')
 need(chg['old']==old[-1] and chg['new']==new[-1] and chg['cue']==54 and chg['caption_unchanged']==r['exact_original_per_cue_caption'][-1] and norm(old[-1])==norm(new[-1]) and old[-1]!=new[-1] and chg['only_space_and_punctuation_equivalent'] is True,'changed technical source concepts')
 need(new[-1]=='Postgres Q L 的地理扩展，Post G I S，能查附近门店和配送范围；向量扩展，P G Vector，能找相似商品。','not explicitly reviewed cue54 spelling/pauses')
 need(''.join(old)==r['exact_original_input'] and ''.join(new)==r['exact_candidate_input'] and sha(compact(old))==r['original_speech_inventory_sha256'] and sha(compact(new))==r['candidate_speech_inventory_sha256'] and sha(r['exact_candidate_input'].encode())==r['candidate_capture_text_sha256'],'wrong original/candidate content inventory bind')
 return raw,used,p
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
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--request',type=Path,required=True);ap.add_argument('--archive',type=Path,required=True);ap.add_argument('--source',type=Path);ap.add_argument('--models',type=Path);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--preflight-artifact-only',action='store_true');a=ap.parse_args()
 need(digest(a.request)==CONFIG,'wrong explicit fixed comparison request')
 r=read(a.request);need(r['source']==SOURCE and r['max_new_actual_calls']==1 and r['no_seed_sweep'] and r['no_source_or_caption_edits'] and r['no_publish'],'wrong actual authorized scope')
 oldraw,oldused,oldprofile=verify_origin(r,a.archive);out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 if a.preflight_artifact_only:
  dump(out/'artifact-only-preflight.json',{'request_sha256':CONFIG,'native_old_raw_sha256':sha(oldraw.tobytes()),'native_old_used_sha256':sha(oldused.tobytes()),'candidate_capture_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'new_actual_calls':0,'source_checkout_not_checked':True,'not_synthesis_or_approval':True});print('Actual native A scope preflight verified, no synthesis.');return
 need(a.source is not None and a.models is not None,'missing pinned source/model root')
 source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable recovery provider source')
 sys.path.insert(0,str(source/'tools'));import natural_voice_provider as provider,natural_voice as voice,continuous_voice as cv
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 l=next(v for v in read(source/'course/lessons.json') if v['id']==r['lesson']);allrows=cv.cue_rows(l,voice.source_pairs);oldrows=[allrows[i-1] for i in r['cues']]
 need([v['caption'] for v in oldrows]==r['exact_original_per_cue_caption'] and [v['speech'] for v in oldrows]==r['exact_original_per_cue_speech'],'pinned source and exact actual original differ')
 rows=copy.deepcopy(oldrows);rows[-1]['speech']=r['changed_cue_only']['new'];need([v['caption'] for v in rows]==r['exact_original_per_cue_caption'] and [v['speech'] for v in rows]==r['candidate_per_cue_speech'] and cv.norm(r['exact_original_input'])==cv.norm(r['exact_candidate_input']),'candidate source words changed')
 wav(out/'A-original-actual-seed03-raw.wav',oldraw);wav(out/'A-original-actual-seed03-used.wav',oldused)
 cfg=read(source/'course/preferred-erp-voice.json');provider.prepare(source,cfg,a.models);worker,_,speaker,alignpath,_=provider.create(source,cfg,a.models)
 aligner=voice.PreferredAligner(alignpath,source);aligner.lesson_id=r['lesson']
 def strict(w,rr):
  cuts,proof=aligner.align(w.astype(np.float32)/32768,24000,rr)
  need(len(cuts)==len(rr)==len(proof['boundary_evidence'])==6 and cuts[0]==0 and all(x<y for x,y in zip(cuts,cuts[1:])) and cuts[-1]<len(w),'six actual full cue boundaries required')
  return cuts,proof
 # Confirm native old actual measured clock before any new synthesis.
 try:
  ac,aprf=strict(oldused,oldrows);need(ac==r['original_old_actual_strict_cuts'],'old actual native strict clock differs')
 except BaseException:
  worker.close();raise
 ctx=dict(id=r['lesson'],group=12,scene=5,cues=r['cues'],capture_text_sha256=r['candidate_capture_text_sha256'],seed=r['candidate_seed'])
 try:rawf,sr=worker(r['exact_candidate_input'],ctx)
 finally:worker.close()
 need(sr==24000 and speaker=='serena' and np.asarray(rawf).ndim==1 and np.isfinite(rawf).all(),'wrong actual preferred stock voice')
 newraw=pcm(rawf);e,pause=provider.reduce_excess_quiet(rawf,sr);newused=pcm(e);need(np.array_equal(exact_retain(newraw,pause,rawf),newused),'nonexact retained candidate PCM')
 wav(out/'B-same-seed03-candidate-raw.wav',newraw);wav(out/'B-same-seed03-candidate-used.wav',newused)
 bc=bprf=err=None
 try:bc,bprf=strict(newused,rows)
 except ValueError as e:err=str(e)
 dump(out/'native-and-alignment.json',{'source':SOURCE,'request_sha256':CONFIG,'new_actual_calls':1,'old_native_raw_sha256':sha(oldraw.tobytes()),'old_native_used_sha256':sha(oldused.tobytes()),'new_native_raw_sha256':sha(newraw.tobytes()),'new_native_used_sha256':sha(newused.tobytes()),'new_pause_receipt':pause,'old_strict_cuts':ac,'old_strict_alignment':aprf,'new_strict_cuts':bc,'new_strict_alignment':bprf,'new_alignment_error':err,'not_content_or_publication_approval':True,'human_listened':False})
 def realclips(x,rr,cuts,letter):
  result={}
  if cuts:
   for row,lo,hi in zip(rr,cuts,cuts[1:]+[len(x)]):
    y=x[lo:hi];result[row['cue']]=y;wav(out/f'{letter}-actual-cue-{row["cue"]}.wav',y)
  return result
 A=realclips(oldused,oldrows,ac,'A');B=realclips(newused,rows,bc,'B')
 m=a.models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(m/'tokens.txt'),paraformer=str(m/'model.int8.onnx'),num_threads=2)
 wm=a.models/'whisper-base';wm.mkdir()
 for name,n,h in WHISPER_FILES:provider.pull('https://huggingface.co/'+WHISPER_REPO+'/resolve/'+WHISPER_REV+'/'+name,wm/name,n,n,h)
 def wh(language):return so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language=language,task='transcribe',num_threads=2)
 whzh=wh('zh');when=wh('en')
 def hear(clip,also_en=False):
  v=resample_poly(clip.astype(np.float32)/32768,2,3).astype(np.float32);tok,ts=aligner.observe(v,16000)
  s=small.create_stream();s.accept_waveform(16000,v);small.decode_stream(s)
  w=whzh.create_stream();w.accept_waveform(16000,v);whzh.decode_stream(w)
  res={'large':''.join(tok),'small':s.result.text,'whisper_zh':w.result.text,'actual_large_tokens':tok,'actual_large_times':ts}
  if also_en:
   t=when.create_stream();t.accept_waveform(16000,v);when.decode_stream(t);res['whisper_en']=t.result.text
  return res
 def peru(rr,clips):
  result={}
  for row in rr:
   cue=row['cue']
   if cue in clips:
    obs=hear(clips[cue]);result[cue]={'source':row['speech'],'obs':obs,'lexical':{k:lex(row['speech'],obs[k],cv) for k in ('large','small','whisper_zh')}}
  return result
 AA=peru(oldrows,A);BB=peru(rows,B)
 # A's actual observed native time windows are independently established from
 # the previous real native strict group, not a guessed reference time.
 termsA={};termsB={}
 for title,name in TERMS.items():
  s,e=r['old_native_term_windows_seconds'][title];lo=max(0,round((s-.08)*24000));hi=min(len(oldused),round((e+.22)*24000));q=oldused[lo:hi]
  wav(out/f'A-native-term-{title}.wav',q);termsA[title]={'sample_range':[lo,hi],'obs':hear(q,True)}
 if bc is not None:
  obs=BB[54]['obs'];tok=obs['actual_large_tokens'];ts=obs['actual_large_times'];chars='';ix=[]
  for i,t in enumerate(tok):
   q=norm(t);chars+=q;ix.extend([i]*len(q))
  for title,name in TERMS.items():
   p=chars.find(name)
   if p<0 or chars.find(name,p+1)>=0:
    termsB[title]={'strictly_observed_unique_actual_term':False,'reason':'no unique exact real large ASR spelling; no fabricated clip/clock'};continue
   i,j=ix[p],ix[p+len(name)-1];need(0<=i<=j<len(ts),'bad actual measured term indices')
   lo=max(0,round((float(ts[i])-.10)*24000));hi=min(len(B[54]),round((float(ts[j+1])+.12 if j+1<len(ts) else len(B[54])/24000)*24000))
   if hi-lo<round(.2*24000):
    termsB[title]={'strictly_observed_unique_actual_term':False,'reason':'real observed term window too short'};continue
   y=B[54][lo:hi];wav(out/f'B-native-term-{title}.wav',y);termobs=hear(y,True)
   # Large actual name must be unique and within the actual target cue. The
   # other independent model and Whisper must support the name either in the
   # complete cue or this independently recognized native localized clip.
   flags={'large':name in norm(obs['large']),'small':name in norm(obs['small']) or name in norm(termobs['small']),'whisper':name in norm(obs['whisper_zh']) or name in norm(termobs['whisper_zh']) or name in norm(termobs['whisper_en'])}
   termsB[title]={'strictly_observed_unique_actual_term':True,'actual_target_relative_sample_range':[lo,hi],'actual_term_tokens':tok[i:j+1],'actual_term_onsets':ts[i:j+1],'obs':termobs,'three_independent_actual_name_flags':flags}
 def aggregate(d,k):return sum(v['lexical'][k]['matched_units'] for v in d.values())/max(1,sum(v['lexical'][k]['source_units'] for v in d.values()))
 before={k:aggregate(AA,k) for k in ('large','small','whisper_zh')};after={k:aggregate(BB,k) for k in before} if BB else {};low=[];repeat=[]
 for cue,v in BB.items():
  a0,b0=v['lexical']['large'],v['lexical']['small']
  if min(a0['coverage'],b0['coverage'])<.78 or all(x['max_missing']>=8 for x in (a0,b0)):low.append(cue)
  if a0['potential_extra_repeat'] and b0['potential_extra_repeat']:repeat.append(cue)
 x0=profile(oldused);x1=profile(newused);x0['units_per_sec']=units(r['exact_original_input'])/x0['seconds'];x1['units_per_sec']=units(r['exact_candidate_input'])/x1['seconds'];cadence_ok=2.8<=x1['units_per_sec']<=6.1 and x1['max_gap_seconds']<=max(1.2,x0['max_gap_seconds']+.15)
 content_ok=len(BB)==6 and all(after.get(k,0)>=max(.86,before[k]-.025) for k in ('large','small')) and not low and not repeat
 technology_ok=set(termsB)==set(TERMS) and all(v.get('strictly_observed_unique_actual_term') and all(v['three_independent_actual_name_flags'].values()) for v in termsB.values())
 improved=bc is not None and content_ok and technology_ok and cadence_ok
 report={'source':SOURCE,'origin_run':r['origin_run'],'origin_artifact':r['origin_artifact'],'request_sha256':CONFIG,'origin_zip_sha256':r['origin_zip_sha256'],'A_actual_native_raw_and_used_validated':True,'B_new_actual_calls':1,'speaker':speaker,'same_seed03':True,'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'new_raw_pcm_sha256':sha(newraw.tobytes()),'new_used_pcm_sha256':sha(newused.tobytes()),'new_raw_samples':len(newraw),'new_used_samples':len(newused),'new_pause_receipt':pause,'old_strict_cuts':ac,'new_strict_cuts':bc,'new_alignment':bprf,'new_alignment_error':err,'old_actual_cue_recognition':AA,'new_actual_cue_recognition':BB,'old_actual_native_term_windows':termsA,'new_actual_native_term_windows':termsB,'old_coverage':before,'new_coverage':after,'low_missing_cues':low,'potential_repeat_cues':repeat,'old_cadence':x0,'new_cadence':x1,'all_six_content_ok':content_ok,'three_actual_technical_names_ok':technology_ok,'cadence_ok':cadence_ok,'actual_candidate_improved':improved,'human_listened':False,'no_publish':True}
 dump(out/'actual-contrast.json',report);print(json.dumps({k:report[k] for k in ['new_strict_cuts','new_alignment_error','new_actual_native_term_windows','old_coverage','new_coverage','all_six_content_ok','three_actual_technical_names_ok','cadence_ok','actual_candidate_improved']},ensure_ascii=False,allow_nan=False,default=native_json),flush=True)
 need(improved,'actual one-group fixed candidate did not satisfy all three terms, six strict cues, content, and pace; preserved actual evidence only')
if __name__=='__main__':main()
