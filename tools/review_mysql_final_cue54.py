"""Read-only independent actual final cue54 native review: zero synthesis, original RED retained."""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,tarfile,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='8923960abefc8764d79b79293323ee4e1e0cfb2d'
CONFIG='5671de9132750e9d1b512aa2ac9d1e36d9b99c3a93c2f7bd5ad9da1634d6418a'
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
def lex(ref,obs,cv):
 a=cv.norm(ref);b=cv.norm(obs.replace('@@',''));need(bool(a),'empty reference');pair,_,ed=cv.text_alignment(a,b) if b else ({},{},len(a))
 unmatched=[];p=None
 for i in range(len(a)+1):
  if i<len(a) and i not in pair:
   if p is None:p=i
  elif p is not None:unmatched.append(a[p:i]);p=None
 repeats=[b[i:i+2*k] for k in range(min(25,len(b)//2),7,-1) for i in range(len(b)-2*k+1) if b[i:i+k]==b[i+k:i+2*k] and b[i:i+2*k] not in a]
 return {'source_units':len(a),'matched':len(pair),'coverage':len(pair)/len(a),'longest_missing':max(map(len,unmatched),default=0),'repeats':list(dict.fromkeys(repeats))}
def normalized(s):return ''.join(c for c in str(s).casefold() if c.isalnum())
def verify_origin(r,z):
 need(z.stat().st_size==r['origin_zip_size'] and digest(z)==r['origin_zip_sha256'],'wrong original actual RED final cue artifact')
 with zipfile.ZipFile(z) as f:
  members=f.infolist();need(len(members)<30 and len(f.namelist())==len(set(f.namelist())) and sum(v.file_size for v in members)<12000000,'unexpected original actual ZIP')
  for v in members:
   p=Path(v.filename);need(not p.is_absolute() and '..' not in p.parts and chr(92) not in v.filename and(v.external_attr>>16&0o170000) in (0,stat.S_IFREG),'unsafe artifact path')
  n0=f.read('native-prefix-and-last-cue-alignment.json');c0=f.read('actual-final-cue54-contrast.json')
  need(sha(n0)==r['native_receipt_sha256'] and sha(c0)==r['contrast_receipt_sha256'],'original RED native/contrast receipts differ')
  n=json.loads(n0);c=json.loads(c0);need(n['request_sha256']==c['request_sha256']==r['original_request_sha256'] and n['source']==c['source']==SOURCE and n['new_actual_calls']==c['new_actual_calls']==1 and c['final_one_cue_candidate_accepted'] is False,'original actual one-call RED provenance mismatch')
  files={};arr={}
  for name,h in r['native_container_sha256'].items():
   b=f.read(name);need(sha(b)==h,'original native WAV bytes changed');files[name]=b;arr[name]=pcm(b)
  ar,au,prefix,A,br,B,combined=[arr[k] for k in ['original-whole-group-native-raw.wav','original-whole-group-native-used.wav','preserved-native-first-five-cues.wav','A-actual-native-last-cue54.wav','B-only-new-cue54-native-raw.wav','B-only-new-cue54-native-used.wav','candidate-prefix-plus-B-used.wav']]
  need(sha(ar.tobytes())==r['old_group_raw_pcm_sha256'] and sha(au.tobytes())==r['old_group_used_pcm_sha256']==n['old_group_used_pcm_sha256'],'original whole native A PCM differs')
  i=r['prefix_samples'];need(i==len(prefix) and np.array_equal(prefix,au[:i]) and sha(prefix.tobytes())==r['prefix_pcm_sha256']==n['preserved_first_five_PCM_sha256'] and np.array_equal(A,au[i:]) and sha(A.tobytes())==r['old_last_pcm_sha256']==n['old_last_cue_PCM_sha256'],'protected previous prefix or original final cue differs')
  need(sha(br.tobytes())==r['new_last_raw_pcm_sha256']==n['new_last_raw_pcm_sha256']==c['candidate_last_raw_sha256'] and sha(B.tobytes())==r['new_last_used_pcm_sha256']==n['new_last_used_pcm_sha256']==c['candidate_last_used_sha256'] and len(br)==r['new_last_raw_samples'] and len(B)==r['new_last_used_samples'] and np.array_equal(exact_retain(br,n['new_last_pause_receipt']),B),'actual new final native cut/PCM receipt mismatch')
  need(np.array_equal(combined,np.concatenate([prefix,B])) and sha(combined.tobytes())==r['combined_used_pcm_sha256']==n['candidate_combined_used_pcm_sha256'] and len(combined)==r['combined_used_samples'],'actual combined two source spans differ')
  need(n['new_last_cue_cuts']==c['new_last_strict_cuts']==[0] and n['six_original_cuts_replayed']==r['original_strict_cuts'] and sha(r['candidate_speech'].encode())==r['candidate_capture_text_sha256']==n['candidate_text_sha256']==c['candidate_capture_text_sha256'] and sha(compact([r['candidate_speech']]))==r['candidate_inventory_sha256']==n['candidate_inventory_sha256'],'actual original and candidate clock/content binding differs')
 return au,prefix,A,B,n,c,files
def profile(x):
 y=x.astype(float)/32768;f=y[:len(y)//240*240].reshape(-1,240);rms=np.sqrt(np.mean(f*f,axis=1));q=rms<10**(-38/20);z=np.flatnonzero(np.diff(np.r_[False,q,False]));g=[(b-a)/100 for a,b in zip(z[::2],z[1::2]) if b-a>=16 and a>0 and b<len(f)]
 return {'seconds':len(x)/24000,'max_internal_wide_pause_seconds':float(max(g,default=0.0)),'wide_pause_count':len(g),'quiet_fraction':float(q.mean())}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--request',type=Path,required=True);ap.add_argument('--archive',type=Path,required=True);ap.add_argument('--source',type=Path);ap.add_argument('--models',type=Path);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--preflight-artifact-only',action='store_true');a=ap.parse_args()
 need(digest(a.request)==CONFIG,'wrong explicit approved independent subject');r=read(a.request);need(r['source']==SOURCE and r['original_pilot_conclusion']=='failure' and r['new_audio_generation_calls']==0 and r['no_build_TTS'] and r['no_publish'],'wrong reviewed zero-synthesis scope')
 au,prefix,A,B,n,c,files=verify_origin(r,a.archive);out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 # Exact copied, not decoded/re-encoded, original actual pilot native B WAVs.
 for key in ('B-only-new-cue54-native-raw.wav','B-only-new-cue54-native-used.wav','preserved-native-first-five-cues.wav'):
  (out/key).write_bytes(files[key]);need(digest(out/key)==r['native_container_sha256'][key],'output native WAV file changed')
 dump(out/'native-origin-preflight.json',{'source':SOURCE,'original_pilot_run':r['original_pilot_run'],'original_pilot_artifact':r['original_pilot_artifact'],'original_pilot_conclusion_preserved':'failure','old_native_prefix_pcm_sha256':sha(prefix.tobytes()),'new_last_raw_pcm_sha256':r['new_last_raw_pcm_sha256'],'new_last_used_pcm_sha256':sha(B.tobytes()),'native_original_pilot_calls':1,'new_actual_synthesis_calls':0,'not_final_content_approval':True})
 if a.preflight_artifact_only:print('Exact RED native B and unchanged prefix verified; zero synthesis.');return
 need(a.source and a.models,'missing readonly source/ASR paths');source=a.source.resolve();need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE,'wrong immutable original provider source')
 sys.path.insert(0,str(source/'tools'));import continuous_voice as cv,natural_voice as voice
 from adaptive_cadence import units
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 rr=cv.cue_rows(next(v for v in read(source/'course/lessons.json') if v['id']==r['lesson']),voice.source_pairs);rows=[rr[i-1] for i in r['original_cues']]
 need([q['speech'] for q in rows]==r['exact_original_per_cue_speech'] and [q['caption'] for q in rows]==r['exact_original_per_cue_caption'],'wrong actual original immutable source')
 candidate=dict(rows[-1]);candidate['speech']=r['candidate_speech'];need(candidate['cue']==54 and candidate['caption']==r['exact_original_per_cue_caption'][-1],'wrong preserved caption')
 align,smallpath,whpath=prepare_asr_only(source,a.models);eng=voice.PreferredAligner(align,source);eng.lesson_id=r['lesson']
 ac,aprf=eng.align(au.astype(np.float32)/32768,24000,rows);bc,bprf=eng.align(B.astype(np.float32)/32768,24000,[candidate]);need(ac==r['original_strict_cuts'] and bc==[0] and len(bprf['boundary_evidence'])==1 and bprf['boundary_evidence'][0]['cue']==54,'real actual strict original/single-cue replay failed')
 small=so.OfflineRecognizer.from_paraformer(tokens=str(smallpath/'tokens.txt'),paraformer=str(smallpath/'model.int8.onnx'),num_threads=2)
 def wh(lang):return so.OfflineRecognizer.from_whisper(encoder=str(whpath/'base-encoder.int8.onnx'),decoder=str(whpath/'base-decoder.int8.onnx'),tokens=str(whpath/'base-tokens.txt'),language=lang,task='transcribe',num_threads=2)
 zh=wh('zh');en=wh('en')
 def whisper(w,x,expanded=False):
  s=w.create_stream()
  if expanded:s.set_option('max_tokens_per_second','15');s.set_option('max_context_tokens','420')
  s.accept_waveform(16000,x);w.decode_stream(s);return s.result.text
 def hear(y,english=False):
  x=resample_poly(y.astype(np.float32)/32768,2,3).astype(np.float32);tok,ts=eng.observe(x,16000);s=small.create_stream();s.accept_waveform(16000,x);small.decode_stream(s);v={'large':''.join(tok),'small':s.result.text,'whisper_zh':whisper(zh,x),'actual_large_tokens':tok,'actual_large_times':ts}
  if english:v['whisper_en']=whisper(en,x,True)
  return v
 aobs=hear(A);bobs=hear(B,True)
 # The existing actual near-spelling starts the cue, not a fabricated term
 # inferred from its expected source. Verify it at real BPE token onset with
 # unique exact following Chinese context, and independent English evidence.
 tok=bobs['actual_large_tokens'];ts=bobs['actual_large_times'];text='';ix=[]
 for i,q in enumerate(tok):
  v=normalized(q);text+=v;ix.extend([i]*len(v))
 observed_alias_spelling=text.split('的地理扩展',1)[0];smallpre=normalized(bobs['small']).split('的地理扩展',1)[0]
 need(len(observed_alias_spelling)>0 and all(x.isascii() and x.isalpha() for x in observed_alias_spelling) and observed_alias_spelling in r['reviewed_Postgres_native_near_spellings'] and smallpre in r['reviewed_Postgres_native_near_spellings'] and text.count('的地理扩展')==1,'Postgres actual large/small near spellings not the narrowly reviewed variants')
 inds=ix[:len(observed_alias_spelling)];j0,j1=inds[0],inds[-1];need(j0==0 and ts[j0]<.4 and j1+1<len(tok) and normalized(tok[j1+1]).startswith('的') and ts[j1+1]<1.5,'no actual first-term BPE anchor and unique following context')
 s,e=r['actual_context_review_samples'];need(0<=s<e<=len(B),'wrong exact actual context sample span')
 actual=B[s:e];wav(out/'B-real-two-name-context.wav',actual);postctx=hear(actual,True)
 # English decoder is run with real context and expanded token budget, not
 # a prompt or transcription constraint. Both real language contexts must
 # corroborate Postgres; large/small are explicitly near spelling only.
 alias_ok='postgres' in normalized(bobs['whisper_zh']) and 'postgres' in normalized(postctx['whisper_en']) and 'postgres' in normalized(bobs['whisper_en'])
 alias={'actual_large_near_spelling':observed_alias_spelling,'actual_small_near_spelling':smallpre,'observed_first_term_tokens':tok[j0:j1+1],'observed_first_term_onsets':ts[j0:j1+1],'exact_following_context':'的地理扩展','actual_full_chinese_whisper':bobs['whisper_zh'],'actual_english_two_term_context':postctx['whisper_en'],'actual_full_english_whisper':bobs['whisper_en'],'actual_alias_review_supported':alias_ok,'not_claiming_all_literal_ASR_identical':True}
 terms={}
 for title,name in [('PostGIS','postgis'),('PGVector','pgvector')]:
  p=text.find(name)
  if p<0 or text.find(name,p+1)>=0:terms[title]={'unique_actual_anchor':False};continue
  i,j=ix[p],ix[p+len(name)-1];lo=max(0,round((ts[i]-.12)*24000));hi=min(len(B),round((ts[j+1]+.12 if j+1<len(ts) else len(B)/24000)*24000))
  need(hi-lo>=4800,'actual term window too short')
  x=B[lo:hi];wav(out/f'B-real-term-{title}.wav',x);v=hear(x,True);flags={'large':name in normalized(bobs['large']),'small':name in normalized(bobs['small']) or name in normalized(v['small']),'whisper':name in normalized(bobs['whisper_zh']) or name in normalized(v['whisper_zh']) or name in normalized(v['whisper_en'])}
  terms[title]={'unique_actual_anchor':True,'actual_word_tokens':tok[i:j+1],'actual_word_onsets':ts[i:j+1],'actual_clip_samples':[lo,hi],'actual_local_observations':v,'three_independent_name_flags':flags}
 def examples(s):
  q=normalized(s).replace('門','门').replace('範圍','范围')
  return {'nearby_store_and_delivery':'附近门店' in q and '配送范围' in q,'similar_goods':'相似商品' in q}
 ex={k:examples(bobs[k]) for k in ('large','small','whisper_zh')};coverage={k:lex(candidate['speech'],bobs[k],cv) for k in ex}
 content_ok=all(sum(v[f] for v in ex.values())>=2 for f in ('nearby_store_and_delivery','similar_goods')) and all(coverage[k]['coverage']>=.82 and coverage[k]['longest_missing']<8 for k in ('large','small')) and not (coverage['large']['repeats'] and coverage['small']['repeats'])
 terms_ok=alias_ok and set(terms)=={'PostGIS','PGVector'} and all(v.get('unique_actual_anchor') and all(v['three_independent_name_flags'].values()) for v in terms.values())
 a0=profile(A);b0=profile(B);a0['units_per_sec']=units(rows[-1]['speech'])/a0['seconds'];b0['units_per_sec']=units(candidate['speech'])/b0['seconds'];cadence_ok=2.8<=b0['units_per_sec']<=6.1 and b0['max_internal_wide_pause_seconds']<=max(1.2,a0['max_internal_wide_pause_seconds']+.15)
 result={'schema':'actual-final-cue54-independent-zero-synthesis-review/1','source':SOURCE,'request_sha256':CONFIG,'original_pilot_run':r['original_pilot_run'],'original_pilot_artifact':r['original_pilot_artifact'],'original_pilot_conclusion_preserved':'failure','original_pilot_artifact_sha256':r['origin_zip_sha256'],'native_original_pilot_calls':1,'new_actual_synthesis_calls':0,'exact_preserved_prefix_pcm_sha256':sha(prefix.tobytes()),'exact_preserved_prefix_samples':len(prefix),'new_raw_pcm_sha256':r['new_last_raw_pcm_sha256'],'new_used_pcm_sha256':r['new_last_used_pcm_sha256'],'new_raw_WAV_sha256':r['native_container_sha256']['B-only-new-cue54-native-raw.wav'],'new_used_WAV_sha256':r['native_container_sha256']['B-only-new-cue54-native-used.wav'],'new_raw_samples':r['new_last_raw_samples'],'new_used_samples':r['new_last_used_samples'],'new_pause_receipt':n['new_last_pause_receipt'],'new_strict_cuts':bc,'new_actual_alignment':bprf,'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_inventory_sha256'],'candidate_combined_used_pcm_sha256':r['combined_used_pcm_sha256'],'candidate_combined_samples':r['combined_used_samples'],'actual_postgres_alias_review':alias,'other_actual_technical_name_evidence':terms,'actual_business_examples':ex,'actual_content_coverage':coverage,'all_three_actual_name_evidence_ok':terms_ok,'both_actual_examples_and_source_content_ok':content_ok,'actual_old_cadence':a0,'actual_new_cadence':b0,'cadence_ok':cadence_ok,'independent_review_success':terms_ok and content_ok and cadence_ok,'human_listened':False,'no_publication':True}
 dump(out/'independent-zero-synthesis-final-cue54-review.json',result)
 print(json.dumps({k:result[k] for k in ['native_original_pilot_calls','new_actual_synthesis_calls','new_strict_cuts','actual_postgres_alias_review','other_actual_technical_name_evidence','actual_business_examples','actual_new_cadence','independent_review_success']},ensure_ascii=False,allow_nan=False,default=nd),flush=True)
 need(result['independent_review_success'],'independent precise one-cue evidence did not meet actual alias, all technical concepts and cadence; preserve original red and actual files')
if __name__=='__main__':main()
