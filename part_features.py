"""Bounded, declarative solid edits shared by reconstructed and native parts."""
import numpy as np
from geometry import _number, _check_closed


def vector(row, label, low=-2000, high=2000):
    if not isinstance(row,list) or len(row)!=3:
        raise ValueError(label+'需要三个数值')
    return [_number(i,label,low,high) for i in row]


def _expand(features,stock):
    # Parametric side handle stays attached when the tray is resized in later turns.
    for f in features:
        if not isinstance(f,dict) or f.get('shape')!='handle':
            yield f
            continue
        if f.keys()-{'shape','op','side','span','reach','bar'} or f.get('op')!='add' or f.get('side') not in ('left','right'):
            raise ValueError('把手需要指定 left 或 right 侧')
        w,d,h=stock
        sign=-1 if f['side']=='left' else 1
        span=_number(f.get('span',min(float(d)*.6,60)),'把手跨度',12,float(d))
        reach=_number(f.get('reach',22),'把手伸出长度',6,200)
        bar=_number(f.get('bar',4),'把手边宽',1,min(reach/2,span/3))
        def leg(x,y,a,b):
            return dict(op='add',shape='box',center=[float(sign*(w/2+x)),y,float((min(h,8)-h)/2)],size=[a,b,float(min(h,8))])
        for y in [(-span+bar)/2,(span-bar)/2]:
            yield leg((reach-bar)/2,y,reach-bar+2,bar)
        yield leg(reach-bar/2,0,bar,span)


def apply_features(solid, features, engine):
    """Local origin is at the centre of the sized stock, before any cut or addition."""
    if not isinstance(features,list) or len(features)>24:
        raise ValueError('单件最多添加 24 个特征')
    bounds=np.array(solid.bounding_box())
    for f in _expand(features,bounds[3:]-bounds[:3]):
        if not isinstance(f,dict) or f.get('op') not in ('add','cut'):
            raise ValueError('只允许添加或切除实体')
        pos=vector(f.get('center'),'特征中心')
        if f.get('shape')=='box' and set(f)=={'op','shape','center','size'}:
            tool=engine.Manifold.cube(vector(f['size'],'长方体尺寸',.01,4000),center=True)
        elif f.get('shape')=='cylinder' and not f.keys()-{'op','shape','center','diameter','length','axis'}:
            radius=_number(f.get('diameter'),'圆柱直径',.01,4000)/2
            length=_number(f.get('length'),'圆柱长度',.01,4000)
            axis=f.get('axis','z')
            if axis not in ('x','y','z'):
                raise ValueError('圆柱方向限 x / y / z')
            tool=engine.Manifold.cylinder(length,radius,circular_segments=64,center=True)
            if axis!='z':
                tool=tool.rotate([0,90,0] if axis=='x' else [90,0,0])
        else:
            raise ValueError('特征只支持长方体或圆柱，请检查参数')
        tool=tool.translate(pos)
        after=(solid+tool if f['op']=='add' else solid-tool).simplify(1e-6)
        if (after.status()!=engine.Error.NoError or after.num_tri()>150000 or
                after.volume()<=1e-6 or abs(after.volume()-solid.volume())<1e-6):
            raise ValueError('特征没有有效改变实体，请检查位置和尺寸')
        if len(after.decompose())!=1:
            raise ValueError('特征产生悬空、封闭内壳或切断零件，请调整位置')
        solid=after
    return solid


def modify(parts, edits):
    """Evaluate edits before any mesh isolation. Non-target vertex arrays are untouched."""
    from multiview import engine, _edit
    if not isinstance(edits,dict) or edits.keys()-{str(i) for i in range(len(parts))} or len(edits)>48:
        raise ValueError('零件清单已变化，无法匹配原有修改')
    for idx, edit in edits.items():
        i=int(idx)
        if not isinstance(edit,dict) or edit.keys()-{'size','name','bore','x','y','features'}:
            raise ValueError('零件修改字段无效')
        part=parts[i]
        lib=engine()
        v=np.asarray(part['vertices'],dtype=np.float64)
        faces=np.asarray(part['faces'],dtype=np.int64)
        if (not np.isfinite(v).all() or np.abs(v).max()>100000 or
                faces.min()<0 or faces.max()>=len(v) or len(faces)>160000):
            raise ValueError('零件网格数据无效')
        body=lib.Manifold(lib.Mesh64(v,faces.astype(np.uint64)))
        if body.status()!=lib.Error.NoError or body.is_empty() or body.volume()<=0:
            raise ValueError('零件需要是闭合的正向实体，请先检查网格')
        body,center,meta=_edit(i,body,{'name':part['name'],**edit})
        mesh=body.to_mesh64()
        vertices=np.asarray(mesh.vert_properties)[:,:3]+center
        vertices[:,2]+=v[:,2].min()-vertices[:,2].min()
        faces=mesh.tri_verts.tolist()
        _check_closed(faces)
        parts[i]=dict(name=meta['name'],vertices=vertices.tolist(),faces=faces,stock=meta['original'])
    return parts
