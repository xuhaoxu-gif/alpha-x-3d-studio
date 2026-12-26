"""Local millimetre solids. Requires Shapely >=2.1 and GEOS >=3.10."""
from collections import defaultdict
from math import cos, radians, sin
from shapely import (LineString, Point, Polygon, box, constrained_delaunay_triangles,
                     orient_polygons, set_precision, union_all)
from shapely.affinity import scale
from shapely.ops import polygonize

_GRID = 0.00001


def templates():
    """Parameter metadata: label, default, minimum, maximum, suggested increment."""
    return {
        'tray': {
            'name': '圆角分格收纳盘',
            'params': {
                'width': ['总宽', 156, 40, 400, 1],
                'depth': ['进深', 96, 30, 400, 1],
                'height': ['总高', 28, 6, 180, 1],
                'wall': ['壁厚', 2.4, 0.8, 6, 0.2],
                'base': ['底厚', 2.4, 0.8, 5, 0.2],
                'radius': ['外圆角半径', 12, 1, 40, 1],
                'cells': ['分格数量', 3, 1, 8, 1],
            },
            'steps': ['用卡尺量收纳位置，预留取放空间。', '底面朝下，检查隔板在切片预览中是否连续。', '打印后等热床冷却，取下并检查底部平整度。'],
        },
        'mount': {
            'name': '四孔安装板',
            'params': {
                'width': ['总宽', 100, 25, 400, 1],
                'depth': ['进深', 64, 20, 400, 1],
                'thickness': ['板厚', 4, 1, 20, 0.2],
                'hole': ['通孔直径', 4.5, 1, 24, 0.1],
                'inset': ['孔心距边', 10, 2, 60, 0.5],
                'radius': ['圆角半径', 8, 0, 40, 1],
            },
            'steps': ['横纵孔距分别为总宽、进深减去两倍孔心距边。', '平放打印，先用样件核对螺丝孔与安装面。', '仅作定位试装。承载设计需另做材料、受力和实物验证。'],
        },
        'spacer': {
            'name': '圆形垫圈',
            'params': {
                'outer': ['外径', 22, 5, 200, 0.1],
                'inner': ['内径', 8.4, 1, 190, 0.1],
                'height': ['厚度', 6, 0.6, 100, 0.1],
            },
            'steps': ['按实测轴径留出配合余量。', '圆环平放，先小批试印一枚。', '冷却后检查内径、厚度和插入阻力，再调整内径。'],
        },
        'hinge': {
            'name': '可拆销合页',
            'params': {
                'length': ['轴向长度', 48, 30, 100, 1],
                'wing': ['单页宽度', 25, 14, 60, 1],
                'thickness': ['页片厚度', 3, 1.2, 4, 0.2],
                'pin': ['销轴直径', 4, 3, 8, 0.2],
                'gap': ['单边间隙', 0.3, 0.15, 0.8, 0.05],
            },
            'steps': ['按铺板状态打印，检查横孔桥接和销轴附着，必要时给细销加边。', '去掉毛边和支撑，将单节叶片嵌入双节叶片，两页长槽可穿扎带。', '对齐轴孔，从一端插入带帽销，轻转试配。过紧时增大单边间隙重印。仅供机构演示。'],
        },
    }


def _number(value, name, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError(f'{name} 范围为 {lo:g} 至 {hi:g}')
    return float(value)


def _parameters(key, params):
    if key not in templates() or not isinstance(params, dict):
        raise ValueError('请检查模板及参数对象')
    fields = templates()[key]['params']
    if params.keys() - fields.keys():
        raise ValueError('不支持的参数 ' + ', '.join(map(str, params.keys() - fields.keys())))
    result = {k: _number(params.get(k, default), label, lo, hi)
              for k, (label, default, lo, hi, _) in fields.items()}
    if 'cells' in result and not result['cells'].is_integer():
        raise ValueError('分格数量必须为整数')
    return result


def _rect(cx, cy, w, d, radius=0):
    if 2 * radius > min(w, d) + 1e-8:
        raise ValueError('圆角半径不能超过短边的一半')
    if not radius:
        return box(cx - w/2, cy - d/2, cx + w/2, cy + d/2)
    x, y = max(0, w/2 - radius), max(0, d/2 - radius)
    if x and y:
        core = box(cx - x, cy - y, cx + x, cy + y)
    elif x or y:
        core = LineString([(cx - x, cy - y), (cx + x, cy + y)])
    else:
        core = Point(cx, cy)
    return core.buffer(radius, quad_segs=12)


def _circle(x, y, radius):
    return Point(x, y).buffer(radius, quad_segs=24)


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _check_closed(faces):
    """Each edge has two opposite uses; every vertex link must be one cycle."""
    links = defaultdict(dict)
    for a, b, c in faces:
        for i, j, k in ((a,b,c), (b,c,a), (c,a,b)):
            if j in links[i]:
                raise ValueError('零件存在共边接触或重复面，请分开或加大重合区域')
            links[i][j] = k
    for ring in links.values():
        first = v = next(iter(ring))
        while v in ring:
            v = ring.pop(v)
        if v != first or ring:
            raise ValueError('网格有开口或共点接触，请检查各层连接')


def _solid(name, layers):
    """Node all layer boundaries together before capping to avoid T-junctions."""
    levels = [0.0]
    profiles = []
    for h, poly in layers:
        poly = set_precision(poly, _GRID)
        if h <= 0 or poly.is_empty or poly.area < _GRID or not poly.is_valid:
            raise ValueError('存在空层或无效轮廓，请检查尺寸、布尔运算及层高')
        levels.append(round(levels[-1] + h, 6))
        profiles.append(poly)

    segments = union_all([p.boundary for p in profiles], grid_size=_GRID)
    if len(getattr(segments, 'geoms', ())) > 40000:
        raise ValueError('轮廓过于复杂，请拆分零件')
    vertices, faces, indices = [], [], {}
    walls = [set() for p in profiles]

    def vertex(pt, layer):
        xyz = (round(pt[0], 5), round(pt[1], 5), levels[layer])
        if xyz not in indices:
            indices[xyz] = len(vertices)
            vertices.append(list(xyz))
        return indices[xyz]

    for cell in polygonize(segments):
        point = cell.representative_point()
        occupied = [p.covers(point) for p in profiles]
        if not any(occupied):
            continue
        cell = orient_polygons(cell)
        triangles = []
        for triangle in constrained_delaunay_triangles(cell).geoms:
            a, b, c, _ = triangle.exterior.coords
            if _cross(a, b, c) < 0:
                b, c = c, b
            triangles.append((a,b,c))
        for layer, inside in enumerate(occupied):
            if not inside:
                continue
            if layer == 0 or not occupied[layer - 1]:
                faces.extend([vertex(c,layer), vertex(b,layer), vertex(a,layer)]
                             for a,b,c in triangles)
            if layer == len(occupied) - 1 or not occupied[layer + 1]:
                faces.extend([vertex(a,layer+1), vertex(b,layer+1), vertex(c,layer+1)]
                             for a,b,c in triangles)
            edges = walls[layer]
            for ring in (cell.exterior, *cell.interiors):
                coords = list(ring.coords)
                for a, b in zip(coords, coords[1:]):
                    if (b, a) in edges:
                        edges.remove((b, a))
                    else:
                        edges.add((a, b))

    for layer, edges in enumerate(walls):
        for a, b in sorted(edges):
            i, j = vertex(a,layer), vertex(b,layer)
            k, l = vertex(b,layer+1), vertex(a,layer+1)
            faces.extend(([i,j,k], [i,k,l]))
    if not faces:
        raise ValueError('没有可导出的实体')
    _check_closed(faces)
    return {'name': name, 'vertices': vertices, 'faces': faces}


def _tray(width, depth, height, wall, base, radius, cells):
    outer = _rect(0, 0, width, depth, radius)
    span = (width - (cells + 1)*wall) / cells
    if span < 4 or depth - 2*wall < 4 or height - base < 1:
        raise ValueError('分格过小，请减少格数或增加外形尺寸')
    inner_r = min(max(0.0, radius-wall), span / 2, depth / 2 - wall)
    if radius - wall > inner_r + 1e-8:
        raise ValueError('分格与外圆角相交，请减小圆角或减少格数')
    holes = [_rect(-width/2 + wall + span/2 + i*(wall+span), 0, span, depth-2*wall, inner_r)
             for i in range(int(cells))]
    return [_solid('分格盘', [(base, outer), (height-base, outer - union_all(holes))])]


def _mount(width, depth, thickness, hole, inset, radius):
    plate = _rect(0, 0, width, depth, radius)
    x, y = width/2 - inset, depth/2 - inset
    if min(x,y)*2 < hole + 1 or not plate.covers(Point(x,y)) or plate.boundary.distance(Point(x,y)) < hole/2+1:
        raise ValueError('孔间或孔边需至少留出 1 mm，请调整孔径或边距')
    holes = union_all([_circle(i*x,j*y,hole/2) for i in [-1,1] for j in [-1,1]])
    return [_solid('安装板', [(thickness, plate - holes)])]


def _spacer(outer, inner, height):
    if outer - inner < 1.6 - 1e-8:
        raise ValueError('垫圈单边宽度至少需要 0.8 mm')
    return [_solid('垫圈', [(height, _circle(0,0,outer/2) - _circle(0,0,inner/2))])]


def _hinge(length, wing, thickness, pin, gap):
    # Flat-bottom leaves with chamfered barrel foot and teardrop horizontal bore.
    hole = pin/2 + gap
    r = hole + 2
    edge = r + gap
    if thickness >= r:
        raise ValueError('页片厚度应小于轴套半径，请减薄页片或增大销轴')
    arm = box(edge, -r, edge+wing, -r+thickness)
    slot = box(edge+wing*0.52, -r-1, edge+wing*0.52+3, 1)
    foot = Polygon([(-r,0),(-r,-0.42*r),(-0.42*r,-r),(edge+2,-r),(edge+2,-r+thickness),
                    (r,-r+thickness),(r,0)])
    # Use a 45-degree roof for small holes. A short flat bridge preserves shell thickness.
    roof = min(hole*2**0.5, hole+0.6)
    crown = hole*2**0.5 - roof
    bore = _circle(0,0,hole) | Polygon([(-hole/2**0.5,hole/2**0.5),
        (-crown,roof), (crown,roof), (hole/2**0.5,hole/2**0.5)])
    barrel = (_circle(0,0,r) | foot) - bore
    stops = [0, length/6, length/3-gap/2, length/3+gap/2,
             2*length/3-gap/2, 2*length/3+gap/2, 5*length/6, length]
    parts = []
    for mirror, label in ((-1,'左页 · 双节'), (1,'右页 · 单节')):
        layers = []
        for i, (a,b) in enumerate(zip(stops, stops[1:])):
            profile = arm if i in (0,6) else arm - slot
            if (mirror < 0 and i in (0,1,5,6)) or (mirror > 0 and i == 3):
                profile = profile | barrel
            if mirror < 0:
                profile = scale(profile, xfact=-1, yfact=1, origin=(0,0))
            layers.append((b-a, profile))
        part = _solid(label, layers)
        for v in part['vertices']:
            x,y,z = v
            v[:] = [round(x+mirror*(r+4),5), round(length/2-z,6), round(y+r,5)]
        parts.append(part)
    pin_part = _solid('带帽插销', [(2,_circle(0,0,r)), (length+2*gap+1,_circle(0,0,pin/2))])
    for v in pin_part['vertices']:
        v[1] = round(v[1]+length/2+r+6,5)
    return [*parts,pin_part]


def assemble_hinge(params=None, angle=90):
    """Assembled preview only, degrees from open. Export the original bed layout."""
    p = _parameters('hinge', {} if params is None else params)
    t = radians(_number(angle, '角度', 0, 180))
    r = p['pin']/2 + p['gap'] + 2
    half = p['length']/2
    left, right, pin = _hinge(**p)
    for v in left['vertices']:
        v[0] += r+4
    for v in right['vertices']:
        x, z = v[0]-r-4, v[2]-r
        v[0], v[2] = cos(t)*x-sin(t)*z, r+sin(t)*x+cos(t)*z
    for v in pin['vertices']:
        v[1],v[2] = half+2+p['gap']-v[2], v[1]-half-6
    return [left,right,pin]


def _shape(row):
    if not isinstance(row, list) or not row:
        raise ValueError('每个形状要用数组描述')
    def pos(v):
        return _number(v, '坐标', -2000, 2000)
    def size(v):
        return _number(v, '尺寸', 0.01, 2000)
    if row[0] == 'rect' and len(row) in (5,6):
        return _rect(pos(row[1]), pos(row[2]), size(row[3]), size(row[4]),
                     _number(row[5], '半径', 0, 1000) if len(row)==6 else 0)
    if row[0] == 'circle' and len(row) == 4:
        return _circle(pos(row[1]), pos(row[2]), size(row[3]))
    if row[0] == 'poly' and 4 <= len(row) <= 257:
        if any(not isinstance(pt,list) or len(pt)!=2 for pt in row[1:]):
            raise ValueError('多边形每个顶点需要两个坐标')
        poly = Polygon([(pos(x),pos(y)) for x,y in row[1:]])
        if poly.is_valid and poly.area > 0:
            return poly
    raise ValueError('请用 rect、circle 或无自交的 poly 形状，检查参数个数')


def _custom(params):
    if not isinstance(params, dict) or params.keys() != {'layers'}:
        raise ValueError('自定义参数使用 layers 数组')
    rows = params['layers']
    if not isinstance(rows,list) or not 1 <= len(rows) <= 48:
        raise ValueError('请提供 1 至 48 个连续分层')
    layers = []
    count = 0
    for row in rows:
        if not isinstance(row,dict) or row.keys() - {'height','add','cut'}:
            raise ValueError('每层只支持 height、add、cut')
        h = _number(row.get('height'), '层高', 0.01, 1000)
        add, cut = row.get('add'), row.get('cut',[])
        if not isinstance(add,list) or not add or not isinstance(cut,list):
            raise ValueError('每层 add 必须有轮廓，cut 是可选的轮廓数组')
        count += len(add)+len(cut)
        if count > 192:
            raise ValueError('形状超过 192 个，请拆分为多个零件')
        full = union_all([_shape(i) for i in add], grid_size=_GRID)
        if cut:
            full = full - union_all([_shape(i) for i in cut], grid_size=_GRID)
        if layers and full.difference(layers[-1][1]).area > 1e-7:
            # Unsupported overhangs are allowed, floating islands are not.
            for piece in getattr(full, 'geoms', [full]):
                if piece.intersection(layers[-1][1]).area < _GRID:
                    raise ValueError('上层轮廓与下层没有接触面积，请检查悬空零件')
        layers.append((h,full))
    return [_solid('自定义零件', layers)]


def make(key, params=None):
    """Build a list of printable parts, each with indexed outward-wound triangles."""
    params = {} if params is None else params
    if key == 'custom':
        return _custom(params)
    p = _parameters(key, params)
    return {'tray':_tray, 'mount':_mount, 'spacer':_spacer, 'hinge':_hinge}[key](**p)
