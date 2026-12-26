"""Bounded local orbit-video decoding, sharp-frame selection and silhouette fusion."""
from base64 import b64encode
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading

import numpy as np

from geometry import _number
import multiview as mv
from reconstruction import segment_rgb

MAX_BYTES=512*1024*1024
SAMPLES=96
SCAN=threading.Lock()
GUIDE=[
    '按单圈平视环拍估计方位，画面时间与角度保存在设计文件中。请用实测尺寸复核外形。',
    '看不到的槽、内腔和装配关系无法从环拍轮廓确定。竖孔可补拍顶部或在单件上添加。',
    *mv.GUIDE[1:]
]


def _run(program,arguments,timeout):
    exe=shutil.which(program) or '/opt/homebrew/bin/'+program
    try:
        proc=subprocess.run([exe,*arguments],stdin=subprocess.DEVNULL,capture_output=True,
                            timeout=timeout,check=False)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError('本机视频解码不可用或超时，请检查 FFmpeg 或缩短视频') from exc
    if proc.returncode:
        raise ValueError('无法解码视频，请使用可播放的 MP4 / MOV（H.264 或 HEVC）')
    return proc


def _decode(path,start,end):
    # Force the MP4/MOV demuxer. Do not follow external media references.
    args=['-protocol_whitelist','file','-f','mov','-enable_drefs','0']
    probe=_run('ffprobe',['-v','error',*args,'-select_streams','v:0','-show_entries',
          'stream=codec_name,width,height,duration:stream_side_data=rotation:format=duration',
          '-of','json',str(path)],12)
    try:
        meta=json.loads(probe.stdout)
        stream=meta['streams'][0]
        if stream.get('codec_name') not in ('h264','hevc'):
            raise ValueError
        duration=float(stream.get('duration') or meta['format']['duration'])
        w,h=int(stream['width']),int(stream['height'])
        rotation=next((float(s['rotation']) for s in stream.get('side_data_list',[]) if 'rotation' in s),0)
    except (TypeError,ValueError,KeyError,IndexError) as exc:
        raise ValueError('需要带时长的 H.264 或 HEVC 视频轨道') from exc
    if not (2<=duration<=120 and 64<=min(w,h) and max(w,h)<=4096 and w*h<=4096*2304):
        raise ValueError('请使用 2 至 120 秒、最高 4K 的环拍视频')
    end=duration if end is None else _number(end,'结束秒数',0,duration+.02)
    end=min(end,duration)
    if end-start<2:
        raise ValueError('截取区间至少 2 秒，且须包含完整一圈')
    if round(rotation/90)%2:
        w,h=h,w
    scale=min(640/w,640/h,1.)
    w,h=round(w*scale),round(h*scale)
    if min(w,h)<48:
        raise ValueError('画幅过窄，无法识别')
    # Keep actual decoded timestamps (including variable-frame-rate sources).
    period=(end-start)/SAMPLES
    vf=(f'setpts=PTS-STARTPTS,select=gte(t+0.00001\\,selected_n*{period:.10f}),'
        f'scale={w}:{h}:flags=area,showinfo')
    dec=_run('ffmpeg',['-nostdin','-hide_banner','-nostats','-loglevel','info','-threads','3',
        *args,'-ss',str(start),'-t',str(end-start),'-i',str(path),'-map','0:v:0',
        '-an','-sn','-dn','-vf',vf,'-fps_mode','passthrough','-frames:v',str(SAMPLES),
        '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],120)
    times=[float(v) for v in re.findall(rb'Parsed_showinfo[^\n]*?\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([-+.eE\d]+)',dec.stderr)]
    count=len(dec.stdout)//(w*h*3)
    if count<12 or len(times)<count or len(dec.stdout)!=count*w*h*3:
        raise ValueError('可解码的帧或时间戳不足，请换用正常帧率的视频')
    frames=np.frombuffer(dec.stdout,np.uint8).reshape(count,h,w,3)
    return frames,np.asarray(times[:count])+start,duration,end


def _angles(times,start,end,anchors):
    if not isinstance(anchors,list) or len(anchors)!=3:
        raise ValueError('请检查三个方向对应的秒数')
    seconds=[start]
    bearings=[0]
    for i,value in enumerate(anchors,1):
        if value is not None:
            seconds.append(_number(value,'方位秒数',start,end))
            bearings.append(90*i)
    seconds.append(end)
    bearings.append(360)
    if min(np.diff(seconds))<.1:
        raise ValueError('侧面、背面和另一侧的时间须依次递增并在截取范围内')
    return np.interp(times,seconds,bearings)


def _symmetric_timing(candidates,start,end):
    """Only trust extrema when all four width profiles agree after alignment.

    Head-on, symmetric subjects can show two broad and two narrow views
    per revolution. Reject weak signals, non-monotone quadrants, missing
    coverage or a small improvement over the uniform-speed assumption.
    """
    if len(candidates)<40:
        return None
    t=np.array([r['time'] for r in candidates])
    if max(np.diff(np.r_[start,t,end]))>(end-start)*.05:
        return None
    width=np.array([r['view']['aspect'] for r in candidates])
    lo,hi=np.percentile(width,[3,97])
    if hi-lo<.12*hi:
        return None
    profile=(width-lo)/(hi-lo)
    if profile[0]<.5:
        profile=1-profile
    if min(profile[0],profile[-1])<.88:
        return None
    turns=[start]
    for i in range(1,4):
        target=start+(end-start)*i/4
        region=np.where(abs(t-target)<.13*(end-start))[0]
        values=profile if i%2 else 1-profile
        idx=region[np.argmin(values[region])]
        if values[idx]>.07:
            return None
        if not 1<=idx<len(t)-1:
            return None
        # Average across a possible plateau at the extreme of the projection.
        near=region[values[region]<values[idx]+.018]
        if np.ptp(t[near])>.09*(end-start):
            return None
        turns.append(round(float(np.mean(t[near])),4))
    turns.append(end)
    if min(np.diff(turns))<(end-start)*.12:
        return None
    def score(times):
        sections=[]
        for i,(a,b) in enumerate(zip(times,times[1:])):
            x=np.interp(np.linspace(a,b,17),t,profile)
            sections.append(x[::-1] if i%2 else x)
        return np.std(sections,axis=0).mean(),np.max(np.diff(sections,axis=1))
    corrected,backtrack=score(turns)
    baseline,_=score(np.linspace(start,end,5))
    if backtrack>.08 or corrected>.065 or corrected>.65*baseline or baseline<.055:
        return None
    return turns[1:-1]


def _sharpness(cv,rgb,mask):
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    band=cv.morphologyEx(mask,cv.MORPH_GRADIENT,np.ones((5,5),np.uint8))
    return float(cv.mean(cv.Laplacian(gray,cv.CV_32F)**2,mask=band)[0])


def _pick(candidates,count):
    """One exposure per sector. Reward focus without moving far off target."""
    step=360/count
    chosen=[]
    for i in range(count):
        slots=[r for r in candidates if -step*.5<=r['angle']-step*i<step*.5]
        if not slots:
            continue
        best=max(r['focus'] for r in slots)
        def rank(r):
            return (r['focus']/max(best,.01))**.5-1.3*abs(r['angle']-step*i)/step
        chosen.append(max(slots,key=rank))
    return chosen


def _coverage(angles):
    a=np.sort(np.asarray(angles,dtype=float))
    if len(a)<6 or len(a)>24:
        raise ValueError('需要 6 至 24 个有效角度，请检查背景、曝光和取景')
    gaps=np.diff(np.r_[a,a[0]+360])
    if gaps.min()<1 or gaps.max()>90.01:
        raise ValueError('角度过于接近或有超过 90° 的缺口，请调整选帧')
    return round(float(gaps.max()),2)


def analyse(path,options):
    try:
        import cv2 as cv
    except ImportError as exc:
        raise ValueError('本机缺少 OpenCV，请按 README 安装视频依赖') from exc
    count=options.get('count',16)
    if count not in (8,12,16,24) or type(count) is not int:
        raise ValueError('请选择 8、12、16 或 24 帧')
    start=_number(options.get('start',0),'起始秒数',0,120)
    threshold=_number(options.get('threshold',0),'背景色差',0,254)
    frames,times,duration,end=_decode(path,start,options.get('end'))
    anchors=options.get('anchors',[None]*3)
    angles=_angles(times,start,end,anchors)
    candidates=[]
    previous=None
    first=cv.resize(frames[0],(96,72),interpolation=cv.INTER_AREA)
    changes=[]
    for idx,(rgb,sec,a) in enumerate(zip(frames,times,angles)):
        thumb=cv.resize(rgb,(96,72),interpolation=cv.INTER_AREA)
        changes.append(float(cv.absdiff(thumb,first).mean()))
        if a>=359.999 or (previous is not None and cv.absdiff(thumb,previous).mean()<.30):
            continue
        try:
            _,mask,used=segment_rgb(rgb,dict(mode='photo',threshold=threshold))
            view=mv.raster_outline(cv,mask,used,options.get('fill',False))
            view['frameSize']=[int(rgb.shape[1]),int(rgb.shape[0])]
            x,y,w,h=view['crop']
            if min(w,h)<32 or len(view['rings'])>18 or sum(map(len,view['rings']))>480:
                continue
            focus=_sharpness(cv,rgb,mask)
            if focus<1:
                continue
            candidates.append(dict(index=idx,time=round(float(sec),4),angle=round(float(a),3),
                                   focus=round(focus,2),view=view))
            previous=thumb
        except ValueError:
            continue
    if max(changes,default=0)<1.5:
        raise ValueError('没有检测到明显视角变化，请使用环绕实物拍摄的视频')
    inferred=None
    if options.get('calibrate',True) and all(v is None for v in anchors):
        inferred=_symmetric_timing(candidates,start,end)
        if inferred:
            calibrated=_angles([r['time'] for r in candidates],start,end,inferred)
            for r,a in zip(candidates,calibrated):
                r['angle']=round(float(a),3)
    selected=_pick(candidates,count)
    max_gap=_coverage([r['angle'] for r in selected])
    warnings=[]
    if len(selected)<count:
        warnings.append(f'有 {count-len(selected)} 个方向缺少可用画面。')
    closure=changes[-1]>max(8,max(changes)*.55)
    if closure:
        warnings.append('首尾画面差异较大，请确认截取区间恰好一圈。')
    heights=[r['view']['crop'][3] for r in selected]
    drift=max(heights)/min(heights)>1.2
    if drift:
        warnings.append('物体在画面中的高度变化超过 20%，请检查距离、俯角或杂物。')
    for r in selected:
        im=frames[r.pop('index')]
        k=230/max(im.shape[:2])
        small=cv.resize(im,None,fx=k,fy=k,interpolation=cv.INTER_AREA)
        ok,jpg=cv.imencode('.jpg',small[:,:,::-1],[cv.IMWRITE_JPEG_QUALITY,82])
        if not ok:
            raise ValueError('无法生成关键帧预览')
        r['thumbnail']=b64encode(jpg).decode()
    return dict(frames=selected,duration=round(duration,4),start=start,end=round(end,4),
                sampled=len(frames),valid=len(candidates),inferred=inferred,maxGap=max_gap,warnings=warnings,
                closureWarning=bool(closure),heightWarning=bool(drift))


def receive(stream,length,options):
    if not 0<length<=MAX_BYTES:
        raise ValueError('请选择 512 MiB 以内的 MP4 或 MOV 视频')
    if not isinstance(options,dict):
        raise ValueError('环拍参数无效')
    if not SCAN.acquire(blocking=False):
        raise ValueError('另一段视频正在解码，请稍后重试')
    try:
        with tempfile.TemporaryDirectory(prefix='alpha-orbit-') as folder:
            f=Path(folder)/'clip.mov'
            with f.open('wb') as dest:
                while length:
                    block=stream.read(min(length,1024*1024))
                    if not block:
                        raise ValueError('视频传输不完整')
                    dest.write(block)
                    length-=len(block)
            return analyse(f,options)
    finally:
        SCAN.release()


def _snap(frames):
    """Merge repeatedly observed horizontal ledges within a small pixel tolerance."""
    levels=[]
    for index,r in enumerate(frames):
        for ring in r['view']['rings']:
            for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1]):
                if abs(u-x)>.065 and abs(v-y)<.009 and (.02<y<.98 or y==v==1 or y==v==0):
                    levels.append(((y+v)/2,index))
    levels.sort()
    groups=[]
    for y,index in levels:
        if not groups or y-groups[-1][0][0]>.012:
            groups.append([])
        groups[-1].append((y,index))
    return [float(np.median([y for y,_ in g])) for g in groups
            if len({index for _,index in g})>=len(frames)/2]


def _square_corners(p,levels,crop):
    """Remove a 1–2 pixel mask bevel only between long, near-perpendicular edges."""
    if (not isinstance(crop,list) or len(crop)!=4 or
            any(type(a) is not int or not 32<=a<=640 for a in crop[2:])):
        return
    scale=np.asarray(crop[2:])
    for i in range(len(p)):
        a,b,c,d=(p[j%len(p)] for j in (i-1,i,i+1,i+2))
        if max(abs((b-c)*scale))>2.1 or min(abs(b-c)*scale)<.5:
            continue
        if not any(min(abs(b[1]-y),abs(c[1]-y))<.009 for y in levels):
            continue
        u,v=abs((b-a)*scale),abs((d-c)*scale)
        if u[0]>16 and u[1]<2.1 and v[1]>16 and v[0]<2.1:
            b[0],c[1]=c[0],b[1]
        elif v[0]>16 and v[1]<2.1 and u[1]>16 and u[0]<2.1:
            c[0],b[1]=b[0],c[1]


def _aligned(view,levels):
    from shapely import Polygon
    if not levels:
        return view
    rings=[]
    for ring in view['rings']:
        p=np.array(ring,dtype=float)
        _square_corners(p,levels,view.get('crop'))
        for y in levels:
            # Only align a near-horizontal base/top when the displacement
            # stays within two source pixels. Keep thin internal slots intact.
            if y in (0,1):
                crop=view.get('crop')
                if (len(view['rings'])!=1 or not isinstance(crop,list) or len(crop)!=4
                        or type(crop[3]) is not int or not 32<=crop[3]<=640):
                    continue
                tolerance=min(.009,2.1/crop[3])
            else:
                tolerance=.009
            p[np.abs(p[:,1]-y)<tolerance,1]=y
        # Discard a snap if it changes the topology of a small detail.
        poly=Polygon(p)
        if poly.is_valid and poly.area>1e-7 and abs(poly.area/Polygon(ring).area-1)<.04:
            rings.append(list(map(list,poly.simplify(.0002).exterior.coords[:-1])))
        else:
            rings.append(ring)
    return {**view,'rings':rings}


def _straight_walls(frames):
    """Optional perspective correction for stacked straight-sided profiles.

    A tilted view can show the underside/upper face of each horizontal
    level. Estimate thicknesses from vertical spans, excluding those faces.
    Require matching pairs on *every* view, with no holes or other shells.
    """
    from shapely import Polygon
    layers=[]
    for r in frames:
        view=r['view']
        if len(view['rings'])!=1:
            return None
        ring=view['rings'][0]
        sides=[]
        for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1]):
            if abs(y-v)>.09 and abs(x-u)<min(.015,.06*abs(y-v)):
                sides.append((min(y,v),max(y,v),(x+u)/2))
        if len(sides) not in (4,6,8) or (layers and len(sides)!=len(layers[0])*2):
            return None
        sides.sort()
        spans=[]
        last=0
        for a,b in zip(sides[::2],sides[1::2]):
            if abs(a[0]-b[0])>.045 or abs(a[1]-b[1])>.045 or abs(a[2]-b[2])<.13:
                return None
            start=(a[0]+b[0])/2
            if not -.015<=start-last<=.08:
                return None
            last=(a[1]+b[1])/2
            spans.append((last-start,min(a[2],b[2]),max(a[2],b[2])))
        if last<.92:
            return None
        layers.append(spans)
    heights=np.array(layers)[:,:,0]
    total=heights.sum(axis=1)
    fractions=heights/total[:,None]
    if np.ptp(fractions,axis=0).max()>.055 or not .82<np.median(total)<.96:
        return None
    typical=np.median(fractions,axis=0)
    edges=np.r_[0,np.cumsum(typical)/sum(typical)]
    edges[-1]=1.
    result=[]
    for row,spans in zip(frames,layers):
        left,right=[],[]
        for (_,x,u),y,v in zip(spans,edges,edges[1:]):
            left.extend([[x,float(y)],[x,float(v)]])
            right.extend([[u,float(y)],[u,float(v)]])
        ring=left+right[::-1]
        raw=Polygon(row['view']['rings'][0])
        fitted=Polygon(ring)
        if (not fitted.is_valid or fitted.hausdorff_distance(raw)>.09 or
                raw.symmetric_difference(fitted).area>.13*raw.area):
            return None
        result.append({**row,'view':{**row['view'],'rings':[ring]}})
    return result


def gradual_step(body):
    """Look for a short shoulder separating two stable cross sections.

    Perspective can turn a physical ledge into a ramp. Split on its
    narrower side so the narrower part does not acquire a wide flange.
    """
    low,high=mv._bounds(body)
    height=high[2]-low[2]
    if height<5 or body.num_tri()>40000:
        return None
    z=low[2]+height*np.arange(1,100)/100
    areas=np.array([body.slice(float(level)).area() for level in z])
    best=.45
    cut=None
    for i in range(6,len(z)-11):
        a,b=areas[i],areas[i+5]
        if min(a,b)<.04*max(areas):
            continue
        score=abs(a-b)/max(a,b)
        if score<=best:
            continue
        if np.ptp(areas[i-4:i+1])>.05*a or np.ptp(areas[i+5:i+10])>.05*b:
            continue
        changes=np.diff(areas[i:i+6])
        if np.any(np.sign(b-a)*changes<-.01*max(a,b)):
            continue
        best=score
        cut=float(z[i+5 if b<a else i])
    return dict(axis='z',at=cut) if cut is not None else None


def hull(params):
    data=params.get('orbit')
    if not isinstance(data,dict) or not isinstance(data.get('frames'),list):
        raise ValueError('环拍数据格式无效')
    frames=data['frames']
    if not 6<=len(frames)<=24 or any(not isinstance(r,dict) for r in frames):
        raise ValueError('环拍需要 6 至 24 帧')
    direction=data.get('direction','right')
    if direction not in ('right','left'):
        raise ValueError('请指定起步时向左或向右绕行')
    angles=[_number(r.get('angle'),'估计角度',0,359.9999) for r in frames]
    gap=_coverage(angles)
    width=_number(params.get('width'),'实测总宽',1,2000)
    for r in frames:
        _number(r.get('time'),'帧时间',0,120)
        view=r.get('view')
        if not isinstance(view,dict) or not isinstance(view.get('rings'),list) or len(view['rings'])>18:
            raise ValueError('帧轮廓无效，请重新抽帧')
        if sum(len(path) if isinstance(path,list) else 1000 for path in view['rings'])>480:
            raise ValueError('单帧轮廓太复杂，请简化背景')
        mv._view(view,False)
    corrected=_straight_walls(frames) if data.get('straight',False) else None
    if corrected:
        frames=corrected
    levels=_snap(frames) if data.get('snap',True) else []
    m=mv.engine()
    cones=[]
    radius=max(r['view']['aspect'] for r in frames)+1
    for frame,theta in zip(frames,angles):
        section,ratio=mv._view(_aligned(frame['view'],levels),False)
        rad=math.radians(theta if direction=='right' else -theta)
        c,s=round(math.cos(rad),12),round(math.sin(rad),12)
        # The image horizontal axis is (cos theta, sin theta, 0), the image
        # vertical is world Z. Height normalisation compensates distance drift.
        projection=section.extrude(1).transform([
            [ratio*c,0,2*radius*s,-ratio*c/2-radius*s],
            [ratio*s,0,-2*radius*c,-ratio*s/2+radius*c],
            [0,1,0,0]])
        cones.append(projection)
    obj=m.Manifold.batch_boolean(cones,m.OpType.Intersect).simplify(.000075)
    if obj.is_empty() or obj.status()!=m.Error.NoError or mv._size(obj).min()<.001:
        raise ValueError('视角没有共同实体。请排除遮挡帧，检查是否正好绕行一圈。')
    low,_=mv._bounds(obj)
    size=mv._size(obj)
    ref=size*(width/size[0])
    warnings=[]
    estimated=[]
    for i,key,label in [(1,'depth','进深'),(2,'height','高度')]:
        if params.get(key) is None:
            estimated.append(label)
        else:
            value=_number(params[key],label,.1,2000)
            if abs(value/ref[i]-1)>.12:
                warnings.append(label+'与视频估算相差超过 12%，请复核选帧和拍摄角度。')
            ref[i]=value
    if estimated:
        warnings.append('、'.join(estimated)+'根据视频轮廓估算，请实测复核。')
    if max(ref)>2000 or min(ref)<.1:
        raise ValueError('推算的尺寸异常，请实测宽、深、高')
    obj=obj.translate((-low).tolist()).scale((ref/size).tolist())
    if data.get('top') is not None:
        top,_=mv._view(data['top'],False)
        prism=top.extrude(1).transform([[width,0,0,0],[0,float(ref[1]),0,0],
                                       [0,0,float(ref[2])+2,-1]])
        obj=(obj^prism).simplify(.00001)
        if obj.is_empty() or obj.volume()<=1e-7:
            raise ValueError('顶视图与环拍不匹配，请检查顶部方向')
        if (mv._size(obj)<.97*ref).any():
            warnings.append('补充顶视图后部分尺寸缩小超过 3%，请检查朝向与轮廓。')
    if corrected:
        warnings.append('已根据多帧直壁估算平底和台阶高度，细小倒角可能被简化。请实测复核。')
    if gap>50:
        warnings.append('部分方向间隔超过 50°，这些区域的形状可能偏厚。')
    if data.get('inferred'):
        warnings.append('已按对称轮廓估算两侧与背面的经过时间。请对照视频复核角度。')
    if data.get('closureWarning'):
        warnings.append('首尾画面差异较大，请复核环拍区间。')
    if data.get('heightWarning'):
        warnings.append('画面中物体高度变化较大，请核对俯角和背景。')
    warnings.append('方位角为估算值。未拍到的内腔和凹面需另行确认。')
    return obj,dict(reference=ref.round(4).tolist(),size=mv._size(obj).round(4).tolist(),
        orbit=dict(count=len(frames),maxGap=gap,straight=bool(corrected),top=data.get('top') is not None,
                   direction=direction,levels=sum(0<y<1 for y in levels)),warnings=warnings)
