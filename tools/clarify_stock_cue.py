#!/usr/bin/env python3
"""One approved stock sentence, one rendered film; never re-encode the other 41."""
from __future__ import annotations
import argparse,copy,hashlib,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
import batch_render as b,finish_render as finish,stage_render_objects as st
LID='ch06-01-day-one-monolith'; OLD='第一笔扣成，第二笔轮到时只剩零，便不能再卖。'
PRIOR_SOURCE='51bf90a0622b77d82a5c13c5ca82aa907636c4f1'; PRIOR_RUN=53032086666
READ=b.read_json;WRITE=b.write_json;CHECK=b.require
SIX={f'videos/{LID}/{n}' for n in b.public_names(LID)}
PATCH=SIX|{f'chapters/{LID}.md','videos/index.json','README.md'}
def config(root):
 cfg=READ(root/'course/stock-clarity.json');source=b.source_identity();run=int(os.environ['GITHUB_RUN_ID'])
 CHECK(os.environ.get('GITHUB_REPOSITORY')=='tempforAI/ProjectArchitectureTutorial2' and os.environ.get('GITHUB_REF')=='refs/heads/work/spoken-stock-clarity' and os.environ.get('GITHUB_ACTIONS')=='true','unexpected producer')
 CHECK((cfg['prior_source'],cfg['prior_run'],cfg['film'],cfg['cue'],cfg['old'])==(PRIOR_SOURCE,PRIOR_RUN,LID,14,OLD) and cfg['human_listened'] is False and re.fullmatch('[0-9a-f]{40}',cfg['prior_release']),'unexpected source/target')
 CHECK(cfg['new']=='第一单扣掉最后一副，第二单来时，库存为零，不能再卖。' and cfg['required_meaning_groups']==[['第一单'],['最后一副'],['第二单'],['库存'],['为零'],['不能再卖']],'not the measured, reviewed one-sentence decision')
 CHECK(isinstance(cfg['required_meaning_groups'],list) and len(cfg['required_meaning_groups'])>=4 and all(isinstance(g,list) and g and all(isinstance(t,str) and t for t in g) for g in cfg['required_meaning_groups']),'no actual positive-context stock acceptance')
 CHECK(cfg['ab_evidence']['old_production_run']==53030279026 and cfg['ab_evidence']['old_cue']==14 and cfg['ab_evidence']['speaker']==14 and cfg['ab_evidence']['human_listened'] is False,'wrong fixed-sample A/B provenance')
 parent=st.git(root,'rev-parse','HEAD^');CHECK(parent==cfg['prior_release'] and source!=parent and run!=PRIOR_RUN,'wrong source parent')
 diff=set(st.git(root,'diff','--name-only',parent,source).splitlines())
 CHECK(diff=={'course/lessons.json','course/stock-clarity.json','tools/clarify_stock_cue.py','.github/workflows/clarify-stock.yml'},'unexpected source changes')
 old_data=json.loads(subprocess.check_output(['git','-C',str(root),'show',parent+':course/lessons.json']))
 lessons,seconds=b.load_course(root);before=next(i for i in old_data if i['id']==LID)
 beat=before['scenes'][2]['beats'][1];CHECK(beat['say'].count(OLD)==1 and 'speech' not in beat and not any(c in cfg['new'][:-1] for c in '。！？；!?;\n') and cfg['new'].endswith('。'),'wrong beat or cue boundary')
 beat['say']=beat['say'].replace(OLD,cfg['new']);CHECK(old_data==lessons,'more than one local sentence changed')
 idx=READ(root/'videos/index.json');CHECK(idx['render_source']==PRIOR_SOURCE and idx['production_sources']['assembly_run']==PRIOR_RUN and len(idx['items'])==42 and idx['human_listening_verified'] is False,'wrong inherited public course')
 return cfg,source,run,lessons,seconds,idx
def render(root,model,work,patch):
 cfg,src,run,lessons,seconds,idx=config(root);import voice
 CHECK(not work.exists() and not patch.exists(),'new rendering destination required');work.mkdir();patch.mkdir()
 item=next(i for i in idx['items'] if i['id']==LID);original=root/'videos'/LID
 for name,v in item['files'].items():CHECK(b.digest(original/name)==v['sha256'] and (original/name).stat().st_size==v['bytes'],'bad prior lesson')
 prev=READ(original/(LID+'.timing.json'));cue=prev['lines'][13];CHECK(cue['speech']==cue['caption']==OLD and (cue['scene'],cue['beat'])==(2,1),'wrong prior encoded cue')
 rules=READ(root/'course/pronunciation-decisions.json');CHECK(len(rules['overrides'])==50 and not set(voice.OVERRIDES).intersection(rules['overrides']),'different reviewed course lexicon');voice.OVERRIDES.update(rules['overrides'])
 file=next(l for l in lessons if l['id']==LID);dest=patch/'videos'/LID;dest.parent.mkdir()
 CHECK(LID not in finish.EDITS,'conflicting wording');finish.EDITS[LID]=[2,1,14,OLD,cfg['new']]
 finish.new_speech(root,original,dest,work,file,seconds[LID],voice.make_tts(model,2),[],[])
 qa=READ(dest/(LID+'.qa.json'));now=READ(dest/(LID+'.timing.json'));nc=now['lines'][13]
 CHECK(len(prev['lines'])==len(now['lines']) and nc['speech']==nc['caption']==cfg['new'],'wrong result')
 for n,(a,c) in enumerate(zip(prev['lines'],now['lines']),1):
  CHECK((a['scene'],a['beat'])==(c['scene'],c['beat']) and (n==14 or (a['caption'],a['speech'])==(c['caption'],c['speech'])),'other cue content changed')
 CHECK(len(qa['checks'])>=36 and all(x is True for x in qa['checks'].values()) and [x['cue'] for x in qa['pronunciation_revision']['actual_target_cue_signals']]==[14],'missing actual measured target')
 qa['stock_clarity']={'prior_release':cfg['prior_release'],'actual_producer_source':src,'actual_producer_run':run,'changed_utterance':14,'same_reviewed_lexicon':True,'prior_polyphone_cue9':now['lines'][8]['speech'],'human_listened':False}
 WRITE(dest/(LID+'.qa.json'),qa)
 notes=patch/'chapters'/(LID+'.md');notes.parent.mkdir();notes.write_text(b.lesson_notes(file),encoding='utf-8')
 oldnotes=(root/'chapters'/(LID+'.md')).read_text();CHECK(oldnotes.count(OLD)==1 and oldnotes.replace(OLD,cfg['new'])==notes.read_text(),'extra editorial changes in notes')
 print(json.dumps({'source':src,'film':LID,'source_checks':len(qa['checks']),'old_bounds':[cue['start_sample'],cue['end_sample']],'new_bounds':[nc['start_sample'],nc['end_sample']],'seconds':qa['media']['durations_seconds']['format']},ensure_ascii=False),flush=True)
def screen(root,patch,model,prior,reports):
 import screen_spoken_v2 as asr
 cfg,src,run,lessons,seconds,idx=config(root);CHECK(not reports.exists(),'new speech audit destination required'); reports.mkdir()
 item=next(i for i in idx['items'] if i['id']==LID);previous=copy.deepcopy(item);d=patch/'videos'/LID
 prior_summary=READ(prior/'summary.json')
 CHECK(prior_summary['counts']==idx['machine_speech_review']['counts'] and idx['machine_speech_review']['run_id']==PRIOR_RUN and {i.name for i in prior.iterdir()}=={'summary.json'}|{lid+'.asr.json' for lid in b.IDS},'wrong prior official reviews')
 real=asr.recognize(d/(LID+'.mp4'),d/(LID+'.timing.json'),d/(LID+'.srt'),model)
 real['render_source']=src;WRITE(reports/(LID+'.asr.json'),real)  # retained separately as diagnostic if the actual speech gate fails
 CHECK(real['actual_decoded_audio'] and not real['human_listened'] and real['model_archive_sha256']==asr.MODEL_SHA and real['cues'][13]['caption']==cfg['new'],'wrong new speech screen')
 heard=re.sub(r'[^\w\u3400-\u9fff]','',real['cues'][13]['recognized'])
 CHECK(all(any(word in heard for word in options) for options in cfg['required_meaning_groups']),'actual encoded stock outcome did not preserve the tested words: '+heard)
 qa=READ(d/(LID+'.qa.json'));item['files']={n:{'sha256':b.digest(d/n),'bytes':(d/n).stat().st_size} for n in b.public_names(LID)}
 for ext,k in (('.mp4','video_sha256'),('.srt','srt_sha256'),('.timing.json','timing_sha256')):CHECK(item['files'][LID+ext]['sha256']==real['inputs'][k],'ASR input differs')
 item.update({'actual_producer_source':src,'actual_producer_run':run,'media_render_source':src,'qa_measurement_source':src,'audio_origin':src,'seconds':qa['media']['durations_seconds']['format'],'stock_clarity_upstream':cfg['prior_release'],'upstream_release':cfg['prior_release'],'previous_media_source':previous['media_render_source'],'previous_batch_provenance':{'original_visual_upstream':previous['upstream_release'],'previous_media_source':previous['previous_media_source'],'producer_source':previous['actual_producer_source'],'producer_run':previous['actual_producer_run'],'original_batch_manifest_sha256':previous['original_batch_manifest_sha256']},'prior_file_sha256':{n:m['sha256'] for n,m in previous['files'].items()}})
 del item['original_batch_manifest_sha256']
 manifest={'id':LID,'source':src,'run':run,'prior_release':cfg['prior_release'],'six_files':item['files'],'changed_cue':14}
 item['single_film_manifest_sha256']=hashlib.sha256((json.dumps(manifest,sort_keys=True,ensure_ascii=False,separators=(',',':'))+'\n').encode()).hexdigest()
 WRITE(reports/(LID+'.asr.json'),real);item['machine_speech_screen']={'sha256':b.digest(reports/(LID+'.asr.json')),'cues':real['cue_count'],'high_text_difference_cues':real['high_risk_cues']}
 counts={'films':0,'cues':0,'high_transcript_difference':0,'empty_transcripts':0};hints=[]
 for i in idx['items']:
  lid=i['id'];name=lid+'.asr.json';orig=prior/name;old_row=next(g for g in READ(root/'videos/index.json')['items'] if g['id']==lid)
  CHECK(b.digest(orig)==old_row['machine_speech_screen']['sha256'],'wrong prior official ASR bytes')
  if lid!=LID:
   CHECK(i==old_row,'carried film manifest changed')
   shutil.copyfile(orig,reports/name)
   for n,v in i['files'].items():CHECK(b.digest(root/'videos'/lid/n)==v['sha256'] and (root/'videos'/lid/n).stat().st_size==v['bytes'],'retained media changed')
  rr=READ(reports/name);CHECK(rr['render_source']==i['actual_producer_source'] and b.digest(reports/name)==i['machine_speech_screen']['sha256'] and (rr['cue_count'],rr['high_risk_cues'])==(len(rr['cues']),sum(c['high_risk'] for c in rr['cues'])),'fresh or carried transcription source mismatch')
  for ext,k in (('.mp4','video_sha256'),('.srt','srt_sha256'),('.timing.json','timing_sha256')):CHECK(i['files'][lid+ext]['sha256']==rr['inputs'][k],'inherited report input differs')
  counts['films']+=1;counts['cues']+=rr['cue_count'];counts['high_transcript_difference']+=rr['high_risk_cues'];counts['empty_transcripts']+=sum(not c['recognized'].strip() for c in rr['cues'])
  hints.extend({'id':lid,'cue':c['cue'],'time':c['seek'],'expected':c['caption'],'recognized':c['recognized']} for c in rr['cues'] if c['high_risk'])
 CHECK(counts['films']==42 and counts['cues']==973,'final population differs')
 idx['stock_clarity']={'upstream_release':cfg['prior_release'],'upstream_assembly_source':PRIOR_SOURCE,'upstream_assembly_run':PRIOR_RUN,'new_single_film_manifest':manifest,'films_refined':1,'films_copied_identically':41,'files_copied_identically':246,'human_listened':False}
 idx['production_sources']['preceding_assembly_commit']=idx['production_sources']['assembly_commit'];idx['production_sources']['preceding_assembly_run']=idx['production_sources']['assembly_run'];idx['production_sources'].update(assembly_commit=src,assembly_run=run)
 idx['production_sources']['single_film_stock_clarification']={'source':src,'run':run,'film':LID}
 idx['render_source']=src
 idx['editorial_clarifications'].append({'id':LID,'cue':14,'new':cfg['new']})
 ar=dict(idx['machine_speech_review']);ar.update(counts=counts,render_source=src,run_id=run,artifact='final-spoken-machine-review');idx['machine_speech_review']=ar;WRITE(reports/'summary.json',{**ar,'review_hints':hints});WRITE(patch/'videos/index.json',idx)
 oldread=(root/'README.md').read_text();target=next(line for line in oldread.splitlines() if line.startswith('| 6.1 |'))
 newtarget=target.replace('| '+b.minutes(previous['seconds'])+' |','| '+b.minutes(item['seconds'])+' |');CHECK(oldread.count(target)==1 and target.split('|')[3].strip()==b.minutes(previous['seconds']),'wrong prior index duration')
 oldread=oldread.replace(target,newtarget).replace('[本次实际视频的自动转写检查]','[本句改写前的全套自动转写检查]');oldread=oldread.replace('本合集的实际整合源：'+PRIOR_SOURCE,'逐句发音修订时的整合源：'+PRIOR_SOURCE)
 text='\n## 最后一个讲清楚的地方\n\n第 6.1 课的两笔单争最后一副耳机。旧旁白的“只剩零”被两种识别器听写成了别的词；这不等于证实错音，却提示这句话不够清楚。现在直接说：“'+cfg['new']+'” 这次只重做第 6.1 课，其余 41 课的 246 份文件与上轮逐字节一致。\n\n[最终成片核验记录](https://github.com/tempforAI/ProjectArchitectureTutorial2/actions/runs/'+str(run)+')。源版本：'+src+'。机器检测不能代替真人试听。\n'
 (patch/'README.md').write_text(oldread+text,encoding='utf-8')
 CHECK({p.relative_to(patch).as_posix() for p in patch.rglob('*') if p.is_file()}==PATCH,'unexpected final publication paths')
 print(json.dumps({'final_actual_recognized':heard,'new_changed_episodes':1,'carried_files':246,'counts':counts},ensure_ascii=False))
def stage(root,patch,receipt):
 cfg,src,run,lessons,seconds,idx=config(root);CHECK(not receipt.exists() and not subprocess.run(['git','-C',str(root),'diff','--quiet','HEAD','--']).returncode,'modified source worktree')
 files={p.relative_to(patch).as_posix():p for p in patch.rglob('*') if p.is_file()};CHECK(set(files)==PATCH and not any(p.is_symlink() for p in patch.rglob('*')),'unexpected publication objects')
 check=READ(patch/'videos/index.json');CHECK(check['stock_clarity']['films_refined']==1 and check['stock_clarity']['files_copied_identically']==246 and check['machine_speech_review']['counts']['cues']==973,'unverified new index')
 rows=[];token=os.environ['PUBLIC_OBJECT_TOKEN'];initial=st.git(root,'rev-parse','HEAD^{tree}')
 remote=st.api_request(token,'GET','/git/commits/'+src);CHECK(remote['tree']['sha']==initial and [p['sha'] for p in remote['parents']]==[cfg['prior_release']],'server source tree/parent differs')
 import base64
 with tempfile.TemporaryDirectory(prefix='tutorial-single-index-') as td:
  env={**os.environ,'GIT_INDEX_FILE':str(Path(td)/'index')};st.git(root,'read-tree',src,env=env);lines=[]
  for name,p in sorted(files.items()):
   data=p.read_bytes();CHECK(0<len(data)<12000000 and (root/name).is_file(),'invalid update for existing course path')
   g=st.git(root,'hash-object','-w','--stdin',data=data);CHECK(g==st.oid(data),'bad local OID')
   old=st.git(root,'rev-parse',src+':'+name)
   if old!=g:
    blob=st.api_request(token,'POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(data).decode()});CHECK(blob['sha']==g,'GitHub blob differs')
   rows.append({'path':name,'type':'blob','mode':'100644','sha':g});lines.append('100644 '+g+'\t'+name+'\n')
  st.git(root,'update-index','--index-info',data=''.join(lines).encode(),env=env);tree=st.git(root,'write-tree',env=env)
 api=st.api_request(token,'POST','/git/trees',{'base_tree':initial,'tree':rows});CHECK(api['sha']==tree,'GitHub staged tree differs')
 obj=st.api_request(token,'POST','/git/commits',{'message':'Publish the final 42 lessons with the single measured stock explanation','tree':tree,'parents':[src]})
 val=st.api_request(token,'GET','/git/commits/'+obj['sha']);CHECK(val['tree']['sha']==tree and [x['sha'] for x in val['parents']]==[src],'unverified official candidate')
 out={'commit_sha':obj['sha'],'tree_sha':tree,'parent_sha':src,'base_tree_sha':initial,'official_run':run,'prior_release':cfg['prior_release'],'intended_release_ref':'release/spoken-v2-'+src[:10],'publication_paths':rows,'verified_media_files':252,'new_videos':1,'old_unchanged_six_file_sets':41,'refs_written':False};WRITE(receipt,out);print(json.dumps(out,ensure_ascii=False),flush=True)
def main():
 p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='op',required=True)
 q=sub.add_parser('render');q.add_argument('--model',type=Path,required=True);q.add_argument('--work',type=Path,required=True)
 q=sub.add_parser('screen');q.add_argument('--model',type=Path,required=True);q.add_argument('--prior',type=Path,required=True);q.add_argument('--reports',type=Path,required=True)
 q=sub.add_parser('stage');q.add_argument('--receipt',type=Path,required=True)
 for q in sub.choices.values():q.add_argument('--patch',type=Path,required=True)
 args=p.parse_args();root=Path.cwd()
 if args.op=='render':render(root,args.model,args.work,args.patch)
 elif args.op=='screen':screen(root,args.patch,args.model,args.prior,args.reports)
 else:stage(root,args.patch,args.receipt)
if __name__=='__main__':main()
