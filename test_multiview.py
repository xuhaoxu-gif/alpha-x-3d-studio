"""Acceptance tests for orthographic reconstruction and independently printable parts."""
import base64
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

import formats3d
import multiview as mv
import studio
from test_geometry import inspect_mesh

BED={'bed':[256]*3}


def rect(x0=0,y0=0,x1=1,y1=1):
    return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]


def flip(path):
    return [[1-x,y] for x,y in path]


def example():
    profile=[[0,1],[1,1],[1,.8],[.65,.8],[.65,0],[.25,0],[.25,.8],[0,.8]]
    views=dict(front=dict(rings=[profile],aspect=2),
               back=dict(rings=[flip(profile)],aspect=2),
               side=dict(rings=[rect()],aspect=64/60),
               top=dict(rings=[rect()],aspect=120/64))
    return dict(views=views,width=120)


def model(p):
    return studio.model(dict(key='multiview',params=p),BED)


class FourViews(unittest.TestCase):
    def test_step_is_exact_and_mass_preserved(self):
        p=example()
        split=model(p)
        self.assertEqual(split['multiview']['size'],[120,64,60])
        self.assertEqual(split['multiview']['overlap'],100)
        self.assertEqual(split['multiview']['disconnected'],1)
        self.assertAlmostEqual(split['multiview']['suggestion']['at'],12,places=4)
        self.assertTrue(any('估算' in w for w in split['stats']['warnings']))
        self.assertEqual(split['stats']['parts'],2)
        for part,expected in zip(split['parts'],[[120,64,12],[48,64,48]]):
            vol,size=inspect_mesh(part)
            np.testing.assert_allclose(size,expected,atol=1e-5)
            self.assertAlmostEqual(vol,np.prod(expected),delta=.02)
        for cuts in ([],[dict(axis='z',at=12)]):
            result=model({**p,'cuts':cuts})
            self.assertEqual(result['stats']['volume'],split['stats']['volume'])
        self.assertEqual(model({**p,'cuts':[]})['stats']['parts'],1)

    def test_uses_all_views_and_left_right(self):
        p=example()
        v=p['views']
        # A through-hole visible only in the back still cuts the merged result.
        v['back']['rings'].append(rect(.5,.25,.6,.5))
        vol=model(p)['stats']['volume']
        self.assertAlmostEqual(vol,239.616-12*15*64/1000,places=3)
        v['top']['rings'].append(rect(.8,.3,.9,.5))
        self.assertAlmostEqual(model(p)['stats']['volume'],vol-12*12.8*12/1000,places=3)
        step=[[0,1],[1,1],[1,.8],[.5,.8],[.5,0],[.125,0],[.125,.8],[0,.8]]
        v['side']['rings']=[step]
        right=model(p)
        self.assertAlmostEqual(right['multiview']['components'][1]['size'][1],24,places=4)
        v['side']['rings']=[flip(step)]
        left=model({**p,'side':'left'})
        np.testing.assert_allclose(right['multiview']['offsets'],left['multiview']['offsets'],atol=1e-4)
        self.assertEqual(right['stats']['volume'],left['stats']['volume'])

    def test_disconnected_parts_and_manual_planes(self):
        p=example()
        for key in ('front','back','top'):
            p['views'][key]['rings']=[rect(0,0,.375,1),rect(.625,0,1,1)]
        result=model(p)
        self.assertEqual(result['multiview']['disconnected'],2)
        self.assertIsNone(result['multiview']['suggestion'])
        self.assertEqual(result['stats']['parts'],2)
        p['cuts']=[dict(axis='x',at=20),dict(axis='y',at=32)]
        sliced=model(p)
        self.assertEqual(sliced['stats']['parts'],6)
        self.assertAlmostEqual(result['stats']['volume'],sliced['stats']['volume'],places=3)
        for part in sliced['parts']:
            inspect_mesh(part)

    def test_independent_edits_and_offsets(self):
        p=example()
        unchanged=model({**p,'part':1})['parts']
        p['edits']={'0':dict(name='底座',size=[120,64,15],bore=6,x=-15)}
        corrected=model(p)
        self.assertTrue(any('重叠' in w for w in corrected['stats']['warnings']))
        self.assertEqual(model({**p,'part':1})['parts'],unchanged)
        p['edits']['0']['offset']=[0,0,-1.5]
        self.assertFalse(any('重叠' in w for w in model(p)['stats']['warnings']))
        base=model({**p,'part':0})
        self.assertEqual(base['stats']['size'],[120,64,15])
        self.assertLess(base['stats']['volume'],115.2)
        self.assertEqual(base['parts'][0]['name'],'底座')
        inspect_mesh(base['parts'][0])

    def test_download_save_and_reopen(self):
        spec=dict(key='multiview',params=example())
        with patch.object(studio.bambu,'status',return_value=BED), TemporaryDirectory() as tmp:
            path=Path(studio.execute('cad',spec,Path(tmp))['path'])
            self.assertEqual(studio.initial(path/'design.json'),spec)
            self.assertTrue((path/'reconstruction.json').is_file())
            self.assertEqual((path/'model.step').read_bytes().count(b'FACETED_BREP('),2)
            with zipfile.ZipFile(io.BytesIO(studio.execute('part-files',spec))) as files:
                self.assertEqual(len(files.namelist()),8)
                self.assertEqual(json.loads(files.read('design.json')),spec)
                original=formats3d.decode(files.read('original.3mf'),'3mf')
                self.assertEqual(studio.metrics(original,BED)['size'],[120,64,60])
                self.assertEqual(len(original),1)
                for i in (1,2):
                    ref=model({**spec['params'],'part':i-1})['stats']
                    for fmt in ('stl','3mf'):
                        name=f'part-{i:02}.{fmt}'
                        decoded=formats3d.decode(files.read(name),fmt)
                        self.assertEqual(len(decoded),1)
                        observed=studio.metrics(decoded,BED)
                        self.assertTrue(observed['closed'])
                        self.assertEqual(observed['size'],ref['size'])
                        self.assertAlmostEqual(observed['volume'],ref['volume'],places=3)
                        self.assertTrue((path/'parts'/name).is_file())

    def test_impossible_inputs(self):
        p=example()
        for bad in [dict(width=0),dict(height=float('inf')),dict(side='up'),
                    dict(part=-1),dict(part=True),dict(views={}),dict(edits={'2':{}}),
                    dict(cuts=[dict(axis='z',at=60)]),dict(cuts=[dict(axis='x',at=1)]*7),
                    dict(edits={'0':{'size':[-1,8,2]}}),dict(edits={'0':{'bore':99}})]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                model({**p,**bad})
        p['views']['back']['rings']=[rect(0,0,.15,1)]
        with self.assertRaisesRegex(ValueError,'重合'):
            model(p)

    def test_automatic_fallback_does_not_override_manual_cut(self):
        with patch.object(mv,'_bisect',side_effect=ValueError('bad plane')):
            r=model(example())
            self.assertEqual(len(r['parts']),1)
            self.assertTrue(any('保留原始' in s for s in r['stats']['warnings']))
            with self.assertRaises(ValueError):
                model({**example(),'cuts':[dict(axis='z',at=12)]})

    def test_four_compressed_images(self):
        import cv2
        views={}
        for key,label in zip(mv.VIEWS,('正面','背面','右侧','顶部')):
            rgb=cv2.imread(str(studio.ROOT/'02-assets'/'四视图测试'/(label+'.jpg')))
            self.assertIsNotNone(rgb)
            h,w=rgb.shape[:2]
            k=min(960/w,640/h)
            rgb=cv2.resize(rgb,(round(w*k),round(h*k)),interpolation=cv2.INTER_AREA)
            h,w=rgb.shape[:2]
            views[key]=studio.execute('silhouette',dict(width=w,height=h,
                        rgb=base64.b64encode(rgb[:,:,::-1].tobytes()).decode()))
        self.assertNotIn('rgb',json.dumps(views))
        p=dict(views=views,width=120,depth=64,height=60)
        result=model(p)
        np.testing.assert_allclose(result['multiview']['size'],[120,64,60],atol=.1)
        self.assertGreater(result['multiview']['overlap'],95)
        self.assertEqual(len(result['parts']),2)
        self.assertAlmostEqual(result['stats']['volume'],model({**p,'cuts':[]})['stats']['volume'],delta=.002)
        for part in result['parts']:
            inspect_mesh(part)
            for fmt in ('stl','3mf'):
                mesh=formats3d.decode(formats3d.encode([part],fmt),fmt)
                self.assertTrue(studio.metrics(mesh,BED)['closed'])


if __name__=='__main__':
    unittest.main()
