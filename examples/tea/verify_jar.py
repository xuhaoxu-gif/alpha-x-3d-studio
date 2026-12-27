"""实体验收。使用 manifold3d 和 256 mm 参考打印空间，按毫米验证。"""
import numpy as np, json, math
from pathlib import Path
import tea_jar as J
import manifold3d as m
def solid(p):
    o=m.Manifold(m.Mesh(np.asarray(p['vertices'],np.float32), np.asarray(p['faces'],np.uint32)))
    assert o.status()==m.Error.NoError and o.volume()>0
    return o

def capacity(a):
    # Inward profile from mouth down to bottom. Adjacent polygons are similar.
    pts=np.array(a['vertices'][:-2]).reshape((-1,J.N,3))[:,0,[0,2]]
    first=np.argmin(np.abs(pts[:,0]-J.BORE-.4)+np.abs(pts[:,1]-J.TOP))
    r,z=pts[first:].T
    assert np.all(np.diff(z)<=0) and r.min()>=J.BORE
    factor=J.N*math.sin(2*math.pi/J.N)/2
    return float(np.sum(-np.diff(z)*factor*(r[1:]**2+r[:-1]**2+r[1:]*r[:-1]))/3/1000)

def verify(out,clearance,parts,stats):
    a,b,t=parts
    records={}
    for filename,originals in [('茶叶罐.3mf',[a,b]),('先试配合.3mf',[t,b]),('罐身.stl',[a]),('旋盖.stl',[b]),('短罐口试环.stl',[t])]:
        data=J.formats3d.decode((out/filename).read_bytes(),filename.split('.')[-1])
        assert len(data)==len(originals)
        test=J.studio.metrics(data,{'bed':[256,256,256]})
        assert test['closed'] and test['fits'] and not test['warnings'],test
        for new,expected in zip(data,originals):
            assert np.allclose(np.ptp(new['vertices'],axis=0),np.ptp(expected['vertices'],axis=0),atol=.0001)
            x=solid(new)
            assert abs(x.volume()-solid(expected).volume())<.08 and len(x.decompose())==1
        records[filename]=test
    body=solid(a)
    lid=solid(J.move(b,flip=True,dz=J.H))
    assert abs(body.bounding_box()[5]-J.TOP)<1e-5 and abs(lid.bounding_box()[5]-J.H)<1e-5
    assert lid.bounding_box()[2]-J.SHOULDER>1.1
    trial=solid(J.move(t,dz=J.SHOULDER-2))
    # Test a helix to full separation. A pitch mismatch must collide in a negative control.
    positions=range(0,1081,15)
    for deg in positions:
        moved=lid.rotate((0,0,deg)).translate((0,0,J.LEAD*deg/360))
        for male in [body,trial]:
            result=male^moved
            assert result.status()==m.Error.NoError and abs(result.volume())<1e-5,(deg,result.volume())
    assert (body^lid.rotate((0,0,120))).volume()>10
    # Model an approximately incompressible O-ring as an ellipse in its seated gland.
    half=J.CHANNEL_D/2
    wide=(J.CORD/2)**2/half
    assert wide<J.CHANNEL_W/2 and J.MID-wide>J.GI and J.MID+wide<J.GO
    section=[(J.MID+wide*math.cos(u), J.TOP-half+half*math.sin(u)) for u in np.arange(64)*math.pi/32]
    compressed=solid(J.revolve('圈',section,True))
    assert abs((body^compressed).volume())<1e-5 and abs((lid^compressed).volume())<1e-5
    fill=math.pi*(J.CORD/2)**2/(J.CHANNEL_D*J.CHANNEL_W)
    assert .6<fill<.85
    min_d=2*J.BORE*math.cos(math.pi/J.N)
    assert min_d>70
    result=dict(单位='毫米',图纸='右旋单头旋盖，罐口端面 O 形密封圈',合盖外径=2*J.OUTER,合盖总高=J.H,
        罐口内径=J.BORE*2,罐口网格最小对边=round(min_d,4),腹部内径=J.INNER*2,净深=J.TOP-3.2,
        至罐口理论容量毫升=round(capacity(a),1),罐身主体最薄直壁=round(J.OUTER-.76-J.INNER,2),
        螺纹=dict(方向='右旋',螺距=J.LEAD,牙高=J.TOOTH,设计单边径向间隙=clearance,
            旋松检查='每 15 度沿螺纹抬升 0.25 mm，罐身及短试环各检查 73 个位置，未发现实体穿插。另做只转不升的反例，检测到干涉。'),
        O形圈=dict(内径=J.RING_ID,线径=J.CORD,槽内径=round(J.GI*2,3),槽外径=round(J.GO*2,3),
            槽宽=J.CHANNEL_W,槽深=J.CHANNEL_D,到位时名义压缩率百分比=round(100*(1-J.CHANNEL_D/J.CORD),2),
            矩形截面名义填充率百分比=round(100*fill,2),说明='用等截面积的椭圆核对压缩后的空间。未仿真材料受力，也未实测气密性。'),
        工作台=stats,导出后重新导入=records)
    (out/'模型核验.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('PASS',result['至罐口理论容量毫升'],'mL',len(positions),'positions x 2, 5 file round trips',flush=True)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--clearance',type=float,default=.4)
    args=parser.parse_args()
    state=J.studio.initial(args.directory/'design.json')
    verify(args.directory,args.clearance,[J.body(),J.lid(args.clearance),J.body(True)],J.studio.model(state,{'bed':[256,256,256]})['stats'])
