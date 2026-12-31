#!/usr/bin/env python3
"""Finish one ledger illustration; no script, voice, model, or timing changes."""
from __future__ import annotations
import argparse,copy,hashlib,json,os,re,subprocess,shutil,sys,tempfile
from pathlib import Path
import batch_render as b,stage_render_objects as gitobj
ID='ch06-01-day-one-monolith';PARENT='0e9d4ec304607f775f29da0d0e77440aa4e92c84';B3='d5da0c91508582ffb28d6c04ff802f20de4c04fe';B3_RUN=53033764432
BEFORE_MP4='c85154333463192e7a98fb6fdc3517e68768188b004cd12094d2eb603ecf8729';ROUTE='videos/'+ID+'/';PATCH={ROUTE+i for i in b.public_names(ID)}|{'README.md','videos/index.json'}
R=b.read_json;W=b.write_json;Q=b.require
def conf(root):
 src=b.source_identity();run=int(os.environ['GITHUB_RUN_ID']);c=R(root/'course/stock-ledger-focus.json');idx=R(root/'videos/index.json')
 Q(os.environ.get('GITHUB_REPOSITORY')=='tempforAI/ProjectArchitectureTutorial2' and os.environ.get('GITHUB_REF')=='refs/heads/work/spoken-ledger-focus' and os.environ.get('GITHUB_ACTIONS')=='true','wrong producer')
 Q(gitobj.git(root,'rev-parse','HEAD^')==PARENT and src!=PARENT and run!=B3_RUN and c['parent_release']==PARENT and c['prior_producer']==B3 and c['prior_run']==B3_RUN and c['film']==ID,'wrong ledger source or release')
 Q([(rule['cue'],rule['scene'],rule['beat'],rule['focus'],rule['label']) for rule in c['visual_rules']]==[(15,2,1,2,'待支付订单'),(16,2,2,2,'待支付订单'),(17,2,2,2,'待支付订单')] and all(rule.get('moving_payload') is False for rule in c['visual_rules'][1:]),'wrong scope: ledger focus only')
 changes=set(gitobj.git(root,'diff','--name-only',PARENT,src).splitlines())
 Q(changes=={'course/stock-ledger-focus.json','tools/stock_ledger_release.py','tools/stock_ledger_picture.py','tools/test_stock_ledger_picture.py','.github/workflows/stock-ledger.yml','tools/verify_public_release.py'},'unexpected source changes')
 Q(idx['render_source']==B3 and idx['production_sources']['assembly_run']==B3_RUN and idx['stock_clarity']['new_single_film_manifest']['id']==ID and idx['human_listening_verified'] is False,'wrong previous rendition')
 z=next(i for i in idx['items'] if i['id']==ID);Q(z['actual_producer_source']==B3 and z['actual_producer_run']==B3_RUN and z['files'][ID+'.mp4']['sha256']==BEFORE_MP4,'wrong authorized old film')
 return c,idx,z,src,run
def render(root,patch):
 from stock_ledger_picture import repair
 c,idx,old,src,run=conf(root);Q(not patch.exists(),'fresh output required');target=patch/'videos'/ID;target.parent.mkdir(parents=True)
 lessons=R(root/'course/lessons.json');l=next(x for x in lessons if x['id']==ID)
 before=root/'videos'/ID;repair(before,target,l,expected_files=old['files'])
 Q({f.name for f in target.iterdir()}==set(b.public_names(ID)),'unexpected six-file output')
 for ext in ('.srt','.timing.json','-poster.png'):Q((before/(ID+ext)).read_bytes()==(target/(ID+ext)).read_bytes(),'script, cue clock, or opening poster changed')
 def audio(mp4,rate):
  p=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(mp4),'-map','0:a:0','-ac','1','-ar',str(rate),'-c:a','pcm_s16le','-f','s16le','-'],check=True,capture_output=True,timeout=120);return {'bytes':len(p.stdout),'sha256':hashlib.sha256(p.stdout).hexdigest()}
 def packet(mp4):
  s=subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_packets','-show_data_hash','sha256','-show_entries','packet=pts,dts,duration,size,flags,data_hash','-of','json',str(mp4)],timeout=60);a=json.loads(s)['packets'];Q(len(a)>100 and all('data_hash' in p and 'pts' in p and 'dts' in p and 'duration' in p for p in a),'incomplete exact packet stream');return len(a),hashlib.sha256(json.dumps(a,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 prior=before/(ID+'.mp4');new=target/(ID+'.mp4');pp,pn=packet(prior),packet(new);Q(pn==pp and b.digest(new)!=BEFORE_MP4,'audio packets changed or image not updated')
 sig={str(rate):audio(new,rate) for rate in (24000,48000)}
 Q(all(sig[str(rate)]==audio(prior,rate) for rate in (24000,48000)),'decoded voice changed')
 q=R(target/(ID+'.qa.json'));beforeqa=R(before/(ID+'.qa.json'))
 Q(q['id']==ID and q['passed'] and len(q['checks'])>=24 and all(value is True for value in q['checks'].values()) and bool(q['unverified']),'incomplete fresh decoded picture checks')
 corrections=q['ledger_picture_only']['effective_visual_overrides']
 Q([(t['cue'],t['scene'],t['beat'],t['focus'],t['focus_label']) for t in corrections]==[(u['cue'],u['scene'],u['beat'],u['focus'],u['label']) for u in c['visual_rules']] and all(t['transfer'] is None and t['static_no_token'] is True for t in corrections),'effective drawing differs from the three reviewed ledger cues')
 for suf,k in (('.mp4','video'),('.srt','srt'),('.timing.json','timing')):Q(q['inputs'][k]['sha256']==b.digest(target/(ID+suf)),'new QA input mismatch')
 Q(q['contact_sheet']['sha256']==b.digest(target/(ID+'.contact.png')),'wrong decoded contact')
 q['visual_only_release_proof']={'original_public_commit':PARENT,'original_media_producer':B3,'original_qa_sha256':old['files'][ID+'.qa.json']['sha256'],'source':src,'run':run,'same_srt_and_timing_bytes':True,'same_poster_bytes':True,'packet_count':pp[0],'packet_time_and_data_sha256':pp[1],'original_packets_byte_and_timestamp_identical':True,'entire_pcm_exact':sig,'original_checks_inherited_only_when_stated':True,'actual_visual_rules':c['visual_rules'],'human_listened':False}
 W(target/(ID+'.qa.json'),q);print(json.dumps(q['visual_only_release_proof'],ensure_ascii=False),flush=True)
def screen(root,patch,model,prior,out):
 import screen_spoken_v2 as sr
 c,idx,item,src,run=conf(root);previous=copy.deepcopy(item);before=root/'videos'/ID;dst=patch/'videos'/ID
 Q({p.name for p in prior.iterdir()}=={lid+'.asr.json' for lid in b.IDS}|{'summary.json'} and not out.exists(),'wrong ASR inputs');out.mkdir()
 for row in idx['items']:
  lid=row['id'];p=prior/(lid+'.asr.json');Q(b.digest(p)==row['machine_speech_screen']['sha256'],'previous report digest differs')
  if lid!=ID:
   shutil.copyfile(p,out/p.name)
   for nm,chk in row['files'].items():Q(b.digest(root/'videos'/lid/nm)==chk['sha256'] and (root/'videos'/lid/nm).stat().st_size==chk['bytes'],'one of 246 untouched files changed')
 q=R(dst/(ID+'.qa.json'));pr=q['visual_only_release_proof'];Q(pr['source']==src and pr['run']==run and pr['original_packets_byte_and_timestamp_identical'] and pr['same_srt_and_timing_bytes'],'missing immutable sound proof')
 measured={n:{'sha256':b.digest(dst/n),'bytes':(dst/n).stat().st_size} for n in b.public_names(ID)}
 actual=sr.recognize(dst/(ID+'.mp4'),dst/(ID+'.timing.json'),dst/(ID+'.srt'),model);actual['render_source']=src
 Q(actual['id']==ID and actual['actual_decoded_audio'] and not actual['human_listened'] and actual['model_archive_sha256']==sr.MODEL_SHA and actual['cue_count']==23,'incomplete actual ledger screen')
 old_asr=R(prior/(ID+'.asr.json'));Q([i['caption'] for i in actual['cues']]==[i['caption'] for i in old_asr['cues']],'script or clock changed')
 for i,u in zip(actual['cues'],old_asr['cues']):
  Q((i['start_seconds'],i['end_seconds'],i['synthesized_words'])==(u['start_seconds'],u['end_seconds'],u['synthesized_words']),'transcription bounds changed')
 W(out/(ID+'.asr.json'),actual);asr_sha=b.digest(out/(ID+'.asr.json'))
 item['previous_ledger_pass']={'media_source':previous['media_render_source'],'run':previous['actual_producer_run'],'manifest_sha256':previous['single_film_manifest_sha256'],'input_sha256':BEFORE_MP4,'source_index_sha256':b.digest(root/'videos/index.json')}
 item.pop('single_film_manifest_sha256');item['last_change']='ledger_picture_only_same_audio'
 item.update(actual_producer_source=src,actual_producer_run=run,media_render_source=src,qa_measurement_source=src,audio_origin=B3,upstream_release=PARENT,previous_media_source=B3,files=measured)
 item['machine_speech_screen']={'sha256':asr_sha,'cues':23,'high_text_difference_cues':actual['high_risk_cues']}
 item['ledger_picture_only']={'visual_rules':c['visual_rules'],'source_file':'course/stock-ledger-focus.json','source':src,'run':run,'parent':PARENT,'old_audio_origin':B3,'original_qa_sha256':pr['original_qa_sha256'],'all_original_aac_packets_pcm_srt_timing_identical':True,'poster_preserved':True}
 Q(abs(q['media']['durations_seconds']['format']-previous['seconds'])<=.001,'delivered clip duration changed')
 item['seconds']=q['media']['durations_seconds']['format']
 counts={'films':0,'cues':0,'high_transcript_difference':0,'empty_transcripts':0};hints=[]
 for row in idx['items']:
  lid=row['id'];r=R(out/(lid+'.asr.json'));Q(r['render_source']==row['actual_producer_source'] and b.digest(out/(lid+'.asr.json'))==row['machine_speech_screen']['sha256'] and r['cue_count']==len(r['cues']) and not r['human_listened'],'one report not from actual media producer')
  for ext,k in (('.mp4','video_sha256'),('.srt','srt_sha256'),('.timing.json','timing_sha256')): Q(row['files'][lid+ext]['sha256']==r['inputs'][k],'ASR input drift')
  counts['films']+=1;counts['cues']+=r['cue_count'];counts['high_transcript_difference']+=r['high_risk_cues'];counts['empty_transcripts']+=sum(not l['recognized'].strip() for l in r['cues'])
  hints += [{'id':lid,'cue':x['cue'],'time':x['seek'],'expected':x['caption'],'recognized':x['recognized']} for x in r['cues'] if x['high_risk']]
 Q(counts['films']==42 and counts['cues']==973,'wrong entire course')
 idx['production_sources']['stock_speech_assembly_commit']=B3;idx['production_sources']['stock_speech_assembly_run']=B3_RUN;idx['production_sources'].update(assembly_commit=src,assembly_run=run)
 idx['production_sources']['terminal_ledger_focus']={'source':src,'run':run,'picture_only':ID,'unchanged_audio_source':B3}
 idx['terminal_ledger_focus']={'source':src,'run':run,'upstream_release':PARENT,'preserved_full_films':41,'preserved_full_media_files':246,'retained_all_42_audio_tracks':True,'identical_all_42_subtitle_and_time_tables':True,'changed_picture':ID,'visual_rules':c['visual_rules']}
 idx['render_source']=src;ar=dict(idx['machine_speech_review']);ar.update(counts=counts,render_source=src,run_id=run,artifact='final-spoken-machine-review');idx['machine_speech_review']=ar;W(out/'summary.json',{**ar,'review_hints':hints});W(patch/'videos/index.json',idx)
 readme=(root/'README.md').read_text().replace('[最终成片核验记录]','[库存句修订后的语音核验记录]')
 readme+='\n## 6.1 的最后一处画面\n\n第二单没货时，高亮“后到的订单”。说到成功那笔的待支付订单，画面立即切到“待支付订单”；讲事务时不再让标牌穿过失败订单。旁白、字幕和每句时间都没有再改。其余 41 集原文件不动。\n\n[最后一次画面和完整课程核验](https://github.com/tempforAI/ProjectArchitectureTutorial2/actions/runs/'+str(run)+')。\n'
 (patch/'README.md').write_text(readme,encoding='utf-8');Q({p.relative_to(patch).as_posix() for p in patch.rglob('*') if p.is_file()}==PATCH,'unexpected patch paths');print(json.dumps({'counts':counts,'copied_unchanged_media':246,'audio_identical_all_films':42},ensure_ascii=False),flush=True)
def stage(root,patch,receipt):
 cfg,idx,item,src,run=conf(root);Q(not receipt.exists() and not subprocess.run(['git','-C',str(root),'diff','--quiet','HEAD','--']).returncode,'modified source worktree')
 files={p.relative_to(patch).as_posix():p for p in patch.rglob('*') if p.is_file()};Q(set(files)==PATCH and not any(p.is_symlink() for p in patch.rglob('*')),'unexpected publication objects')
 check=R(patch/'videos/index.json');Q(check['terminal_ledger_focus']['preserved_full_films']==41 and check['terminal_ledger_focus']['retained_all_42_audio_tracks'] is True and check['machine_speech_review']['counts']['cues']==973,'unverified new index')
 rows=[];token=os.environ['PUBLIC_OBJECT_TOKEN'];initial=gitobj.git(root,'rev-parse','HEAD^{tree}')
 remote=gitobj.api_request(token,'GET','/git/commits/'+src);Q(remote['tree']['sha']==initial and [p['sha'] for p in remote['parents']]==[PARENT],'server source tree/parent differs')
 import base64
 with tempfile.TemporaryDirectory(prefix='tutorial-single-index-') as td:
  env={**os.environ,'GIT_INDEX_FILE':str(Path(td)/'index')};gitobj.git(root,'read-tree',src,env=env);lines=[]
  for name,p in sorted(files.items()):
   data=p.read_bytes();Q(0<len(data)<12000000 and (root/name).is_file(),'invalid update for existing course path')
   g=gitobj.git(root,'hash-object','-w','--stdin',data=data);Q(g==gitobj.oid(data),'bad local OID')
   old=gitobj.git(root,'rev-parse',src+':'+name)
   if old!=g:
    blob=gitobj.api_request(token,'POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(data).decode()});Q(blob['sha']==g,'GitHub blob differs')
   rows.append({'path':name,'type':'blob','mode':'100644','sha':g});lines.append('100644 '+g+'\t'+name+'\n')
  gitobj.git(root,'update-index','--index-info',data=''.join(lines).encode(),env=env);tree=gitobj.git(root,'write-tree',env=env)
 api=gitobj.api_request(token,'POST','/git/trees',{'base_tree':initial,'tree':rows});Q(api['sha']==tree,'GitHub staged tree differs')
 obj=gitobj.api_request(token,'POST','/git/commits',{'message':'Publish the final 42 architecture lessons with the failed and successful orders visually separated','tree':tree,'parents':[src]})
 val=gitobj.api_request(token,'GET','/git/commits/'+obj['sha']);Q(val['tree']['sha']==tree and [x['sha'] for x in val['parents']]==[src],'unverified official candidate')
 out={'commit_sha':obj['sha'],'tree_sha':tree,'parent_sha':src,'base_tree_sha':initial,'official_run':run,'prior_release':PARENT,'intended_release_ref':'release/spoken-v2-'+src[:10],'publication_paths':rows,'verified_media_files':252,'new_videos':1,'sound_tracks_unchanged':42,'old_unchanged_six_file_sets':41,'refs_written':False};W(receipt,out);print(json.dumps(out,ensure_ascii=False),flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='op',required=True)
 sub.add_parser('render')
 q=sub.add_parser('screen');q.add_argument('--model',type=Path,required=True);q.add_argument('--prior',type=Path,required=True);q.add_argument('--reports',type=Path,required=True)
 q=sub.add_parser('stage');q.add_argument('--receipt',type=Path,required=True)
 for q in sub.choices.values():q.add_argument('--patch',type=Path,required=True)
 args=p.parse_args();root=Path.cwd()
 if args.op=='render':render(root,args.patch)
 elif args.op=='screen':screen(root,args.patch,args.model,args.prior,args.reports)
 else:stage(root,args.patch,args.receipt)
if __name__=='__main__':main()
