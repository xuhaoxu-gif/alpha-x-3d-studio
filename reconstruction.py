"""Trace a local image or sketch. Input profiles use canvas coordinates, Y down."""
from base64 import b64decode
from math import dist

import numpy as np
from shapely import Polygon, box, set_precision, union_all
from shapely.affinity import affine_transform

from geometry import _GRID, _number, _shape, _solid

WIDTH, HEIGHT = 960, 640
MAX_ROWS = 48
SOURCES = ('hand', 'photo', 'sketch', 'example', 'mesh')
GUIDE = [
    '从正上方核对轮廓、孔径和孔距，按实测长度校准比例。',
    '高度从底面算起，通孔贯穿整件。照片无法确定背面、盲孔和装配间隙。',
    '分件检查壁厚和配合尺寸，再试印小样。'
]


def _read_image(data):
    """Accept only bounded raw RGB from a browser canvas. No file or EXIF handling."""
    w, h = data.get('width'), data.get('height')
    raw = data.get('rgb')
    if (type(w) is not int or type(h) is not int or not 16 <= w <= WIDTH or
            not 16 <= h <= HEIGHT or not isinstance(raw, str) or len(raw) != 4*w*h):
        raise ValueError('图片画幅或像素数据无效，请重新导入')
    pixels = b64decode(raw, validate=True)
    if len(pixels) != 3*w*h:
        raise ValueError('图片数据不完整')
    return np.frombuffer(pixels, np.uint8).reshape(h, w, 3)


def _profile(cv, contour, dx, dy):
    """Prefer a fitted circle for round bores, otherwise a bounded polygon."""
    (cx, cy), radius = cv.minEnclosingCircle(contour)
    area = abs(cv.contourArea(contour))
    if radius > 3 and area / (np.pi * radius**2) > .92:
        return ['circle', round(cx+dx, 3), round(cy+dy, 3), round(radius, 3)]
    epsilon = max(.8, cv.arcLength(contour, True)*.0012)
    points = cv.approxPolyDP(contour, epsilon, True)
    while len(points) > 192:
        epsilon *= 1.35
        points = cv.approxPolyDP(contour, epsilon, True)
    pts = [[float(x)+dx, float(y)+dy] for x,y in points[:,0,:]]
    if len(pts) < 3 or not Polygon(pts).is_valid:
        return None
    return ['poly', *pts]


def segment(data):
    """Extract the foreground locally for both tracing and orthographic views."""
    if not isinstance(data, dict) or data.get('mode') not in ('photo', 'sketch'):
        raise ValueError('请选择实物照片或手绘线稿')
    return segment_rgb(_read_image(data),data)


def segment_rgb(image,data):
    """The video decoder already supplies bounded RGB, bypass the JSON codec."""
    try:
        import cv2 as cv
    except ImportError:
        raise ValueError('本机缺少 OpenCV，请按 README 安装依赖，或手动描边') from None
    h, w = image.shape[:2]
    # Estimate the background from the frame, allowing both dark and light objects.
    border = np.concatenate((image[:3].reshape(-1,3), image[-3:].reshape(-1,3),
                             image[:,:3].reshape(-1,3), image[:,-3:].reshape(-1,3)))
    bg = np.median(border, axis=0).astype('int16')
    contrast = np.abs(image.astype('int16') - bg).max(axis=2).astype('uint8')
    contrast = cv.GaussianBlur(contrast, (3,3), 0)
    threshold = _number(data.get('threshold',0), '背景色差', 0, 254)
    if not threshold:
        threshold = max(12, cv.threshold(contrast, 0, 255, cv.THRESH_OTSU)[0])
    binary = cv.threshold(contrast, threshold, 255, cv.THRESH_BINARY)[1]
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (3,3))
    line = data['mode'] == 'sketch'
    binary = cv.morphologyEx(binary, cv.MORPH_CLOSE, kernel, iterations=2 if line else 1)
    if not line:
        binary = cv.morphologyEx(binary, cv.MORPH_OPEN, kernel)
    return cv, binary, int(threshold)


def recognise(data):
    """Photo masks alternate solid/void. A line drawing has two edges per stroke."""
    cv, binary, threshold = segment(data)
    line = data['mode'] == 'sketch'
    h, w = binary.shape
    contours, tree = cv.findContours(binary, cv.RETR_TREE, cv.CHAIN_APPROX_SIMPLE)
    if len(contours) > 4000:
        raise ValueError('背景杂点过多，请调高色差或改用纯色背景')
    rows, skipped = [], 0
    for i, contour in enumerate(contours):
        area = abs(cv.contourArea(contour))
        if area < max(20, w*h*.00010):
            continue
        parent, depth = tree[0,i,3], 0
        while parent >= 0:
            depth += 1
            parent = tree[0,parent,3]
        if line:
            if depth % 2:
                continue  # inner side of the same ink stroke
            depth //= 2
            if tree[0,i,2] < 0 and area < cv.arcLength(contour, True)*5:
                skipped += 1
                continue
        x,y,bw,bh = cv.boundingRect(contour)
        if x == 0 or y == 0 or x+bw == w or y+bh == h:
            skipped += 1
            continue
        shape = _profile(cv, contour, (WIDTH-w)//2, (HEIGHT-h)//2)
        if shape is None:
            skipped += 1
            continue
        rows.append((area, dict(op='cut' if depth % 2 else 'add', shape=shape)))
    if not rows:
        raise ValueError('没找到完整轮廓。请给四周留白、调整色差，或在图上手动描边。')
    rows.sort(key=lambda r: -r[0])
    skipped += max(0,len(rows)-MAX_ROWS)
    return dict(rows=[r for _,r in rows[:MAX_ROWS]], threshold=int(threshold), skipped=skipped)


def _point(pt):
    if not isinstance(pt,list) or len(pt)!=2:
        raise ValueError('请在图上标出两个端点')
    return [_number(v, '标定点', 0, limit) for v,limit in zip(pt,(WIDTH,HEIGHT))]


def build(params):
    """All pads start on the bed. Subtract through-cuts before splitting islands."""
    if not isinstance(params,dict) or params.get('source') not in SOURCES:
        raise ValueError('请检查图形来源')
    rows = params.get('rows')
    if not isinstance(rows,list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError('请保留 1 至 48 条轮廓')
    pads, cuts = [], []
    frame = box(0,0,WIDTH,HEIGHT)
    for i,row in enumerate(rows,1):
        if not isinstance(row,dict) or row.get('op') not in ('add','cut','ignore'):
            raise ValueError('请选择实体、通孔或忽略')
        try:
            shape = _shape(row.get('shape'))
        except ValueError as e:
            raise ValueError(f'轮廓 {i} 无效，请检查是否自交或缺少顶点') from e
        if not frame.covers(shape):
            raise ValueError(f'轮廓 {i} 超出画布，请调整位置或尺寸')
        if row['op']=='add':
            pads.append((_number(row.get('height'), '实体高度', .01, 1000),shape))
        elif row['op']=='cut':
            cuts.append((i,shape))
    if not pads:
        raise ValueError('请至少保留一个实体轮廓')
    heights = sorted(set(h for h,_ in pads))
    if len(heights)>16 or any(b-a < .009999 for a,b in zip(heights,heights[1:])):
        raise ValueError('最多 16 种高度，高度差至少 0.01 mm')
    x1,y1,x2,y2 = union_all([p for _,p in pads]).bounds
    length = _number(params.get('mm'), '参考长度（mm）', .1, 2000)
    ref = params.get('points')
    pixels = x2-x1
    if ref is not None:
        if not isinstance(ref,list) or len(ref)!=2:
            raise ValueError('请选两个标定点')
        pixels = dist(*map(_point,ref))
        if pixels < 4:
            raise ValueError('两个标定点太近，请重新标定')
    ratio = length / pixels
    if max(x2-x1,y2-y1)*ratio > 2000.00001:
        raise ValueError('轮廓超过 2000 mm，请核对标定距离')
    def to_mm(poly):
        return set_precision(affine_transform(poly,[ratio,0,0,-ratio,
            -ratio*(x1+x2)/2,ratio*(y1+y2)/2]),_GRID)
    pads = [(h,to_mm(p)) for h,p in pads]
    solid = union_all([p for _,p in pads])
    for i,p in cuts:
        tool = to_mm(p)
        if tool.intersection(solid).area < _GRID:
            raise ValueError(f'通孔 {i} 没有切到实体，请检查或忽略这条轮廓')
        solid = solid - tool
    if solid.is_empty:
        raise ValueError('通孔切除了整个模型，请检查轮廓')
    pieces = list(getattr(solid,'geoms',[solid]))
    if len(pieces)>MAX_ROWS:
        raise ValueError('切分后零件过多，请简化轮廓')
    if not solid.is_valid or not solid.is_simple:
        raise ValueError('轮廓有交叉或接触，请修正')
    parts = []
    for piece in sorted(pieces, key=lambda p:p.bounds[:2]):
        layers = []
        previous = 0
        for z in heights:
            active = [p for h,p in pads if h >= z and p.intersects(piece)]
            if not active:
                break
            level = piece.intersection(union_all(active))
            if level.area < _GRID:
                break
            # Remove line-only remnants of touching pads.
            level = level.buffer(0)
            if layers and level.equals(layers[-1][1]):
                layers[-1] = (layers[-1][0]+z-previous,level)
            else:
                layers.append((z-previous,level))
            previous = z
        if not layers:
            raise ValueError('轮廓过小，请调整标定或删除细碎轮廓')
        parts.append(_solid(f'轮廓件 {len(parts)+1}', layers))
    return parts
