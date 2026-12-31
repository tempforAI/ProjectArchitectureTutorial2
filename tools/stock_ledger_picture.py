#!/usr/bin/env python3
"""6.1 picture-only ledger correction from the verified public cut.

No TTS, no WAV fabrication, no source overwrite. Preserve SRT and the original
sampling/beat metadata byte for byte. Document the per-cue visual override in
new QA independently of that metadata; copy the original AAC packets exactly.
"""
from __future__ import annotations
import argparse, copy, hashlib, math, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import draw
import check_render as qa
from caption_finish import audio_packets, decode_pcm, probe, faststart, video_raw

W,H,FPS,RATE=1280,720,24,24000
LID='ch06-01-day-one-monolith'
PRIOR_RELEASE='0e9d4ec304607f775f29da0d0e77440aa4e92c84'
PRIOR_PRODUCER='d5da0c91508582ffb28d6c04ff802f20de4c04fe'; PRIOR_RUN=53033764432
# Only the drawing interior, including selected row borders and the actual focus legend.
# Keep figure number/step, title, captions, progress, header/footer outside this rectangle.
RECT=(66,250,1210,524)
PREIMAGE={
 '.mp4':(2140967,'c85154333463192e7a98fb6fdc3517e68768188b004cd12094d2eb603ecf8729'),
 '.srt':(2184,'43150f65f30df9b92c086b625b31ce46c6d4c031c95e6c761801fe654b29bf0b'),
 '.timing.json':(8820,'bad874eb7974cc3ab1019d3b0e04422acab00cfe6d8063e88bae682aeaa44643'),
 '.qa.json':(14558,'136188e65c17a28ca72e66e69780d6098baa6427612b9cea101c9328e20521aa'),
 '.contact.png':(225592,'3f3712415c8537c5b4c873a3347b7758f13d36df72cbe94589a5ca4bffd334fd'),
 '-poster.png':(63077,'828aca0ff93f9a5c07e83eab1b1bd2fb5c729f6dc0e943a350f3a467ebdabfe3'),
}
EXPECTED_FILES={LID+suffix:{'bytes':size,'sha256':sha} for suffix,(size,sha) in PREIMAGE.items()}
CAPTIONS={14:'第一单扣掉最后一副，第二单来时，库存为零，不能再卖。',
 15:'扣成的那笔，还要写一张待支付订单。',16:'这两条记录一起生效。',
 17:'如果订单没写成，库存也不扣，这叫一笔事务。'}
# Indices for scene/beat in source are zero-based; cue numbers in QA are one-based.
OVERRIDES=[{'cue':15,'scene':2,'beat':1,'focus':2,'focus_label':'待支付订单','transfer':None,'static_no_token':True},
 {'cue':16,'scene':2,'beat':2,'focus':2,'focus_label':'待支付订单','transfer':None,'static_no_token':True},
 {'cue':17,'scene':2,'beat':2,'focus':2,'focus_label':'待支付订单','transfer':None,'static_no_token':True}]
WAV_ONLY={'timing_covers_entire_wav','source_pcm_format','source_pcm_sample_count','source_audio_is_finite_and_non_silent',
          'source_audio_not_obviously_clipped','every_utterance_has_audio','explicit_sentence_gaps_are_silent'}

def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def file_record(path):return {'bytes':path.stat().st_size,'sha256':qa.sha256(path)}
def read(path):
    require(path.is_file() and not path.is_symlink(),'not a regular input: '+str(path))
    return json.loads(path.read_text(encoding='utf-8'))
def write(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def check_input(before,lesson,expected_files):
    require(lesson['id']==LID and len(lesson['scenes'])==4,'wrong lesson/scene population')
    files=set(EXPECTED_FILES); require(set(p.name for p in before.iterdir())==files,'exact six original files required')
    if expected_files is not None:require(expected_files==EXPECTED_FILES,'upstream public index does not match pinned input identity')
    for name,want in EXPECTED_FILES.items():
        p=before/name;require(p.is_file() and not p.is_symlink() and file_record(p)==want,'upstream file differs: '+name)
    tm=read(before/(LID+'.timing.json'));old=read(before/(LID+'.qa.json'));ss=qa.read_srt(before/(LID+'.srt'))
    require(old['id']==LID and old['passed'] is True and all(old['checks'].values()) and old['checks']['completed_all_measurements'] and WAV_ONLY<=set(old['checks']),'original QA incomplete')
    require(old['stock_clarity']['actual_producer_source']==PRIOR_PRODUCER and old['stock_clarity']['actual_producer_run']==PRIOR_RUN and old['stock_clarity']['changed_utterance']==14 and old['stock_clarity']['human_listened'] is False,'wrong stock producer')
    require(all(old['inputs'][key]['sha256']==EXPECTED_FILES[LID+ext]['sha256'] for key,ext in [('video','.mp4'),('srt','.srt'),('timing','.timing.json')]),'original QA media identity mismatch')
    require(old['contact_sheet']['sha256']==EXPECTED_FILES[LID+'.contact.png']['sha256'],'original contact identity mismatch')
    require(tm['id']==LID and tm['sample_rate']==RATE and tm['speaker']==14 and len(tm['lines'])==len(ss)==23 and set(c['scene'] for c in tm['lines'])==set(range(4)),'wrong original caption clock')
    # Independent reconciliation of frozen narration and original sampled timing.
    split=lambda x:re.findall(r'[^。！？；!?;\n]+[。！？；!?;]*',x.strip())
    expected=[]
    for si,sc in enumerate(lesson['scenes']):
        for bi,b in enumerate(sc['beats']):
            captions=split(b['say']);spoken=split(b.get('speech',b['say']))
            require(len(captions)==len(spoken),'ambiguous source sentence preimage')
            expected.extend((si,bi,c) for c in captions)
    require(len(expected)==23,'source cue count differs')
    last=0;errors=[]
    for c,s,(si,bi,caption) in zip(tm['lines'],ss,expected):
        require((c['scene'],c['beat'],c['caption'])==(si,bi,caption) and c['caption']==s['caption'],'lesson/SRT preimage mismatch')
        q0,q1,q2=(c[k] for k in ('start_sample','end_sample','next_sample'))
        require(all(type(x) is int for x in (q0,q1,q2)) and last==q0<q1<=q2<=tm['total_samples'],'noncontiguous original clock')
        errors.extend([abs(s['start_ms']-1000*q0/RATE),abs(s['end_ms']-1000*q1/RATE)]);last=q2
    require(last==tm['total_samples'] and max(errors)<=1.1,'original sampling/SRT disagreement')
    sc=lesson['scenes'][2];require(sc['kind']=='ledger' and not sc.get('route_map') and [i['label'] for i in sc['items']]==['先到的订单','后到的订单','待支付订单'] and [i['detail'] for i in sc['items']]==['库存够，才扣一副','剩零，不再扣','和扣库存一起提交'],'wrong ledger rows')
    require(sc['beats'][1]['focus']==1 and sc['beats'][2]['focus']==2 and (sc['beats'][2].get('from'),sc['beats'][2].get('to'),sc['beats'][2].get('payload'))==(0,2,'一起提交'),'wrong original ledger visual beats')
    for i,cap in CAPTIONS.items():require(tm['lines'][i-1]['caption']==cap and tm['lines'][i-1]['scene']==2,'wrong reviewed cue '+str(i))
    require([(tm['lines'][i-1]['beat'],tm['lines'][i-1]['focus']) for i in (14,15,16,17)]==[(1,1),(1,1),(2,2),(2,2)],'old ledger metadata differs')
    require(tm['lines'][15].get('transfer')==[0,2],'original transfer not present')
    return tm,old,max(errors)

def windows(timing):
    result=[]
    for rule in OVERRIDES:
        c=timing['lines'][rule['cue']-1];begin=(c['start_sample']*FPS+RATE-1)//RATE;end=(c['next_sample']*FPS+RATE-1)//RATE
        require(begin<end and (c['scene'],c['beat'])==(rule['scene'],rule['beat']),'bad target cue window')
        result.append({**rule,'caption':c['caption'],'first_frame':begin,'last_frame_inclusive':end-1,
            'start_sample':c['start_sample'],'end_sample':c['end_sample'],'next_sample':c['next_sample']})
    require(result[0]['first_frame']>(timing['lines'][13]['start_sample']*FPS+RATE-1)//RATE and all(a['last_frame_inclusive']+1==b['first_frame'] for a,b in zip(result,result[1:])),'targeting not contiguous or touches cue14')
    return result

def picture_patch(lesson,w):
    altered=copy.deepcopy(lesson);b=altered['scenes'][w['scene']]['beats'][w['beat']];b['focus']=w['focus']
    # Base draw.make_plate is static: omit from/to/payload explicitly, never animate the rejected row.
    for k in ('from','to','payload'):b.pop(k,None)
    require(altered['scenes'][w['scene']]['items'][w['focus']]['label']==w['focus_label'],'bad new focus legend')
    img,_=draw.make_plate(altered,w['scene'],w['beat'],w['caption']);x0,y0,x1,y1=RECT;ww,hh=x1-x0,y1-y0
    p=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{ww}x{hh}','-i','pipe:0','-frames:v','1','-threads','1','-pix_fmt','yuv420p','-f','rawvideo','pipe:1'],input=img.crop(RECT).tobytes())
    require(len(p)==ww*hh*3//2,'unexpected patch raster size')
    return np.frombuffer(p,dtype=np.uint8)

def paste_picture(frame,patch):
    # Native planar YUV420 patch, even crop coordinates to preserve chroma sampling.
    x0,y0,x1,y1=RECT;ww,hh=x1-x0,y1-y0;a=np.frombuffer(frame,dtype=np.uint8).copy();a[:W*H].reshape(H,W)[y0:y1,x0:x1]=patch[:ww*hh].reshape(hh,ww)
    for i in range(2):
        dst=W*H+i*W*H//4;src=ww*hh+i*ww*hh//4
        a[dst:dst+W*H//4].reshape(H//2,W//2)[y0//2:y1//2,x0//2:x1//2]=patch[src:src+ww*hh//4].reshape(hh//2,ww//2)
    return a.tobytes()

def selected(frame,ws):return next((i for i,w in enumerate(ws) if w['first_frame']<=frame<=w['last_frame_inclusive']),None)
def frame_errors(a,b,inside=False):
    # Aggregate Y/U/V differences, restricted to specified crop or its complement if requested.
    x=np.frombuffer(a,dtype=np.uint8);y=np.frombuffer(b,dtype=np.uint8);d=x.astype(np.int16)-y.astype(np.int16)
    absolute=np.abs(d);squared=np.square(d,dtype=np.int32);ta=int(absolute.sum(dtype=np.int64));ts=int(squared.sum(dtype=np.int64));tn=d.size
    if not inside:return ta,ts,tn,0,0,0
    x0,y0,x1,y1=RECT;ia=ii=nn=0
    for offset,w,h,scale in ((0,W,H,1),(W*H,W//2,H//2,2),(W*H+W*H//4,W//2,H//2,2)):
        sl=(slice(y0//scale,y1//scale),slice(x0//scale,x1//scale));ab=absolute[offset:offset+w*h].reshape(h,w)[sl];sq=squared[offset:offset+w*h].reshape(h,w)[sl]
        ia+=int(ab.sum(dtype=np.int64));ii+=int(sq.sum(dtype=np.int64));nn+=ab.size
    return ta-ia,ts-ii,tn-nn,ia,ii,nn

def psnr(sq,n):return 99.0 if sq==0 else 10*math.log10(255**2*n/sq)
def compare_decodes(before,after,tm,ws,patches,prehash):
    size=W*H*3//2;out_abs=out_sq=out_n=0;worst_psnr=99.;worst_mae=0.;counts=0;stats={};actual=hashlib.sha256();pre=hashlib.sha256()
    with video_raw(before) as old,video_raw(after) as new:
        while True:
            o=old.stdout.read(size);n=new.stdout.read(size)
            if not o and not n:break
            require(len(o)==len(n)==size,'incomplete decoded frame pair')
            which=selected(counts,ws);ex=o if which is None else paste_picture(o,patches[which]);pre.update(ex);actual.update(n)
            ab,sq,pop,_,_,_=frame_errors(o,n,which is not None);out_abs+=ab;out_sq+=sq;out_n+=pop;worst_psnr=min(worst_psnr,psnr(sq,pop));worst_mae=max(worst_mae,ab/pop)
            if which is not None:
                cue=ws[which]['cue'];r=stats.setdefault(cue,{'frames':0,'samples':0,'new_crop_sse':0,'old_crop_sse':0})
                *_,s_new,p_new=frame_errors(ex,n,True);*_,s_old,p_old=frame_errors(ex,o,True);require(p_new==p_old,'patch area count mismatch')
                r['frames']+=1;r['samples']+=p_new;r['new_crop_sse']+=s_new;r['old_crop_sse']+=s_old
            counts+=1
        require(old.wait()==new.wait()==0,'actual complete frame scan decode failure')
    require(pre.hexdigest()==prehash and counts==math.ceil(tm['total_samples']*FPS/RATE),'decoded frame count or expected source projection differs')
    metrics={'frames':counts,'actual_new_decoded_yuv_sha256':actual.hexdigest(),'independent_pre_encode_sha256':pre.hexdigest(),
        'non_target_codec_error':{'mean_absolute_error':out_abs/out_n,'psnr_db':psnr(out_sq,out_n),'worst_frame_mae':worst_mae,'worst_frame_psnr_db':worst_psnr},'target_crop_raster_error':stats}
    require(metrics['non_target_codec_error']['psnr_db']>=40 and worst_psnr>=32 and out_abs/out_n<=2 and worst_mae<=4,'unexpected codec damage outside intended picture rectangle')
    require(set(stats)=={15,16,17},'missing actual patch interval')
    # Cue15 was wrong-focused. Cue16 carried an unwanted overlay. Cue17 already had a static ledger.
    # Compare raster fidelity to the explicit native target, not as a statement of human comprehension.
    for cue,r in stats.items():
        r['new_crop_psnr_db']=psnr(r['new_crop_sse'],r['samples']);r['old_crop_psnr_db']=psnr(r['old_crop_sse'],r['samples'])
        require(r['new_crop_psnr_db']>=30,'encoded target crop differs excessively from its native target')
        if cue==15:require(r['new_crop_sse']<r['old_crop_sse'],'new focus raster is not closer than previous erroneous focus')
    return metrics

def encode(before,after,tm,lesson):
    size=W*H*3//2;ws=windows(tm);patches=[picture_patch(lesson,w) for w in ws];count=updated=0;oldh=hashlib.sha256();preh=hashlib.sha256()
    command=['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pixel_format','yuv420p','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-i',str(before),'-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast','-crf','12','-profile:v','high','-level:v','4.0','-threads','2','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(after)]
    with video_raw(before) as dec, subprocess.Popen(command,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as enc:
        try:
            for frame in iter(lambda:dec.stdout.read(size),b''):
                require(len(frame)==size,'partial original decoded frame');oldh.update(frame);which=selected(count,ws);value=frame
                if which is not None:value=paste_picture(frame,patches[which]);updated+=1
                preh.update(value);enc.stdin.write(value);count+=1
        finally:enc.stdin.close()
        err=enc.stderr.read().decode('utf-8',errors='replace');require(dec.wait()==enc.wait()==0,'picture encode failure: '+err[-400:])
    require(count==math.ceil(tm['total_samples']*FPS/RATE) and updated==sum(w['last_frame_inclusive']-w['first_frame']+1 for w in ws),'patched frame coverage mismatch')
    require(after.is_file() and after.stat().st_size<95000000,'new film exceeds delivery bound')
    measure=compare_decodes(before,after,tm,ws,patches,preh.hexdigest())
    return {'rect_luma_xyxy_exclusive':list(RECT),'frame_windows':ws,'patched_frames':updated,'frames':count,
        'old_decoded_yuv_sha256':oldh.hexdigest(),'expected_pre_encode_yuv_sha256':preh.hexdigest(),
        'pre_encode_changes_restricted_to_three_cue_picture_rectangles':True,'lossy_video_reencode':True,'faststart_atoms':faststart(after),**measure}

def contact_measure(video,tm,out):
    times={};duration=tm['total_samples']/RATE
    for c in tm['lines']:times.setdefault(c['scene'],(c['start_sample']+c['end_sample'])/(2*RATE))
    selected_times=[(k+1,(tm['lines'][k]['start_sample']+tm['lines'][k]['end_sample'])/(2*RATE)) for k in (8,12,13,14,15,16,17,19,22)]
    seconds=sorted(set(round(min(duration-.08,s),4) for s in list(times.values())+[s for n,s in selected_times]))
    images=[];rows=[]
    for t in seconds:
        data=qa.command(['ffmpeg','-nostdin','-v','error','-ss',str(t),'-i',str(video),'-map','0:v:0','-frames:v','1','-vf','scale=384:216','-f','rawvideo','-pix_fmt','rgb24','pipe:1']);require(len(data)==384*216*3,'incorrect actual still dimensions');im=Image.frombytes('RGB',(384,216),data);lum=np.asarray(im.convert('L'));images.append(im);rows.append({'time_seconds':t,'rgb_sha256':digest(data),'mean_luma':float(lum.mean()),'luma_std':float(lum.std())})
    require(all(2<r['mean_luma']<253 and r['luma_std']>3 for r in rows) and len({r['rgb_sha256'] for r in rows})>=2,'blank/unvarying encoded actual samples')
    sheet=Image.new('RGB',(1152,240*math.ceil(len(images)/3)),'#F8F5EC');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('DejaVuSans.ttf',13)
    for i,(im,r) in enumerate(zip(images,rows)):
        x,y=i%3*384,i//3*240;sheet.paste(im,(x,y));d.text((x+8,y+219),f'decoded {r["time_seconds"]:.2f}s',font=font,fill='#172E34')
    sheet.save(out)
    return {'method':'Actual decoded patched video; includes cue 13–18 and all four scenes','samples':rows,'distinct_rgb_samples':len({r['rgb_sha256'] for r in rows}),'limitations':'Measured encoded samples; the native target and actual cue semantics still require a visual inspection.'}

def report(before,after,tm,old,timing_error,patch):
    video=after/(LID+'.mp4');p0,p1=probe(before/(LID+'.mp4')),probe(video);v=next(s for s in p1['streams'] if s['codec_type']=='video');a=next(s for s in p1['streams'] if s['codec_type']=='audio')
    require(len(p1['streams'])==2 and v['codec_name']=='h264' and v['width']==W and v['height']==H and v['pix_fmt']=='yuv420p' and v['profile']=='High' and int(v['level'])<=40 and qa.fraction(v['avg_frame_rate'])==FPS and a['codec_name']=='aac' and int(a['sample_rate'])==48000 and a['channels']==1,'final codec/profile mismatch')
    pk0,hash0=audio_packets(before/(LID+'.mp4'));pk1,hash1=audio_packets(video);require(pk0==pk1 and hash0==hash1,'AAC packet bytes or timestamps changed')
    pcm0=decode_pcm(before/(LID+'.mp4'));pcm1=decode_pcm(video);require(pcm0==pcm1,'decoded original audio PCM differs');aud=qa.measure_audio(np.frombuffer(pcm1,dtype='<f4'))
    duration=tm['total_samples']/RATE;orig=float(old['media']['original_seconds']);dur={k:float(x['duration']) for k,x in [('format',p1['format']),('video',v),('audio',a)]}
    require(all(abs(x-duration)<=.12 for x in dur.values()) and dur['format']/orig<=1.05 and abs(len(pcm1)/4/48000-duration)<=.12 and aud['finite'] and aud['rms_dbfs']>-45 and aud['near_full_scale_fraction']<.001,'actual duration/audio verification failed')
    for n,want in EXPECTED_FILES.items():require(file_record(before/n)==want,'upstream input changed during work: '+n)
    stable={LID+s:EXPECTED_FILES[LID+s] for s in ('.srt','.timing.json','-poster.png')};require(all(file_record(after/n)==want for n,want in stable.items()),'immutable subtitle/clock/poster changed')
    contact=after/(LID+'.contact.png');visual=contact_measure(video,tm,contact)
    # Only measurements actually performed here. Original source-WAV checks are inherited separately.
    names=['original_six_inputs_exact','correct_lesson_and_caption_preimage','original_timing_clock_monotonic_and_complete',
      'srt_cue_count','srt_text_and_sample_bounds_exact','original_srt_bytes_unchanged','original_timing_bytes_unchanged',
      'unaffected_scene_two_poster_unchanged','targeted_cue_windows_exact','only_intended_picture_rectangle_updated_preencode',
      'native_ledger_focus_2_static_target_defined','complete_media_decode','actual_decoded_frame_count_matches_clock','actual_target_raster_fidelity_checked',
      'outside_target_lossy_codec_error_bounded','video_format','high_profile_level_4_and_faststart','exactly_one_video_and_one_audio_stream','audio_format',
      'container_and_stream_durations_match_source','not_longer_than_105_percent_of_original','all_original_aac_packets_exact',
      'full_decoded_pcm_exact','decoded_audio_is_finite_and_non_silent','decoded_audio_not_obviously_clipped','decoded_audio_duration_matches',
      'actual_sample_sizes_and_nonblank_checked','actual_decoded_picture_changes','original_input_hashes_unchanged','completed_all_measurements']
    result=copy.deepcopy(old)
    result['checks']={n:True for n in names};result['passed']=True
    result['inputs']={k:{'name':(after/(LID+s)).name,**file_record(after/(LID+s))} for k,s in [('video','.mp4'),('srt','.srt'),('timing','.timing.json')]}
    result['inputs']['wav']={**old['inputs']['wav'],'measurement_origin':'original synthesized WAV measurement inherited; no WAV present in picture-only repair'}
    result['inherited_original_qa']={'sha256':EXPECTED_FILES[LID+'.qa.json']['sha256'],'prior_release':PRIOR_RELEASE,'original_qa_source':PRIOR_PRODUCER,'original_qa_run':PRIOR_RUN,
         'wav_only_checks':{k:{'passed':old['checks'][k],'measurement_origin':'original QA only; not rerun'} for k in sorted(WAV_ONLY)},
         'source_audio':old['source_audio'],'utterance_measurements':old['utterance_measurements'],'pronunciation_revision':old['pronunciation_revision']}
    result['subtitles']={'cues':len(tm['lines']),'max_boundary_delta_ms':timing_error}
    result['media']={'container':p1['format']['format_name'],'video_codec':'h264','width':W,'height':H,'pixel_format':'yuv420p','video_profile':v['profile'],'video_level':v['level'],'fps':FPS,'audio_codec':'aac','audio_rate':'48000','audio_channels':1,'durations_seconds':dur,'original_seconds':orig,'duration_ratio':dur['format']/orig,'allowed_clock_tolerance_seconds':.12}
    result['decode']={'frames':patch['frames'],'finished':True};result['decoded_audio']=aud;result['visual_samples']=visual;result['contact_sheet']={'name':contact.name,'sha256':qa.sha256(contact)}
    result['warnings']=old.get('warnings',[])+[{'kind':'localized_ledger_picture_only','note':'No narration synthesis; AAC packet stream copied exactly. H.264 recompression is lossy; measured outside-region error is not claimed zero. Original timing/transfer metadata retained as historical synthesis metadata; effective visual focus/animation override is below.'}]
    result['unverified']=old.get('unverified',[])+['Original synthesized WAV checks are inherited by original QA hash, not measured again.','No human listening or every-frame visual opinion is claimed.']
    result['ledger_picture_only']={**patch,'upstream_release':PRIOR_RELEASE,'upstream_producer':PRIOR_PRODUCER,'upstream_producer_run':PRIOR_RUN,'upstream_files':EXPECTED_FILES,
        'original_timing_and_srt_bytes_preserved':True,'historical_timing_visual_metadata_not_rewritten':True,'effective_visual_overrides':OVERRIDES,
        'actual_poster_unchanged_from_unaffected_scene':True,'audio_packet_count':len(pk1),'audio_packet_signature_sha256':hash1,
        'decoded_audio_f32le_sha256':digest(pcm1),'decoded_audio_f32le_bytes':len(pcm1),'packet_copy_verified':True,'full_pcm_copy_verified':True,
        'source_WAV_checks_inherited_not_remeasured':True,'human_listened':False,
        'visual_logic':'Cue 15 highlights pending order; 16 and 17 remain on pending order without any token crossing the failed second-order row. Cue 14, non-target frames, captions, and sample clock are unmodified before lossy encoding.'}
    return result

def repair(before:Path,after:Path,lesson:dict,expected_files:dict|None=None):
    before=Path(before).resolve(strict=True);after=Path(after);require(not after.exists(),'destination must be fresh');tm,old,err=check_input(before,lesson,expected_files)
    after.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='stock-ledger-only-',dir=after.parent) as temp:
        ready=Path(temp)/'ready';ready.mkdir()
        for suffix in ('.srt','.timing.json','-poster.png'):shutil.copyfile(before/(LID+suffix),ready/(LID+suffix))
        patch=encode(before/(LID+'.mp4'),ready/(LID+'.mp4'),tm,lesson)
        measured=report(before,ready,tm,old,err,patch);write(ready/(LID+'.qa.json'),measured)
        require(set(p.name for p in ready.iterdir())==set(EXPECTED_FILES),'new output inventory mismatch');os.replace(ready,after)
    return measured

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('--lessons',type=Path,required=True)
    a=p.parse_args();lesson=next(x for x in read(a.lessons) if x['id']==LID);r=repair(a.before,a.after,lesson)
    b=r['ledger_picture_only'];print(json.dumps({'id':LID,'new_checks':len(r['checks']),'original_wav_checks_inherited':len(WAV_ONLY),'passed':r['passed'],'frames':r['decode']['frames'],'patched_frames':b['patched_frames'],'aac_packets':b['audio_packet_count'],'packet_copy_verified':b['packet_copy_verified'],'full_pcm_copy_verified':b['full_pcm_copy_verified'],'non_target_codec_error':b['non_target_codec_error'],'effective_visual_overrides':b['effective_visual_overrides'],'human_listened':False},ensure_ascii=False))
if __name__=='__main__':main()
