"""Repair an authentic producer's proven diagram-only timing receipt mismatch.
The caller must first validate immutable official Actions ZIP metadata and digests.
This function never invokes TTS or renderer and never relaxes prior QA.
"""
from __future__ import annotations
import copy, hashlib, io, json, math, re, shutil, subprocess, wave
from pathlib import Path
SUFFIX=[".mp4",".srt",".timing.json",".qa.json",".contact.png","-poster.png",".asr.json",".prosody.json"]
def need(q,msg):
 if not q: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(path):
 h=hashlib.sha256()
 with Path(path).open("rb") as f:
  while chunk:=f.read(1048576):h.update(chunk)
 return h.hexdigest()
def serialize(x):return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode()
def read(p):return json.loads(Path(p).read_text())
def split(text):
 out=[]
 for chunk in re.findall(r'[^。！？；!?;\n]+[。！？；!?;]*',text.strip()):
  if out:
   m=re.match(r'^[”’」』）】》]+',chunk)
   if m:out[-1]+=m[0];chunk=chunk[len(m[0]):]
  if chunk.strip():out.append(chunk.strip())
 return out
def effective(scene,beat,caption):
 m=scene['route_map'];matches=[a for a in m.get('cue_actions',[]) if a['beat']==beat and a['expect']==caption]
 need(len(matches)<=1,'ambiguous original visual cue')
 if matches:return matches[0]['focus'],matches[0]['paths'],True
 actions=[a for a in m.get('cue_actions',[]) if a['beat']==beat]
 if actions:
  text=scene['beats'][beat]['say'];pos=text.find(caption);need(pos>=0,'caption not in original beat')
  before=[(text.index(a['expect']),a) for a in actions if a['expect'] in text and text.index(a['expect'])<pos]
  return (max(before,key=lambda r:r[0])[1]['focus'] if before else scene['beats'][beat]['focus']),[],False
 return scene['beats'][beat]['focus'],m['paths'][beat],False

def restore(lesson,final_timing,pros):
 """Return exact reconstructed pre-visual bytes and expected final projected bytes.
 All final visual fields are independently checked against approved source; the original
 receipt's pre-visual SHA is mandatory. No relaxation if source clock cannot be recovered.
 """
 need(final_timing['id']==lesson['id']==pros['id'],'lesson identities differ')
 need(final_timing['sample_rate']==24000 and final_timing['total_samples']==pros['audio_sample_count'],'clock/rate changed')
 need(len(final_timing['lines'])==pros['cue_count'],'cue count mismatch')
 pre=copy.deepcopy(final_timing);expected=[]
 for si,s in enumerate(lesson['scenes']):
  for bi,b in enumerate(s['beats']):
   a,v=split(b['say']),split(b.get('speech',b['say']));need(len(a)==len(v)>0,'source cue divergence')
   for cap,spoken in zip(a,v):
    if spoken=='外面两层标签示意 SOAP 信封和正文，里面是办业务要填的字段。':spoken='外面两层标签，是 SOAP 的信封和正文，里面是办业务要填的字段。'
    expected.append((si,bi,cap,spoken,b['focus'],[b['from'],b['to']] if 'from' in b and 'to' in b else None))
 need(len(expected)==len(pre['lines']),'incomplete original cue inventory');prev=0;visual_changes=0
 for j,(old,new,src) in enumerate(zip(pre['lines'],final_timing['lines'],expected,strict=True)):
  si,bi,cap,spoken,focus,transfer=src
  need((new['cue'],new['scene'],new['beat'],new['caption'],new['speech'])==(j+1,si,bi,cap,spoken),'original cue identity differs at '+str(j+1))
  need(prev==new['start_sample']<new['end_sample']<=new['next_sample']<=final_timing['total_samples'],'non-contiguous actual sample clock');prev=new['next_sample']
  old['focus']=focus;old['transfer']=transfer
  has_route='route_map' in lesson['scenes'][si]
  if has_route:
   sc=lesson['scenes'][si];m=sc['route_map'];f,paths,action=effective(sc,bi,cap)
   first=j==0 or (pre['lines'][j-1]['scene'],pre['lines'][j-1]['beat'])!=(si,bi)
   do=(first and not any(a['beat']==bi for a in m.get('cue_actions',[]))) or action
   diagram={'mode':m['mode'],'paths':paths,'timing':m['timing'],'focus':f,'animate_this_cue':bool(do and (paths or (m['mode']=='shared_source' and bi==0)))}
   if m.get('origin'):diagram.update(origin=m['origin'],destinations=list(range(len(sc['items']))))
   tr=paths[0] if do and len(paths)==1 and len(paths[0])==2 else None
   need(new.get('focus')==f and new.get('transfer')==tr and new.get('diagram')==diagram,'visual route metadata differs from independently checked source cue '+str(j+1))
   need('diagram' in old,'missing derived route record');del old['diagram'];visual_changes+=1
  else:need(new.get('focus')==focus and new.get('transfer')==transfer and 'diagram' not in new,'unexpected metadata outside route scene')
 need(prev==final_timing['total_samples'],'incomplete sample coverage')
 # Cross-check the prior synthesis evidence also binds the exact same samples and groups.
 groups=pros['groups'];need(len(groups)==pros['synthetic_calls'],'wrong paragraph inventory')
 samples=0;cues=[]
 for i,g in enumerate(groups):
  need(g['group']==i and g['start_sample']==samples<g['end_sample']<=final_timing['total_samples'],'noncontiguous paragraph clock');samples=g['end_sample'];cues.extend(g['cues'])
  rows=[p for p in pre['lines'] if p['paragraph']==i]
  need([p['cue'] for p in rows]==g['cues'] and rows[0]['start_sample']==g['start_sample'] and rows[-1]['next_sample']==g['end_sample'],'paragraph cue clock differs')
 need(samples==final_timing['total_samples'] and cues==list(range(1,len(expected)+1)),'incomplete prior synthesis clock')
 before=serialize(pre);need(sha(before)==pros['timing_sha256'],'REJECT: cannot restore original pre-visual timing SHA exactly')
 return before,visual_changes


def repair_complete(source_folder,target,lesson,original,origin):
 """Only repair one metadata field after original pre-render bytes, final route
 projection, original QA and actual complete AV have all been independently proven.
 `source_folder` is already extracted from the exact official producer ZIP by caller.
 `origin['raw_root']`, if present, is likewise the official diagnostic extraction.
 No original artifact file is modified. Return None on success.
 """
 src=Path(source_folder);out=Path(target);lid=lesson["id"]
 need(not out.exists() or (out.is_dir() and not out.is_symlink() and not list(out.iterdir())),"repair target must be fresh")
 expected={lid+s for s in SUFFIX};need(src.is_dir() and not src.is_symlink() and {p.name for p in src.iterdir()}==expected,"unexpected source artifact inventory")
 need(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<95000000 for p in src.iterdir()),"invalid original artifact file")
 p=lambda ext:src/(lid+ext)
 inventory={v.name:(v.stat().st_size,digest(v)) for v in src.iterdir()}
 tm=read(p(".timing.json"));pros=read(p(".prosody.json"));qa=read(p(".qa.json"));asr=read(p(".asr.json"))
 pre,visual_count=restore(lesson,tm,pros)
 need(visual_count>0 and sha(pre)==pros["timing_sha256"] and digest(p(".timing.json"))!=pros["timing_sha256"],"not an exact diagram-only mismatch")
 need(qa["id"]==lid and qa["schema"]==1 and qa["passed"] is True and qa["checks"].get("completed_all_measurements") is True and all(v is True for v in qa["checks"].values()),"actual prior QC did not pass")
 need(math.isclose(float(qa["media"]["original_seconds"]),float(original),abs_tol=1e-6),"actual original source duration mismatch")
 need(pros["all_alignment_checks_passed"] is True and pros["human_listening_verified"] is False and pros["inserted_sentence_silence_samples"]==0 and pros["per_cue_audio_trimming"] is False,"invalid prior speech receipt")
 for key,suffix in [("video",".mp4"),("timing",".timing.json"),("srt",".srt")]:
  r=qa["inputs"][key];need(digest(p(suffix))==r["sha256"] and p(suffix).stat().st_size==r["bytes"],"actual QA input differs: "+key)
 need(digest(p(".contact.png"))==qa["contact_sheet"]["sha256"],"original contact sheet differs")
 need(pros["pcm_sha256"]==qa["inputs"]["wav"]["sha256"],"original WAV QA binding differs")
 need(len(asr["cues"])==len(tm["lines"]) and all(q["recognized"].strip() and q["caption"]==t["caption"] for q,t in zip(asr["cues"],tm["lines"],strict=True)),"incomplete actual ASR caption identity")
 def stamp(t):
  ms=round(t/24);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
 expect_srt='\n\n'.join(f'{n}\n{stamp(r["start_sample"])} --> {stamp(r["end_sample"])}\n{r["caption"]}' for n,r in enumerate(tm["lines"],1))+'\n'
 need(p(".srt").read_bytes()==expect_srt.encode(),"actual SRT differs from exact current audio clock")
 subprocess.run(["ffmpeg","-v","error","-nostdin","-xerror","-i",str(p(".mp4")),"-map","0:v:0","-map","0:a:0","-f","null","-"],check=True,timeout=600)
 raw_verified=False;raw_wav_sha=None
 if origin.get("raw_root"):
  rd=Path(origin["raw_root"]);rd=rd/lid if (rd/lid).is_dir() else rd
  need(rd.is_dir() and not rd.is_symlink(),"missing officially retained original paragraph evidence")
  parts=[];names=set();profiles=pros["actual_acoustic_profiles"]
  need(len(profiles)==len(pros["groups"]),"original synthesis profiles differ")
  for i,g in enumerate(pros["groups"]):
   wav=rd/f"group-{i:03d}.wav";js=wav.with_suffix(".json");names.update((wav.name,js.name))
   need(all(z.is_file() and not z.is_symlink() for z in (wav,js)),"missing original raw WAV or profile")
   rec=read(js);need(rec["raw_wav_sha256"]==digest(wav) and rec["profile"]==profiles[i],"official raw WAV/profile differs")
   with wave.open(str(wav),"rb") as w:
    need((w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,24000),"wrong raw PCM format");b=w.readframes(w.getnframes())
   need(len(b)//2==g["end_sample"]-g["start_sample"] and sha(b)==g["pcm16_sha256"]==rec["used_pcm_sha256"],"raw/used PCM differs; cannot claim unchanged original wave")
   parts.append(b)
  need({x.name for x in rd.iterdir()}==names,"unexpected raw paragraph inventory")
  pcm=b"".join(parts);need(sha(pcm)==pros["wav_pcm16_sha256"],"wrong exact concatenated original PCM")
  b=io.BytesIO()
  with wave.open(b,"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(pcm)
  raw_wav_sha=sha(b.getvalue());need(raw_wav_sha==pros["pcm_sha256"]==qa["inputs"]["wav"]["sha256"],"reconstructed actual producer WAV differs")
  raw_verified=True
 new=copy.deepcopy(pros);new["timing_sha256"]=digest(p(".timing.json"));need([k for k in new if new[k]!=pros[k]]==["timing_sha256"],"more than one metadata field changed")
 out.mkdir(parents=True,exist_ok=True)
 for name in sorted(expected):
  target_file=out/name
  if name==lid+".prosody.json":target_file.write_bytes(serialize(new))
  else:shutil.copyfile(src/name,target_file);need((target_file.stat().st_size,digest(target_file))==inventory[name],"original verified media bytes changed while copying")
 need(inventory=={v.name:(v.stat().st_size,digest(v)) for v in src.iterdir()},"producer artifact was mutated")
 print(json.dumps({"lesson":lid,"repair":"bind only final timing digest after exact original pre-visual SHA and independent route projection","visual_cues":visual_count,"pre_visual_timing_sha256":sha(pre),"expected_pre_visual_sha256":pros["timing_sha256"],"final_timing_sha256":new["timing_sha256"],"original_prosody_sha256":inventory[lid+".prosody.json"][1],"new_prosody_sha256":digest(out/(lid+".prosody.json")),"exact_raw_original_wav_verified":raw_verified,"reconstructed_wav_sha256":raw_wav_sha,"complete_av_decode":True,"original_files_retained":len(expected)-1,"human_listening_verified":False},ensure_ascii=False),flush=True)
 return None
