"""Bridge tests use a private socket directory and never access a user's workbench."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import agent_bridge
from plugin import studio_mcp
import studio


class Agent(unittest.TestCase):
    def setUp(self):
        self.owner=SimpleNamespace()
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for module in (agent_bridge,studio_mcp):
            mock=patch.object(module,'directory',return_value=Path(self.tmp.name))
            mock.start()
            self.addCleanup(mock.stop)
        self.spec={'key':'hinge','params':{}}
        self.conn=self.route('connect',spec=self.spec,target=1)
        self.session=self.conn['session']
        self.rev=self.conn['revision']

    def tearDown(self):
        agent_bridge.close(self.owner)
        for _ in range(60):
            if not self.owner.agents:
                break
            time.sleep(.025)

    def route(self,action,**body):
        return agent_bridge.route(self.owner,action,body,studio.model)

    def apply(self,plan):
        return studio_mcp.call('studio_apply',dict(revision=self.rev,intent='修改左页',plan=plan))

    def test_state_no_files_and_no_global_credentials(self):
        result=studio_mcp.call('studio_state',{})
        self.assertEqual(result['revision'],self.rev)
        self.assertEqual(len(result['current']['parts']),1)
        self.assertNotIn('vertices',json.dumps(result))
        self.assertNotIn(self.session,json.dumps(result))
        for path in Path(self.tmp.name).iterdir():
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
        with self.assertRaises(ValueError):
            studio.execute('chat',dict(spec=self.spec,text='修改左页',provider={}))

    def test_ack_and_duplicate_rejection(self):
        plan=dict(op='part',index=1,values={'width':37})
        with ThreadPoolExecutor() as pool:
            answer=pool.submit(self.apply,plan)
            for _ in range(100):
                pending=self.route('poll',session=self.session).get('edit')
                if pending:
                    break
                time.sleep(.01)
            self.assertIsNotNone(pending)
            self.assertFalse(answer.done())
            self.assertEqual(pending['spec']['partEdits']['0']['size'][0],37)
            with self.assertRaises(ValueError):
                self.route('ack',session=self.session,id='wrong',ok=True,spec=self.spec)
            self.route('ack',session=self.session,id=pending['id'],ok=True,spec=pending['spec'],target=1)
            self.assertTrue(answer.result(timeout=2)['changed'])
        with self.assertRaisesRegex(ValueError,'变化'):
            self.apply(plan)

    def test_reject_cross_scope_file_and_print(self):
        for plan in (dict(op='part',index=2,values={'width':37}),dict(op='print'),dict(op='save'),
                     dict(op='part',index=1,script='noop'),dict(op='template',template='tray')):
            with self.assertRaises(ValueError):
                self.apply(plan)
        self.assertNotIn('edit',self.route('poll',session=self.session))

    def test_manual_change_invalidates_revision(self):
        self.route('sync',session=self.session,spec=self.spec,target=2)
        with self.assertRaisesRegex(ValueError,'变化'):
            self.apply(dict(op='part',index=1,values={'height':8}))

    def test_multiple_tabs_require_workspace(self):
        other=self.route('connect',spec=studio.initial())
        with self.assertRaisesRegex(ValueError,'多个工作台'):
            studio_mcp.call('studio_state',{})
        data=studio_mcp.call('studio_state',{'workspace':other['workspace']})
        self.assertEqual(data['current']['type'],'tray')
        with self.assertRaises(ValueError):
            studio_mcp.call('studio_state',{'workspace':'../invalid'})

    def test_disconnected_and_idle_are_inaccessible(self):
        self.owner.agents[self.session].seen-=agent_bridge.IDLE+1
        with self.assertRaises(ValueError):
            studio_mcp.call('studio_state',{})
        with self.assertRaises(ValueError):
            self.route('sync',session=self.session,spec=self.spec)

    def test_rpc_schema_and_errors(self):
        rpc=lambda method,**params:studio_mcp.rpc({'jsonrpc':'2.0','method':method,'id':1,'params':params})
        tools=rpc('tools/list')['result']['tools']
        self.assertEqual([t['name'] for t in tools],['studio_state','studio_apply'])
        self.assertTrue(rpc('tools/call',name='print')['result']['isError'])
        self.assertEqual(rpc('shell')['error']['code'],-32601)
        self.assertIsNone(studio_mcp.rpc({'jsonrpc':'2.0','method':'notifications/initialized'}))
