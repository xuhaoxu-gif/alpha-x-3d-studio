"""Round trip the project shelf without touching existing projects."""
from pathlib import Path
import tempfile
import unittest
import studio


class Library(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'projects'
        self.root.mkdir()

    def test_metadata_and_open(self):
        spec = {'key':'spacer', 'params':{'outer':31}, 'notes':[]}
        self.assertEqual(studio.execute('recent', {}, self.root), [])
        path = Path(studio.execute('save', spec, self.root)['path'])
        row, = studio.execute('recent', {}, self.root)
        self.assertEqual(set(row), {'id','name','saved'})
        self.assertEqual(row['id'],path.name)
        self.assertEqual(studio.execute('open-design',dict(id=row['id']),self.root),spec)

    def test_legacy_jar_and_limit(self):
        for day in range(1,25):
            base = self.root/f'202612{day:02d}-142540-000012-mesh'
            base.mkdir()
            (base/'design.json').write_text('{}')
        (base/'制作说明.md').write_text('# 自定义模型\n- 罐身 × 1\n- 旋盖 × 1')
        rows = studio.recent_designs(self.root)
        self.assertEqual(len(rows),20)
        self.assertEqual(rows[0],dict(id=base.name,name='茶叶罐',saved='2026-12-24 14:25:40'))
        self.assertEqual(rows[-1]['saved'],'2026-12-05 14:25:40')

    def test_invalid_id_and_symlinks(self):
        outside = self.root.parent/'outside'
        outside.mkdir()
        (outside/'design.json').write_text('{}')
        folder = self.root/'20261224-142540-000012-mesh'
        folder.symlink_to(outside, target_is_directory=True)
        for key in (None, [], str(outside), '../outside', 'tea-jar/../', folder.name):
            with self.assertRaises(ValueError):
                studio.open_design(self.root, key)
        folder.unlink()
        folder.mkdir()
        (folder/'design.json').symlink_to(outside/'design.json')
        with self.assertRaises(ValueError):
            studio.open_design(self.root, folder.name)
        self.assertEqual(studio.recent_designs(self.root), [])

    def test_example_never_populates_history(self):
        spec = studio.open_design(self.root, 'tea-jar')
        self.assertEqual(spec['assembly']['kind'],'screw-cap')
        self.assertEqual(studio.recent_designs(self.root), [])
