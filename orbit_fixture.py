"""Reproducible orthographic orbit of two stacked elliptical cylinders, units mm."""
from pathlib import Path
import math
import subprocess
import tempfile
import shutil

import cv2 as cv
import numpy as np


DIMENSIONS=((60,42,0,12),(32,18,12,60))
VOLUME=sum(math.pi*a*b*(top-base) for a,b,base,top in DIMENSIONS)/1000
SAMPLE=Path(__file__).resolve().parent/'02-assets'/'环拍测试'/'双层椭圆台-合成环拍.mp4'


def render(angle=None):
    rgb=np.full((540,960,3),245,np.uint8)
    scale=6
    if angle is None:
        for (a,b,_,_),color in zip(DIMENSIONS,((33,88,151),(165,86,32))):
            cv.ellipse(rgb,(480,270),(a*scale,b*scale),0,0,360,color,-1,cv.LINE_AA)
        return rgb
    t=math.radians(angle)
    u=np.array([math.cos(t),math.sin(t)])
    towards=np.array([math.sin(t),-math.cos(t)])
    phi=np.linspace(0,2*math.pi,241)
    loop=np.column_stack((np.cos(phi),np.sin(phi)))
    for (a,b,z1,z2),material in zip(DIMENSIONS,([47,110,167],[181,90,35])):
        xy=loop*[a,b]
        normals=loop/[a,b]
        normals/=np.linalg.norm(normals,axis=1)[:,None]
        projected=np.rint(480+scale*(xy@u)).astype(int)
        lower,upper=450-scale*z1,450-scale*z2
        for i,(left,right) in enumerate(zip(projected,projected[1:])):
            normal=normals[i]
            if normal@towards<0:continue
            light=.68+.26*(normal@towards)-.10*(normal@u)
            color=tuple(int(v*light) for v in material)
            if 158<=i<164 or 20<=i<24:
                color=(27,51,70)
            cv.rectangle(rgb,(left,upper),(right,lower),color,-1)
    return rgb


PERSPECTIVE=SAMPLE.with_name('双层椭圆台-变速透视环拍.mp4')
TIMES=[1.6,4.4,6.8]


def perspective(i,distance=760,pitch=1.0):
    t=i/24
    theta=math.radians(float(np.interp(t,[0,*TIMES,8],[0,90,180,270,360])))
    elevation=math.radians(pitch+.3*math.sin(4*t))
    # Camera points to the centre, with varying distance and framing.
    a,b=math.cos(theta),math.sin(theta)
    c,s=math.cos(elevation),math.sin(elevation)
    camera=np.array([[a,b,0.],[-s*b,s*a,c],[c*b,-c*a,s]])
    focal=distance*5.6
    radius=distance*(1+.04*math.sin(t*5))
    centre=np.array([480+9*math.sin(3*t),270+6*math.sin(2*t)])
    rgb=np.full((540,960,3),240,np.uint8)
    phi=np.linspace(0,2*math.pi,96)
    for (u,v,l,h),material in zip(DIMENSIONS,((41,107,164),(184,86,34))):
        shape=np.vstack([np.column_stack((u*np.cos(phi),v*np.sin(phi),np.full_like(phi,z-30))) for z in [l,h]])
        coords=shape@camera.T
        pixels=centre+coords[:,:2]*[focal,-focal]/(radius-coords[:,2:])
        cv.fillConvexPoly(rgb,cv.convexHull(np.rint(pixels).astype('int32')),material,cv.LINE_AA)
    return rgb

def create(path=SAMPLE,codec='libx264',static=False,handheld=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    args=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-f','rawvideo',
          '-s','960x540','-r','24','-pix_fmt','rgb24','-i','pipe:0','-an','-c:v',codec,
          '-pix_fmt','yuv420p','-crf','19' if handheld else '17','-preset','veryfast','-movflags','+faststart']
    if codec=='libx265':args+=['-tag:v','hvc1','-x265-params','log-level=error']
    with tempfile.TemporaryDirectory() as temp:
        movie=Path(temp)/('sample'+path.suffix)
        with subprocess.Popen([*args,str(movie)],stdin=subprocess.PIPE) as proc:
            for i in range(192):
                rgb=perspective(i) if handheld else render(0 if static else 360*i/192)
                proc.stdin.write(rgb.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError('无法创建测试视频')
        with movie.open('rb') as src,path.open('xb') as dest:
            shutil.copyfileobj(src,dest)



if __name__=='__main__':
    if not SAMPLE.exists():create()
    if not PERSPECTIVE.exists():create(PERSPECTIVE,handheld=True)
    print(SAMPLE, 'analytic volume (cm³)',round(VOLUME,5))
