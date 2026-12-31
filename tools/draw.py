"""Draw the Arch Notes films. Vector-like diagrams are native, not stock images.
Usage: python draw.py LESSONS.json --id ch02-05-soa-esb --out rendered
Requires the actual speech.wav and timing.json made by voice.py.
"""
from __future__ import annotations
import argparse,bisect,functools,hashlib,json,math,os,re,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
W,H=1280,720
PAPER='#F8F5EC'; INK='#172E34'; MUTED='#526866'; LINE='#CFD4C7'; PANEL='#FFFDF6'; LIGHT='#EBEEE4'
TEAL='#00695F'; TURQ='#DBEEE2'; RUST='#A14422'; PEACH='#F5DFCB'; GOLD='#D2993E'; NAVY='#193A3E'
ACCENTS=[(TEAL,'#DAEEE3'),('#945018','#F7E8C9'),('#3E5783','#E1E9F0'),('#973F57','#F4E2E6')]
SC=2
@functools.lru_cache(None)
def font(size,bold=False,latin=False):
    if latin:
        p='/usr/share/fonts/truetype/dejavu/DejaVuSansMono'+('-Bold' if bold else '')+'.ttf'
        return ImageFont.truetype(p,size)
    p='/usr/share/fonts/opentype/noto/NotoSansCJK-'+('Bold' if bold else 'Regular')+'.ttc'
    return ImageFont.truetype(p,size,index=SC)
def txt(d,xy,s,size=22,fill=INK,bold=False,anchor='lm',latin=False):
    d.text(xy,s,font=font(size,bold,latin),fill=fill,anchor=anchor,stroke_width=0)
def fit(d,xy,s,size,maxw,fill=INK,bold=False,anchor='lm',floor=12):
    while size>floor and d.textlength(s,font(size,bold))>maxw:size-=1
    assert d.textlength(s,font(size,bold))<=maxw+1,('label overflow',s,maxw)
    txt(d,xy,s,size,fill,bold,anchor);return size
def rounded(d,box,fill,outline=None,r=15,width=1):d.rounded_rectangle(tuple(round(a) for a in box),r,fill=fill,outline=outline,width=width)
def line(d,pts,color=LINE,w=2):d.line(pts,fill=color,width=w,joint='curve')
def arrow(d,a,b,col,w=3):
    line(d,[a,b],col,w);th=math.atan2(b[1]-a[1],b[0]-a[0]);k=9
    u,v=b;d.polygon([(u,v),(u-k*math.cos(th-.58),v-k*math.sin(th-.58)),(u-k*math.cos(th+.58),v-k*math.sin(th+.58))],fill=col)
def dashline(d,a,b,col,width=2,dash=7):
    dx,dy=b[0]-a[0],b[1]-a[1];dist=math.hypot(dx,dy) or 1
    for t in range(0,math.ceil(dist),dash*2):
        f1=min(1,t/dist);f2=min(1,(t+dash)/dist);line(d,[(a[0]+f1*dx,a[1]+f1*dy),(a[0]+f2*dx,a[1]+f2*dy)],col,width)
def icon(d,x,y,key,col,scale=1):
    # Purpose-drawn engineering illustrations; all glyphs use the same stroke.
    def q(a,b):return (x+a*scale,y+b*scale)
    def p(points):return [q(a,b) for a,b in points]
    def path(pts,w=3):line(d,p(pts),col,max(1,round(w*scale)))
    def box(a,b,c,e,fill=None):d.rounded_rectangle([q(a,b),q(c,e)],radius=max(1,round(4*scale)),fill=fill,outline=col,width=max(1,round(3*scale)))
    def oval(a,b,c,e,fill=None):d.ellipse([q(a,b),q(c,e)],fill=fill,outline=col,width=max(1,round(2.5*scale)))
    if re.search('库|存储|存货|余量|货架|账本|数据|余量',key):
        oval(-24,-21,24,-4);path([(-24,-13),(-24,12)]);path([(24,-13),(24,12)])
        for h in [-4,7,14]:d.arc([q(-24,h-10),q(24,h+9)],0,180,fill=col,width=max(1,round(3*scale)))
    elif re.search('转|换|适配|路由|总线|网关|分发|翻译|网线|代理',key):
        path([(-28,0),(-8,0),(7,-15),(26,-15)]);path([(-8,0),(7,15),(26,15)]);path([(19,-21),(26,-15),(19,-9)]);path([(19,9),(26,15),(19,21)]);oval(-31,-3,-25,3,col)
    elif re.search('队列|消息|信封|事件|通知|回信|物流|短信',key):
        box(-24,-16,24,16);path([(-23,-14),(0,3),(23,-14)]);path([(-22,13),(-6,0)]);path([(22,13),(6,0)])
    elif re.search('顾客|用户|员工|团队|店员|组长|人手|买家|前端|乘客|柜台',key):
        oval(-9,-22,9,-4);d.arc([q(-23,0),q(23,30)],180,360,fill=col,width=max(2,round(3*scale)));path([(-23,15),(-23,20),(23,20),(23,15)])
    elif re.search('锁|保护|保险|限制|熔断|风控|互斥|防止',key):
        box(-18,-3,18,21);d.arc([q(-13,-22),q(13,8)],180,360,fill=col,width=max(2,round(3*scale)));path([(-13,-7),(-13,-3)]);path([(13,-7),(13,-3)]);oval(-3,5,3,11,col)
    elif re.search('订单|票|登记|记录|提交|合同|表|协议|报表|格式|请求|清单|账|计划|凭证|回执|日志|草稿',key):
        path([(-17,-23),(10,-23),(19,-14),(19,22),(-17,22),(-17,-23)]);path([(9,-22),(9,-13),(18,-13)]);path([(-10,-6),(10,-6)]);path([(-10,1),(10,1)]);path([(-10,9),(4,9)])
    elif re.search('时间|超时|等待|重试|期限|延时|增长|过程|测量|秒',key):
        oval(-21,-21,21,21);path([(0,-15),(0,0),(12,8)]);oval(-2,-2,2,2,col)
    elif re.search('模块|组件|服务|系统|容器|部署|发布|实例|进程|节点',key):
        for b in [-14,0,14]:
            box(-21,b-6,21,b+5);oval(12,b-2,15,b+1,col);path([(-15,b),(0,b)],2)
    else:
        p1=[(-24,11),(-3,-18),(23,11)];path(p1+[p1[0]],2)
        for a,b in p1:oval(a-5,b-5,a+5,b+5,PANEL)
def wrap(d,text,size,maxw):
    chars=[];word='';out=[];cur=''
    # Keep Latin words intact when they fit, and avoid starting a subtitle line with punctuation.
    for g in re.findall(r'[A-Za-z0-9][A-Za-z0-9.\-_/]*|.',text):
        if cur and d.textlength(cur+g,font(size))>maxw and g not in '，。？！；：、）》”':out.append(cur.strip());cur=g
        else:cur+=g
    if cur.strip():out.append(cur.strip())
    return out
def ident(id):
    m=re.match(r'ch(\d\d)(?:-(\d\d))?',id);return m.group(1)+('.'+m.group(2) if m.group(2) else '')
def colorpair(lesson):return ACCENTS[(int(lesson['id'][2:4])-1)%len(ACCENTS)]
K={'flow':'数据怎么走','compare':'放在一起看','boundary':'谁负责什么','queue':'先后次序','timeline':'一步一步','decision':'怎么取舍','ledger':'看一笔账'}
def coords(kind,n):
    xs=[640] if n==1 else [round(190+i*900/(n-1)) for i in range(n)]
    if kind=='decision':return [(round(100+(i+.5)*1080/n),378) for i in range(n)]
    if kind=='compare' and n in (2,4):
        return [(int(355+(i%2)*560),int((354 if n==2 else 292)+(i//2)*143)) for i in range(n)]
    if kind=='ledger':return [(210,round(263+(i+.5)*(240/n))) for i in range(n)]
    if kind=='boundary' and n>=3:return [(round(195+i*275),370) for i in range(n)]
    return [(x,360) for x in xs]
def shape(d,kind,items,focus,ac,acbg,transfer=None):
    n=len(items);cent=coords(kind,n)
    if kind=='ledger':
        for i,(it,(_,y)) in enumerate(zip(items,cent)):
            active=i==focus;col=ac if active else MUTED;h=min(67,215//n)
            rounded(d,(108,y-h//2,1171,y+h//2),acbg if active else PANEL,ac if active else LINE,r=8,width=2 if active else 1)
            txt(d,(135,y),f'{i+1:02}',17,col,True,latin=True);icon(d,205,y,it['label'],col,.64)
            fit(d,(258,y),it['label'],24,290,INK,True);line(d,[(572,y-h//3),(572,y+h//3)],LINE,1);fit(d,(602,y),it['detail'],23,505,col)
        return cent
    if kind=='compare' and n in (2,4):
        for i,(it,(cx,cy)) in enumerate(zip(items,cent)):
            active=i==focus;col=ac if active else MUTED;hh=86 if n==2 else 59;w=249
            rounded(d,(cx-w,cy-hh,cx+w,cy+hh),acbg if active else PANEL,col if active else LINE,r=19,width=2 if active else 1)
            if n==2:
                icon(d,cx-168,cy-5,it['label'],col,1.22);fit(d,(cx-113,cy-19),it['label'],33,333,INK,True);fit(d,(cx-113,cy+33),it['detail'],20,336,col)
            else:
                icon(d,cx-194,cy,it['label'],col,.83);fit(d,(cx-151,cy-14),it['label'],25,365,INK,True);fit(d,(cx-151,cy+20),it['detail'],18,360,col)
            txt(d,(cx+w-15,cy-hh+15),chr(65+i),15,col,True,'rm',True)
        return cent
    if kind=='decision':
        # These are criteria or alternatives, not children of the first item.
        # The question is the common header. Only a declared transfer can connect cards.
        half=1080/n/2-9
        for i,(it,(x,y)) in enumerate(zip(items,cent)):
            active=i==focus;col=ac if active else MUTED
            rounded(d,(x-half,276,x+half,466),acbg if active else PANEL,ac if active else LINE,15,3 if active else 1)
            rounded(d,(x-half+15,292,x-half+56,319),col,None,6)
            txt(d,(x-half+36,306),f'{i+1:02}',16,PANEL,True,'mm',True)
            icon(d,x,322,it['label'],col,.81)
            fit(d,(x,376),it['label'],28,2*half-25,INK,True,'mm')
            size=22;limit=2*half-28
            rows=wrap(d,it['detail'],size,limit)
            while len(rows)>2 and size>17:size-=1;rows=wrap(d,it['detail'],size,limit)
            for k,row in enumerate(rows):fit(d,(x,418+(k-(len(rows)-1)/2)*(size+6)),row,size,limit,col,False,'mm')
        return cent
    if kind=='boundary':
        for j,(cx,cy) in enumerate(cent):
            a=cx-108;b=cx+108;rounded(d,(a,263,b,463),None,ac if j==focus else LINE,16,2)
            dashline(d,(a+13,292),(b-13,292),LINE,1,4);txt(d,(a+17,280),f'域 {j+1:02}',14,MUTED)
    if kind=='queue':
        for y in [348,379]:line(d,[(92,y),(1187,y)],'#C9D3C8',2)
        for i in range(21):line(d,[(100+i*54,375),(113+i*54,352)],'#D5DBCF',2)
    if kind=='timeline':
        line(d,[(104,287),(1175,287)],LINE,3)
        for j,(cx,cy) in enumerate(cent):
            dot=7 if j==focus else 5;d.ellipse((cx-dot,287-dot,cx+dot,287+dot),fill=ac if j==focus else MUTED)
            line(d,[(cx,296),(cx,319)],LINE,1)
    if kind not in ('ledger','decision','compare'):
        for j in range(n-1):
            ax,ay=cent[j];bx,by=cent[j+1];shown=transfer and min(transfer)<=j<max(transfer)
            a,b=(ax+58,ay),(bx-58,by);rev=shown and transfer[1]<transfer[0]
            arrow(d,b if rev else a,a if rev else b,ac if shown else '#9DADA2',4 if shown else 2)
    for j,(it,(cx,cy)) in enumerate(zip(items,cent)):
        active=j==focus;col=ac if active else MUTED;r=42 if n<=3 else 36
        d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=acbg if active else PANEL,outline=col if active else LINE,width=3 if active else 2)
        icon(d,cx,cy,it['label'],col,.96 if n<=3 else .78)
        if kind!='boundary':fit(d,(cx,cy+66),it['label'],26,204,INK,True,'mm')
        else:fit(d,(cx,cy+58),it['label'],24,193,INK,True,'mm')
        fit(d,(cx,cy+94),it['detail'],19,226 if n<=3 else 214,col,False,'mm')
    return cent
def make_plate(lesson,si,bi,cap):
    scene=lesson['scenes'][si];beat=scene['beats'][bi];ac,pale=colorpair(lesson)
    im=Image.new('RGB',(W,H),PAPER);d=ImageDraw.Draw(im)
    # Letterpress masthead, lots of breathing room; quiet grid is exclusive to drawing.
    rounded(d,(43,26,74,57),ac,None,8);line(d,[(49,49),(56,36),(66,48)],'#FFFFFF',3);line(d,[(57,43),(64,43)],'#FFFFFF',2)
    txt(d,(86,42),'架构手记',26,INK,True);txt(d,(212,45),'FIELD NOTES',15,MUTED,True,latin=True)
    txt(d,(W-49,42),'第 '+ident(lesson['id'])+' 讲   /   修订版',19,MUTED,False,'rm');line(d,[(44,73),(1236,73)],LINE,1)
    txt(d,(48,104),f'{si+1:02} / {len(lesson["scenes"]):02}    '+K[scene['kind']],17,ac,True)
    fit(d,(45,155),scene['title'],44,1170,INK,True)
    rounded(d,(44,200,1236,526),'#FAFAF2',LINE,19,1)
    for yy in range(220,520,22):
        for xx in range(65,1225,22):d.point((xx,yy),fill='#D6DDD1')
    txt(d,(71,225),'FIG. '+ident(lesson['id'])+f' / {si+1:02}',13,MUTED,True,latin=True)
    txt(d,(1205,225),f'第 {bi+1} 步 · 共 {len(scene["beats"])} 步',15,MUTED,False,'rm')
    cent=coords(scene['kind'],len(scene['items'])) if scene.get('forms') else shape(d,scene['kind'],scene['items'],beat['focus'],ac,pale,(beat['from'],beat['to']) if 'from' in beat else None)
    # A real example, when present, occupies the drawing (not a subtitle recitation).
    if scene.get('forms') and len(scene['forms'])==2:
        focused=beat['focus'];wide=775;narrow=323;gap=23
        widths=[wide,narrow] if focused==0 else [narrow,wide]
        origins=[80,80+widths[0]+gap]
        for i,doc in enumerate(scene['forms']):
            x=origins[i];width=widths[i];y=255;active=focused==i
            rounded(d,(x,y,x+width,482),pale if active else PANEL,ac if active else LINE,17,3 if active else 1)
            fit(d,(x+21,y+28),doc['name'],28 if active else 22,width-42,INK,True)
            line(d,[(x+20,y+56),(x+width-20,y+56)],ac if active else LINE,1)
            if active:
                spacing=min(37,int(129/max(1,len(doc['rows'])-1)))
                for j,val in enumerate(doc['rows']):
                    fit(d,(x+24,y+83+j*spacing),val,33,width-48,ac if j in doc.get('emphasis',[]) else INK,j in doc.get('emphasis',[]))
            else:
                icon(d,x+width/2,y+108,'订单小票' if i==0 else '消息信封',MUTED,1.15)
                fit(d,(x+width/2,y+171),scene['items'][i]['detail'],22,width-26,MUTED,False,'mm')
    if scene.get('badge'):
        badge=scene['badge'];bw=round(d.textlength(badge,font(18,True)))+42
        rounded(d,(640-bw//2,269,640+bw//2,304),pale,None,12)
        txt(d,(640,287),badge,18,ac,True,'mm')
    # An explicit object legend makes color nonessential, useful at phone size.
    txt(d,(70,505),'正在讲：'+scene['items'][beat['focus']]['label'],15,ac,True)
    if scene.get('terms'):fit(d,(1204,505),'图中术语：'+' · '.join(scene['terms']),15,530,MUTED,False,'rm')
    rounded(d,(44,545,1236,672),NAVY,None,15);rounded(d,(59,566,63,649),'#E9B86D',None,1)
    size=29;lines=wrap(d,cap,size,1098)
    while len(lines)>2 and size>17:size-=1;lines=wrap(d,cap,size,1098)
    assert len(lines)<=2,('subtitle overflow',cap)
    for i,s in enumerate(lines):txt(d,(88,608+(i-(len(lines)-1)/2)*(size+11)),s,size,'#FFFDF4')
    fit(d,(48,696),lesson['title'],16,890,MUTED);txt(d,(1232,696),'架构 · 讲给人听',15,MUTED,False,'rm')
    return im,cent
def dot_at(d,a,b,t,ac,label='',kind='flow',indices=(0,1)):
    # One deliberate transfer per semantic beat, even when a beat has several captions.
    if not 0<t<1:return
    u=t*t*(3-2*t);sx,sy=a;ex,ey=b
    dx=ex-sx;dy=ey-sy;dist=math.hypot(dx,dy)
    margin=min(47,dist*.12) if kind in ('flow','queue','boundary','timeline') else 0
    frac=margin/max(1,dist)+(1-2*margin/max(1,dist))*u
    x=sx+dx*frac;y=sy+dy*frac
    if label:
        bw=round(d.textlength(label,font(17,True)))+24;rounded(d,(x-bw/2,y-16,x+bw/2,y+16),ac,None,9)
        txt(d,(x,y),label,17,PANEL,True,'mm')
    else:
        d.ellipse((x-12,y-12,x+12,y+12),fill=PANEL,outline=ac,width=2);d.ellipse((x-5,y-5,x+5,y+5),fill=ac)
def render(lesson,out,fps,poster=False):
    out=Path(out);tm=json.loads((out/'timing.json').read_text());rate=tm['sample_rate']; ls=tm['lines'];duration=tm['total_samples']/rate;ac,pale=colorpair(lesson);ends=[a['next_sample'] for a in ls];cache={}
    def plate(idx):
        if idx not in cache:
            c=ls[idx];cache[idx]=make_plate(lesson,c['scene'],c['beat'],c['caption'])
            if len(cache)>4:cache.pop(next(iter(cache)))
        return cache[idx]
    out.mkdir(exist_ok=True,parents=True)
    frames=math.ceil(duration*fps)
    dest=out/(lesson['id']+'.mp4');temp=out/(lesson['id']+'.partial.mp4')
    cmd=['ffmpeg','-v','error','-y','-nostdin','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}','-framerate',str(fps),'-i','pipe:0','-i',str(out/'speech.wav'),'-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast','-crf','21','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','96k','-ar','48000','-af','loudnorm=I=-17:TP=-1.5:LRA=8','-movflags','+faststart','-t',f'{frames/fps:.6f}',str(temp)]
    if poster:
        fi=next((j for j,c in enumerate(ls) if c['scene']==min(1,len(lesson['scenes'])-1)),0);p,_=plate(fi);p.save(out/(lesson['id']+'-poster.png'));return
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
        try:
            current=-1;prev=None;static=None
            for fr in range(frames):
                sample=int(fr/fps*rate);idx=min(len(ls)-1,bisect.bisect_right(ends,sample));c=ls[idx]
                if idx!=current:
                    prev=static;static,cent=plate(idx);current=idx
                delta=(sample-c['start_sample'])/rate
                frame=Image.blend(prev,static,max(0,min(1,delta/.20))) if prev is not None and delta<.20 else static.copy()
                # Picture can dissolve; words switch on the sampled voice boundary.
                if prev is not None and delta<.20:frame.paste(static.crop((74,554,1225,663)),(74,554))
                d=ImageDraw.Draw(frame)
                if sample>=c['end_sample']:d.rectangle((75,554,1224,662),fill=NAVY)
                if c['transfer'] and (idx==0 or (ls[idx-1]['scene'],ls[idx-1]['beat'])!=(c['scene'],c['beat'])):
                    i,j=c['transfer'];span=(c['end_sample']-c['start_sample'])/rate
                    dot_at(d,cent[i],cent[j],(delta-.21)/max(.6,min(2.4,span-.62)),ac,lesson['scenes'][c['scene']]['beats'][c['beat']].get('payload',''),lesson['scenes'][c['scene']]['kind'],(i,j))
                elif .18<delta<1.4:
                    i=c['focus'];x,y=cent[i];p=(delta-.18)/1.22;rr=9+14*p
                    d.arc((x-rr,y-rr,x+rr,y+rr),250,250+round(110*(1-p)),fill=ac,width=2)
                line(d,[(45,680),(1235,680)],LINE,2);line(d,[(45,680),(45+1190*fr/max(1,frames-1),680)],ac,3)
                ff.stdin.write(frame.tobytes())
        finally:ff.stdin.close()
        if ff.wait():raise RuntimeError('ffmpeg did not finish')
    os.replace(temp,dest);print(f'{dest.name}: {frames} frames; {duration:.3f}s, {dest.stat().st_size} bytes',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('lessons',type=Path);ap.add_argument('--id',required=True);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--fps',type=int,default=24);ap.add_argument('--poster',action='store_true');a=ap.parse_args()
    lesson=next(l for l in json.loads(a.lessons.read_text()) if l['id']==a.id)
    render(lesson,a.out,a.fps,a.poster)
