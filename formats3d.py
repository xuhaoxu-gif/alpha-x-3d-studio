"""Offline STL and geometry-only 3MF I/O, plus faceted STEP export. Coordinates in mm."""
from datetime import datetime, timezone
import io
import math
from pathlib import PurePosixPath
import struct
from xml.parsers import expat
from xml.sax.saxutils import quoteattr
import zipfile
import zlib

MAX_FACES = 160000
MAX_VERTICES = MAX_FACES * 3
MAX_BYTES = 32 * 1024 * 1024
_CORE = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
_MODEL_REL = 'http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel'
_PROD = 'http://schemas.microsoft.com/3dmanufacturing/production/2015/06'
_ID = (1,0,0, 0,1,0, 0,0,1, 0,0,0)
_UNITS = {'millimeter':1, 'centimeter':10, 'micron':.001, 'meter':1000, 'inch':25.4, 'foot':304.8}


def _check(ok, message='模型数据无效'):
    if not ok:
        raise ValueError(message)


def _cross(u, v):
    a,b,c = u
    x,y,z = v
    return b*z-c*y, c*x-a*z, a*y-b*x


def _delta(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def _unit(v):
    length = math.hypot(*v)
    _check(length > 0 and math.isfinite(length), '存在零面积面或非法向量')
    return tuple(t / length for t in v)


def _normal(a, b, c):
    return _unit(_cross(_delta(b,a), _delta(c,a)))


def _validate(parts):
    _check(isinstance(parts, (list,tuple)) and 0 < len(parts) <= 2048, '没有可用的几何体或部件过多')
    nv = nf = 0
    for p in parts:
        vs, fs = p['vertices'], p['faces']
        nf += len(fs)
        nv += len(vs)
        _check(0 < len(fs) and nf <= MAX_FACES and nv <= MAX_VERTICES, '空网格或超出 16 万三角面限制')
        for v in vs:
            _check(len(v) == 3 and all(type(x) in (float,int) and abs(x) <= 1e7 for x in v), '顶点坐标异常')
        for f in fs:
            _check(len(f) == 3 and all(type(i) is int and 0 <= i < len(vs) for i in f), '三角形顶点索引无效')
            _normal(*(vs[i] for i in f))
    return parts


def _write_stl(parts):
    n = sum(len(p['faces']) for p in parts)
    out = io.BytesIO()
    out.write(struct.pack('<80sI', b'Alpha 3D Studio | mm', n))
    for p in parts:
        for face in p['faces']:
            # Check again at STL precision to catch tiny features lost to float32.
            a,b,c = [struct.unpack('<3f', struct.pack('<3f', *p['vertices'][i])) for i in face]
            out.write(struct.pack('<12fH', *_normal(a,b,c), *a,*b,*c,0))
    return out.getvalue()


def _read_stl(data):
    vs, fs, index = [], [], {}

    def tri(points):
        _check(len(fs) < MAX_FACES, 'STL 超过 16 万三角面')
        f = []
        for pt in points:
            if pt not in index:
                index[pt] = len(vs)
                vs.append(list(pt))
            f.append(index[pt])
        fs.append(f)

    count = struct.unpack_from('<I', data, 80)[0] if len(data) >= 84 else -1
    if count >= 0 and 84 + count * 50 == len(data):
        _check(0 < count <= MAX_FACES, 'STL 三角面数量无效')
        for i in range(count):
            xyz = struct.unpack_from('<9f', data, 96 + i*50)
            tri([xyz[:3], xyz[3:6], xyz[6:]])
    else:
        # A binary STL header may itself start with "solid"; exact lengths take precedence.
        def lines():
            stream = io.BytesIO(data.removeprefix(b'\xef\xbb\xbf'))
            while line := stream.readline(4097):
                _check(len(line) <= 4096, 'STL 文本行过长')
                if line.strip():
                    yield line.split()
        rows = lines()
        current = False
        for row in rows:
            tag = row[0].lower()
            if tag == b'solid' and not current:
                current = True
            elif tag == b'endsolid' and current:
                current = False
            else:
                _check(current and len(row) == 5 and tag == b'facet' and row[1].lower() == b'normal', 'STL 格式损坏')
                _check(all(math.isfinite(float(x)) for x in row[2:]))
                _check([s.lower() for s in next(rows)] == [b'outer',b'loop'])
                pts = []
                for _ in range(3):
                    v = next(rows)
                    _check(len(v) == 4 and v[0].lower() == b'vertex')
                    pts.append(tuple(map(float, v[1:])))
                _check([s.lower() for s in next(rows)] == [b'endloop'])
                _check([s.lower() for s in next(rows)] == [b'endfacet'])
                tri(pts)
        _check(not current, 'STL 文件不完整')
    return [dict(name='STL', vertices=vs, faces=fs)]


def _name(p):
    return ''.join(c for c in str(p.get('name','Part'))[:128]
                   if c.isprintable() and c not in '\ufffe\uffff') or 'Part'


def _write_3mf(parts):
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = (f'<Relationships xmlns="{_REL}"><Relationship Target="/3D/3dmodel.model" '
            f'Id="rel0" Type="{_MODEL_REL}"/></Relationships>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', types)
        z.writestr('_rels/.rels', rels)
        with z.open('3D/3dmodel.model','w') as model:
            def put(s):
                model.write(s.encode('utf-8'))
            put(f'<model unit="millimeter" xml:lang="zh-CN" xmlns="{_CORE}"><resources>')
            for i,p in enumerate(parts,1):
                put(f'<object id="{i}" type="model" name={quoteattr(_name(p))}><mesh><vertices>')
                for x,y,w in p['vertices']:
                    put(f'<vertex x="{x}" y="{y}" z="{w}"/>')
                put('</vertices><triangles>')
                for a,b,c in p['faces']:
                    put(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
                put('</triangles></mesh></object>')
            put('</resources><build>')
            for i in range(1, len(parts)+1):
                put(f'<item objectid="{i}"/>')
            put('</build></model>')
    return out.getvalue()


def _parse(raw, namespace, visit):
    """Stream events only. Expat does not fetch resources; abort at the start of any DTD."""
    parser = expat.ParserCreate(namespace_separator='}')
    parents = []
    count = 0

    def reject(*_):
        raise ValueError('3MF 禁止 DTD 与 XML 实体声明')

    def start(tag, attrs):
        nonlocal count
        count += 1
        _check(count <= 750000 and len(parents) < 40 and len(tag) <= 512 and len(attrs) <= 128, 'XML 结构超出限制')
        key = tag.removeprefix(namespace + '}')
        if not parents:
            _check(tag == namespace + '}' + ('model' if namespace == _CORE else 'Relationships'), '3MF 命名空间错误')
        parents.append(key if tag.startswith(namespace + '}') else '?')
        visit(tuple(parents), attrs)

    parser.StartDoctypeDeclHandler = parser.EntityDeclHandler = parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler = start
    parser.EndElementHandler = lambda _: parents.pop()
    parser.Parse(raw, True)


def _safe_path(path):
    _check(isinstance(path, str) and 0 < len(path) <= 512 and '\\' not in path and ':' not in path
           and all(x not in ('','.','..') for x in path.split('/')) and all(c.isprintable() for c in path),
           '3MF 路径无效，禁止外部文件')
    return path.casefold()


def _transform(attr, scale):
    if not attr:
        return _ID
    _check(len(attr) <= 1024)
    m = list(map(float, attr.split()))
    _check(len(m) == 12 and all(abs(t) <= 1e8 for t in m), '3MF 变换矩阵无效')
    m[9:] = [x*scale for x in m[9:]]
    return tuple(m)


def _compose(local, outer):
    # 3MF uses row vectors. Translation is the fourth row of the 4-by-3 matrix.
    m = tuple(local[i]*outer[j] + local[i+1]*outer[j+3] + local[i+2]*outer[j+6]
              + (outer[9+j] if i == 9 else 0) for i in (0,3,6,9) for j in range(3))
    _check(all(abs(t) <= 1e10 for t in m), '3MF 变换超出范围')
    return m


def _read_3mf(data):
    _check(data.count(b'PK\x01\x02') <= 512, '3MF 压缩包条目过多')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files, models = {}, {}
        total = vertices = faces = refs = object_count = 0
        for zi in z.infolist():
            name = _safe_path(zi.orig_filename.removesuffix('/'))
            _check(name not in files and not zi.flag_bits & 1 and
                   zi.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), '3MF 重复、加密或压缩格式不受支持')
            total += zi.file_size
            _check(total <= 64*1024*1024 and zi.file_size <= 256*max(zi.compress_size,1), '3MF 解压规模超出限制')
            files[name] = zi

        def read(name):
            _check(name in files, '缺失 3MF 内部模型文件')
            item = files[name]
            raw = z.read(item)
            _check(len(raw) == item.file_size, '3MF 内容长度错误')
            return raw

        start = '3d/3dmodel.model'
        if '_rels/.rels' in files:
            roots = []

            def relation(path, a):
                if path == ('Relationships','Relationship') and a.get('Type') == _MODEL_REL:
                    _check(a.get('TargetMode', 'Internal') == 'Internal')
                    roots.append(_safe_path(a['Target'].removeprefix('/')))

            _parse(read('_rels/.rels'), _REL, relation)
            _check(len(roots) == 1, '缺失或重复的 3MF 主模型')
            start = roots[0]

        def model(path):
            if path in models:
                return models[path]
            _check(path.endswith('.model') and len(models) < 128, '3MF 模型文件数量或名称无效')
            objects, items = {}, []
            scale = 1
            obj = None

            def visit(tags, a):
                nonlocal scale, obj, refs, vertices, faces, object_count
                if tags == ('model',):
                    scale = _UNITS.get(a.get('unit','millimeter'))
                    _check(scale is not None, '未知 3MF 长度单位')
                elif tags == ('model','resources','object'):
                    object_count += 1
                    oid = int(a['id'])
                    _check(0 < oid <= 2147483647 and oid not in objects and object_count <= 8192, '3MF 零件编号无效')
                    obj = objects[oid] = dict(name=_name({'name':a.get('name',f'Part {oid}')}),
                                              vertices=[], faces=[], links=[])
                elif tags == ('model','resources','object','mesh','vertices','vertex'):
                    vertices += 1
                    _check(vertices <= MAX_VERTICES, '3MF 顶点过多')
                    _check(all(len(a[k]) <= 128 for k in ('x','y','z')), '3MF 顶点数据异常')
                    obj['vertices'].append([float(a[k])*scale for k in ('x','y','z')])
                elif tags == ('model','resources','object','mesh','triangles','triangle'):
                    faces += 1
                    _check(faces <= MAX_FACES, '3MF 超过 16 万三角面')
                    obj['faces'].append([int(a[k]) for k in ('v1','v2','v3')])
                elif tags in (('model','build','item'), ('model','resources','object','components','component')):
                    refs += 1
                    _check(refs <= 8192, '3MF 引用过多')
                    target = a.get(_PROD+'}path') or a.get('path')
                    if target:
                        key = target[1:] if target.startswith('/') else str(PurePosixPath(path).parent / target)
                        key = _safe_path(key)
                    else:
                        key = path
                    dest = items if len(tags) == 3 else obj['links']
                    dest.append((key, int(a['objectid']), _transform(a.get('transform'),scale)))

            _parse(read(path), _CORE, visit)
            models[path] = (objects,items)
            return objects,items

        parts = []
        nv = nf = nodes = 0

        def expand(ref, stack, outer):
            nonlocal nv, nf, nodes
            path, oid, transform = ref
            nodes += 1
            _check(nodes <= 8192 and len(stack) < 24 and (path,oid) not in stack, '3MF 嵌套过深或循环引用')
            obj = model(path)[0][oid]
            m = _compose(transform, outer)
            if obj['links']:
                _check(not obj['vertices'] and not obj['faces'], '3MF 零件定义冲突')
                for child in obj['links']:
                    expand(child, stack+((path,oid),), m)
                return
            nv += len(obj['vertices'])
            nf += len(obj['faces'])
            _check(nv <= MAX_VERTICES and nf <= MAX_FACES and len(parts) < 2048, '3MF 展开后超出限制')
            det = sum(a*b for a,b in zip(m[:3], _cross(m[3:6],m[6:9])))
            _check(det != 0, '3MF 奇异变换')
            vs = [[x*m[j]+y*m[3+j]+w*m[6+j]+m[9+j] for j in (0,1,2)] for x,y,w in obj['vertices']]
            fs = [f[:] if det > 0 else [f[0],f[2],f[1]] for f in obj['faces']]
            parts.append(dict(name=obj['name'], vertices=vs, faces=fs))

        for item in model(start)[1]:
            expand(item, (), _ID)
        return parts


def _shells(vs, faces, action='STEP'):
    """One closed shell per edge-connected outward-oriented component."""
    edge = {}
    for i,(a,b,c) in enumerate(faces):
        for e in ((a,b),(b,c),(c,a)):
            _check(e not in edge, action+'需要边方向一致且无重复面的闭合实体')
            edge[e] = i
    seen = set()
    for i in range(len(faces)):
        if i in seen:
            continue
        component = []
        stack = [i]
        origin = vs[faces[i][0]]
        vol = 0
        while stack:
            k = stack.pop()
            if k in seen:
                continue
            seen.add(k)
            component.append(k)
            a,b,c = faces[k]
            u,v,w = (_delta(vs[j],origin) for j in (a,b,c))
            vol += sum(x*y for x,y in zip(u,_cross(v,w)))
            for e in ((b,a),(c,b),(a,c)):
                _check(e in edge, action+'不支持开放网格，请先修复')
                stack.append(edge[e])
        _check(vol > 0, action+'需要外法向一致的正体积壳，暂不支持独立内腔')
        yield component


def split_parts(parts):
    """Preserve 3MF object boundaries and compact indices in every isolated shell."""
    result = []
    for part in parts:
        vs, fs = part['vertices'], part['faces']
        for i, indices in enumerate(_shells(vs,fs,'拆件'),1):
            _check(len(result)<500, '超过 500 个独立零件，请分批导入')
            used = sorted({v for index in indices for v in fs[index]})
            remap = {v:j for j,v in enumerate(used)}
            result.append(dict(name=f"{part['name']} · {i}",
                               vertices=[vs[v] for v in used],
                               faces=[[remap[v] for v in fs[j]] for j in indices]))
    return result


def _write_step(parts):
    """AP214 planar FACETED_BREP; preserves tessellation, not a parametric feature tree."""
    out = io.StringIO()
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    out.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('Faceted mesh'),'2;1');\n")
    out.write(f"FILE_NAME('model.step','{now}',('Alpha 3D Studio'),(''),'Alpha 3D Studio','Alpha 3D Studio','');\n")
    out.write("FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n")
    seq = 0

    def put(text):
        nonlocal seq
        seq += 1
        out.write(f"#{seq}={text};\n")
        return f"#{seq}"

    def real(x):
        mant, sep, exponent = format(float(x), '.17G').partition('E')
        return mant + ('' if '.' in mant else '.') + sep + exponent

    def vec(v):
        return '(' + ','.join(map(real,v)) + ')'

    def refs(items):
        return ',\n'.join(','.join(items[i:i+16]) for i in range(0, len(items), 16))

    put("APPLICATION_CONTEXT('automotive design')")
    put("APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#1)")
    put("PRODUCT_CONTEXT('',#1,'mechanical')")
    put("PRODUCT('Studio','Studio','',(#3))")
    put("PRODUCT_DEFINITION_FORMATION('1','',#4)")
    put("PRODUCT_DEFINITION_CONTEXT('part definition',#1,'design')")
    put("PRODUCT_DEFINITION('design','',#5,#6)")
    put("PRODUCT_DEFINITION_SHAPE('','',#7)")
    put("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    put("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    put("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    put("UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-7),#9,'distance_accuracy_value','')")
    put("(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#12)) "
        "GLOBAL_UNIT_ASSIGNED_CONTEXT((#9,#10,#11)) REPRESENTATION_CONTEXT('','3D'))")
    solids = []
    for p in parts:
        vs, fs = p['vertices'], p['faces']
        name = '\\X2\\' + _name(p).encode('utf-16-be').hex().upper() + '\\X0\\'
        points = [put(f"CARTESIAN_POINT('',{vec(v)})") for v in vs]
        for indices in _shells(vs,fs):
            surfaces = []
            for k in indices:
                a,b,c = fs[k]
                loop = put(f"POLY_LOOP('',({points[a]},{points[b]},{points[c]}))")
                outer = put(f"FACE_OUTER_BOUND('',{loop},.T.)")
                normal = put(f"DIRECTION('',{vec(_normal(vs[a],vs[b],vs[c]))})")
                tangent = put(f"DIRECTION('',{vec(_unit(_delta(vs[b],vs[a])))})")
                axis = put(f"AXIS2_PLACEMENT_3D('',{points[a]},{normal},{tangent})")
                plane = put(f"PLANE('',{axis})")
                surfaces.append(put(f"FACE_SURFACE('',({outer}),{plane},.T.)"))
            shell = put(f"CLOSED_SHELL('',({refs(surfaces)}))")
            solids.append(put(f"FACETED_BREP('{name}',{shell})"))
    shape = put(f"FACETED_BREP_SHAPE_REPRESENTATION('',({refs(solids)}),#13)")
    put(f"SHAPE_DEFINITION_REPRESENTATION(#8,{shape})")
    out.write("ENDSEC;\nEND-ISO-10303-21;\n")
    return out.getvalue().encode('ascii')


def encode(parts, fmt):
    writer = {'stl': _write_stl, '3mf': _write_3mf, 'step': _write_step}.get(fmt)
    _check(writer, '支持 STL、3MF 和分面 STEP 导出')
    try:
        return writer(_validate(parts))
    except (KeyError, TypeError, IndexError, OverflowError, struct.error) as exc:
        raise ValueError('零件结构无效') from exc


def decode(data, fmt):
    _check(isinstance(data,(bytes, bytearray)) and 0 < len(data) <= MAX_BYTES, '空文件或文件超过 32 MiB')
    _check(fmt in ('3mf','stl'), '支持 STL 和 3MF 导入，STEP 只支持导出')
    try:
        return _validate(_read_3mf(data) if fmt == '3mf' else _read_stl(data))
    except (zipfile.BadZipFile, zlib.error, expat.ExpatError, KeyError, IndexError, TypeError,
            EOFError, StopIteration, OverflowError, RuntimeError, LookupError, struct.error) as exc:
        raise ValueError('无法读取模型，文件损坏或格式不受支持') from exc
