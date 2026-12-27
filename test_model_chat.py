"""Exercise local text commands and actual solid construction."""
import base64
import json
import tempfile
import unittest

import model_chat
import studio
from test_multiview import example


def run_turn(spec, text, target=None, **options):
    return model_chat.turn(dict(spec=spec,text=text,target=target,**options),studio.model,{})


def planned(spec, plan, target=None):
    return model_chat.apply_plan(spec,plan,target,studio.model,{})


def model(spec):
    return studio.model(spec,{})


class Conversation(unittest.TestCase):
    def test_accumulates_units_and_relative_values(self):
        spec=studio.initial()
        hist=[]
        for text in ('收纳盘，宽 18 厘米，壁厚 3，分成 4 格','再加宽 10 毫米','进深改为100','再加 5'):
            result=run_turn(spec,text,history=hist)
            hist.append(dict(user=text,answer=result['answer']))
            spec=result['spec']
        self.assertEqual(spec['params'],dict(width=190,depth=105,wall=3,cells=4))
        self.assertEqual(model(spec)['stats']['size'],[190,105,28])
        self.assertFalse(run_turn(spec,'加宽一点')['changed'])

    def test_turn_after_part_edit_changes_effective_template_dimensions(self):
        spec=run_turn({'key':'spacer','params':{}},'加厚1',1)['spec']
        spec=run_turn(spec,'厚度改为9，外径30')['spec']
        self.assertEqual(model(spec)['stats']['size'],[30,30,9])

    def test_parametric_handle_rebuilds_and_can_be_removed(self):
        spec=run_turn(studio.initial(),'在左边增加一个把手')['spec']
        spec=run_turn(spec,'再加宽10')['spec']
        self.assertEqual(model(spec)['stats']['size'],[188,96,28])
        spec=run_turn(spec,'去掉把手')['spec']
        self.assertEqual(model(spec)['stats']['size'],[166,96,28])

    def test_selection_is_enforced_not_a_prompt_hint(self):
        spec={'key':'hinge','params':{}}
        for plan in [dict(op='set',values=dict(pin=5)),dict(op='template',template='tray'),
                     dict(op='layers',layers=[]),dict(op='part',index=2,values={'height':10}),
                     dict(op='part',index=1,values={'gap':.5}),dict(op='print')]:
            with self.assertRaises(ValueError):
                planned(spec,plan,1)
        self.assertEqual(spec,{'key':'hinge','params':{}})

    def test_hinge_sibling_vertices_unchanged_and_single_export(self):
        spec={'key':'hinge','params':{}}
        before=model(spec)['parts']
        edited=run_turn(spec,'再加宽 2',1)['spec']
        after=model(edited)['parts']
        self.assertEqual(after[1:],before[1:])
        self.assertEqual(after[0]['dimensions'],[35.9,48,8.6])
        raw=studio.execute('part-stl',dict(spec=edited,index=1))
        single=studio.formats3d.decode(raw,'stl')
        self.assertEqual(studio.metrics(single,{})['size'],[35.9,48,8.6])
        self.assertAlmostEqual(min(v[2] for v in single[0]['vertices']),0)

    def test_split_import_and_isolated_selection(self):
        b=studio.formats3d.encode(model({'key':'hinge'})['parts'],'3mf')
        spec=dict(key='mesh',params=dict(split=True,part=1),format='3mf',data=base64.b64encode(b).decode())
        edited=run_turn(spec,'高度改为10')['spec']
        self.assertEqual(set(edited['partEdits']),{'1'})
        self.assertEqual(model(edited)['parts'][0]['dimensions'][-1],10)
        with self.assertRaises(ValueError):
            run_turn(spec,'高度改为9',1)
        edited['params']['part']=spec['params']['part']=None
        for i in (0,2):
            self.assertEqual(model(edited)['parts'][i],model(spec)['parts'][i])

    def test_multi_edit_hole_and_assembly(self):
        spec=dict(key='multiview',params=example())
        before=model(spec)['multiview']['components']
        spec=run_turn(spec,'高度改为 15',1)['spec']
        spec=run_turn(spec,'在中心开一个直径6毫米的通孔',1)['spec']
        spec=run_turn(spec,'改名为底座',1)['spec']
        result=model(spec)
        self.assertEqual(result['multiview']['components'][1],before[1])
        self.assertTrue(any('重叠' in msg for msg in result['stats']['warnings']))
        self.assertEqual(spec['params']['edits']['0']['bore'],6)
        spec=run_turn(spec,'上移1.5',2)['spec']
        self.assertFalse(any('重叠' in msg for msg in model(spec)['stats']['warnings']))
        self.assertEqual(model(spec)['multiview']['components'][0]['name'],'底座')

    def test_trace_and_structural_edits_round_trip(self):
        spec=dict(key='trace',params=dict(mm=100,source='hand',points=None,defaultHeight=5,
                  rows=[dict(op='add',height=5,shape=['rect',400,250,400,200,0])]))
        spec=run_turn(spec,'加厚2',1)['spec']
        self.assertEqual(model(spec)['stats']['size'][2],7)
        spec=planned(spec,dict(op='part',index=1,features=[
            dict(op='add',shape='box',center=[0,0,6],size=[14,20,10]),
            dict(op='cut',shape='cylinder',axis='x',center=[0,0,7],diameter=4,length=20)]),1)['spec']
        result=model(spec)
        self.assertTrue(result['stats']['closed'])
        with tempfile.TemporaryDirectory() as d:
            folder=studio.project(spec,result,{},studio.Path(d))
            loaded=studio.initial(folder/'design.json')
            self.assertEqual(model(loaded)['stats'],result['stats'])
            self.assertNotIn('history',loaded)
            self.assertNotIn('provider',loaded)
            for fmt in ('3mf','stl'):
                parts=studio.formats3d.decode((folder/('model.'+fmt)).read_bytes(),fmt)
                self.assertTrue(studio.metrics(parts,{})['closed'])

    def test_out_of_range_and_disconnected_features(self):
        spec=studio.initial()
        for feature in (dict(op='add',shape='box',center=[500,0,0],size=[10]*3),
                        dict(op='cut',shape='box',center=[0,0,0],size=[1,500,500]),
                        dict(op='cut',shape='python',center=[0,0,0])):
            with self.assertRaises(ValueError):
                planned(spec,dict(op='part',index=1,features=[feature]))
        for value in (0,-5,True,float('nan'),float('inf'),401,'200'):
            with self.assertRaises(ValueError):
                planned(spec,dict(op='set',values=dict(width=value)))
        self.assertEqual(spec,studio.initial())

    def test_scope_and_history_minimisation(self):
        spec=dict(key='multiview',params=example(),notes=[dict(text='not shared')])
        ctx=model_chat.describe(spec,2,studio.model,{})
        self.assertEqual([p['index'] for p in ctx['current']['parts']],[2])
        for private in ('not shared','views','rings','vertices','notes','printer','history'):
            self.assertNotIn(private,json.dumps(ctx))

    def test_new_template_custom_and_clarification(self):
        spec=planned(studio.initial(),dict(op='template',template='mount',values=dict(width=115)))['spec']
        self.assertEqual(model(spec)['stats']['size'][0],115)
        spec=planned(spec,dict(op='layers',layers=[dict(height=5,add=[['rect',0,0,88,50,6]],
                                                        cut=[['circle',0,0,4]])]))['spec']
        self.assertEqual(model(spec)['stats']['size'],[88,50,5])
        self.assertFalse(planned(spec,dict(op='ask',message='孔径多少？'))['changed'])
