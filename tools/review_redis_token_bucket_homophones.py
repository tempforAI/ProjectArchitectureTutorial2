"""Independent zero-synthesis review. Do NOT build TTS or change the original pilot.
Only exact previously retained B PCM, strict actual timing, explicit same-tone Mandarin
variants, and one actual inter-sentence cadence review are permitted.
"""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,tarfile,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='2d358f795d602296666d5dd2a6ed7ee91c5c0ba9'
CONFIG='0ab35fb4afadccc18e041c5f83604d6655e57d8379af6dd9950397caec7d4c00'
WHISPER_REPO='csukuangfj/sherpa-onnx-whisper-base';WHISPER_REV='bb53ee204431c90d314c1cc08d28d23e5b7927cc'
WHISPER_FILES=[('base-encoder.int8.onnx',29120534,'0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11'),('base-decoder.int8.onnx',130672026,'9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d'),('base-tokens.txt',816730,'b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126')]
def need(v,msg):
 if not v:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):return sha(Path(p).read_bytes())
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def read(p):return json.loads(Path(p).read_text())
def nd(x):
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,np.ndarray):return x.tolist()
 raise TypeError('unknown JSON object '+type(x).__name__)
def dump(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False,default=nd)+'\n')
def pcm(b):
 with wave.open(io.BytesIO(b),'rb') as w:
  need((w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,24000),'wrong actual native WAV')
  return np.frombuffer(w.readframes(w.getnframes()),'<i2').copy()
def wav(p,x):
 with wave.open(str(p),'wb') as w:w.setparams((1,2,24000,0,'NONE','not compressed'));w.writeframes(x.astype('<i2').tobytes())
def exact_retain(raw,q):
 need(q['retained_audio_sample_exact'] is True and q['input_samples']==len(raw),'wrong original quiet policy receipt');p=0;parts=[]
 for z in q['removed_quiet_runs']:
  a,b,lo,hi=z['raw_start_sample'],z['raw_end_sample'],z['removed_start_sample'],z['removed_end_sample'];need(0<=p<=lo<hi<=b<=len(raw) and a<=lo,'invalid quiet cut')
  y=raw[a:b].astype(float)/32768;need(len(y)%240==0 and np.max(abs(y))<=10**(-38/20)+1/32768 and np.max(np.sqrt(np.mean(y.reshape(-1,240)**2,axis=1)))<=10**(-48/20)+1/32768,'removed span not objectively very quiet')
  parts.append(raw[p:lo]);p=hi
 parts.append(raw[p:]);v=np.concatenate(parts)
 need(len(v)==q['output_samples'] and len(raw)-len(v)==q['removed_samples'],'wrong retained exact sample count');return v
def verify_origin(r,z):
 need(z.stat().st_size==r['origin_zip_size'] and digest(z)==r['origin_zip_sha256'],'wrong actual original RED pilot artifact')
 with zipfile.ZipFile(z) as f:
  a=f.infolist();need(len(a)<40 and len(f.namelist())==len(set(f.namelist())) and sum(v.file_size for v in a)<15000000,'unexpected actual ZIP')
  for x in a:
   p=Path(x.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in x.filename and (x.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe artifact member')
  native=f.read('native-and-alignment.json');contrast=f.read('actual-contrast.json');need(sha(native)==r['native_receipt_sha256'] and sha(contrast)==r['contrast_receipt_sha256'],'original actual RED receipts mismatched')
  n=json.loads(native);c=json.loads(contrast)
  need(n['request_sha256']==c['request_sha256']==r['original_request_sha256'] and n['source']==c['source']==SOURCE and n['new_actual_calls']==c['new_actual_calls']==1 and c['three_recognizer_actual_term_improved'] is False,'original RED not preserved or incorrect trial')
  b={}
  for name,h in r['native_wave_container_sha256'].items():
   x=f.read(name);need(sha(x)==h,'native WAV bytes changed');b[name]=pcm(x)
  ar,au,br,bu=[b[k] for k in ['A-original-native-raw.wav','A-original-native-used.wav','B-same-original-seed-raw.wav','B-same-original-seed-used.wav']]
  need(sha(ar.tobytes())==n['old_actual_native_raw_sha256']==r['old_raw_pcm_sha256'] and sha(au.tobytes())==n['old_actual_native_used_sha256']==r['old_used_pcm_sha256'] and sha(br.tobytes())==n['new_actual_native_raw_sha256']==r['new_raw_pcm_sha256'] and sha(bu.tobytes())==n['new_actual_native_used_sha256']==r['new_used_pcm_sha256'] and np.array_equal(exact_retain(br,n['new_pause_receipt']),bu) and len(bu)==r['expected_new_used_samples'],'actual native A/B PCM identity or quiet policy mismatch')
  for letter,y,cuts in [('A',au,r['old_strict_cuts']),('B',bu,r['new_strict_cuts'])]:
   need(len(cuts)==len(r['cues'])==6 and cuts[0]==0 and all(a<b for a,b in zip(cuts,cuts[1:])) and cuts[-1]<len(y),'incomplete six original actual cuts')
   for cue,lo,hi in zip(r['cues'],cuts,cuts[1:]+[len(y)]):
    need(np.array_equal(pcm(f.read(f'{letter}-actual-cue-{cue}.wav')),y[lo:hi]),'actual original cue clip changed')
 need(n['new_strict_cuts']==c['new_strict_cuts']==r['new_strict_cuts'] and sha(r['candidate_input'].encode())==r['candidate_capture_text_sha256'] and sha(compact(r['candidate_per_cue_speech']))==r['candidate_speech_inventory_sha256'],'candidate actual capture or cues differ')
 return au,bu,n,c
def gap_review(x,r):
 f=x[:len(x)//240*240].astype(float).reshape(-1,240)/32768;rms=np.sqrt(np.mean(f*f,axis=1));peak=np.max(abs(f),axis=1)
 q=rms<10**(-38/20);z=np.flatnonzero(np.diff(np.r_[False,q,False]));gaps=[(int(a)*240,int(b)*240) for a,b in zip(z[::2],z[1::2]) if b-a>=16 and a>0 and b<len(f)]
 a,b=max(gaps,key=lambda v:v[1]-v[0]);wide=[v for v in gaps if (v[1]-v[0])/24000>r['original_ordinary_gap_limit_seconds']]
 need([a,b]==r['actual_reviewed_wide_gap_samples'] and wide==[(a,b)] and a<r['actual_reviewed_semantic_boundary_sample']<b and max(r['actual_reviewed_semantic_boundary_sample']-a,b-r['actual_reviewed_semantic_boundary_sample'])/24000<1.4 and (b-a)/24000<=r['actual_reviewed_gap_max_seconds'],'new or non-boundary long gap, do not approve')
 peakmax=20*np.log10(max(1e-8,np.max(peak[a//240:b//240])));rmsmax=20*np.log10(max(1e-8,np.max(rms[a//240:b//240])))
 need(peakmax>-38 or rmsmax>-48,'not the specific preserved noneligible quiet exception')
 return {'sample_range':[a,b],'seconds':(b-a)/24000,'actual_sentence_boundary_sample':r['actual_reviewed_semantic_boundary_sample'],'wide_threshold_dbfs_rms':-38,'max_peak_dbfs':float(peakmax),'max_rms_dbfs':float(rmsmax),'near_silence_policy_unchanged':True,'not_eligible_for_further_quiet_only_deletion':True,'other_unreviewed_long_gap_count':len(wide)-1,'actual_original_ordinary_limit':r['original_ordinary_gap_limit_seconds']}
def prepare_asr_only(source,root):
 # Use original locked read-only pull routines/constants, never provider.prepare,
 # provider.create, any TTS engine build/download, or synthesis.
 import natural_voice_provider as provider
 root.mkdir();align=root/'aligner';align.mkdir()
 for obj in provider.ALIGNER['files']:
  provider.pull('https://huggingface.co/'+provider.ALIGNER['id']+'/resolve/'+provider.ALIGNER['revision']+'/'+obj['file'],align/obj['file'],obj['bytes'],obj['bytes'],obj['sha256'])
 archive=root/(provider.ASR_NAME+'.tar.bz2');provider.pull('https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'+archive.name,archive,provider.ASR_BYTES,provider.ASR_BYTES,provider.ASR_SHA)
 with tarfile.open(archive) as z:
  chosen=[m for m in z.getmembers() if m.name in (provider.ASR_NAME+'/tokens.txt',provider.ASR_NAME+'/model.int8.onnx')];need(len(chosen)==2 and all(m.isfile() for m in chosen),'unsafe or missing fixed independent ASR entries');z.extractall(root,members=chosen,filter='data')
 archive.unlink();w=root/'whisper-base';w.mkdir()
 for name,n,h in WHISPER_FILES:provider.pull('https://huggingface.co/'+WHISPER_REPO+'/resolve/'+WHISPER_REV+'/'+name,w/name,n,n,h)
 return align,root/provider.ASR_NAME,w
def term_observation(text,variants,expected):
 from pypinyin import pinyin,Style
 s=''.join(c for c in text if c.isalnum());matches=[v for v in variants if v in s]
 observations=[{'asr_written':v,'tone3':[q[0] for q in pinyin(v,style=Style.TONE3,neutral_tone_with_five=True)]} for v in matches]
 # Explicit expected pinyin, not arbitrary fuzzy word equivalence.
 bad=[v for v in ['令牌头','令排头','另排头','另排頭','令牌頭','令排頭','另牌头'] if v in s]
 return {'recognized_reviewed_variants':observations,'correct_same_tone':bool(observations) and all(q['tone3']==expected for q in observations),'distinguishes_old_tou2':not bool(bad),'old_wrong_variants':bad,'algorithm_word_present':'算法' in s,'sliding_window_present':'滑动窗口' in s or '滑動窗口' in s}
def lex(ref,obs,cv):
 a=cv.norm(ref);b=cv.norm(obs.replace('@@',''));need(bool(a),'empty reference');pair,_,ed=cv.text_alignment(a,b) if b else ({},{},len(a))
 unmatched=[];p=None
 for i in range(len(a)+1):
  if i<len(a) and i not in pair:
   if p is None:p=i
  elif p is not None:unmatched.append(a[p:i]);p=None
 repeats=[b[i:i+2*k] for k in range(min(25,len(b)//2),7,-1) for i in range(len(b)-2*k+1) if b[i:i+k]==b[i+k:i+2*k] and b[i:i+2*k] not in a]
 return {'source_units':len(a),'matched':len(pair),'coverage':len(pair)/len(a),'longest_missing':max(map(len,unmatched),default=0),'repeats':list(dict.fromkeys(repeats))}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--request',required=True,type=Path);ap.add_argument('--archive',required=True,type=Path);ap.add_argument('--source',type=Path);ap.add_argument('--models',type=Path);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--preflight-artifact-only',action='store_true');a=ap.parse_args()
 need(digest(a.request)==CONFIG,'wrong explicitly reviewed exact subject');r=read(a.request);need(r['source']==SOURCE and r['original_pilot_conclusion']=='failure' and r['allow_new_synthesis_calls']==0 and r['no_source_edits'] and r['no_release'],'wrong independent review scope')
 A,B,n,c=verify_origin(r,a.archive);gap=gap_review(B,r);out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 # Preserve the exact already-generated candidate native bytes in this independent review artifact.
 with zipfile.ZipFile(a.archive) as original:
  for name in ('B-same-original-seed-raw.wav','B-same-original-seed-used.wav'):(out/name).write_bytes(original.read(name))
 dump(out/'native-origin-and-gap.json',{'origin_run':r['original_pilot_run'],'origin_artifact':r['original_pilot_artifact'],'origin_conclusion_preserved':'failure','A_exact_native_used_sha256':sha(A.tobytes()),'B_exact_native_used_sha256':sha(B.tobytes()),'measured_gap':gap,'new_actual_synthesis_calls':0,'not_final_content_review':True})
 if a.preflight_artifact_only:print('Exact native origin and specific real gap preflight passed; no model setup or synthesis.');return
 need(a.source and a.models,'missing readonly source/ASR paths');source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable source')
 sys.path.insert(0,str(source/'tools'));import continuous_voice as cv,natural_voice as voice
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 rr=cv.cue_rows(next(v for v in read(source/'course/lessons.json') if v['id']==r['lesson']),voice.source_pairs);oldrows=[rr[i-1] for i in r['cues']]
 need([q['caption'] for q in oldrows]==r['exact_original_per_cue_caption'] and [q['speech'] for q in oldrows]==r['exact_original_per_cue_speech'],'original immutable source differs')
 rows=[dict(q) for q in oldrows]
 for q,s in zip(rows,r['candidate_per_cue_speech'],strict=True):q['speech']=s
 need([q['caption'] for q in rows]==r['exact_original_per_cue_caption'] and rows[-1]['speech']=='需要平滑些，就改用滑动窗口或令牌桶算法。','wrong exact reviewed candidate cue')
 align,smallpath,whpath=prepare_asr_only(source,a.models)
 aligner=voice.PreferredAligner(align,source);aligner.lesson_id=r['lesson']
 ac,aprf=aligner.align(A.astype(np.float32)/32768,24000,oldrows);bc,bprf=aligner.align(B.astype(np.float32)/32768,24000,rows)
 need(ac==r['old_strict_cuts'] and bc==r['new_strict_cuts'] and len(bc)==6 and all(s<t for s,t in zip(bc,bc[1:])),'actual strict clock re-verification failed')
 small=so.OfflineRecognizer.from_paraformer(tokens=str(smallpath/'tokens.txt'),paraformer=str(smallpath/'model.int8.onnx'),num_threads=2);wh=so.OfflineRecognizer.from_whisper(encoder=str(whpath/'base-encoder.int8.onnx'),decoder=str(whpath/'base-decoder.int8.onnx'),tokens=str(whpath/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2)
 def hear(y):
  z=resample_poly(y.astype(np.float32)/32768,2,3).astype(np.float32);tok,ts=aligner.observe(z,16000);s=small.create_stream();s.accept_waveform(16000,z);small.decode_stream(s);w=wh.create_stream();w.accept_waveform(16000,z);wh.decode_stream(w)
  return {'large':''.join(tok),'small':s.result.text,'whisper':w.result.text,'actual_tokens':tok,'actual_onsets':ts}
 def peru(x,rr,cut,letter):
  d={}
  for q,lo,hi in zip(rr,cut,cut[1:]+[len(x)]):
   y=x[lo:hi];wav(out/f'{letter}-actual-cue-{q["cue"]}.wav',y);v=hear(y);d[q['cue']]={'source':q['speech'],'obs':v,'start_sample':lo,'end_sample':hi,'lexical':{k:lex(q['speech'],v[k],cv) for k in ('large','small','whisper')}}
  return d
 ad=peru(A,oldrows,ac,'A');bd=peru(B,rows,bc,'B')
 target=bd[69];flags={k:term_observation(target['obs'][k],r['explicit_pronunciation_variants'],r['expected_pinyin']) for k in ('large','small','whisper')}
 term_good=all(v['correct_same_tone'] and v['distinguishes_old_tou2'] and v['algorithm_word_present'] for v in flags.values()) and sum(v['sliding_window_present'] for v in flags.values())>=2
 def critical(v):s=cv.norm(v);return ('十秒' in s or '10秒' in s) and ('五次' in s or '5次' in s)
 def atom(v):s=cv.norm(v);return ('原子加一' in s or '原子加1' in s)
 critical_good=sum(critical(bd[64]['obs'][k]) for k in flags)>=2 and sum(atom(bd[65]['obs'][k]) for k in flags)>=2
 def cov(d,k):return sum(v['lexical'][k]['matched'] for v in d.values())/sum(v['lexical'][k]['source_units'] for v in d.values())
 coverage={k:[cov(ad,k),cov(bd,k)] for k in flags}
 low=[];reps=[]
 for cue,q in bd.items():
  x,y=q['lexical']['large'],q['lexical']['small']
  if min(x['coverage'],y['coverage'])<.78 or all(v['longest_missing']>=8 for v in (x,y)):low.append(cue)
  if x['repeats'] and y['repeats']:reps.append(cue)
 content_good=critical_good and all(coverage[k][1]>=max(.86,coverage[k][0]-.025) for k in ('large','small')) and not low and not reps
 # Verify the human-meaningful boundary with actual adjacent words and onsets,
 # not merely proximity of a quiet interval to a subtitle timestamp.
 prev=bd[68]['obs'];nxt=bd[69]['obs'];need(prev['actual_tokens'] and nxt['actual_tokens'],'no actual preceding/following lexical tokens')
 prevlast=bc[4]/24000+prev['actual_onsets'][-1];nextfirst=bc[5]/24000+nxt['actual_onsets'][0];lo,hi=gap['sample_range'];boundary_good=prev['actual_tokens'][-1]=='人' and nxt['actual_tokens'][0]=='需' and cv.norm(prev['large']).endswith('不少人') and cv.norm(nxt['large']).startswith('需要平滑') and prevlast<=lo/24000 and nextfirst>=hi/24000-.16
 pace=units(r['candidate_input'])/(len(B)/24000);cadence_good=2.8<=pace<=6.1 and boundary_good
 result={'source':SOURCE,'request_sha256':CONFIG,'original_pilot_run':r['original_pilot_run'],'original_pilot_conclusion_preserved':'failure','artifact_zip_sha256':r['origin_zip_sha256'],'new_actual_synthesis_calls':0,'native_original_pilot_calls':1,'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'new_raw_pcm_sha256':n['new_actual_native_raw_sha256'],'new_used_pcm_sha256':n['new_actual_native_used_sha256'],'new_pause_receipt':n['new_pause_receipt'],'new_strict_cuts':bc,'exact_native_B_used_sha256':sha(B.tobytes()),'new_strict_cuts_replayed':bc,'actual_new_alignment':bprf,'three_actual_same_tone_term_evidence':flags,'old_actual_per_cue':ad,'new_actual_per_cue':bd,'coverage':coverage,'critical_numeric_atomic_content_ok':critical_good,'other_source_content_ok':content_good,'low_cues':low,'possible_repeat_cues':reps,'exact_reviewed_inter_sentence_pause':gap,'preceding_real_token':[prev['actual_tokens'][-1],prevlast],'following_real_token':[nxt['actual_tokens'][0],nextfirst],'natural_sentence_boundary_evidence':boundary_good,'actual_source_units_per_s':pace,'exact_scoped_cadence_review_passed':cadence_good,'independent_reviewed_same_tone_and_content_accepted':term_good and content_good and cadence_good,'human_listened':False,'no_source_edits_or_publication':True}
 dump(out/'independent-zero-synthesis-review.json',result)
 print(json.dumps({k:result[k] for k in ['new_actual_synthesis_calls','three_actual_same_tone_term_evidence','critical_numeric_atomic_content_ok','other_source_content_ok','exact_reviewed_inter_sentence_pause','natural_sentence_boundary_evidence','actual_source_units_per_s','independent_reviewed_same_tone_and_content_accepted']},ensure_ascii=False,allow_nan=False,default=nd),flush=True)
 need(result['independent_reviewed_same_tone_and_content_accepted'],'independent exact native B still not accepted; preserve actual evidence')
if __name__=='__main__':main()
