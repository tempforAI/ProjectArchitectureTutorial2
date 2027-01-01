"""Zero synthesis, independent official review of exact targeted ERP media.
No new MP4, no release update; red producer remains an immutable recorded fact.
"""
import argparse,hashlib,io,json,math,os,stat,subprocess,sys,tempfile,wave,zipfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
REQUEST='c7f7e6d2cd1f854317a69333b0ec78703c22142c06922e985f68cd83effed727'
def need(x,m):
 if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def h(p):return sha(p.read_bytes())
def load(p):return json.loads(p.read_text())
def njson(x):
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,np.ndarray):return x.tolist()
 raise TypeError(type(x).__name__)
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False,default=njson)+'\n')
def unpack(zip_path,out,size,digest):
 need(zip_path.stat().st_size==size and h(zip_path)==digest,'wrong exact official archive')
 out.mkdir(parents=True,exist_ok=False)
 with zipfile.ZipFile(zip_path) as z:
  info=z.infolist();need(len(info)<120 and len(z.namelist())==len(set(z.namelist())) and sum(i.file_size for i in info)<80_000_000,'unexpected official archive inventory')
  for m in info:
   pp=Path(m.filename);need(not pp.is_absolute() and '..' not in pp.parts and (m.external_attr>>16&0o170000) in (0,stat.S_IFREG,stat.S_IFDIR),'unsafe archive entry')
  z.extractall(out)
def wavebytes(p):
 with wave.open(str(p),'rb') as f:need((f.getnchannels(),f.getsampwidth(),f.getframerate())==(1,2,24000),'non-native PCM');return f.readframes(f.getnframes())
def wav(p,a):
 with wave.open(str(p),'wb') as w:w.setparams((1,2,24000,0,'NONE','not compressed'));w.writeframes(np.asarray(a,dtype='<i2').tobytes())
def wav_image(b):
 buf=io.BytesIO()
 with wave.open(buf,'wb') as w:w.setparams((1,2,24000,0,'NONE','not compressed'));w.writeframes(b)
 return buf.getvalue()
def decode(p):
 return np.frombuffer(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(p),'-map','0:a:0','-ac','1','-ar','24000','-f','s16le','-']),'<i2')
def normal(s):
 return ''.join(c for c in s.casefold() if c.isalnum())
def words_flags(s):
 s=normal(s).replace('數量','数量').replace('兩','两').replace('臺','台')
 return {'exact_two_units':any(v in s for v in ('两台','2台','二台')),'near_spelling_liangtai':'亮台' in s,'wrong_two_rows':any(v in s for v in ('两排','2排','二排'))}
def verify_receipts(r,origin,media,evidence,cv,provider,proof):
 lid=r['lesson'];comp=r['companion'];d=media/lid;old=origin/lid;E=evidence/'prior/targeted'
 newbatch=load(media/'batch-02.json');need(newbatch['complete'] and newbatch['source']==r['targeted']['source'] and newbatch['run']==r['targeted']['run'],'wrong targeted producer')
 need(h(E/'targeted-final-word-actual-AAC.json')==r['targeted']['failed_word_report_sha256'],'wrong actual original failed word report');bad=load(E/'targeted-final-word-actual-AAC.json');need(bad['passed'] is False and bad['actual_mp4_sha256']==r['targeted']['actual_target_mp4_sha256'],'original red outcome not retained')
 need(h(d/(lid+'.mp4'))==r['targeted']['actual_target_mp4_sha256'],'actual target video bytes changed')
 for q in newbatch['records']:
  p=media/q['id'];need(set(q['files'])=={x.name for x in p.iterdir()} and len(q['files'])==8,'wrong exact media inventory')
  for n,m in q['files'].items():need((p/n).stat().st_size==m['bytes'] and h(p/n)==m['sha256'],'official media file changed')
 need({p.name:h(p) for p in (media/comp).iterdir()}=={p.name:h(p) for p in (origin/comp).iterdir()},'unrelated companion bytes changed')
 tm=load(d/(lid+'.timing.json'));prev=load(old/(lid+'.timing.json'));pros=load(d/(lid+'.prosody.json'));prior=load(old/(lid+'.prosody.json'));qa=load(d/(lid+'.qa.json'));screen=load(d/(lid+'.asr.json'))
 need(tm['sample_rate']==24000 and pros['timing_sha256']==h(d/(lid+'.timing.json')) and qa['inputs']['video']['sha256']==h(d/(lid+'.mp4')) and qa['inputs']['srt']['sha256']==h(d/(lid+'.srt')) and qa['inputs']['timing']['sha256']==pros['timing_sha256'],'actual movie clocks/media not bound')
 need(len(tm['lines'])==len(prev['lines'])==len(screen['cues'])==59 and [(v['cue'],v['caption'],v['speech'],v['scene'],v['beat']) for v in tm['lines']]==[(v['cue'],v['caption'],v['speech'],v['scene'],v['beat']) for v in prev['lines']],'approved actual words/captions changed')
 need(qa['passed'] and len(qa['checks'])==37 and all(qa['checks'].values()) and screen['high_review_count']==0,'whole-film actual QA or producer ASR gate failed')
 def stamp(a):
  n=round(a/24);return f'{n//3600000:02}:{n//60000%60:02}:{n//1000%60:02},{n%1000:03}'
 need((d/(lid+'.srt')).read_text()=='\n\n'.join(f"{a['cue']}\n{stamp(a['start_sample'])} --> {stamp(a['end_sample'])}\n{a['caption']}" for a in tm['lines'])+'\n','subtitle timing no longer actual native clock')
 need(pros['new_actual_synthesis_calls']==12 and pros['reused_exact_actual_paragraphs']==1 and pros['synthetic_calls']==13 and pros['inserted_sentence_silence_samples']==0,'wrong actual group synthesis provenance')
 parts=[];groupmeta=[];rd=evidence/'rendered/paragraph-evidence'/lid
 for j,g in enumerate(pros['groups']):
  f=rd/f'group-{j:03d}.wav';m=load(f.with_suffix('.json'));actual=m['profile'];b=wavebytes(f);need(h(f)==m['raw_wav_sha256'] and sha(b)==actual['raw_pcm_sha256'],'actual native old/new wave hash differs')
  need(g['cues']==prior['groups'][j]['cues'] and g['text']==prior['groups'][j]['text']==m['text'],'source group changed')
  x=np.frombuffer(b,'<i2').astype('float32')/32768;y,rec=provider.reduce_excess_quiet(x,24000);used=np.rint(np.clip(y,-1,32767/32768)*32768).astype('<i2').tobytes()
  need(rec==actual['pause_reduction'] and sha(used)==m['used_pcm_sha256']==g['pcm16_sha256'] and len(used)//2==g['end_sample']-g['start_sample'],'actual raw -> used group PCM proof fails')
  if j==r['target_group']:
   need(sha(b)==r['candidate']['raw_pcm_sha256'] and sha(used)==r['candidate']['used_pcm_sha256'],'previous actual approved candidate not retained')
   rel=[int(tm['lines'][n-1]['start_sample']-g['start_sample']) for n in g['cues']];need(rel==r['candidate']['strict_cuts']==proof['strict_reconstructed_cuts'],'candidate strict clock not identical')
   need(actual['retained_exact_prior_pcm'] is True,'approved prior actual candidate was regenerated')
  else:need(actual['seed']==prior['actual_acoustic_profiles'][j]['seed'] and sha(used)!=prior['groups'][j]['pcm16_sha256'],'incorrectly claimed reused unchanged original paragraph')
  parts.append(used);groupmeta.append({'group':j,'cues':g['cues'],'old_selected_used_sha256':prior['groups'][j]['pcm16_sha256'],'actual_used_sha256':sha(used),'same_prior_used_pcm':sha(used)==prior['groups'][j]['pcm16_sha256'],'actual_samples':len(used)//2,'actual_target_candidate':j==r['target_group']})
 allpcm=b''.join(parts);need(len(allpcm)//2==tm['total_samples']==pros['audio_sample_count'] and sha(allpcm)==pros['wav_pcm16_sha256'] and sha(wav_image(allpcm))==pros['pcm_sha256']==qa['inputs']['wav']['sha256'],'whole actual PCM clock/WAV digest differs')
 subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(d/(lid+'.mp4')),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
 return d,old,tm,prev,pros,prior,groupmeta,parts
def actual_windows(x):
 # Never let a long Mandarin ASR call silently omit the end.
 out=[];a=0;n=len(x);w=3600
 while n-a>26*24000:
  lo=a+13*24000;hi=min(a+22*24000,n);b=min(range(lo,hi-w,240),key=lambda k:float(np.mean(x[k:k+w].astype(np.float64)**2)))+w//2;out.append((a,b));a=b
 return out+[(a,n)]
def lexical(cv,ref,s):
 a=cv.norm(ref);b=cv.norm(s.replace('@@',''));m,_,ed=cv.text_alignment(a,b)
 missing=[];st=None
 for i in range(len(a)+1):
  if i<len(a) and i not in m:
   if st is None:st=i
  elif st is not None:
   if i-st>=2:missing.append(a[st:i])
   st=None
 return {'reference_units':len(a),'coverage':len(m)/len(a),'edits':ed,'unmatched_spans':missing,'largest_missing':max((len(x) for x in missing),default=0)}
def run_review(root,req,origin,media,evidence,models,proof,out):
 need(h(proof)==req['candidate']['independent_proof_sha256'],'wrong independent original candidate proof')
 sys.path.insert(0,str(root/'tools'))
 import continuous_voice as cv,natural_voice_provider as provider,sherpa_onnx as so
 proof=load(proof);d,old,tm,prev,pros,prior,gm,parts=verify_receipts(req,origin,media,evidence,cv,provider,proof);lid=req['lesson']
 tt=decode(d/(lid+'.mp4'));oo=decode(old/(lid+'.mp4'));need(abs(len(tt)-tm['total_samples'])<.12*24000,'actual final AAC duration off')
 big=cv.ParaformerAnchorAligner(models/'aligner',2);S=models/provider.ASR_NAME;small=so.OfflineRecognizer.from_paraformer(tokens=str(S/'tokens.txt'),paraformer=str(S/'model.int8.onnx'),num_threads=2)
 W=models/'whisper-base';wh=so.OfflineRecognizer.from_whisper(encoder=str(W/'base-encoder.int8.onnx'),decoder=str(W/'base-decoder.int8.onnx'),tokens=str(W/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2)
 def heard(a,which=('large','whisper')):
  v=resample_poly(a.astype('float32')/32768,2,3).astype('float32');q={}
  if 'large' in which:q['large']=''.join(big.observe(v,16000)[0])
  if 'small' in which:
   s=small.create_stream();s.accept_waveform(16000,v);small.decode_stream(s);q['small']=s.result.text
  if 'whisper' in which:
   s=wh.create_stream();s.set_option('max_tokens_per_second','15');s.set_option('max_context_tokens','420');s.accept_waveform(16000,v);wh.decode_stream(s);q['whisper']=s.result.text
  return q
 r={'schema':'actual-official-review-no-new-synthesis/1','persist_original_red_run':req['targeted']['run'],'actual_final_MP4_SHA':req['targeted']['actual_target_mp4_sha256'],'actual_media_artifact':req['targeted']['media_artifact'],'exact_original_candidate_used_PCM_retained':True,'other_12_real_new_groups':gm,'all_37_normal_QA_and_full_AV_passed':True,'original_caption_and_speech_59_retained':True,'human_listened':False,'new_synthesis_calls':0,'actual_contexts':[],'actual_groups':[]}
 for lo,hi in [(13,13),(12,14),(13,15),(12,15)]:
  a=tm['lines'][lo-1]['start_sample'];b=tm['lines'][hi-1]['end_sample'];c=tt[a:b];q=heard(c,('large','small','whisper'))
  f=out/f'actual-AAC-cues-{lo}-{hi}.wav';wav(f,c);v={'cues':[lo,hi],'actual_samples':[a,b],'actual_wav_sha256':h(f),'recognitions':q,'word_flags':{k:words_flags(s) for k,s in q.items()}}
  r['actual_contexts'].append(v);save(out/'review-progress.json',r);print('actual context',lo,hi,q,flush=True)
 # Every genuinely re-created paragraph gets independent actual short-window content review,
 # not merely original production's same small-ASR high flag count.
 for g,oldg in zip(pros['groups'],prior['groups'],strict=True):
  n=g['group'];a=tt[g['start_sample']:g['end_sample']];oldx=oo[oldg['start_sample']:oldg['end_sample']];views=[]
  for s,e in actual_windows(a):
   q=heard(a[s:e]);views.append({'sample_range_within_group':[s,e],'observed':q})
  observed={k:' '.join(v['observed'][k] for v in views) for k in ['large','whisper']}
  z={'group':n,'cues':g['cues'],'original_group_text':g['text'],'old_actual_seconds':len(oldx)/24000,'new_actual_seconds':len(a)/24000,'actual_lexical_views':views,'large':lexical(cv,g['text'],observed['large']),'whisper':lexical(cv,g['text'],observed['whisper']),'producer_final_ASR_group':g['recognized_units']}
  r['actual_groups'].append(z);save(out/'review-progress.json',r);print('group',n,{k:z[k] for k in ['cues','new_actual_seconds','large','whisper']},flush=True)
 # A third-family literal variant can be checked in a real alternate context
 # rather than changing the sound merely to satisfy one transcription spelling.
 decisive=[z for z in r['actual_contexts'] if z['cues']!=[13,13]]
 unit_ok=all(z['word_flags']['large']['exact_two_units'] and z['word_flags']['small']['exact_two_units'] for z in decisive) and not any(f['wrong_two_rows'] for z in r['actual_contexts'] for f in z['word_flags'].values()) and any(z['word_flags']['whisper']['exact_two_units'] for z in decisive)
 suspicious=[z['group'] for z in r['actual_groups'] if z['large']['coverage']<.86 or z['whisper']['coverage']<.72 or (z['large']['largest_missing']>=8 and z['whisper']['largest_missing']>=8)]
 r['unit_word_context_review_passed']=unit_ok;r['substantive_group_review_pending']=suspicious
 r['limits']='Actual independent short-window content/word evidence and normal whole-film QA, not listening by a person. The prior producer literal red result remains unchanged.'
 save(out/'actual-zero-synthesis-review.json',r);print('review:',unit_ok,suspicious,flush=True)
 # An official green is only returned if the bounded real contextual check
 # and all 13 independent actual content screens passed.
 need(unit_ok and not suspicious,'actual audio contextual or content review unresolved; original red remains')
def main():
 p=argparse.ArgumentParser();p.add_argument('--request',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--proof',type=Path,required=True);p.add_argument('--models',type=Path,required=True);p.add_argument('--origin-dir',type=Path);p.add_argument('--media-dir',type=Path);p.add_argument('--evidence-dir',type=Path);p.add_argument('--origin-zip',type=Path);p.add_argument('--media-zip',type=Path);p.add_argument('--evidence-zip',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--prepare-recognizers',action='store_true');a=p.parse_args()
 need(h(a.request)==REQUEST,'wrong exact review request');r=load(a.request);need(r['must_not_synthesize'] and r['must_not_replace_or_modify_actual_media'],'not zero-synthesis review')
 a.out.mkdir(parents=True,exist_ok=False);root=a.source.resolve()
 if a.prepare_recognizers:
  need(subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==r['source'],'wrong fixed original recognition source')
  sys.path.insert(0,str(root/'tools'));import natural_voice_provider as provider,tarfile
  a.models.mkdir(parents=True,exist_ok=False);align=a.models/'aligner';align.mkdir()
  for v in provider.ALIGNER['files']:provider.pull('https://huggingface.co/'+provider.ALIGNER['id']+'/resolve/'+provider.ALIGNER['revision']+'/'+v['file'],align/v['file'],v['bytes'],v['bytes'],v['sha256'])
  archive=a.models/(provider.ASR_NAME+'.tar.bz2');provider.pull('https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/'+archive.name,archive,provider.ASR_BYTES,provider.ASR_BYTES,provider.ASR_SHA)
  with tarfile.open(archive) as z:
   files=[q for q in z.getmembers() if q.name in (provider.ASR_NAME+'/tokens.txt',provider.ASR_NAME+'/model.int8.onnx')];need(len(files)==2 and all(q.isfile() for q in files),'wrong independent ASR archive');z.extractall(a.models,members=files,filter='data')
  W=a.models/'whisper-base';W.mkdir()
  for v in r['whisper']['files']:provider.pull('https://huggingface.co/'+r['whisper']['repo']+'/resolve/'+r['whisper']['revision']+'/'+v['name'],W/v['name'],v['bytes'],v['bytes'],v['sha256'])
 if a.origin_zip:
  # Official runs use only explicit immutable artifacts, not unchecked local trees.
  for path,name,size,dig in [(a.origin_zip,'origin',r['origin']['zip_bytes'],r['origin']['zip_sha256']),(a.media_zip,'media',r['targeted']['media_zip_bytes'],r['targeted']['media_zip_sha256']),(a.evidence_zip,'evidence',r['targeted']['evidence_zip_bytes'],r['targeted']['evidence_zip_sha256'])]:unpack(path,a.out/name,size,dig)
  d=[a.out/name for name in ('origin','media','evidence')]
 else:d=[a.origin_dir,a.media_dir,a.evidence_dir]
 run_review(root,r,*d,a.models,a.proof,a.out)
if __name__=='__main__':main()
