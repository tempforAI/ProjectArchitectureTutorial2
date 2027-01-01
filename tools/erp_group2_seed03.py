"""One bounded candidate for the actual V2 ERP unit-pronunciation error.
Original comparison audio is decoded delivery AAC, never labeled raw PCM.
No writes to any course files, no release, no synthesized second take.
"""
import argparse,hashlib,json,math,os,re,subprocess,sys,wave,zipfile,stat,time,tempfile
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
SOURCE='883bf9118264eef778dcd18ea8037901f261b315'
CONFIG_SHA='a4c1c341a8d4ff8397a66771fa576d740bbb5e740c17c8d37cbf9f3d46e526f6'
def sha(b):return hashlib.sha256(b).hexdigest()
def hs(p):return sha(p.read_bytes())
def req(x,msg):
 if not x:raise ValueError(msg)
def read(p):return json.loads(p.read_text())
def wave_save(p,x):
 with wave.open(str(p),'wb') as f:f.setparams((1,2,24000,0,'NONE','not compressed'));f.writeframes(np.asarray(x,dtype='<i2').tobytes())
def pcm(x):return np.rint(np.clip(x,-1,32767/32768)*32768).astype('<i2')
def json_save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def word_flags(s):
 s=''.join(c for c in s if c.isalnum());s=s.replace('數量','数量').replace('兩','两').replace('臺','台')
 return {'correct_two_units':('两台' in s or '2台' in s or '二台' in s),'incorrect_two_rows':('两排' in s or '2排' in s or '二排' in s)}
def profile(x):
 import parselmouth
 y=x.astype(np.float32)/32768;step=240;n=len(y)//step;fr=y[:n*step].reshape(-1,step);rms=np.sqrt(np.mean(fr*fr,axis=1));p=parselmouth.Sound(y,sampling_frequency=24000).to_pitch(time_step=.01,pitch_floor=65,pitch_ceiling=520);f=p.selected_array['frequency'];v=f>0;st=12*np.log2(f[v]/440);q=rms<10**(-38/20);z=np.flatnonzero(np.diff(np.r_[False,q,False]));gaps=[(b-a)/100 for a,b in zip(z[::2],z[1::2]) if b-a>=16 and a>0 and b<n];return {'seconds':len(y)/24000,'quiet_fraction':float(q.mean()),'gaps_ge160ms':len(gaps),'median_gap_seconds':float(np.median(gaps)) if gaps else 0,'max_gap_seconds':max(gaps,default=0),'F0_span_p90p10_semitones':float(np.ptp(np.quantile(st,[.1,.9]))) if len(st) else None}
def review(c,a,b):
 from continuous_voice import norm,text_alignment
 ref=norm(c);obs=norm(a.replace('@@',''));m,_,d=text_alignment(ref,obs);return {'coverage_large':len(m)/len(ref),'edit_large':d,'independent_recognized':b}
def main():
 p=argparse.ArgumentParser();p.add_argument('--request',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--models',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 req(hs(a.request)==CONFIG_SHA,'wrong explicit request; only bounded seed03 authorized');r=read(a.request);source=a.source.resolve()
 req(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==SOURCE==r['source'],'not exact original renderer source')
 req(r['test_seed']==20270103 and r['old_attempted_seeds']==[20270101,20270102] and r['approved_text_change'] is False and r['old_aac_not_raw'] is True,'unreviewed candidate')
 req(a.archive.stat().st_size==r['origin_zip_size'] and hs(a.archive)==r['origin_zip_sha256'],'wrong actual official original ZIP')
 out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 sys.path.insert(0,str(source/'tools'))
 import natural_voice_provider as provider, natural_voice as voice, continuous_voice as cv
 import sherpa_onnx as so
 os.environ['NATURAL_TERM_REPAIR']='preferred-erp-v3'
 lid=r['lesson'];root=lid+'/'
 with zipfile.ZipFile(a.archive) as z:
  all_entries=z.infolist();req(len(set(z.namelist()))==len(all_entries) and sum(q.file_size for q in all_entries)<=15000000,'unexpected archive inventory')
  for q in all_entries:
   pp=Path(q.filename);req(not pp.is_absolute() and '..' not in pp.parts and (q.external_attr>>16&0o170000) in (0,stat.S_IFREG,stat.S_IFDIR),'unsafe ZIP')
  raw=z.read('batch-02.json');req(sha(raw)==r['batch_manifest_sha256'],'wrong original batch manifest');b=json.loads(raw)
  req(b['source']==SOURCE and b['run']==r['origin_run'] and b['complete'] is True,'wrong completed producer')
  rec=next(x for x in b['records'] if x['id']==lid);req(rec['files']==r['expected_old_artifact_files'],'manifest lesson inventory differs')
  for name,proof in rec['files'].items():
   v=z.read(root+name);req(len(v)==proof['bytes'] and sha(v)==proof['sha256'],'changed actual delivered lesson file '+name)
  t=json.loads(z.read(root+lid+'.timing.json'));pr=json.loads(z.read(root+lid+'.prosody.json'))
  f=out/'old-source-delivery.mp4';f.write_bytes(z.read(root+lid+'.mp4'))
 req(t['sample_rate']==24000 and pr['timing_sha256']==rec['files'][lid+'.timing.json']['sha256'],'original clock not bound')
 g=pr['groups'][r['group']];gp=pr['actual_acoustic_profiles'][r['group']];orig=[t['lines'][i-1] for i in r['cues']]
 req(g['cues']==gp['cues']==r['cues'] and g['group']==r['group'] and [g['start_sample'],g['end_sample']]==r['old_group_samples'] and g['pcm16_sha256']==gp['used_pcm_sha256']==r['old_pcm_sha256'],'wrong original selected PCM receipt')
 req(gp['seed']==gp['cadence_selection']['selected_seed']==r['old_selected_seed'] and sorted(x['seed'] for x in gp['cadence_selection']['candidates'])==r['old_attempted_seeds'],'wrong known attempted seeds')
 req(g['text']==r['exact_input'] and sha(g['text'].encode())==r['capture_text_sha256'],'different original capture text')
 req(sha(json.dumps([v['speech'] for v in orig],ensure_ascii=False,separators=(',',':')).encode())==r['source_speech_inventory_sha256'],'original cue text differs')
 l=next(v for v in read(source/'course/lessons.json') if v['id']==lid);allrows=cv.cue_rows(l,voice.source_pairs);rows=[allrows[i-1] for i in r['cues']]
 req([(v['cue'],v['caption'],v['speech']) for v in rows]==[(v['cue'],v['caption'],v['speech']) for v in orig],'original immutable caption/spoken source differs')
 req(cv.norm(''.join(v['speech'] for v in rows))==cv.norm(r['exact_input']),'original text no longer exact')
 old=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-nostdin','-xerror','-i',str(f),'-map','0:a:0','-ac','1','-ar','24000','-f','s16le','-']),'<i2')
 req(abs(len(old)-t['total_samples'])<.12*24000,'old aac decode clock differs')
 st,en=r['old_group_samples'];oldgroup=old[st:en];oldcue=old[orig[1]['start_sample']:orig[1]['end_sample']];wave_save(out/'A-actual-original-delivery-group.wav',oldgroup);wave_save(out/'A-actual-original-delivery-cue13.wav',oldcue)
 # The only new engine build and synthesis: exact original provider/worker at
 # SOURCE, same source capture, explicit previously unused seed03.
 cfg=read(source/'course/preferred-erp-voice.json');provider.prepare(source,cfg,a.models)
 worker,_,speaker,alignpath,_=provider.create(source,cfg,a.models);ctx=dict(id=lid,group=r['group'],scene=r['scene'],cues=r['cues'],capture_text_sha256=r['capture_text_sha256'],seed=r['test_seed'])
 tick=time.monotonic()
 try:rawf,sr=worker(r['exact_input'],ctx)
 finally:worker.close()
 req(sr==24000 and speaker=='serena','wrong fixed original stock voice')
 raw=pcm(rawf);edited,q=provider.reduce_excess_quiet(rawf,sr);used=pcm(edited);wave_save(out/'B-seed03-raw-group.wav',raw);wave_save(out/'B-seed03-used-group.wav',used)
 # Exact original strict anchor algorithm. No fabricated timing on failed candidate.
 aligner=voice.PreferredAligner(alignpath,source);aligner.lesson_id=lid
 cuts=None;proof=None;failure=None
 try:
  cuts,proof=aligner.align(used.astype(np.float32)/32768,sr,rows);req(len(cuts)==4 and cuts[0]==0 and all(a<b for a,b in zip(cuts,cuts[1:])) and cuts[-1]<len(used),'candidate requires four strict actual cues')
  wave_save(out/'B-seed03-used-cue13.wav',used[cuts[1]:cuts[2]])
 except ValueError as e:failure=str(e)
 # Read and verify original independent speech recognizer from pinned setup.
 m=a.models/provider.ASR_NAME
 small=so.OfflineRecognizer.from_paraformer(tokens=str(m/'tokens.txt'),paraformer=str(m/'model.int8.onnx'),num_threads=2)
 wm=a.models/'whisper-base';wm.mkdir()
 for obj in r['whisper']['files']:
  provider.pull('https://huggingface.co/'+r['whisper']['repo']+'/resolve/'+r['whisper']['revision']+'/'+obj['name'],wm/obj['name'],obj['bytes'],obj['bytes'],obj['sha256'])
 whis=so.OfflineRecognizer.from_whisper(encoder=str(wm/'base-encoder.int8.onnx'),decoder=str(wm/'base-decoder.int8.onnx'),tokens=str(wm/'base-tokens.txt'),language='zh',task='transcribe',num_threads=2)
 def hear(clip):
  v=resample_poly(clip.astype('float32')/32768,2,3).astype('float32');tok,ts=aligner.observe(v,16000);large=''.join(tok);s=small.create_stream();s.accept_waveform(16000,v);small.decode_stream(s);w=whis.create_stream();w.set_option('max_tokens_per_second','15');w.set_option('max_context_tokens','420');w.accept_waveform(16000,v);whis.decode_stream(w)
  return {'large':large,'small':s.result.text,'whisper':w.result.text,'actual_large_tokens':tok,'actual_large_times':ts}
 aa=hear(oldgroup);ao=hear(oldcue);bb=hear(used)
 bo=hear(used[cuts[1]:cuts[2]]) if cuts else None
 old_flags={k:word_flags(ao[k]) for k in ('large','small','whisper')};new_flags={k:word_flags(bo[k]) for k in ('large','small','whisper')} if bo else {}
 a0=profile(oldgroup);b0=profile(used)
 from adaptive_cadence import units
 a0['source_units_per_second']=units(r['exact_input'])/a0['seconds'];b0['source_units_per_second']=units(r['exact_input'])/b0['seconds']
 cadence_ok=2.8<=b0['source_units_per_second']<=6.1 and b0['max_gap_seconds']<=max(1.2,a0['max_gap_seconds']+.15)
 coverage_old=review(r['exact_input'],aa['large'],aa['small']);coverage_new=review(r['exact_input'],bb['large'],bb['small'])
 # Do not declare a human listening pass. The explicit contrast only establishes
 # whether the two-unit reading is now supported by three independent outputs.
 improved=cuts is not None and all(v['incorrect_two_rows'] for v in old_flags.values()) and all(v['correct_two_units'] and not v['incorrect_two_rows'] for v in new_flags.values()) and coverage_new['coverage_large']>=max(.86,coverage_old['coverage_large']-.025) and cadence_ok
 req(r['test_seed'] not in r['old_attempted_seeds'],'candidate seed was not unused')
 report={'schema':'one-actual-seed-contrast/1','original_official_run':r['origin_run'],'official_zip_sha256':r['origin_zip_sha256'],'original_recorded_selected_pcm_sha256':r['old_pcm_sha256'],'comparison_actual_old_aac_not_original_raw':True,'source':SOURCE,'source_speech_inventory_sha256':r['source_speech_inventory_sha256'],'capture_text_sha256':r['capture_text_sha256'],'cues':r['cues'],'target_cue':r['target_cue'],'seed':r['test_seed'],'speaker':speaker,'new_actual_calls':1,'raw_pcm_sha256':sha(raw.tobytes()),'used_pcm_sha256':sha(used.tobytes()),'new_pause_receipt':q,'new_actual_strict_cuts':cuts,'new_alignment':proof,'new_alignment_failure':failure,'old_group':aa,'new_group':bb,'old_target_cue':ao,'new_target_cue':bo,'old_target_flags':old_flags,'new_target_flags':new_flags,'old_duration_and_acoustics':a0,'new_duration_and_acoustics':b0,'old_coverage':coverage_old,'new_coverage':coverage_new,'measured_candidate_cadence_not_severe':cadence_ok,'actual_two_units_three_asr_improved':improved,'no_published_replacement':True,'human_listened':False,'limitation':'Actual waveform and three recognizers, not human speech certification. Candidate sounds must be judged in context. No original PCM reconstructed from AAC.'}
 f.unlink() # remove only this transient extracted original copy; comparison WAVs remain
 json_save(out/'actual-contrast.json',report);print(json.dumps({k:report[k] for k in ['seed','new_actual_calls','new_actual_strict_cuts','new_alignment_failure','old_target_flags','new_target_flags','old_duration_and_acoustics','new_duration_and_acoustics','actual_two_units_three_asr_improved']},ensure_ascii=False),flush=True)
 # A failing criterion keeps artifact available but does not authorize production.
 req(improved,'actual seed03 did not meet tightly scoped three-engine cue13 comparison')
if __name__=='__main__':main()
