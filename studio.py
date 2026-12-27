#!/usr/bin/env python3
"""Local Alpha-X Studio. All geometry in millimetres. Optional local Agent plugin. No printer network API."""
import re, argparse,base64,json,math,secrets,sys,threading,webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

from collections import Counter
import numpy as np
import io, zipfile
import geometry,bambu,formats3d,reconstruction,multiview,orbit
import agent_bridge, model_chat, part_features, codex_chat

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'projects'
MAX=32*1024*1024
TEMPLATES=geometry.templates()
SLICER=threading.Lock()

def metrics(parts,profile):
    bounds=[]; warnings=[]; volume=bad=steep=count=0
    if not 1<=len(parts)<=500: raise ValueError('请检查零件数量')
    for part in parts:
        v=np.asarray(part['vertices'],dtype=float)
        f=np.asarray(part['faces'],dtype=int)
        count+=len(f)
        if (v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or not len(f) or
            count>160000 or not np.isfinite(v).all() or np.abs(v).max()>100000 or f.min()<0 or f.max()>=len(v)):
            raise ValueError('模型过大或三角面数据错误')
        a,b,c=v[f].transpose(1,0,2)
        bounds.extend([v.min(0),v.max(0)])
        normals=np.cross(b-a,c-a)
        area=np.linalg.norm(normals,axis=1)
        vol=np.einsum('ij,ij->',a,normals)/6
        if vol<=0 or (area<1e-11).any(): warnings.append('存在反向实体或退化三角面，请修复后使用')
        volume+=vol
        steep+=int(((normals[:,2]<-area*0.707107)&((a[:,2]+b[:,2]+c[:,2])/3>v[:,2].min()+0.001)).sum())
        edges=Counter((i,j) for face in part['faces'] for i,j in zip(face,face[1:]+face[:1]))
        bad+=sum(n!=1 or edges[j,i]!=1 for (i,j),n in edges.items())
    size=np.ptp(bounds,axis=0)
    bed=profile.get('bed')
    fits=bool((size<=np.array(bed)+1e-5).all()) if bed else None
    if bad: warnings.append('存在开放边、非流形边或面朝向冲突')
    if steep: warnings.append('有悬垂或桥接区域，请在切片预览检查支撑')
    if profile.get('bed_exclusions'): warnings.append('热床有限制区域，请在切片软件中重新排版')
    if not fits: warnings.append('尺寸超出当前打印范围' if fits is False else '尚未确认打印范围')
    return dict(size=size.round(4).tolist(),volume=round(volume/1000,3),faces=count,parts=len(parts),
                closed=bad==0, fits=fits, warnings=list(dict.fromkeys(warnings)))

def model(spec,profile):
    key=spec['key']; p=spec.get('params',{})
    components=None
    mods=spec.get('partEdits',{})
    if mods and key=='multiview':
        raise ValueError('四视图和环拍请使用原生零件修改')
    if key=='mesh':
        raw=base64.b64decode(spec['data'],validate=True)
        if len(raw)>MAX: raise ValueError('文件超过 32 MB')
        parts=formats3d.decode(raw,spec['format'])
        scale=float(p.get('scale',100))/100
        if not 0.001<=scale<=100: raise ValueError('缩放系数超出范围')
        for part in parts:
            part['vertices']=(np.array(part['vertices'])*scale).tolist()
        if p.get('split'):
            parts=formats3d.split_parts(parts)
            if mods: part_features.modify(parts,mods)
            components=[dict(name=part['name'],size=np.ptp(part['vertices'],axis=0).round(4).tolist())
                        for part in parts]
            index=p.get('part')
            if index is not None:
                if type(index) is not int or not 0<=index<len(parts):
                    raise ValueError('请选择有效的零件')
                parts=[parts[index]]
                v=np.asarray(parts[0]['vertices'])
                origin=(v.min(0)+v.max(0))/2
                origin[2]=v[:,2].min()
                parts[0]['vertices']=(v-origin).tolist()
    elif key=='multiview':
        parts,info=multiview.build(p)
    elif key=='trace':
        parts=reconstruction.build(p)
    else: parts=geometry.make(key,p)
    if mods and not (key=='mesh' and p.get('split')):
        part_features.modify(parts,mods)
    stats=metrics(parts,profile)
    if mods and (len(parts)>1 or components):
        stats['warnings'].append('单件已修改，请复核装配、打印位置和相邻零件间隙。')
    if key=='tray' and profile.get('nozzle') and min(p.get('wall',2.4),p.get('base',2.4))<profile['nozzle']*2:
        stats['warnings'].append('壁厚或底厚不足两倍喷嘴直径，请检查线宽和层数')
    for part in parts:
        part['dimensions']=np.ptp(part['vertices'],axis=0).round(3).tolist()
    result=dict(parts=parts,stats=stats)
    if key=='multiview':
        result['multiview']=info
        result['steps']=orbit.GUIDE if 'orbit' in info else multiview.GUIDE
        stats['warnings'].extend(info['warnings'])
    if components is not None: result['components']=components
    if key=='trace': result['steps']=reconstruction.GUIDE
    return result

def component_files(spec,result):
    """Bundle the original hull and grounded individual parts under fixed paths."""
    original=multiview.original(spec['params'])
    for fmt in ('stl','3mf'):
        yield 'original.'+fmt,formats3d.encode(original,fmt)
    yield 'design.json',json.dumps(spec,ensure_ascii=False,indent=2).encode()
    centers=[]
    for i,part in enumerate(result['parts'],1):
        v=np.asarray(part['vertices'])
        center=(v.min(0)+v.max(0))/2
        center[2]=v[:,2].min()
        single=[{**part,'vertices':(v-center).tolist()}]
        centers.append((center+result['multiview']['offsets'][i-1]).tolist())
        for fmt in ('stl','3mf'):
            yield f'part-{i:02}.{fmt}',formats3d.encode(single,fmt)
    manifest={**result['multiview'],'offsets':centers}
    yield 'parts.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode()


# Only accept Studio's own timestamped save folders. Never accept a client path.
VERSION_ID = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9]{6}-[a-z][a-z0-9_]{0,31}')
TEA = ROOT/'examples'/'tea-jar.json'


def saved_file(root, key):
    if not isinstance(key, str) or not VERSION_ID.fullmatch(key):
        raise ValueError('无效的版本编号')
    folder = root/key
    design = folder/'design.json'
    if (root.is_symlink() or folder.is_symlink() or design.is_symlink()
            or not design.is_file() or design.resolve().parent != folder.resolve()):
        raise ValueError('找不到该版本，请刷新列表')
    return design


def design_title(key, names='', orbit=False):
    if key == 'mesh' and '罐身' in names and '旋盖' in names:
        return '茶叶罐'
    if key == 'multiview':
        return '视频环拍重建' if orbit else '四视图重建'
    return TEMPLATES.get(key, {}).get('name') or {
        'mesh':'导入模型', 'custom':'自定义分层', 'trace':'草图与照片建模'
    }.get(key, '自定义模型')


def recent_designs(root):
    # The existing small production note also identifies older, unnamed imports.
    # Never decode meshes or return private paths, printer profiles or user notes here.
    if root.is_symlink() or not root.is_dir():
        return []
    rows = []
    for key in sorted((p.name for p in root.iterdir() if VERSION_ID.fullmatch(p.name)), reverse=True):
        try:
            design = saved_file(root, key)
            if not 0 < design.stat().st_size <= 46*1024*1024:
                continue
            stamp = datetime.strptime(key[:22], '%Y%m%d-%H%M%S-%f')
            note = design.with_name('制作说明.md')
            text = ''
            if not note.is_symlink() and note.is_file():
                with note.open(encoding='utf-8', errors='replace') as f:
                    text = f.read(2048)
            name = design_title(key.split('-')[-1], text, text.startswith('# 视频环拍重建'))
            rows.append(dict(id=key, name=name, saved=stamp.strftime('%Y-%m-%d %H:%M:%S')))
            if len(rows) == 20:
                break
        except (OSError, ValueError):
            continue
    return rows


def open_design(root, key):
    file = TEA if key == 'tea-jar' else saved_file(root, key)
    try:
        return initial(file)
    except (ValueError, OSError) as e:
        raise ValueError('无法读取设计，请检查版本文件是否完整') from e


def project(spec,result,profile,folder=None,step=False):
    root=folder or OUT
    key=spec['key']
    path=root/(datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+key)
    path.mkdir(parents=True,exist_ok=False)
    def save(name,data):
        (path/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    save('design.json',spec)
    save('check.json',dict(stats=result['stats'],printer=profile,printed=False))
    for fmt in ['3mf','stl']+(['step'] if step else []):
        (path/('model.'+fmt)).write_bytes(formats3d.encode(result['parts'],fmt))
    title=design_title(key, ' '.join(part['name'] for part in result['parts']))
    if key=='multiview':
        title='视频环拍重建' if 'orbit' in result['multiview'] else '四视图重建'
        save('reconstruction.json',result['multiview'])
        if spec['params'].get('part') is None:
            (path/'parts').mkdir()
            for name,data in component_files(spec,result):
                (path/'parts'/name).write_bytes(data)
    lines=['# '+title,'','尺寸单位为毫米。3MF 只含几何体，请在拓竹核对机型、喷嘴、材料和热床。','']
    if key=='multiview':
        info=result['multiview']
        dims=' × '.join(map(str,info['size']))
        if 'orbit' in info:
            summary=f"环拍使用 {info['orbit']['count']} 帧，最大估计角度间隔 {info['orbit']['maxGap']}°。"
        else:
            summary=f"正背轮廓重合率 {info['overlap']}%。"
        lines.extend([f"分件前外形为 {dims} mm。"+summary,
                      "model 文件按打印位置导出。分件包内的 original 保留修改前的整体外形，part 文件按清单顺序编号。",''])
    if key=='trace':
        params=spec['params']
        mode='两点间距' if params.get('points') else '切孔前总宽'
        lines.extend([f"按{mode} {params['mm']} mm 建模，尺寸和厚度需实测复核。",''])
    lines+=['- '+re.sub(r"[^\w .＋×-]", "_", str(part["name"]))[:150]+' × 1'  for part in result['parts']]
    lines+=['']+['- '+s for s in result.get('steps') or TEMPLATES.get(key,{}).get('steps',['核对尺寸、落床和支撑，检查每一层后再试印。'])]
    lines+=['']+['- '+s for s in result['stats']['warnings']]
    (path/'制作说明.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    return path

def execute(action,spec,folder=None):
    if action=='recent':
        return recent_designs(folder or OUT)
    if action=='open-design':
        return open_design(folder or OUT,spec.get('id'))
    if action=='part-stl':
        design,index=spec['spec'],spec['index']
        result=model(design,{})
        parts=result['parts']
        p=design.get('params',{})
        if design['key']=='multiview' or (design['key']=='mesh' and p.get('split')):
            if p.get('part') is not None:
                if index!=p['part']+1:raise ValueError('选择与当前模型不一致')
                index=1
        if type(index)!=int or not 1<=index<=len(parts):raise ValueError('请选择一个零件')
        part=parts[index-1]
        v=np.asarray(part['vertices'],dtype=float)
        center=(v.min(0)+v.max(0))/2
        center[2]=v[:,2].min()
        return formats3d.encode([{**part,'vertices':(v-center).tolist()}],'stl')
    if action=='chat':
        return model_chat.turn(spec,model,bambu.status())
    if action=='silhouette':return multiview.silhouette(spec)
    if action=='recognise':
        return reconstruction.recognise(spec)
    profile=bambu.status()
    result=model(spec,profile)
    if action=='preview':return result
    if action=='part-files' and spec['key']=='multiview' and spec['params'].get('part') is None:
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
            for name,data in component_files(spec,result):
                archive.writestr(name,data)
        return stream.getvalue()
    if action in ('step','stl','3mf'):return formats3d.encode(result['parts'],action)
    if action not in ('save','open','slice','cad'):raise ValueError('不支持该操作')
    if action in ('slice','open') and result['stats']['fits'] is False:raise ValueError('请缩小模型或拆件后再导入')
    path=project(spec,result,profile,folder,action=='cad')
    response=dict(path=str(path),stats=result['stats'])
    if action=='open':response.update(bambu.open_model(path/'model.3mf'))
    if action=='slice':
        if not SLICER.acquire(False):raise ValueError('已有试切片任务')
        try:
            response.update(bambu.slice_check(path/'model.stl'))
            (path/'slice.json').write_text(json.dumps(response,ensure_ascii=False,indent=2),encoding='utf8')
        finally:SLICER.release()
    return response

def initial(path=None):
    if not path:return {'key':'tray','params':{}}
    f=Path(path);fmt=f.suffix[1:].lower()
    if f.stat().st_size>(46*1024*1024 if fmt=='json' else MAX):raise ValueError('输入超过 32 MB')
    if fmt=='json':return json.loads(f.read_text(encoding='utf8'))
    if fmt in ('stl','3mf'):return dict(key='mesh',format=fmt,data=base64.b64encode(f.read_bytes()).decode(),params={'scale':100})
    raise ValueError('支持设计 JSON、STL 或 3MF')

def page(spec,token='',offline=False,codex=False,auto_link=False):
    profile=({'installed':False,'printer':None,'nozzle':None,'bed':None} if offline else bambu.status())
    boot=dict(templates=TEMPLATES,profile=profile,spec=spec,token=token,
              codexChat=codex and not offline, codexPanel=auto_link and not offline,
              library=not offline, teaExample=not offline and TEA.is_file())
    html=(ROOT/'web/index.html').read_text(encoding='utf-8')
    if offline:
        notice=(ROOT/'web/THREE-LICENSE.txt').read_text(encoding='utf-8')
        own_license=(ROOT/'LICENSE').read_text(encoding='utf-8')
        html=html.replace('<!doctype html>', '<!doctype html>\n<!--\n'+own_license+'\n'+notice+'\n-->')
        boot['examples']={}
        for key in TEMPLATES:
            m=model({'key':key},profile)
            m['files']={fmt:base64.b64encode(formats3d.encode(m['parts'],fmt)).decode() for fmt in ('3mf','stl')}
            boot['examples'][key]=m
        html=html.replace('<script src="studio.js"></script>','<script>'+(ROOT/'web/studio.js').read_text(encoding='utf-8').replace('</script>','<\\/script>')+'</script>')
    return html.replace('/*BOOT*/',json.dumps(boot,ensure_ascii=False).replace('<','\\u003c')).encode()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data,ctype='application/json'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',ctype)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        try:
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):
            self.close_connection=True
    def host_ok(self):return self.headers.get('Host')==self.server.host
    def do_GET(self):
        if not self.host_ok():return self.reply(403,{})
        if self.path in ('/', '/tea-jar'):
            spec=initial(TEA) if self.path=='/tea-jar' else self.server.spec
            return self.reply(200,page(spec,self.server.token,
                codex=getattr(self.server,'codex',False),auto_link=getattr(self.server,'auto_link',False)),'text/html; charset=utf-8')
        if self.path=='/orbit-example.mp4':
            sample=ROOT/'02-assets'/'环拍测试'/'双层椭圆台-合成环拍.mp4'
            if sample.is_file():return self.reply(200,sample.read_bytes(),'video/mp4')
        if self.path=='/studio.js':return self.reply(200,(ROOT/'web/studio.js').read_bytes(),'text/javascript')
        self.reply(404,{})
    def do_POST(self):
        movie=self.path=='/orbit-scan'
        mime='application/octet-stream' if movie else 'application/json'
        if (not self.host_ok() or self.headers.get('Origin')!='http://'+self.server.host or
            self.headers.get('X-Studio')!=self.server.token or self.headers.get_content_type()!=mime):
            return self.reply(403,{})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if movie:
                options=json.loads(self.headers.get('X-Orbit-Options','{}'))
                return self.reply(200,orbit.receive(self.rfile,n,options))
            if not 0<n<46*1024*1024:raise ValueError('请使用 32 MB 以内的模型')
            body=json.loads(self.rfile.read(n))
            if self.path=='/codex-chat':
                if not getattr(self.server,'codex',False):
                    raise ValueError('请在 Codex 工作台中发送')
                import select
                import socket
                def cancelled():
                    try:
                        return bool(select.select([self.connection],[],[],0)[0]) and not self.connection.recv(1,socket.MSG_PEEK)
                    except OSError:
                        return True
                data=codex_chat.turn(body,model,bambu.status(),cancelled)
            elif self.path.startswith('/agent-'):
                data=agent_bridge.route(self.server,self.path[7:],body,model)
            else:
                data=execute(self.path[1:],body)
            self.reply(200,data,'application/octet-stream' if isinstance(data,bytes) else 'application/json')
        except Exception as e:self.reply(400,dict(error=str(e)[:300]))
def serve(spec,browser=True,port=0,ready=None,codex=False):
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        server.codex=codex
        server.auto_link=codex and ready is not None
        server.token=secrets.token_urlsafe(32)
        server.host='127.0.0.1:'+str(server.server_port);server.spec=spec
        url='http://'+server.host+'/'
        print('Alpha-X 3D Studio   '+url+'   关闭此窗口或按 Ctrl+C 停止',flush=True)
        if ready is not None:ready(server)
        if browser:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:agent_bridge.close(server)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['serve','templates','status','preview','save','cad','slice','open','offline'],default='serve',nargs='?')
    parser.add_argument('--input');parser.add_argument('--key',choices=[*TEMPLATES,'custom','trace','multiview'])
    parser.add_argument('--params',type=json.loads);parser.add_argument('--out',type=Path);parser.add_argument('--no-browser',action='store_true')
    chat=parser.add_mutually_exclusive_group()
    chat.add_argument('--local-only',action='store_true',help='Use the offline rule parser for the text box')
    chat.add_argument('--codex',action='store_true',help='Use a signed-in Codex CLI for the text box')
    a=parser.parse_args()
    if a.input and a.key:parser.error('请只用 --input 或 --key')
    spec=initial(a.input)
    if a.key:spec['key']=a.key
    if a.params:spec.setdefault('params',{}).update(a.params)
    if a.action=='serve':
        use_codex=a.codex
        if not a.local_only and not use_codex:
            try:
                codex_chat.cli()
                use_codex=True
            except ValueError:
                pass
        return serve(spec,not a.no_browser,codex=use_codex)
    if a.action=='offline':return (ROOT/'离线样例.html').write_bytes(page({'key':'tray','params':{}},offline=True))
    if a.action=='templates':r=TEMPLATES
    elif a.action=='status':r=bambu.status()
    elif a.action=='preview':r=execute('preview',spec)['stats']
    else:r=execute(a.action,spec,a.out)
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('3D Studio · '+str(e))
