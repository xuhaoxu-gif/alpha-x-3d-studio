"""Run from the studio root with python3 -m unittest test_geometry."""
from collections import Counter
from math import pi
import unittest

import numpy as np

from geometry import make, templates, assemble_hinge


def inspect_mesh(part, on_bed=True):
    v = np.asarray(part['vertices'], dtype=float)
    f = np.asarray(part['faces'], dtype=int)
    assert np.isfinite(v).all()
    assert f.min() == 0 and f.max() < len(v)
    if on_bed:
        assert abs(v[:, 2].min()) < 1e-7
    edges = Counter((a, b) for a,b,c in f for a,b in ((a,b),(b,c),(c,a)))
    assert all(n == 1 and edges[b,a] == 1 for (a,b),n in edges.items())
    a, b, c = v[f].transpose(1,0,2)
    assert np.linalg.norm(np.cross(b-a,c-a), axis=1).min() > 1e-10
    volume = np.linalg.det(v[f]).sum()/6
    assert volume > 0
    return volume, np.ptp(v,axis=0)


class TestGeometry(unittest.TestCase):
    def test_all(self):
        for key, template in templates().items():
            with self.subTest(key):
                parts = make(key)
                for part in parts:
                    inspect_mesh(part)
                defaults = {k: item[1] for k,item in template['params'].items()}
                self.assertEqual(parts, make(key, defaults))

    def test_volume(self):
        p = make('mount', {'radius': 0})[0]
        volume, size = inspect_mesh(p)
        self.assertAlmostEqual(volume, 4*(100*64 - 4*pi*2.25**2), delta=0.25)
        np.testing.assert_allclose(size, [100,64,4])
        volume, size = inspect_mesh(make('spacer')[0])
        self.assertAlmostEqual(volume, pi*(11**2-4.2**2)*6, delta=1.5)
        volume, size = inspect_mesh(make('tray', {'cells': 1})[0])
        np.testing.assert_allclose(size, [156,96,28])
        self.assertLess(volume, inspect_mesh(make('tray')[0])[0])

    def test_crossing_profiles(self):
        shape = {'layers': [
            {'height':4, 'add':[['rect',0,0,30,20,0]], 'cut':[['rect',0,0,4,4,0]]},
            {'height':2, 'add':[['rect',0,0,20,30,0]], 'cut':[['rect',0,0,4,4,0]]},
            {'height':3, 'add':[['poly', [0,3],[10,3],[5,8]]]},
        ]}
        volume, size = inspect_mesh(make('custom', shape)[0])
        self.assertAlmostEqual(volume, 6*(30*20-16)+3*25)
        np.testing.assert_allclose(size, [30,30,9])
        shape = {'layers': [
            {'height':3,'add':[['rect',0,0,25,24,3]]},
            {'height':2,'add':[['circle',1,0,13]],'cut':[['circle',0,0,6]]},
        ]}
        inspect_mesh(make('custom',shape)[0])

    def test_swing(self):
        p = {'length':36,'pin':6,'gap':0.45}
        nominal = [inspect_mesh(part)[0] for part in make('hinge',p)]
        for angle in (0,30,90,120,180):
            parts = assemble_hinge(p, angle)
            observed = [inspect_mesh(part,False)[0] for part in parts]
            np.testing.assert_allclose(observed,nominal)
            pin = np.asarray(parts[-1]['vertices'])
            np.testing.assert_allclose(pin[:,(0,2)].mean(axis=0), [0,5.45],atol=1e-5)
            self.assertAlmostEqual(pin[:,1].max(),20.45)
            self.assertAlmostEqual(pin[:,1].min(),-19.45)

    def test_invalid(self):
        for key, params in [
            ('mount',{'inset':34}), ('tray',{'cells':1.5}), ('tray',{'bad':1}),
            ('spacer',{'inner':25}), ('spacer',{'outer':float('nan')}),
            ('hinge',{'gap':False}), ('hinge',{'pin':3,'gap':0.2,'thickness':4}),
            ('custom', {'layers':[{'height':1,'add':[['circle',0,0,1]]},
                                  {'height':1,'add':[['circle',3,0,1]]}]}),
            ('custom', {'layers':[{'height':1,'add':[['rect',0,0,1,1],['rect',1,1,1,1]]}]}),
            ('custom', {'layers':[{'height':1,'add':[['circle',0,0,2]],'cut':[['circle',0,0,3]]}]}),
        ]:
            with self.subTest(key=key,params=params), self.assertRaises(ValueError):
                make(key,params)


if __name__ == '__main__':
    unittest.main()
