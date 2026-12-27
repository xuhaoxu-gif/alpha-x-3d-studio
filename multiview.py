"""Four orthographic visual cones, in mm. +X right, +Y back, +Z up."""
from functools import lru_cache

import numpy as np
from shapely import Polygon

from geometry import _number, _check_closed
from reconstruction import segment

VIEWS=('front','back','side','top')
GUIDE=[
    '四张照片只约束可见外形。用卡尺核对宽、深、高、接触面和孔位。',
    '自动拆分的台阶只是候选接缝。分件后需自行设计连接方式，预留装配间隙。',
    '导出按落床位置排放。逐件复核支撑和最薄处，先试印配合面。'
]


@lru_cache(maxsize=1)
def engine():
    try:
        import manifold3d as lib
    except ImportError as exc:
        raise ValueError('当前 Python 缺少 manifold3d，请按 README 安装四视图依赖') from exc
    return lib


def silhouette(data):
    """Extract camera-space polygons. No pixels, file names or EXIF in the result."""
    if not isinstance(data,dict):
        raise ValueError('请导入单张视图')
    cv, mask, threshold=segment({**data,'mode':'photo'})
    return raster_outline(cv,mask,threshold,data.get('fill'))


def raster_outline(cv,mask,threshold,fill=False):
    h,w=mask.shape
    mode=cv.RETR_EXTERNAL if fill else cv.RETR_TREE
    contours,_=cv.findContours(mask,mode,cv.CHAIN_APPROX_SIMPLE)
    if len(contours)>3000:
        raise ValueError('背景过于复杂，请提高色差或换纯色背景')
    paths=[]
    for contour in contours:
        if abs(cv.contourArea(contour))<max(18,w*h*.00015):
            continue
        x,y,bw,bh=cv.boundingRect(contour)
        if min(x,y,w-x-bw,h-y-bh)<1:
            raise ValueError('前景接触画面边缘，请给物体四周留白或调整色差')
        epsilon=max(1.,cv.arcLength(contour,True)*.0008)
        path=cv.approxPolyDP(contour,epsilon,True)[:,0,:]
        if len(path)>256 or (len(path)>=3 and not Polygon(path).is_valid):
            raise ValueError('轮廓过于复杂或自交，请简化背景')
        if len(path)>=3:
            paths.append(path.astype(float))
    if not paths or len(paths)>48:
        raise ValueError('未提取到有效外形或轮廓超过 48 条，请调整色差')
    allpts=np.concatenate(paths)
    start=allpts.min(0)
    extent=np.ptp(allpts,axis=0)
    if min(extent)<12:
        raise ValueError('物体太小，请靠近拍摄')
    # A small amount of corner rounding from thresholding should not tilt
    # straight machined edges. Snap near-extreme vertices to the bounding box.
    rings=[]
    for path in paths:
        xy=path-start
        xy[xy<=1]=0
        uv=xy/extent
        uv[extent-xy<=1]=1
        rings.append(uv.round(7).tolist())
    return dict(rings=rings,aspect=round(float(extent[0]/extent[1]),7),
                crop=[int(t) for t in (*start,*extent)],threshold=threshold)


def _view(view,flip):
    if not isinstance(view,dict):
        raise ValueError('视图格式错误')
    aspect=_number(view.get('aspect'),'视图宽高比',.01,100)
    rings=view.get('rings')
    if not isinstance(rings,list) or not 1<=len(rings)<=48:
        raise ValueError('每张图需要 1 至 48 条轮廓')
    paths=[]
    for ring in rings:
        if (not isinstance(ring,list) or not 3<=len(ring)<=256 or
                any(not isinstance(p,list) or len(p)!=2 for p in ring)):
            raise ValueError('视图轮廓点数无效')
        path=np.array([[_number(n,'归一化坐标',0,1) for n in point] for point in ring])
        if not Polygon(path).is_valid:
            raise ValueError('请修正自交的视图轮廓')
        if flip:
            path[:,0]=1-path[:,0]
        path[:,1]=1-path[:,1]
        paths.append(path)
    if sum(map(len,paths))>1800:
        raise ValueError('轮廓过于复杂，请简化背景')
    m=engine()
    section=m.CrossSection(paths,m.FillRule.EvenOdd)
    if section.area()<.005:
        raise ValueError('有效视图面积太小，请复核背景和孔洞')
    return section,aspect


def _bounds(obj):
    box=np.array(obj.bounding_box())
    return box[:3],box[3:]


def _size(obj):
    lo,hi=_bounds(obj)
    return hi-lo


def _parts(obj):
    m=engine()
    if obj.status()!=m.Error.NoError:
        raise ValueError('立体求交失败，请检查各视图的方向和轮廓')
    if obj.is_empty():
        return []
    if obj.num_tri()>150000:
        raise ValueError('轮廓过于复杂，请调高色差、减少背景杂点')
    parts=obj.decompose()
    if len(parts)>48 or any(p.volume()<=1e-6 or _size(p).min()<.01 for p in parts):
        raise ValueError('出现细碎残片或无效内壳，请检查视图方向、阴影和孔洞')
    return parts


def _hull(p):
    if 'orbit' in p:
        from orbit import hull
        return hull(p)
    views=p.get('views')
    if not isinstance(views,dict) or set(views)!=set(VIEWS):
        raise ValueError('请提供正面、背面、侧面和顶部四张照片')
    if p.get('side','right') not in ('left','right'):
        raise ValueError('请选择左侧或右侧')
    sections,ratios={},{}
    for key in VIEWS:
        flip=key=='back' or (key=='side' and p.get('side')=='left')
        sections[key],ratios[key]=_view(views[key],flip)
    front,back,side,top=(sections[k] for k in VIEWS)
    width=_number(p.get('width'),'实测宽度',1,2000)
    def dimension(key,label,estimate):
        return _number(estimate if p.get(key) is None else p[key],label,.1,2000)
    height=dimension('height','高度',2*width/(ratios['front']+ratios['back']))
    depth=dimension('depth','进深',width/ratios['top'])
    overlap=front^back
    iou=overlap.area()/(front.area()+back.area()-overlap.area())
    warnings=[]
    if iou<.55:
        raise ValueError('正背轮廓重合不足 55%，请检查背面朝向、照片和背景')
    if iou<.90:
        warnings.append('正背轮廓有差异，求交会削掉不重合的区域。请复核方向与透视。')
    expected=[width/height,width/height,depth/height,width/depth]
    if max(abs(ratios[k]/r-1) for k,r in zip(VIEWS,expected))>.12:
        warnings.append('视图长宽比与建模尺寸偏差超过 12%，请检查侧面、顶部朝向或实测尺寸。')
    inferred=[label for key,label in [('depth','进深'),('height','高度')] if p.get(key) is None]
    if inferred:
        warnings.append('、'.join(inferred)+'按照片估算，打印前请实测。')
    # Map unit prisms to the shared right-handed frame. Extend each along its
    # viewing axis past the other two to avoid coincident end caps.
    front3=overlap.extrude(1).transform([[width,0,0,0],[0,0,-depth-2,depth+1],[0,height,0,0]])
    side3=side.extrude(1).transform([[0,0,width+2,-1],[depth,0,0,0],[0,height,0,0]])
    top3=top.extrude(1).transform([[width,0,0,0],[0,depth,0,0],[0,0,height+2,-1]])
    obj=((front3^side3)^top3).simplify(1e-5)
    if obj.is_empty() or obj.volume()<.00001:
        raise ValueError('四个视图没有共同实体，请复核朝向与轮廓')
    envelope=np.array([width,depth,height])
    if (_size(obj)<.97*envelope).any():
        warnings.append('求交后部分尺寸缩小超过 3%，请核对照片是否对齐。')
    return obj,dict(reference=envelope.round(4).tolist(),size=_size(obj).round(4).tolist(),
                    overlap=round(iou*100,1),warnings=warnings)


def _step(obj):
    """Suggest at most one Z seam at a substantial, abrupt area change."""
    lo,hi=_bounds(obj)
    height=hi[2]-lo[2]
    if height<2:
        return None
    z=np.asarray(obj.to_mesh64().vert_properties)[:,2]
    candidates,counts=np.unique(z.round(5),return_counts=True)
    ranked=sorted(zip(counts,candidates),reverse=True)
    eps=max(.005,height*.002)
    best=.32
    level=None
    for count,t in ranked[:32]:
        if count<3 or min(t-lo[2],hi[2]-t)<max(height*.06,.5):
            continue
        lower=obj.slice(t-eps).area()
        upper=obj.slice(t+eps).area()
        score=abs(lower-upper)/max(lower,upper,1e-9)
        if score>best:
            best=score
            level=float(z[np.argmin(abs(z-t))])
    return None if level is None else dict(axis='z',at=level)


def _valid_cap(half,axis,position,sign):
    """Reject a doubled, coplanar sheet even if it passes the volume check."""
    mesh=half.to_mesh64()
    vertices=np.asarray(mesh.vert_properties)[:,:3]
    triangles=vertices[np.asarray(mesh.tri_verts)]
    cap=triangles[np.all(abs(triangles[:,:,axis]-position)<1e-8,axis=1)]
    if not len(cap):
        return False
    normals=np.cross(cap[:,1]-cap[:,0],cap[:,2]-cap[:,0])
    return bool(np.all(sign*normals[:,axis]>0))


def _bisect(part,axis,at):
    # Align rounded user values to the actual ledge. If a coincident plane
    # generates a zero-thickness facet, retry just inside the thinner side.
    v=np.asarray(part.to_mesh64().vert_properties)[:,axis]
    nearest=float(v[np.argmin(np.abs(v-at))])
    plane=nearest if abs(nearest-at)<.0001 else at
    normal=np.eye(3)[axis].tolist()
    direction=1
    if axis==2 and part.slice(plane+.001).area()>part.slice(plane-.001).area():
        direction=-1
    for delta in (0,.001*direction,-.001*direction):
        position=plane+delta
        try:
            pieces=[]
            for sign,half in zip((-1,1),part.split_by_plane(normal,position)):
                half=half.simplify(1e-6)
                if not _valid_cap(half,axis,position,sign):
                    raise ValueError('切面存在共面薄片')
                pieces.extend(_parts(half))
            if len(pieces)<2:
                continue
            volume=sum(p.volume() for p in pieces)
            if abs(volume-part.volume())<=max(.00001,part.volume()*1e-7):
                return pieces,position
        except ValueError:
            continue
    raise ValueError('当前切面会产生薄片或改变体积，请将切面移离边缘')


def _separate(obj,p,info):
    parts=_parts(obj)
    suggestion=_step(obj) if len(parts)==1 else None
    if suggestion is None and len(parts)==1 and 'orbit' in info:
        from orbit import gradual_step
        suggestion=gradual_step(obj)
        if suggestion:
            info['warnings'].append('台阶有斜度，按截面积变化估算分界。请实测接合面高度，在「调整切面」中复核。')
    cuts=p.get('cuts')
    automatic=cuts is None
    if automatic:
        cuts=[suggestion] if suggestion else []
    if not isinstance(cuts,list) or len(cuts)>6:
        raise ValueError('最多使用 6 个切面')
    if cuts:
        info['warnings'].append('切面仅为几何分割，真实接缝和连接结构需复核。')
    info.update(suggestion=suggestion,cuts=cuts,applied=[],automatic=automatic,disconnected=len(parts))
    for cut in cuts:
        if not isinstance(cut,dict) or cut.get('axis') not in ('x','y','z'):
            raise ValueError('请指定切面方向')
        axis='xyz'.index(cut['axis'])
        at=_number(cut.get('at'),'切面位置',.01,info['reference'][axis]-.01)
        divided=[]
        for part in parts:
            low,high=_bounds(part)
            if low[axis]+.001<at<high[axis]-.001:
                pieces,used=_bisect(part,axis,at)
                info['applied'].append(dict(axis=cut['axis'],requested=at,actual=used))
                if abs(used-at)>.0001:
                    info['warnings'].append(f'为避开退化面，{cut["axis"].upper()} 切面微调到 {used:.4f} mm。')
                divided.extend(pieces)
            else:
                divided.append(part)
        if len(divided)<=len(parts) or len(divided)>48:
            raise ValueError('切面没有分开实体或分件过多，请调整位置')
        parts=divided
    if not parts or len(parts)>48:
        raise ValueError('请检查分件数量和轮廓')
    if abs(sum(s.volume() for s in parts)-obj.volume())>max(.0001,obj.volume()*1e-6):
        raise ValueError('分件前后体积不一致，请调整切面')
    return sorted(parts,key=lambda s:tuple(_bounds(s)[0][[2,0,1]].round(5)))


def _edit(i,body,edit):
    if not isinstance(edit,dict):
        raise ValueError('修改参数无效')
    name=edit.get('name',f'零件 {i+1:02}')
    if not isinstance(name,str) or not 1<=len(name.strip())<=32 or not name.isprintable():
        raise ValueError('零件名需为 1 至 32 个可见字符')
    low,high=_bounds(body)
    original=high-low
    center=(low+high)/2
    size=edit.get('size',original.tolist())
    if not isinstance(size,list) or len(size)!=3:
        raise ValueError('请填写零件宽、深、高')
    size=np.array([_number(n,'零件尺寸',.01,2000) for n in size])
    body=body.translate((-center).tolist()).scale((size/original).tolist())
    bore=_number(edit.get('bore',0),'孔径',0,2000)
    if bore:
        x=_number(edit.get('x',0),'孔心 X',-1000,1000)
        y=_number(edit.get('y',0),'孔心 Y',-1000,1000)
        if abs(x)+bore/2>=size[0]/2 or abs(y)+bore/2>=size[1]/2:
            raise ValueError('孔径或孔心超出零件范围')
        tool=engine().Manifold.cylinder(size[2]+2,bore/2,circular_segments=64,center=True)
        cut=(body-tool.translate([x,y,0])).simplify(1e-6)
        if body.volume()-cut.volume()<1e-6 or len(_parts(cut))!=1:
            raise ValueError('新孔未切到材料或切断了零件，请调整孔位')
        body=cut
    if 'features' in edit:
        from part_features import apply_features
        body=apply_features(body,edit['features'],engine())
    if body.num_tri()>150000 or body.volume()<=1e-6:
        raise ValueError('零件不完整，请核对尺寸')
    offset=edit.get('offset',[0,0,0])
    if not isinstance(offset,list) or len(offset)!=3:
        raise ValueError('请填写三个方向的装配偏移')
    center+=np.array([_number(n,'装配偏移',-2000,2000) for n in offset])
    return body,center,dict(name=name.strip(),original=original.round(5).tolist(),
                            size=_size(body).round(5).tolist(),volume=round(body.volume()/1000,4))


def build(params):
    if not isinstance(params,dict):
        raise ValueError('多视角建模参数无效')
    obj,info=_hull(params)
    try:
        raw=_separate(obj,params,info)
    except ValueError:
        if params.get('cuts') is not None or not info.get('suggestion'):
            raise
        raw=_parts(obj)
        info.update(cuts=[],applied=[],automatic=False)
        info['warnings'].append('自动切面不稳定，已保留原始实体。请手动调整切面。')
    selected=params.get('part')
    edits=params.get('edits',{})
    if selected is not None and (type(selected) is not int or not 0<=selected<len(raw)):
        raise ValueError('零件编号无效')
    if not isinstance(edits,dict) or edits.keys()-{str(i) for i in range(len(raw))}:
        raise ValueError('零件数量已改变，请先重置修改')
    items=[_edit(i,s,edits.get(str(i),{})) for i,s in enumerate(raw)]
    info['components']=[record for _,_,record in items]
    if edits and len(items)>1:
        info['warnings'].append('已单独修改零件。装配预览沿用原中心和设定偏移，请复核间隙与连接面。')
        assembly=[body.translate(center.tolist()) for body,center,_ in items]
        reported=False
        for i,a in enumerate(assembly):
            if reported:
                break
            for j,b in enumerate(assembly[:i]):
                if str(i) not in edits and str(j) not in edits:
                    continue
                lo1,hi1=_bounds(a)
                lo2,hi2=_bounds(b)
                if np.any(np.minimum(hi1,hi2)-np.maximum(lo1,lo2)<.0001):
                    continue
                if (a^b).volume()>.001:
                    info['warnings'].append(f'装配时第 {j+1} 件与第 {i+1} 件重叠，请调整装配偏移或尺寸。')
                    reported=True
                    break
    if selected is not None:
        items=[items[selected]]
    if sum(s.num_tri() for s,_,_ in items)>160000:
        raise ValueError('网格超过 16 万面，请减少轮廓细节')
    # Assembly coordinates are for the viewer. Never export coincident cut faces.
    parts,offsets=[],[]
    cursor=0.
    for body,center,meta in items:
        mesh=body.to_mesh64()
        v=np.asarray(mesh.vert_properties)[:,:3].copy()
        f=np.asarray(mesh.tri_verts).tolist()
        _check_closed(f)
        shift=np.array([cursor-v[:,0].min(),0.,-v[:,2].min()])
        v+=shift
        cursor=float(v[:,0].max())+5.
        parts.append(dict(name=meta['name'],vertices=v.tolist(),faces=f))
        offsets.append(center-shift)
    middle=(cursor-5)/2
    for part,offset in zip(parts,offsets):
        pts=np.asarray(part['vertices'])
        pts[:,0]-=middle
        part['vertices']=pts.tolist()
        offset[0]+=middle
    info['offsets']=[o.tolist() for o in offsets]
    return parts,info


def original(params):
    """Uncut visual hull. Keep disconnected shells in their photo positions."""
    obj,_=_hull(params)
    lo,hi=_bounds(obj)
    origin=(lo+hi)/2
    origin[2]=lo[2]
    result=[]
    for i,part in enumerate(_parts(obj),1):
        mesh=part.to_mesh64()
        faces=np.asarray(mesh.tri_verts).tolist()
        _check_closed(faces)
        result.append(dict(name=f'重建原件 {i:02}',faces=faces,
                           vertices=(np.asarray(mesh.vert_properties)[:,:3]-origin).tolist()))
    return result
