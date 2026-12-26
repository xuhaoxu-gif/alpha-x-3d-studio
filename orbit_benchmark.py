"""Compare a known solid with reconstructions. Run python3 -B orbit_benchmark.py."""
from base64 import b64encode
import json

import cv2 as cv

import formats3d
import multiview
import orbit
import orbit_fixture as fixture
import studio


def top_view():
    image=cv.resize(fixture.render(),(640,360),interpolation=cv.INTER_AREA)
    return multiview.silhouette(dict(width=640,height=360,rgb=b64encode(image.tobytes()).decode()))


def design(scan,**settings):
    frames=[{k:f[k] for k in ('time','angle','focus','view')} for f in scan['frames']]
    return dict(key='multiview',params=dict(width=120,depth=84,height=60,
        orbit=dict(frames=frames,**settings)))


def measure(spec):
    result=studio.model(spec,{})
    stats,info=result['stats'],result['multiview']
    for fmt in ('stl','3mf'):
        data=formats3d.encode(result['parts'],fmt)
        actual=studio.metrics(formats3d.decode(data,fmt),{})
        if (not actual['closed'] or abs(stats['volume']-actual['volume'])>.002
                or actual['size']!=stats['size']):
            raise ValueError(fmt+' 回读检查失败')
    return dict(volume_cm3=stats['volume'],
                absolute_volume_error_pct=round(abs(stats['volume']/fixture.VOLUME-1)*100,4),
                assembled_size_mm=info['size'],parts_mm=[c['size'] for c in info['components']],
                stl_and_3mf_closed=True)


def compare():
    scans={n:orbit.analyse(fixture.SAMPLE,{'count':n}) for n in (8,16,24)}
    top=top_view()
    frames=scans[16]['frames']
    def closest(angle):
        return min(frames,key=lambda f:abs(f['angle']-angle))['view']
    stills=dict(front=closest(0),side=closest(90),back=closest(180),top=top)
    baseline=dict(key='multiview',params=dict(width=120,depth=84,height=60,views=stills))
    records={'four_views':measure(baseline)}
    for n,scan in scans.items():
        records['orbit_'+str(n)]=measure(design(scan))
    records['orbit_16_with_top']=measure(design(scans[16],top=top))
    uneven=orbit.analyse(fixture.PERSPECTIVE,{'calibrate':False})
    auto=orbit.analyse(fixture.PERSPECTIVE,{})
    study=dict(input=fixture.PERSPECTIVE.name,actual_quarter_times_s=fixture.TIMES,
               inferred_quarter_times_s=auto['inferred'],
               uniform_timing=measure(design(uneven)),
               corrected_timing=measure(design(auto)),
               corrected_timing_and_walls=measure(design(auto,straight=True)))
    return dict(input=fixture.SAMPLE.name,perspective=study,
                method='双层椭圆柱的合成正交投影，四视图取视频正面、右侧、背面和独立生成的顶视图。各组均输入相同总宽、进深和高度。误差为体积相对误差的绝对值，仅适用于本样例。',
                reference_volume_cm3=fixture.VOLUME,reference_parts_mm=[[120,84,12],[64,36,48]],
                results=records)


if __name__=='__main__':
    print(json.dumps(compare(),ensure_ascii=False,indent=2))
