"""Exact two-producer native PCM edit; no TTS, no publication, no re-render.
Reconstruct A from its actual old native raw + original reduction, B from actual
one authorized candidate. Only its three independently recognized letters are
used, all other real A samples remain unchanged. Output is edited PCM, never
misrepresented as model-native single-take raw synthesis.
"""
import argparse,hashlib,io,json,math,os,re,stat,subprocess,sys,tarfile,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
REQUEST='5816517aae3d53c67162c6df8821c986f83b628779c1d2550c2b3d26651d8c56'
def need(x,msg):
 if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def h(p):return sha(Path(p).read_bytes())
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def njson(x):
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,np.ndarray):return x.tolist()
 raise TypeError(type(x).__name__)
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False,default=njson)+'\n')
def read_wav(b):
 with wave.open(io.BytesIO(b),'rb') as f:
  need((f.getnchannels(),f.getsampwidth(),f.getframerate())==(1,2,24000),'non-native PCM');return np.frombuffer(f.readframes(f.getnframes()),'<i2').copy()
def wav(p,a):
 with wave.open(str(p),'wb') as f:f.setparams((1,2,24000,0,'NONE','not compressed'));f.writeframes(np.asarray(a,dtype='<i2').tobytes())
def archive(p,obj):
 need(p.stat().st_size==obj['archive_size'] and h(p)==obj['archive_sha256'],'official immutable ZIP mismatch')
 z=zipfile.ZipFile(p);members=z.infolist();need(len(members)<150 and len(z.namelist())==len(set(z.namelist())) and sum(i.file_size for i in members)<100_000_000,'unexpected exact ZIP inventory')
 for m in members:
  pp=Path(m.filename);need(not pp.is_absolute() and '..' not in pp.parts and '\\' not in m.filename and (m.external_attr>>16&0o170000) in (0,stat.S_IFREG,stat.S_IFDIR),'unsafe ZIP path')
 return z
def get(z,n,expected):
 b=z.read(n);need(sha(b)==expected,'incorrect immutable member '+n);return b
def pcm_hash(a):return sha(np.asarray(a,dtype='<i2').tobytes())
def quant(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def db(x):return 20*math.log10(max(float(x),1e-10))
def review_native(r,az,bz,provider,out):
 A=r['original_A'];B=r['actual_B']
 with archive(az,A) as z:
  ab=get(z,A['raw_wav_path'],A['raw_wav_sha256']);meta=json.loads(get(z,A['meta_path'],A['meta_sha256']))
  raw=read_wav(ab);need(pcm_hash(raw)==A['raw_pcm_sha256'] and len(raw)==A['raw_samples'] and meta['profile']['raw_pcm_sha256']==A['raw_pcm_sha256'] and meta['raw_wav_sha256']==A['raw_wav_sha256'] and meta['used_pcm_sha256']==A['used_pcm_sha256'] and meta['text']==r['exact_original_input'] and meta['profile']['seed']==r['old_selected_seed'],'old A native/raw provenance mismatch')
  x,old_pause=provider.reduce_excess_quiet(raw.astype('float32')/32768.,24000);a=quant(x)
  need(old_pause==meta['profile']['pause_reduction'] and pcm_hash(a)==A['used_pcm_sha256'] and len(a)==A['used_samples'],'original A actual retained PCM not reproducible')
 with archive(bz,B) as z:
  rawB=get(z,'B-same-seed-candidate-raw.wav',B['raw_wav_sha256']);usedB=get(z,'B-same-seed-candidate-used.wav',B['used_wav_sha256']);receipt=json.loads(get(z,'actual-native-and-alignment.json',B['native_receipt_sha256']));contrast=json.loads(get(z,'actual-contrast.json',B['contrast_sha256']))
  rb=read_wav(rawB);b=read_wav(usedB)
  need(pcm_hash(rb)==B['raw_pcm_sha256'] and pcm_hash(b)==B['used_pcm_sha256'] and len(rb)==len(b)==B['samples'] and receipt['request_sha256']==contrast['request_sha256']==B['request_sha256'] and receipt['source']==contrast['source']==r['source'] and receipt['lesson']==contrast['lesson']==r['lesson'] and receipt['group']==contrast['group']==r['group'] and receipt['new_actual_calls']==contrast['new_actual_calls']==1 and receipt['seed']==r['old_selected_seed'] and contrast['new_raw_pcm_sha256']==receipt['new_raw_pcm_sha256']==B['raw_pcm_sha256'] and receipt['new_used_pcm_sha256']==contrast['new_used_pcm_sha256']==B['used_pcm_sha256'] and contrast['candidate_capture_text_sha256']==r['candidate_capture_text_sha256'] and contrast['candidate_speech_inventory_sha256']==r['candidate_speech_inventory_sha256'] and contrast['three_recognizer_actual_acronym_improved'] and B['entire_B_not_approved_due_to_negation_and_microservice_risk'],'wrong exact one-pilot B, or implicit whole B acceptance')
  v,breduce=provider.reduce_excess_quiet(rb.astype('float32')/32768.,24000);need(breduce==receipt['new_pause_receipt'] and np.array_equal(quant(v),b),'B raw to used mismatch')
 need(r['pieces'][0]['origin']==r['pieces'][2]['origin']=='A' and r['pieces'][1]['origin']=='B','wrong edit piece order');p0,p1,p2=r['pieces'];need((p0['start'],p0['end'],p1['start'],p1['end'],p2['start'],p2['end'])==(0,181834,162321,183114,211697,len(a)),'wrong independently reviewed exact edit samples')
 segments=[a[:p0['end']],b[p1['start']:p1['end']],a[p2['start']:]]
 for x,p in zip(segments,r['pieces'],strict=True):need(pcm_hash(x)==p['pcm_sha256'] and len(x)==p['end']-p['start'],'edited actual fragment provenance mismatch')
 q={}
 for name,x,idx in [('A_end',a,p0['end']),('B_start',b,p1['start']),('B_end',b,p1['end']),('A_start',a,p2['start'])]:
  y=x[idx-120:idx+120].astype(np.float64)/32768.;rr=db(np.sqrt(np.mean(y*y)));peak=db(np.max(abs(y)));need(len(y)==240 and rr<-48 and peak<-38 and abs(rr-r['quiet_cuts'][name]['rms_dbfs'])<1e-6 and abs(peak-r['quiet_cuts'][name]['peak_dbfs'])<1e-6,'splice boundary not measured quiet');q[name]={'sample':idx,'seconds':idx/24000,'rms_dbfs':rr,'peak_dbfs':peak}
 jumps=[int(segments[1][0])-int(segments[0][-1]),int(segments[2][0])-int(segments[1][-1])];need(jumps==r['join_sample_jump']==[0,0],'nonzero audio sample jump at actual edit')
 c=np.concatenate(segments);need(len(c)==r['candidate']['samples']==621174 and pcm_hash(c)==r['candidate']['pcm_sha256'],'wrong physical PCM result')
 rc,receipt=provider.reduce_excess_quiet(c.astype('float32')/32768.,24000);u=quant(rc)
 need(receipt['removed_samples']==0 and not receipt['removed_quiet_runs'] and receipt['retained_audio_sample_exact'] and len(u)==len(c) and np.array_equal(c,u),'edited already-processed C not idempotent; do not apply another reduction')
 wav(out/'A-actual-native-used.wav',a);wav(out/'B-actual-native-used.wav',b);wav(out/'C-actual-edited-native.wav',c);wav(out/'C-actual-edited-used.wav',u)
 need(h(out/'C-actual-edited-native.wav')==h(out/'C-actual-edited-used.wav')==r['candidate']['wav_sha256'],'edited exact C WAV mismatch')
 report={'schema':'actual-zero-synthesis-native-lexeme-edit/1','source':r['source'],'request_sha256':REQUEST,'lesson':r['lesson'],'group':r['group'],'cues':r['cues'],'candidate_capture_text_sha256':r['candidate_capture_text_sha256'],'candidate_speech_inventory_sha256':r['candidate_speech_inventory_sha256'],'speaker':r['speaker'],'seed':r['old_selected_seed'],'new_actual_calls':0,'new_actual_synthesis_calls':0,'native_original_pilot_calls':1,'synthetic_single_take':False,'no_added_silence':True,'no_gain_no_fade_no_speed_change':True,'raw_field_meaning':'Derived edited native PCM before idempotent replay reducer, NOT a new model-native raw output.','original_A':A,'actual_B':B,'exact_native_pieces':r['pieces'],'actual_quiet_cuts':q,'actual_join_sample_jump':jumps,'new_raw_pcm_sha256':pcm_hash(c),'new_used_pcm_sha256':pcm_hash(u),'new_raw_samples':len(c),'new_used_samples':len(u),'actual_raw_edited_wav_sha256':h(out/'C-actual-edited-native.wav'),'actual_used_wav_sha256':h(out/'C-actual-edited-used.wav'),'new_pause_receipt':receipt,'human_listened':False,'whole_B_rejected':True,'no_published_replacement':True,'independent_success':False}
 save(out/'actual-native-and-alignment.json',report);return a,b,c,report

def normal(s):return ''.join(c for c in s.casefold() if c.isalnum()).replace('務','务').replace('並','并').replace('復','复').replace('經','经').replace('個','个').replace('過','过').replace('處','处')
def flags(s):
 x=normal(s);return {'SOA':('soa' in x),'SOO':('soo' in x),'negation':('并不要求' in x),'microservice':('微服务' in x),'recovery_not_microservice':('恢复更常' in x or '回复更常' in x)}
def acoustic(a):
 import parselmouth
 x=np.asarray(a,dtype=np.float32)/32768.;f=x[:len(x)//240*240].reshape(-1,240);q=np.sqrt(np.mean(f*f,axis=1))<10**(-38/20);p=parselmouth.Sound(x,sampling_frequency=24000).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520);freq=p.selected_array['frequency'];vi=freq>0;st=np.zeros_like(freq);st[vi]=12*np.log2(freq[vi]/440);ts=p.xs();k=np.flatnonzero(np.diff(np.r_[False,q,False]));g=[];reset=[]
 for lo,hi in zip(k[::2],k[1::2]):
  if lo==0 or hi==len(q) or hi-lo<16:continue
  g.append((hi-lo)/100);z0,z1=lo/100,hi/100;pre=st[(ts>=z0-.22)&(ts<z0)&vi];post=st[(ts>z1)&(ts<z1+.22)&vi]
  if min(len(pre),len(post))>2:reset.append(float(np.median(post)-np.median(pre)))
 return {'seconds':len(x)/24000,'quiet_fraction':float(q.mean()),'pause_count_ge160ms':len(g),'pauses_per_minute':len(g)*60/(len(x)/24000),'median_pause_seconds':float(np.median(g)) if g else 0.,'longest_pause_seconds':max(g,default=0.),'F0_span_semitones':float(np.ptp(np.quantile(st[vi],[.1,.9]))),'pitch_reset_median_semitones':float(np.median(reset)) if reset else None,'clipped_fraction':float(np.mean(abs(x)>.999))}
def prep(r,provider,models):
 models.mkdir(parents=True,exist_ok=False);align=models/'aligner';align.mkdir()
 for v in provider.ALIGNER['files']:provider.pull('https://huggingface.co/'+provider.ALIGNER['id']+'/resolve/'+provider.ALIGNER['revision']+'/'+v['file'],align/v['file'],v['bytes'],v['bytes'],v['sha256'])
 archive=models/(provider.ASR_NAME+'.tar.bz2');provider.pull('https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'+archive.name,archive,provider.ASR_BYTES,provider.ASR_BYTES,provider.ASR_SHA)
 with tarfile.open(archive) as z:
  members=[q for q in z.getmembers() if q.name in (provider.ASR_NAME+'/tokens.txt',provider.ASR_NAME+'/model.int8.onnx')];need(len(members)==2 and all(q.isfile() for q in members),'incorrect independent small ASR model');z.extractall(models,members=members,filter='data')
 W=models/'whisper-base';W.mkdir()
 for v in r['whisper']['files']:provider.pull('https://huggingface.co/'+r['whisper']['repo']+'/resolve/'+r['whisper']['revision']+'/'+v['name'],W/v['name'],v['bytes'],v['bytes'],v['sha256'])
def recognize(r,source,models,out,cv,provider,a,b,c,report):
 import sherpa_onnx as so
 big=cv.ParaformerAnchorAligner(models/'aligner',2);S=models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(S/'tokens.txt'),paraformer=str(S/'model.int8.onnx'),num_threads=2)
 W=models/'whisper-base';wh=so.OfflineRecognizer.from_whisper(encoder=str(W/'base-encoder.int8.onnx'),decoder=str(W/'base-decoder.int8.onnx'),tokens=str(W/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2);enwh=so.OfflineRecognizer.from_whisper(encoder=str(W/'base-encoder.int8.onnx'),decoder=str(W/'base-decoder.int8.onnx'),tokens=str(W/'base-tokens.txt'),language='en',task='transcribe',num_threads=2)
 rows=[dict(cue=i,caption=cap,speech=s,scene=r['scene']) for i,cap,s in zip(r['cues'],r['exact_original_per_cue_caption'],r['candidate_per_cue_speech'],strict=True)]
 cuts,e=big.align(c.astype(np.float32)/32768.,24000,rows);need(cuts==r['strict_cuts']==[0,142800,296160,475200] and len(e['boundary_evidence'])==4,'actual four strict cue anchors differ')
 report['new_strict_cuts']=cuts;report['new_actual_strict_cuts']=cuts;report['new_alignment']=e;report['new_alignment_failure']=None;report['actual_recognitions']={}
 def heard(name,lo,hi,eng=False,ref=None):
  need(0<=lo<hi<=len(c),'bad exact actual recognition window');x=c[lo:hi];v=resample_poly(x.astype('float32')/32768.,2,3).astype('float32');tok,ts=big.observe(v,16000);z=small.create_stream();z.accept_waveform(16000,v);small.decode_stream(z);w=enwh if eng else wh;u=w.create_stream();u.set_option('max_tokens_per_second','15');u.set_option('max_context_tokens','420');u.accept_waveform(16000,v);w.decode_stream(u)
  obs={'large':''.join(tok),'small':z.result.text,'whisper':u.result.text};f=out/('C-'+name+'.wav');wav(f,x);entry={'actual_samples':[lo,hi],'actual_wav_sha256':h(f),'recognitions':obs,'flags':{k:flags(s) for k,s in obs.items()}}
  if ref is not None:
   rr=cv.norm(ref);lex={}
   for k,s in obs.items():
    ss=cv.norm(s.replace('@@',''));pairs,_,ed=cv.text_alignment(rr,ss);lex[k]={'coverage':len(pairs)/len(rr),'edits':ed}
   entry['lexical']=lex
  report['actual_recognitions'][name]=entry;save(out/'actual-native-and-alignment.json',report);print(name,obs,flush=True);return entry
 for row,lo,hi in zip(rows,cuts,cuts[1:]+[len(c)],strict=True):heard('cue'+str(row['cue']),lo,hi,ref=row['speech'])
 heard('negative-phrase',212210,286130);heard('microservice-first-word',470450,534530);heard('microservice-context',467330,621170);heard('isolated-SOA',181834,202627,eng=True);heard('context48-49',0,cuts[2]);heard('context49-50',cuts[1],cuts[3]);heard('context50-51',cuts[2],len(c))
 allq=report['actual_recognitions'];allflag=lambda name,key:all(f[key] for f in allq[name]['flags'].values());no_wrong=lambda name,key:not any(f[key] for f in allq[name]['flags'].values())
 gate={'all_four_strict_cues':True,'SOA_all_three_real_isolated_and_single_cue_and_context':all(allflag(n,'SOA') and no_wrong(n,'SOO') for n in ('isolated-SOA','cue49','context48-49','context49-50')),'negation_all_three_exact_independent_clause_cue_context':all(allflag(n,'negation') for n in ('negative-phrase','cue49','context48-49','context49-50')),'microservice_all_three_real_full_cue_and_context':all(allflag(n,'microservice') and no_wrong(n,'recovery_not_microservice') for n in ('cue51','microservice-context','context50-51')) and all(allq['microservice-first-word']['flags'][k]['microservice'] for k in ('large','small')) and no_wrong('microservice-first-word','recovery_not_microservice'),'each_actual_cue_dual_mandarin_content':all(allq['cue'+str(n)]['lexical']['large']['coverage']>=.95 and allq['cue'+str(n)]['lexical']['small']['coverage']>=.95 and allq['cue'+str(n)]['lexical']['whisper']['coverage']>=.85 for n in r['cues'])}
 aa=acoustic(a);bb=acoustic(b);cc=acoustic(c);report['acoustic_profiles']={'old_A':aa,'whole_B_rejected':bb,'edited_C':cc};gate['same_voice_actual_cadence_close_to_old_A']=abs(aa['median_pause_seconds']-cc['median_pause_seconds'])<=.1 and cc['longest_pause_seconds']<=max(1.,aa['longest_pause_seconds']+.05) and abs(aa['F0_span_semitones']-cc['F0_span_semitones'])<=1.0 and cc['clipped_fraction']==0.0 and abs(aa['seconds']-cc['seconds'])<.5
 report['gates']=gate;report['independent_success']=all(gate.values());report['three_recognizer_actual_acronym_improved']=gate['SOA_all_three_real_isolated_and_single_cue_and_context'];report['limitations']='No human listened; actual same-voice edited native samples, measured low-energy zero-amplitude joins, actual real no-hint independent ASR and acoustic/cue evidence. Not full lesson or publication approval.';save(out/'actual-native-and-alignment.json',report);save(out/'actual-contrast.json',report);print(json.dumps(gate,ensure_ascii=False),flush=True);need(report['independent_success'],'actual derived candidate fails content, acronym, negation, microservice or cadence; preserve artifacts only')
def main():
 p=argparse.ArgumentParser();p.add_argument('--request',required=True,type=Path);p.add_argument('--source',required=True,type=Path);p.add_argument('--archive-A',required=True,type=Path);p.add_argument('--archive-B',required=True,type=Path);p.add_argument('--models',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--preflight-only',action='store_true');q=p.parse_args()
 need(h(q.request)==REQUEST,'wrong exact request');r=json.loads(q.request.read_text());need(r['max_new_actual_synthesis_calls']==0 and r['native_original_pilot_calls']==1 and r['must_not_publish_candidate'] and r['no_added_silence'],'wrong explicit scope')
 source=q.source.resolve();need(h(source/'tools/continuous_voice.py')==r['source_cv_sha256'] and h(source/'tools/natural_voice_provider.py')==r['source_provider_sha256'],'wrong exact original algorithms');sys.path.insert(0,str(source/'tools'));import continuous_voice as cv,natural_voice_provider as provider
 need(r['exact_original_input']==''.join(r['exact_original_per_cue_speech']) and sha(r['exact_original_input'].encode())==r['capture_text_sha256'] and r['exact_candidate_input']==''.join(r['candidate_per_cue_speech']) and sha(r['exact_candidate_input'].encode())==r['candidate_capture_text_sha256'] and sha(compact(r['candidate_per_cue_speech']))==r['candidate_speech_inventory_sha256'] and [n for n,(a,b) in zip(r['cues'],zip(r['exact_original_per_cue_speech'],r['candidate_per_cue_speech'],strict=True),strict=True) if a!=b]==[49] and cv.norm(r['exact_original_input'])==cv.norm(r['exact_candidate_input']),'wrong explicitly reviewed speech-only spacing')
 q.out.mkdir(parents=True,exist_ok=False);a,b,c,report=review_native(r,q.archive_A,q.archive_B,provider,q.out)
 if q.preflight_only:print('Exact original artifacts, WAVs, safe boundaries and idempotent edited C verified; no ASR, not final acceptance.');return
 need(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==r['source'],'wrong immutable source checkout')
 L=next(x for x in json.loads((source/'course/lessons.json').read_text()) if x['id']==r['lesson']);rows=cv.cue_rows(L);old=[rows[n-1] for n in r['cues']];need([x['caption'] for x in old]==r['exact_original_per_cue_caption'] and [x['speech'] for x in old]==r['exact_original_per_cue_speech'],'wrong original immutable lesson source')
 need(q.models is not None,'missing exact recognizer workspace');prep(r,provider,q.models);recognize(r,source,q.models,q.out,cv,provider,a,b,c,report)
if __name__=='__main__':main()
