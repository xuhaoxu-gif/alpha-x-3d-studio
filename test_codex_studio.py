"""Tests are isolated from the user's interactive session."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import codex_studio as app
from plugin import studio_mcp


class CodexLauncher(unittest.TestCase):
    def test_plain_mcp_has_no_launch_capability(self):
        msg={'jsonrpc':'2.0','id':1,'method':'tools/list'}
        names=lambda r: [t['name'] for t in r['result']['tools']]
        self.assertEqual(names(studio_mcp.rpc(msg)),['studio_state','studio_apply'])
        self.assertEqual(names(studio_mcp.rpc(msg,launch=app.launch)),['studio_launch','studio_state','studio_apply'])

    def test_reject_addresses_and_commands(self):
        def unsafe():
            self.fail('a tool with extra arguments must not run')
        for params in ({'url':'https://example.org'}, {'command':'noop'}, {'path':'test'}, None):
            request={'jsonrpc':'2.0','id':1,'method':'tools/call',
                     'params':{'name':'studio_launch','arguments':params}}
            self.assertTrue(studio_mcp.rpc(request,launch=unsafe)['result']['isError'])

    def test_reuse_does_not_spawn(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'endpoint',return_value=Path(temp)/'a.ctl'), \
             patch.object(app,'query',return_value='http://127.0.0.1:50000/#codex'), \
             patch.object(app.subprocess,'Popen',side_effect=AssertionError('duplicate')):
            request={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'studio_launch'}}
            r=studio_mcp.rpc(request,launch=app.launch)['result']
            response=json.loads(r['content'][0]['text'])
            self.assertTrue(response['reused'])
            self.assertEqual(response['placement'],'right')

    def test_invalid_endpoint_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/'a.ctl'
            target.write_text('untouched')
            with patch.object(app,'endpoint',return_value=target), self.assertRaises((ValueError,OSError)):
                app.launch()
            self.assertEqual(target.read_text(),'untouched')


class NaturalLanguage(unittest.TestCase):
    def setUp(self):
        import codex_chat,studio
        self.turn=lambda data:codex_chat.turn(data,studio.model,{})
        self.spec=studio.initial()
        self.plan=patch.object(codex_chat,'interpret')
        self.ask=self.plan.start()
        self.addCleanup(self.plan.stop)

    def test_followups_and_questions(self):
        self.ask.return_value={'op':'ask','message':'目前宽 156 mm。'}
        result=self.turn(dict(text='有多宽？',spec=self.spec,history=[dict(user='做个盘子',answer='已创建')]))
        self.assertFalse(result['changed'])
        self.assertEqual(self.ask.call_args.args[0]['history'][0]['user'],'做个盘子')

    def test_combined_edit_is_atomic(self):
        self.ask.return_value={'steps':[{'op':'set','values':{'cells':4,'width':190}},
                                        {'op':'part','index':1,'features':[dict(op='add',shape='handle',side='left')]}]}
        result=self.turn(dict(text='Make four slots and add a side handle',spec=self.spec))
        self.assertEqual(result['spec']['params']['cells'],4)
        self.assertIn('partEdits',result['spec'])
        self.ask.return_value['steps'].append({'op':'print'})
        with self.assertRaises(ValueError):
            self.turn(dict(text='合并变更',spec=self.spec))
        self.assertEqual(self.spec['params'],{})

    def test_do_not_cross_target_or_include_private_notes(self):
        spec={'key':'hinge','params':{},'notes':[{'text':'do not pass'}]}
        self.ask.return_value=dict(op='part',index=2,values={'width':40})
        with self.assertRaisesRegex(ValueError,'不属于选中'):
            self.turn(dict(spec=spec,text='请只改选中的这一件',target=1))
        data=self.ask.call_args.args[0]
        self.assertNotIn('do not pass',json.dumps(data))
        self.assertEqual([i['index'] for i in data['current']['parts']],[1])

    def test_cli_overrides_rejected(self):
        for extra in ({'command':'noop'},{'model':'test'},{'plan':{}},{'provider':{}}):
            with self.assertRaises(ValueError):
                self.turn(dict(text='测试',spec=self.spec,**extra))
        self.ask.assert_not_called()

    def test_discovery_does_not_select_an_external_tab(self):
        with tempfile.TemporaryDirectory() as d,patch.object(studio_mcp,'directory',return_value=Path(d)):
            for name in ('a'*12,'b'*12):
                with app.socket.socket(app.socket.AF_UNIX) as sock:
                    sock.bind(str(Path(d)/(name+'.sock')))
            def reply(path,data):
                if data['method']=='ping':
                    return {'active':True,'codex_panel':path.stem=='b'*12}
                return {'workspace':path.stem}
            with patch.object(studio_mcp,'request',side_effect=reply):
                with self.assertRaisesRegex(ValueError,'多个工作台'):
                    studio_mcp.call('studio_state',{})
                self.assertEqual(studio_mcp.call('studio_state',{},panel_only=True)['workspace'],'b'*12)


class TeaJar(unittest.TestCase):
    def test_only_allow_builtin_tea_example(self):
        with patch.object(app,'query',return_value='http://127.0.0.1:50870/#codex'), \
             tempfile.TemporaryDirectory() as temp,patch.object(app,'endpoint',return_value=Path(temp)/'test.ctl'):
            def call(example):
                return studio_mcp.rpc({'jsonrpc':'2.0','id':1,'method':'tools/call',
                    'params':{'name':'studio_launch','arguments':{'example':example}}},launch=app.launch)['result']
            self.assertEqual(json.loads(call('tea-jar')['content'][0]['text'])['url'],
                             'http://127.0.0.1:50870/tea-jar#codex')
            for name in ('/tmp/file.json','..','https://example.org',False,None):
                self.assertTrue(call(name)['isError'])

    def test_assembly_metadata_survives_edit_without_moving_print_bed(self):
        import studio,model_chat
        spec=studio.initial(studio.ROOT/'examples'/'tea-jar.json')
        updated=model_chat.apply_plan(spec,{'op':'set','values':{'scale':98}},None,studio.model,{})['spec']
        self.assertEqual(spec['assembly'],updated['assembly'])
        self.assertNotIn('assembly',model_chat.describe(spec,None,studio.model,{})['current'])
        self.assertEqual(spec['assembly']['kind'],'screw-cap')
        without={k:v for k,v in spec.items() if k!='assembly'}
        a=studio.model(spec,{})
        self.assertEqual(a['stats']['size'],[194,92,97])
        self.assertEqual(a['parts'],studio.model(without,{})['parts'])

    def test_server_text_modes(self):
        import studio
        from unittest.mock import patch
        for local,installed,enabled in [(True,True,False),(False,False,False),(False,True,True)]:
            args=['studio.py','serve']+(['--local-only'] if local else [])
            with patch('sys.argv',args), patch.object(studio,'serve') as serve, \
                 patch.object(studio.codex_chat,'cli',side_effect=None if installed else ValueError):
                studio.main()
                self.assertIs(serve.call_args.kwargs['codex'],enabled)
