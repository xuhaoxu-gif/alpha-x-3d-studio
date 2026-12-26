"""Local, real codec tests. All imagery is synthetic."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import numpy as np

import formats3d
import orbit
import orbit_fixture as fixture
from orbit_benchmark import design,measure,top_view,compare
import studio


def ffmpeg(*args):
    subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-n',*map(str,args)],check=True)


class Angles(unittest.TestCase):
    def test_interpolation_and_focus(self):
        np.testing.assert_allclose(orbit._angles([1,2,3.5,5,7,10],1,10,[2,5,7]),
                                   [0,90,135,180,270,360])
        np.testing.assert_allclose(orbit._angles([2,4,7],0,10,[None,4,None]),[90,180,270])
        for times in ([2,1,3],[None,12,None],[0,1,3],[]):
            with self.assertRaises(ValueError):
                orbit._angles([1,2,3],0,10,times)
        records=[dict(angle=a,focus=s) for a,s in [(0,10),(2,900),(44,110),(48,100)]]
        self.assertEqual([r['angle'] for r in orbit._pick(records,8)],[2,44])
        for angles in ([0,10,20,30,40,50],[0,0,60,120,180,240,300],[0,90,180,270]):
            with self.assertRaises(ValueError):
                orbit._coverage(angles)

    def test_projection_direction_and_oblique_views(self):
        # A diagonal view clips opposite corners of a square. Reversing the
        # orbit direction must change which diagonal is cut.
        frames=[dict(time=i,angle=a,view=dict(aspect=.8 if a==45 else 1,
                 rings=[[[0,0],[1,0],[1,1],[0,1]]])) for i,a in enumerate([0,45,90,135,180,270])]
        def hull(direction):
            obj,_=orbit.hull(dict(width=100,orbit=dict(direction=direction,frames=frames)))
            v=np.array(obj.to_mesh64().vert_properties)
            return np.ptp(v[:,0]+v[:,1]),np.ptp(v[:,0]-v[:,1])
        a,b=hull('right')
        c,d=hull('left')
        self.assertLess(a,b)
        np.testing.assert_allclose([a,b],[d,c],atol=.001)

    def test_upload_guard_and_cleanup(self):
        for size in (0,orbit.MAX_BYTES+1,32):
            with self.assertRaises(ValueError):
                orbit.receive(io.BytesIO(b'abc'),size,{})
        files=[]
        def fail(path,opts):
            files.append(path)
            self.assertEqual(path.read_bytes(),b'data')
            raise ValueError('解码错误')
        with patch('orbit.analyse',side_effect=fail),self.assertRaisesRegex(ValueError,'解码错误'):
            orbit.receive(io.BytesIO(b'data'),4,{})
        self.assertFalse(files[0].parent.exists())
        self.assertFalse(orbit.SCAN.locked())

    def test_local_origin_and_session(self):
        host='127.0.0.1:34567'
        origin='http://'+host
        def post(url=origin,token='ok',mime='application/octet-stream',hostname=host):
            h=studio.BaseHTTPRequestHandler.MessageClass()
            for key,value in [('Host',hostname),('Origin',url),('X-Studio',token),('Content-Type',mime),
                              ('X-Orbit-Options','{"count":12}'),('Content-Length','3')]:
                h[key]=value
            status=[]
            handler=SimpleNamespace(path='/orbit-scan',headers=h,host_ok=lambda:hostname==host,
                server=SimpleNamespace(host=host,token='ok'),rfile=io.BytesIO(b'mov'),
                reply=lambda code,data:status.append(code))
            studio.Handler.do_POST(handler)
            return status[0]
        with patch('orbit.receive',return_value={}) as read:
            for args in (dict(token=''),dict(url='null'),dict(mime='application/json'),dict(hostname='localhost')):
                self.assertEqual(post(**args),403)
            read.assert_not_called()
            self.assertEqual(post(),200)
            self.assertEqual(read.call_args.args[1:],(3,{'count':12}))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'需要 FFmpeg 和 ffprobe')
class Movies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scan=orbit.analyse(fixture.SAMPLE,{})

    def test_video_selection(self):
        r=self.scan
        self.assertEqual((r['sampled'],len(r['frames'])),(96,16))
        self.assertFalse(r['warnings'])
        self.assertLessEqual(r['maxGap'],30)
        for frame in r['frames']:
            self.assertAlmostEqual(frame['time']*45,frame['angle'],delta=.01)
            self.assertEqual(frame['view']['frameSize'],[640,360])
            self.assertTrue(frame['thumbnail'] and frame['focus']>0)
        # Seek to a nonzero start. Selected timestamps stay in source time.
        clip=orbit.analyse(fixture.SAMPLE,dict(count=12,start=1,end=7,anchors=[2.5,4,5.5]))
        self.assertTrue(all(1<=f['time']<7 for f in clip['frames']))
        self.assertAlmostEqual(clip['frames'][0]['time'],1,delta=.1)

    def test_invalid_or_static(self):
        for options in (dict(count=7),dict(end=1.1),dict(start=-1),dict(end=90),dict(threshold=255)):
            with self.assertRaises(ValueError):
                orbit.analyse(fixture.SAMPLE,options)
        with self.assertRaisesRegex(ValueError,'无法解码'):
            orbit.receive(io.BytesIO(b'bad'),3,{})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'still.mp4'
            ffmpeg('-f','lavfi','-i','color=c=white:s=320x180:d=3:r=24','-c:v','libx264',path)
            with self.assertRaisesRegex(ValueError,'视角变化'):
                orbit.analyse(path,{})

    def test_orientation(self):
        with tempfile.TemporaryDirectory() as folder:
            raw=Path(folder)/'portrait.mov'
            mov=Path(folder)/'rotated.mov'
            ffmpeg('-i',fixture.SAMPLE,'-vf','transpose=clock','-c:v','libx264','-crf','16',raw)
            ffmpeg('-display_rotation','90','-i',raw,'-c:v','copy',mov)
            turned=orbit.analyse(mov,{})
            self.assertEqual(turned['frames'][0]['view']['aspect'],2)
            self.assertEqual(len(measure(design(turned))['parts_mm']),2)

    def test_hevc_mov(self):
        encoders=subprocess.check_output(['ffmpeg','-hide_banner','-encoders'])
        if b'libx265' not in encoders:
            self.skipTest('此 FFmpeg 未配备 HEVC 编码器')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'phone.mov'
            ffmpeg('-i',fixture.SAMPLE,'-c:v','libx265','-tag:v','hvc1','-preset','veryfast',
                   '-x265-params','log-level=error','-crf','17',path)
            scan=orbit.analyse(path,{})
            self.assertEqual(len(scan['frames']),16)
            self.assertLess(measure(design(scan))['absolute_volume_error_pct'],3)

    def test_known_solid(self):
        records=compare()['results']
        self.assertGreater(records['four_views']['absolute_volume_error_pct'],10)
        for name in ('orbit_16','orbit_24','orbit_16_with_top'):
            row=records[name]
            self.assertLess(row['absolute_volume_error_pct'],2)
            np.testing.assert_allclose(row['parts_mm'],[[120,84,12],[64,36,48]],atol=.35)
        self.assertLess(records['orbit_16']['absolute_volume_error_pct'],records['orbit_8']['absolute_volume_error_pct'])

    def test_uneven_motion_and_perspective(self):
        r=orbit.analyse(fixture.PERSPECTIVE,{})
        np.testing.assert_allclose(r['inferred'],fixture.TIMES,atol=.18)
        self.assertIsNone(self.scan['inferred'])
        corrected=design(r,straight=True)
        info=studio.model(corrected,{})['multiview']
        self.assertTrue(info['orbit']['straight'])
        estimate=measure(corrected)
        np.testing.assert_allclose(estimate['parts_mm'],[[120,84,12],[64,36,48]],atol=.65)
        self.assertLess(estimate['absolute_volume_error_pct'],3)
        manual=orbit.analyse(fixture.PERSPECTIVE,{'anchors':fixture.TIMES})
        self.assertIsNone(manual['inferred'])
        normal=orbit.analyse(fixture.PERSPECTIVE,{'calibrate':False})
        self.assertIsNone(normal['inferred'])
        self.assertGreater(measure(design(normal))['absolute_volume_error_pct'],10)
        # A tiny volume error alone does not validate a joint height.
        raw=studio.model(design(r),{})['multiview']
        self.assertTrue(any('斜度' in w for w in raw['warnings']))
        self.assertGreater(raw['components'][0]['size'][2],14)
        self.assertIsNone(orbit._straight_walls(self.scan['frames']))

    def test_revise_and_export(self):
        spec=design(self.scan)
        p=spec['params']
        p['orbit']['frames'].pop(1)
        p['orbit']['top']=top_view()
        src=studio.model(spec,{})['multiview']
        self.assertEqual(src['orbit']['count'],15)
        self.assertTrue(src['orbit']['top'])
        p['edits']={'0':dict(name='底座',size=[120,84,15],bore=5)}
        result=studio.model(spec,{})
        self.assertEqual(result['multiview']['components'][1],src['components'][1])
        with zipfile.ZipFile(io.BytesIO(studio.execute('part-files',spec))) as z:
            self.assertEqual(json.loads(z.read('design.json')),spec)
            self.assertNotIn(b'thumbnail',z.read('design.json'))
            for fmt in ('stl','3mf'):
                for name,height in [('original',60),('part-01',15),('part-02',src['components'][1]['size'][2])]:
                    parts=formats3d.decode(z.read(name+'.'+fmt),fmt)
                    decoded=studio.metrics(parts,{})
                    self.assertTrue(decoded['closed'])
                    self.assertAlmostEqual(decoded['size'][2],height,places=3)
                    self.assertAlmostEqual(min(v[2] for v in parts[0]['vertices']),0,places=5)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(studio.execute('cad',spec,Path(folder))['path'])
            self.assertEqual(studio.initial(path/'design.json'),spec)
            self.assertIn('环拍使用 15 帧',(path/'制作说明.md').read_text())
            self.assertIn(b'FACETED_BREP(', (path/'model.step').read_bytes())
        p.update(part=0)
        self.assertEqual(studio.model(spec,{})['stats']['size'],[120,84,15])

    def test_sparse_and_invalid_views(self):
        spec=design(self.scan)
        p=spec['params']
        p['height']=p['depth']=None
        result=studio.model(spec,{})['multiview']
        self.assertTrue(any('估算' in t for t in result['warnings']))
        np.testing.assert_allclose(result['size'],[120,84,60],atol=.1)
        for key,value in [('direction','unknown'),('frames',[]),('frames',[None]*8),('frames',p['orbit']['frames'][:7])]:
            with self.assertRaises(ValueError):
                orbit.hull({**p,'orbit':{**p['orbit'],key:value}})
        p['orbit']['frames'][0]['view']['rings']=[[[0,0],[1,1],[0,1],[1,0]]]
        with self.assertRaisesRegex(ValueError,'自交'):
            orbit.hull(p)


if __name__=='__main__':
    unittest.main()
