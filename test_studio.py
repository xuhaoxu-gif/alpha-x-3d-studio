import json, tempfile, unittest, io, pathlib
from types import SimpleNamespace
from unittest.mock import patch
import studio as s
class Studio(unittest.TestCase):
    def test_io(self):
        for key in [*s.TEMPLATES,'custom']:
            p={'key':key}
            if key=='custom':
                p=s.initial(s.ROOT/'examples'/'frame.json')
            ref=s.execute('preview',p)['stats']
            self.assertTrue(ref['closed'] and ref['volume']>0)
            for fmt in ('3mf','stl'):
                parts=s.formats3d.decode(s.execute(fmt,p),fmt)
                result=s.metrics(parts,{})
                self.assertTrue(result['closed'])
                self.assertAlmostEqual(ref['volume'],result['volume'],places=2)
                self.assertEqual(ref['size'],result['size'])
            self.assertIn(b'FACETED_BREP(',s.execute('step',p))
    def test_offline_demo_excludes_local_profile(self):
        with patch.object(s.bambu, 'status', side_effect=AssertionError('read local profile')):
            html=s.page(s.initial(),offline=True).decode()
        self.assertIn('three.js authors',html)
        self.assertIn('Alpha X Lab',html)
        self.assertNotIn('/*BOOT*/',html)
        self.assertNotIn('<script src="studio.js">',html)

    def test_public_examples(self):
        designs=list((s.ROOT/'examples').glob('*.json'))
        for path in designs:
            if path.name=='comparison.json':
                continue
            with self.subTest(example=path.name):
                stats=s.model(s.initial(path),{})['stats']
                self.assertTrue(stats['closed'] and stats['volume']>0)

    def test_projects(self):
        with tempfile.TemporaryDirectory() as root:
            p={'key':'mount','params':{'width':108}}
            a,b=[pathlib.Path(s.execute('save',p,pathlib.Path(root))['path']) for _ in range(2)]
            self.assertNotEqual(a,b)
            self.assertEqual(s.initial(a/'design.json'),p)
            self.assertEqual(s.execute('preview',s.initial(b/'model.3mf'))['stats']['size'][0],108)
    def test_http(self):
        class Request:
            def __init__(self,action='preview',origin='http://127.0.0.1:4567',token='xyz'):
                self.server=SimpleNamespace(host='127.0.0.1:4567',token='xyz')
                self.path='/'+action
                self.headers=s.BaseHTTPRequestHandler.MessageClass()
                self.headers['Host']=self.server.host
                self.headers['Origin']=origin
                self.headers['X-Studio']=token
                self.headers['Content-Type']='application/json'
                body=b'{"key":"tray"}'
                self.rfile=io.BytesIO(body)
                self.headers['Content-Length']=str(len(body))
            def reply(self,status,*args):self.status=status
            host_ok=s.Handler.host_ok
        for req,status in [(Request(),200),(Request(token=''),403),(Request(origin='https://example.org'),403),(Request('print'),400)]:
            s.Handler.do_POST(req)
            self.assertEqual(req.status,status)
    def test_bounds(self):
        with patch.object(s.bambu,'status',return_value={'bed':[180,180,180]}):
            with self.assertRaises(ValueError):
                s.execute('open',{'key':'tray','params':{'width':200}})
if __name__=='__main__':unittest.main()
