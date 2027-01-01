"""Opt-in semantic diagrams for audited scenes. The base renderer is frozen.
Only route_map-bearing scenes are repainted. Each edge describes a real transfer;
unrelated options, isolated replicas and fields never acquire implied arrows.
"""
from __future__ import annotations
import bisect,json,math,os,subprocess
from pathlib import Path
from PIL import Image,ImageDraw
import draw as b

TITLES={'parallel':'并排看，不是先后顺序','directed':'只画真正的交接','fork':'从一处分别送出','choice':'按条件选一条路','chain':'沿同一件事走一遍','fan_in':'不同入口，汇到一处','separate':'分开看这几件事','directory':'登记、取名单、直连','partition':'网络隔开，两边各自判断','span':'总时间里，哪一段最长？','fields':'同一个编号，拆开读','shared_source':'同一条消息，各取一份','cache_aside':'先查哪里，从哪里回来'}
def polylen(pts):return sum(math.dist(a,c) for a,c in zip(pts,pts[1:]))
def point(pts,t):
    dist=polylen(pts)*max(0,min(1,t))
    for a,c in zip(pts,pts[1:]):
        L=math.dist(a,c)
        if L and dist<=L:return a[0]+(c[0]-a[0])*dist/L,a[1]+(c[1]-a[1])*dist/L
        dist-=L
    return pts[-1]
def geometry(scene):
    m=scene['route_map'];mode=m['mode'];n=len(scene['items']);order=m.get('order',list(range(n)))
    byrow=lambda y,left=92,right=1188:[(left+(i+.5)*(right-left)/n,y) for i in range(n)]
    if mode in ('fork','choice') and n==3:cent=[(295,369),(920,301),(920,425)];sizes=[(285,106),(388,99),(388,99)]
    elif mode=='fork' and n==4:cent=[(200,366),(555,366),(992,301),(992,427)];sizes=[(224,106),(236,106),(324,98),(324,98)]
    elif mode=='fan_in' and n==3:cent=[(310,301),(310,426),(952,365)];sizes=[(340,98),(340,98),(300,110)]
    elif mode in ('directory','cache_aside') and n==3:cent=[(300,418),(650,300),(1016,418)];sizes=[(289,88),(290,84),(289,88)]
    elif mode=='partition' and n==3:cent=[(326,337),(953,337),(640,442)];sizes=[(360,108),(360,108),(900,56)]
    elif mode=='shared_source':cent=byrow(426);sizes=[(min(304,1040/n-18),84)]*n
    elif mode=='span':cent=[(171,308),(171,368),(171,429)];sizes=[(0,0)]*n
    else:
        pts=byrow(365);cent=[None]*n
        for k,i in enumerate(order):cent[i]=pts[k]
        sizes=[(min(334,1096/n-32),130)]*n
    return cent,sizes
def border(a,c,size):
    dx,dy=c[0]-a[0],c[1]-a[1];w,h=size
    r=min(w/2/max(1e-6,abs(dx)),h/2/max(1e-6,abs(dy)))
    return a[0]+r*dx,a[1]+r*dy
def edgepoints(scene,cent,sizes,i,j):
    a,c=cent[i],cent[j];m=scene['route_map'];mode=m['mode']
    # Forks and fan-in have independent lanes; outgoing lines never visit a sibling.
    if abs(a[0]-c[0])<1:return [border(a,c,sizes[i]),border(c,a,sizes[j])]
    if mode in ('fork','choice','fan_in') and abs(a[1]-c[1])>15:
        f=1 if c[0]>a[0] else -1
        start=(a[0]+f*sizes[i][0]/2,a[1]);end=(c[0]-f*sizes[j][0]/2,c[1]);mx=(start[0]+end[0])*.5
        return [start,(mx,start[1]),(mx,end[1]),end]
    if abs(a[1]-c[1])<5 and any(min(a[0],c[0])+1<x<max(a[0],c[0])-1 and abs(y-a[1])<20 for k,(x,y) in enumerate(cent) if k not in (i,j)):
        lane=261
        return [(a[0],a[1]-sizes[i][1]/2),(a[0],lane),(c[0],lane),(c[0],c[1]-sizes[j][1]/2)]
    return [border(a,c,sizes[i]),border(c,a,sizes[j])]
def static_arrow(d,pts,col,active=False):
    b.line(d,pts,col,4 if active else 3)
    if len(pts)>1:
        u,v=pts[-1];pre=next((p for p in reversed(pts[:-1]) if math.dist(p,(u,v))>0.1),None)
        if pre:
            th=math.atan2(v-pre[1],u-pre[0]);k=13 if active else 10
            d.polygon([(u,v),(u-k*math.cos(th-.50),v-k*math.sin(th-.50)),(u-k*math.cos(th+.50),v-k*math.sin(th+.50))],fill=col)
def labelcard(d,pt,size,it,index,active,col,pale,compact=False):
    x,y=pt;w,h=size;xl=x-w/2;xr=x+w/2;top=y-h/2
    b.rounded(d,(xl,top,xr,y+h/2),pale if active else b.PANEL,col if active else b.LINE,13,3 if active else 2)
    if h<=64:
        b.fit(d,(xl+22,y),it['label'],23,w*.26,b.INK,True);b.fit(d,(xl+w*.28,y),it['detail'],23,w*.66,col if active else b.MUTED);return
    b.rounded(d,(xl+12,top+10,xl+45,top+32),col if active else b.LIGHT,None,5)
    b.txt(d,(xl+28,top+21),f'{index+1:02}',13,b.PANEL if active else b.MUTED,True,'mm',True)
    if w>=210:b.icon(d,xr-24,top+20,it['label'],col if active else b.MUTED,.47)
    b.fit(d,(x,y-(10 if h>95 else 9)),it['label'],28 if w>=255 else 24,w-38,b.INK,True,'mm')
    b.fit(d,(x,y+(22 if h>95 else 19)),it['detail'],22 if w>=275 else 18,w-25,col if active else b.MUTED,False,'mm')
def effective(scene,beat,caption):
    m=scene['route_map']
    matches=[a for a in m.get('cue_actions',[]) if a['beat']==beat and a['expect']==caption]
    if len(matches)>1:raise ValueError('ambiguous cue action')
    if matches:return matches[0]['focus'],matches[0]['paths'],True
    # Expanded narration contains setup and rationale around the original motion.
    # A subtitle without a visual anchor keeps the last reached focus (if any),
    # but must not imply another transfer or replay the earlier movement.
    actions=[a for a in m.get('cue_actions',[]) if a['beat']==beat]
    if actions:
        text=scene['beats'][beat]['say'];pos=text.find(caption)
        if pos<0:raise ValueError('caption not present in expanded illustrated beat')
        prior=[(text.index(a['expect']),a) for a in actions if a['expect'] in text and text.index(a['expect'])<pos]
        return (max(prior,key=lambda v:v[0])[1]['focus'] if prior else scene['beats'][beat]['focus']),[],False
    return scene['beats'][beat]['focus'],m['paths'][beat],False

def plaque(scene,beat,lesson,paths):
    m=scene['route_map'];mode=m['mode'];ac,pale=b.colorpair(lesson);n=len(scene['items'])
    centers,sizes=geometry(scene);ed=set(tuple(q) for q in m['edges'])
    moving=[(i,j) for p in paths for i,j in zip(p,p[1:])]
    # Suppress the opposite static head while a reply is travelling.
    still=sorted(e for e in ed if e not in moving and (e[1],e[0]) not in moving)
    return centers,sizes,still,moving
def plate(lesson,si,bi,caption):
    img,original_centers=b.make_plate(lesson,si,bi,caption);scene=lesson['scenes'][si]
    if 'route_map' not in scene:return img,original_centers,None
    m=scene['route_map'];mode=m['mode'];focus,paths,action=effective(scene,bi,caption);d=ImageDraw.Draw(img);ac,pale=b.colorpair(lesson)
    if mode=='forms':
        if lesson['id']!='ch02-05-soa-esb' or si!=1 or len(scene.get('forms',[]))!=2:raise ValueError('unknown form comparison')
        widths=[775,323] if focus==0 else [323,775];starts=[80,80+widths[0]+23];y=255;bottom=489
        for i,doc in enumerate(scene['forms']):
            active=i==focus;x,w=starts[i],widths[i]
            b.rounded(d,(x,y,x+w,bottom),pale if active else b.PANEL,ac if active else b.LINE,17,3 if active else 1)
            b.fit(d,(x+21,y+28),doc['name'],28 if active else 22,w-42,b.INK,True)
            b.line(d,[(x+20,y+56),(x+w-20,y+56)],ac if active else b.LINE,1)
            if active:
                spacing=min(37,int(120/max(1,len(doc['rows'])-1)))
                for k,word in enumerate(doc['rows']):
                    emphasis=k in doc.get('emphasis',[]);cy=y+81+k*spacing
                    sz=b.fit(d,(x+24,cy),word,33,w-48,ac if emphasis else b.INK,emphasis)
                    bbox=d.textbbox((x+24,cy),word,font=b.font(sz,emphasis),anchor='lm')
                    if bbox[3]>bottom-8 or bbox[1]<y+58:raise ValueError('printed rows crowd the form border')
            else:
                b.icon(d,x+w/2,y+108,'订单小票' if i==0 else '消息信封',b.MUTED,1.15)
                b.fit(d,(x+w/2,y+171),scene['items'][i]['detail'],22,w-26,b.MUTED,False,'mm')
        return img,original_centers,([],[],False)
    centers,sizes,still,moving=plaque(scene,bi,lesson,paths)
    d.rectangle((45,82,1229,128),fill=b.PAPER);b.txt(d,(48,104),f'{si+1:02} / {len(lesson["scenes"]):02}    '+TITLES[mode],17,ac,True)
    b.rounded(d,(44,200,1236,526),'#FAFAF2',b.LINE,19,1)
    for y in range(220,520,22):
        for x in range(65,1225,22):d.point((x,y),fill='#D6DDD1')
    b.txt(d,(71,225),'FIG. '+b.ident(lesson['id'])+f' / {si+1:02}',13,b.MUTED,True,latin=True)
    b.txt(d,(1205,225),f'第 {bi+1} 步 · 共 {len(scene["beats"])} 步',15,b.MUTED,False,'rm')
    for i,j in still:static_arrow(d,edgepoints(scene,centers,sizes,i,j),'#9BACA5')
    for i,j in moving:static_arrow(d,edgepoints(scene,centers,sizes,i,j),ac,True)
    if mode=='partition':
        b.dashline(d,(640,278),(640,396),b.RUST,3,7);b.fit(d,(640,261),'网络中断',18,150,b.RUST,True,'mm')
    if mode=='shared_source':
        top=(640,292);b.rounded(d,(480,265,800,319),pale,ac,12,2);b.fit(d,top,m.get('origin','同一条已支付消息'),25,300,ac,True,'mm')
        for k in sorted(range(len(centers)),key=lambda k:k==focus):
            x,y=centers[k];end=(x,y-sizes[k][1]/2);pt=[(640,320),(640,350),(x,350),end]
            static_arrow(d,pt,ac if k==focus else '#94AAA3',k==focus)
    if mode in ('directory','cache_aside'):
        names={(0,1):'登记地址',(1,2):'返回名单',(2,0):'业务直连'} if mode=='directory' else {(0,1):'先读副本',(0,2):'未命中再查库',(1,0):'命中即返回',(2,0):'新资料返回',(2,1):('旧副本失效' if bi==2 else '回填副本')}
        for (a,c),label in names.items():
            if (a,c) not in still and (a,c) not in moving:continue
            x,y=point(edgepoints(scene,centers,sizes,a,c),.5)
            if abs(centers[a][1]-centers[c][1])<5:y+=(-18 if a<c else 18)
            else:y-=13
            w=round(d.textlength(label,b.font(17,True)))+15
            b.rounded(d,(x-w/2,y-12,x+w/2,y+12),'#FAFAF2',None,6)
            b.txt(d,(x,y),label,17,ac if (a,c) in moving else b.MUTED,True,'mm')
    if mode=='fields':
        b.rounded(d,(83,263,1197,455),None,b.MUTED,18,2);b.fit(d,(105,283),'一张号码牌 · 三个字段合起来是一个编号',18,1030,b.MUTED,True)
    if mode=='span':
        val=m['values'];frac=val[1]/val[0]
        for i,it in enumerate(scene['items']):
            x,y=centers[i];b.fit(d,(x-67,y),it['label'],23,178,b.INK,True)
            if i<2:
                b.rounded(d,(305,y-14,870,y+14),b.LIGHT,None,7)
                b.rounded(d,(305,y-14,305+565*(1 if i==0 else frac),y+14),ac if i==focus else '#8BA99C',None,7)
            b.fit(d,(902,y),it['detail'],23,265,b.INK,False)
    else:
        for i,it in enumerate(scene['items']):labelcard(d,centers[i],sizes[i],it,i,i==focus,ac,pale)
    b.txt(d,(70,505),'正在讲：'+scene['items'][focus]['label'],15,ac,True)
    note={'cache_aside':'图示应用的读写；缓存不会自己查数据库','directory':'注册中心给地址，不转发业务请求'}.get(mode)
    if note:b.fit(d,(1204,505),note,17,660,b.MUTED,True,'rm')
    elif scene.get('terms'):b.fit(d,(1204,505),'图中术语：'+' · '.join(scene['terms']),15,510,b.MUTED,False,'rm')
    return img,centers,(sizes,paths,action)
def token(d,pt,ac,label):
    x,y=pt
    if label:
        width=round(d.textlength(label,b.font(17,True)))+23;b.rounded(d,(x-width/2,y-16,x+width/2,y+16),ac,None,9);b.txt(d,(x,y),label,17,b.PANEL,True,'mm')
    else:
        d.ellipse((x-10,y-10,x+10,y+10),fill=b.PANEL,outline=ac,width=2);d.ellipse((x-4,y-4,x+4,y+4),fill=ac)
def animate(d,scene,bi,cent,sizes,paths,progress,ac):
    if not 0<progress<1:return
    if scene['route_map']['mode']=='shared_source' and bi==0:
        for k,(x,y) in enumerate(cent):
            points=[(640,320),(640,350),(x,350),(x,y-sizes[k][1]/2)]
            token(d,point(points,progress*progress*(3-2*progress)),ac,'')
        return
    for k,path in enumerate(paths):
        t=progress if scene['route_map']['timing']=='simultaneous' else progress*len(paths)-k
        if not 0<t<1:continue
        legs=[edgepoints(scene,cent,sizes,i,j) for i,j in zip(path,path[1:])]
        # A true relay has a brief handoff at the intermediate, not a jump across a sibling.
        scaled=t*len(legs);li=min(len(legs)-1,int(scaled));s=scaled-li;s=s*s*(3-2*s)
        token(d,point(legs[li],s),ac,scene['beats'][bi].get('payload','') if len(paths)==1 else '')
def render(lesson,out,fps,poster=False):
    if not any('route_map' in s for s in lesson['scenes']):return b.render(lesson,out,fps,poster)
    out=Path(out);tm=json.loads((out/'timing.json').read_text());rate=tm['sample_rate'];ls=tm['lines'];ends=[c['next_sample'] for c in ls];frames=math.ceil(tm['total_samples']/rate*fps);ac,_=b.colorpair(lesson)
    if not poster:
        # Keep the exported machine-readable cue metadata honest as well as the picture.
        # The audio clock is untouched. A long beat may contain several subtitle cues.
        for idx,c in enumerate(ls):
            sc=lesson['scenes'][c['scene']];m=sc.get('route_map')
            if m is None:continue
            focus,paths,action=effective(sc,c['beat'],c['caption']);c['focus']=focus
            first=idx==0 or (ls[idx-1]['scene'],ls[idx-1]['beat'])!=(c['scene'],c['beat'])
            c['diagram']={'mode':m['mode'],'paths':paths,'timing':m['timing'],'focus':focus,'animate_this_cue':bool(((first and not any(a['beat']==c['beat'] for a in m.get('cue_actions',[]))) or action) and (paths or (m['mode']=='shared_source' and c['beat']==0)))}
            if m.get('origin'):c['diagram']['origin']=m['origin'];c['diagram']['destinations']=list(range(len(sc['items'])))
            # A many-hop or many-copy action cannot be represented by this legacy single edge.
            c['transfer']=paths[0] if ((first and not any(a['beat']==c['beat'] for a in m.get('cue_actions',[]))) or action) and len(paths)==1 and len(paths[0])==2 else None
        (out/'timing.json').write_text(json.dumps(tm,ensure_ascii=False,indent=2)+'\n')
    if poster:
        c=next((v for v in ls if v['scene']==1),ls[0]);plate(lesson,c['scene'],c['beat'],c['caption'])[0].save(out/(lesson['id']+'-poster.png'));return
    dest=out/(lesson['id']+'.mp4');temp=out/(lesson['id']+'.partial.mp4')
    cmd=['ffmpeg','-v','error','-y','-nostdin','-f','rawvideo','-pixel_format','rgb24','-video_size','1280x720','-framerate',str(fps),'-i','pipe:0','-i',str(out/'speech.wav'),'-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast','-crf','21','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-ar','48000','-af','loudnorm=I=-17:TP=-1.5:LRA=8','-movflags','+faststart','-t',f'{frames/fps:.6f}',str(temp)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
        try:
            current=-1;static=None;prev=None
            for fr in range(frames):
                sample=int(fr/fps*rate);idx=min(len(ls)-1,bisect.bisect_right(ends,sample));c=ls[idx];si,bi=c['scene'],c['beat'];sc=lesson['scenes'][si]
                if idx!=current:
                    prev=static;static,cent,custom=plate(lesson,si,bi,c['caption']);current=idx
                dt=(sample-c['start_sample'])/rate;span=(c['end_sample']-c['start_sample'])/rate
                frame=Image.blend(prev,static,max(0,min(1,dt/.2))) if prev is not None and dt<.2 else static.copy()
                if prev is not None and dt<.2:frame.paste(static.crop((74,554,1225,663)),(74,554))
                d=ImageDraw.Draw(frame)
                if sample>=c['end_sample']:d.rectangle((75,554,1224,662),fill=b.NAVY)
                first=idx==0 or (ls[idx-1]['scene'],ls[idx-1]['beat'])!=(si,bi)
                p=(dt-.20)/max(.58,min(2.7,span-.59))
                if custom is not None:
                    sizes,paths,action=custom
                    if (((first and not any(a['beat']==bi for a in sc['route_map'].get('cue_actions',[]))) or action)) and (paths or (sc['route_map']['mode']=='shared_source' and bi==0)):animate(d,sc,bi,cent,sizes,paths,p,ac)
                elif c['transfer'] and first:
                    i,j=c['transfer'];b.dot_at(d,cent[i],cent[j],(dt-.21)/max(.6,min(2.4,span-.62)),ac,sc['beats'][bi].get('payload',''),sc['kind'],(i,j))
                elif .18<dt<1.4:
                    x,y=cent[c['focus']];k=(dt-.18)/1.22;rr=9+14*k
                    d.arc((x-rr,y-rr,x+rr,y+rr),250,250+round(110*(1-k)),fill=ac,width=2)
                b.line(d,[(45,680),(1235,680)],b.LINE,2);b.line(d,[(45,680),(45+1190*fr/max(1,frames-1),680)],ac,3);ff.stdin.write(frame.tobytes())
        finally:ff.stdin.close()
        if ff.wait():raise RuntimeError('ffmpeg failed for revised scene')
    os.replace(temp,dest);print(f'{dest.name}: {frames} frames; checked semantic routes in source',flush=True)
