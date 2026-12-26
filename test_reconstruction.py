"""Local regression cases for image recognition, tracing and sample disassembly."""
import base64
import importlib.util
import json
import tempfile
import unittest
from math import pi
from pathlib import Path

import numpy as np

import formats3d
import geometry
import reconstruction
import studio
from test_geometry import inspect_mesh

BED = {'bed':[256,256,256]}


def profile(rows, mm=100, points=None):
    return dict(key='trace',params=dict(source='hand',rows=rows,mm=mm,points=points))


def pad(shape,z=4):
    return dict(shape=shape,height=z,op='add')


def cut(shape):
    return dict(shape=shape,op='cut')


def rgb(mask,mode='photo',dark=False):
    h,w=mask.shape
    bg,fg=([20,25,18],[208,207,204]) if dark else ([240,242,237],[24,52,118])
    pixels=np.where(mask[:,:,None],fg,bg).astype(np.uint8)
    return dict(width=w,height=h,rgb=base64.b64encode(pixels).decode(),mode=mode)


class Reconstruction(unittest.TestCase):
    def test_scale_cut_and_orientation(self):
        spec=profile([pad(['rect',250,250,400,200]),cut(['circle',140,200,20])],
                     mm=50,points=[[150,50],[350,50]])
        result=studio.model(spec,BED)
        volume,size=inspect_mesh(result['parts'][0])
        np.testing.assert_allclose(size,[100,50,4])
        self.assertAlmostEqual(volume,4*(5000-pi*25),delta=.3)
        v=np.array(result['parts'][0]['vertices'])
        self.assertTrue(np.all(v[np.abs(v[:,0])<49,1]>0))
        self.assertTrue(result['stats']['closed'])

    def test_different_heights_and_components(self):
        spec=profile([pad(['rect',250,280,400,220]),pad(['circle',250,280,80],12),
                      cut(['circle',250,280,30]),pad(['rect',700,275,100,60],2),
                      dict(op='ignore',shape=['circle',910,40,10])],mm=140)
        result=studio.model(spec,BED)
        self.assertEqual(result['stats']['size'],[140,44,12])
        self.assertEqual(result['stats']['parts'],2)
        volume,size=inspect_mesh(result['parts'][0])
        self.assertAlmostEqual(volume,80*44*4+pi*(16**2*8-6**2*12),delta=4)
        np.testing.assert_allclose(size,[80,44,12])
        self.assertAlmostEqual(inspect_mesh(result['parts'][1])[0],480)
        for fmt in ('stl','3mf'):
            data=formats3d.encode(result['parts'],fmt)
            parts=formats3d.split_parts(formats3d.decode(data,fmt))
            self.assertEqual(len(parts),2)
            self.assertEqual(studio.metrics(parts,BED)['size'],[140,44,12])
        self.assertEqual(formats3d.encode(result['parts'],'step').count(b'FACETED_BREP('),2)

    def test_cut_splits_base_and_overlap_merges(self):
        p=profile([pad(['rect',250,250,300,200]),pad(['rect',400,250,100,200],9),
                   cut(['rect',180,250,10,230])],70)
        a,b=studio.model(p,BED)['parts']
        self.assertAlmostEqual(inspect_mesh(a)[0],15*40*4)
        self.assertAlmostEqual(inspect_mesh(b)[0],33*40*4+20*40*9)

    def test_unsafe_and_invalid(self):
        base=pad(['rect',120,140,100,100])
        for p in [profile([]),profile([base]*49),profile([base],0),profile([base],float('nan')),
                  profile([base],10,[[1,1],[2,1]]),profile([base],100,[[0,0],[4,0]]),
                  profile([pad(['poly',[10,10],[90,90],[10,90],[90,10]])]),
                  profile([pad(['rect',10,10,80,80])]),profile([pad(['circle',40,40,20],0)]),
                  profile([cut(['circle',100,100,20])]),profile([base,cut(base['shape'])]),
                  profile([base,cut(['circle',490,350,10])]),profile([dict(op='bad')])]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                studio.model(p,BED)
        for args in [{},dict(width=20,height=20,rgb='x'*1600,mode='invalid'),
                     dict(width=960,height=800,rgb='',mode='photo'),
                     dict(width=20,height=20,rgb='?'*1600,mode='photo')]:
            with self.assertRaises(ValueError):
                reconstruction.recognise(args)

    def test_project_roundtrip(self):
        p=profile([pad(['rect',120,140,100,100])])
        with tempfile.TemporaryDirectory() as root:
            result=studio.model(p,BED)
            path=studio.project(p,result,BED,Path(root),True)
            self.assertEqual(studio.initial(path/'design.json'),p)
            self.assertTrue(json.loads((path/'check.json').read_text())['stats']['closed'])
            self.assertIn('切孔前总宽 100 mm',(path/'制作说明.md').read_text())
            self.assertNotIn('rgb',(path/'design.json').read_text())

    def test_split_hinge_select_only_one(self):
        for fmt in ('stl','3mf'):
            raw=formats3d.encode(geometry.make('hinge'),fmt)
            spec=dict(key='mesh',format=fmt,data=base64.b64encode(raw).decode(),params={'split':True})
            result=studio.model(spec,BED)
            self.assertEqual(len(result['components']),3)
            for i,component in enumerate(result['components']):
                spec['params']['part']=i
                selected=studio.model(spec,BED)
                self.assertEqual(selected['stats']['size'],component['size'])
                self.assertEqual(len(selected['parts']),1)
                inspect_mesh(selected['parts'][0])
            for index in (3,-1,False,'0'):
                spec['params']['part']=index
                with self.assertRaises(ValueError):
                    studio.model(spec,BED)

    def test_split_rejects_open_and_reversed(self):
        for mode in ('open','reversed'):
            mesh=geometry.make('spacer')
            faces=mesh[0]['faces']
            if mode=='open':faces.pop()
            else:
                for f in faces:f.reverse()
            with self.assertRaises(ValueError):
                formats3d.split_parts(mesh)


@unittest.skipUnless(importlib.util.find_spec('cv2'), '自动提取需要本机 OpenCV')
class Recognition(unittest.TestCase):
    def test_silhouette_with_hole_and_island(self):
        y,x=np.mgrid[:400,:600]
        mask=((x>=50)&(x<=350)&(y>=60)&(y<=340)&((x-150)**2+(y-200)**2>40**2))
        mask|=(x-480)**2+(y-200)**2<55**2
        mask[8,9]=True
        for dark in (True,False):
            data=rgb(mask,dark=dark)
            result=studio.execute('recognise',data)
            rows=result['rows']
            self.assertEqual([r['op'] for r in rows],['add','add','cut'])
            self.assertEqual(rows[-1]['shape'][0],'circle')
            for row in rows:row['height']=6
            parts=studio.model(profile(rows,mm=97),BED)['parts']
            self.assertEqual(len(parts),2)
            for p in parts:inspect_mesh(p)
            data['threshold']=254
            with self.assertRaises(ValueError): studio.execute('recognise',data)

    def test_sketch_pair_stroke_edges(self):
        y,x=np.mgrid[:360,:580]
        dist=np.hypot(x-290,y-180)
        mask=(abs(dist-125)<3)|(abs(dist-40)<3)
        result=studio.execute('recognise',rgb(mask,'sketch'))
        self.assertEqual([r['op'] for r in result['rows']],['add','cut'])
        self.assertEqual(result['rows'][0]['shape'][:3],['circle',480.,320.])
        with self.assertRaises(ValueError):
            studio.execute('recognise',rgb(np.zeros((100,100),bool)))


if __name__=='__main__':
    unittest.main()
