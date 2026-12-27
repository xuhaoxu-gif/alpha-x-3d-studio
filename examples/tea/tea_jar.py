"""茶叶罐 · Alpha-X 3D Studio. Run from this project with Python 3 and numpy.
Use a fresh output directory for each revision. Dimensions in mm; right-handed Z-up.
"""
from pathlib import Path
import argparse, sys, base64, json, math
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import formats3d, studio

# H may be increased to change capacity. Changing the mouth needs a matching seal.
H=100.0
TOP=H-3.0
SHOULDER=TOP-18.8
ENTRY=TOP-17.6
BORE=36.0
OUTER=46.0
INNER=42.6
ROOT_R=41.6
LEAD=6.0
TOOTH=1.4
FLANK=1.6
RING_ID=75.0
CORD=2.5
CHANNEL_W=3.4
CHANNEL_D=2.0
MID=(RING_ID+CORD)/2
GI,GO=MID-CHANNEL_W/2,MID+CHANNEL_W/2
N=320
A=np.arange(N)*2*np.pi/N
POS=np.column_stack((np.cos(A),np.sin(A)))
def flute(r,d,n):
    return r-d*(.5-.5*np.cos(n*A))

def thread(z,female,clearance):
    # The underside of the cap is the axial datum. Ends fade with a conical envelope.
    phase=(z-TOP+4.6-A*LEAD/(2*np.pi)+LEAD/2)%LEAD-LEAD/2
    crest=.5+(.16 if female else 0)
    tooth=TOOTH*np.clip(1-(np.abs(phase)-crest)/FLANK,0,1)
    if female:
        relief=TOOTH*np.clip(1-min(z-ENTRY,TOP-z)/1.8,0,1)
        return ROOT_R+clearance+np.maximum(tooth,relief)
    fade=TOOTH*np.clip(min(z-(TOP-17.5),TOP-1.75-z)/1.75,0,1)
    return ROOT_R+np.minimum(tooth,fade)

def revolve(name,profile,open_tube=False):
    # Traverse the section from underside to exterior, then back down the interior.
    verts=[]; faces=[]
    def band(n,j):
        for i in range(N):
            k=(i+1)%N
            faces.extend([[n+i,n+k,j+k],[n+i,j+k,j+i]])
    for r,z in profile:
        v=np.empty((N,3))
        v[:,:2]=POS*np.broadcast_to(r,(N,))[:,None]
        v[:,2]=z
        m=len(verts)
        if m:band(m-N,m)
        verts.extend(v.round(6).tolist())
    if open_tube:band(m,0)
    else:
        p=len(verts)
        verts.extend([[0,0,round(float(profile[0][1]),6)],[0,0,round(float(profile[-1][1]),6)]])
        for i in range(N):
            k=(i+1)%N
            faces.extend([[p,k,i],[p+1,m+i,m+k]])
    return dict(name=name,vertices=verts,faces=faces)

def body(short=False):
    b=SHOULDER
    if short:
        low=b-2
        section=[(45.35,low),(45.9,low+.65),(46,b-.9)]
    else:
        section=[(44,0),(45.2,1.25),(45.72,2),(45.94,2.6),(46,3.2),
                 (46,6),(45.6,6.48),(45.6,7.08),(46,7.56),(46,8.4),
                 (flute(46,.42,40),9.6),(flute(46,.76,40),11),
                 (flute(46,.76,40),b-10),(flute(46,.42,40),b-8.6),(46,b-7.4),
                 (46,b-6.5),(45.6,b-6.02),(45.6,b-5.42),(46,b-4.94),(46,b-.9)]
    section += [(45.86,b-.48),(45.55,b-.17),(45.1,b),(ROOT_R+.3,b),(ROOT_R,b+.3)]
    section += [(thread(z,False,0),z) for z in np.linspace(TOP-17.5,TOP-1.75,64)]
    # Ring groove has small entry bevels and square 3.4 mm x 2 mm nominal section.
    section += [(ROOT_R,TOP-.45),(ROOT_R-.45,TOP),(GO+.12,TOP),(GO,TOP-.12),
                (GO,TOP-CHANNEL_D),(GI,TOP-CHANNEL_D),(GI,TOP-.12),
                (GI-.12,TOP),(BORE+.4,TOP),(BORE,TOP-.4)]
    if short:
        section += [(BORE,low+.4),(BORE+.4,low)]
        return revolve('配合试环 · 保留完整罐口',[(r,z-low) for r,z in section],True)
    section += [(BORE,b-2.7),(BORE+.15,b-3.3),(INNER-.3,b-11.0),(INNER,b-11.8),
                (INNER,6.2),(INNER-.1,5.43),(INNER-.4,4.7),(INNER-.88,4.08),
                (INNER-1.5,3.6),(INNER-2.23,3.3),(INNER-3,3.2)]
    return revolve('罐身 · 内口 72 mm',section)

def lid(clearance):
    # Build upside-down for printing. Rx(180) maps the cap back to assembly.
    skirt=H-ENTRY
    section=[(44.6,0),(45.6,1.1),(45.9,1.62),(46,2.15),(46,3.1),
             (flute(46,.52,64),4.4),(flute(46,.52,64),skirt-4.4),
             (46,skirt-3.1),(46,skirt-.85),(45.8,skirt-.4),(45.35,skirt),
             (ROOT_R+TOOTH+clearance+.36,skirt)]
    for z in np.linspace(ENTRY+.4,TOP,70):
        # thread samples are defined in the shared assembly frame
        radii=thread(z,True,clearance)
        if z<ENTRY+.9:radii=np.maximum(radii,ROOT_R+TOOTH+clearance-.04)
        section.append((radii[(-np.arange(N))%N],H-z))
    return revolve('旋盖 · 右旋 6 mm',section)

def move(part,dx=0,dz=0,flip=False):
    v=np.array(part['vertices'])
    if flip: v[:,1:]*=-1
    v[:,0]+=dx;v[:,2]+=dz
    return dict(part,vertices=v.round(6).tolist())

def geometry(out,clearance):
    assert H>=65 and .25<=clearance<=.55
    assert GI-BORE>=1 and ROOT_R-GO>=1
    a=body(); c=lid(clearance); t=body(True)
    bed=[move(a,-51),move(c,51)]
    data=formats3d.encode(bed,'3mf')
    (out/'茶叶罐.3mf').write_bytes(data)
    for name,part in [('罐身',a),('旋盖',c),('短罐口试环',t)]:
        (out/(name+'.stl')).write_bytes(formats3d.encode([part],'stl'))
    (out/'先试配合.3mf').write_bytes(formats3d.encode([move(t,-51),move(c,51)],'3mf'))
    spec=dict(key='mesh',assembly=dict(kind='screw-cap',roof=(H-TOP)/(H-ENTRY),mouthRatio=BORE/OUTER),params=dict(split=True,scale=100),format='3mf',
              data=base64.b64encode(data).decode(),notes=[])
    (out/'design.json').write_text(json.dumps(spec,ensure_ascii=False),encoding='utf-8')
    model=studio.model(spec,{"bed":[256,256,256]})
    print('Studio',model['stats'],flush=True)
    assert len(model['components'])==2 and model['stats']['closed']
    return [a,c,t],model['stats']

def main():
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path,help='新建的版本目录')
    p.add_argument('--clearance',type=float,default=.4,help='螺纹单边径向间隙 mm')
    args=p.parse_args()
    dest=args.directory
    dest.mkdir(exist_ok=True,parents=True)
    if any((dest/x).exists() for x in ('design.json','茶叶罐.3mf','先试配合.3mf','罐身.stl','旋盖.stl','短罐口试环.stl')):
        p.error('请使用新的目录，保留已有模型。')
    parts,stats=geometry(dest,args.clearance)
    from verify_jar import verify
    verify(dest,args.clearance,parts,stats)

if __name__=='__main__':main()
