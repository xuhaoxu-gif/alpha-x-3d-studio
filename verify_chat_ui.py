"""Render a dedicated test session and exercise local instructions and the stdio MCP plugin."""
import argparse
import json
from pathlib import Path
import secrets
import threading
import time
import subprocess
import sys
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect
import studio


def invoke(name, **arguments):
    messages=[
        dict(jsonrpc='2.0',id=1,method='initialize',params={'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'qa','version':'1'}}),
        dict(jsonrpc='2.0',method='notifications/initialized'),
        dict(jsonrpc='2.0',id=2,method='tools/call',params={'name':name,'arguments':arguments})]
    script=studio.ROOT/'plugin'/'studio_mcp.py'
    data=''.join(json.dumps(m)+'\n' for m in messages)
    lines=subprocess.check_output([sys.executable,'-I','-B',str(script)],input=data,text=True,timeout=40).splitlines()
    result=json.loads(lines[-1])['result']
    text=result['content'][0]['text']
    if result['isError']:
        raise ValueError(text)
    return json.loads(text)


def verify(pw, out, server):
    b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
    p=b.new_page(viewport={'width':1280,'height':840})
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    p.on('console',lambda msg:errors.append(msg.text[:100]) if msg.type in ('error','warning') and
         'ReadPixels' not in msg.text and '400 (Bad Request)' not in msg.text else None)
    p.on('request',lambda r:errors.append('nonlocal page request') if urlsplit(r.url).hostname not in ('127.0.0.1',None) else None)
    url='http://'+server.host+'/'
    def el(id):
        return p.locator('#'+id)
    def click(id):
        el(id).click()
    def say(text):
        t=el('chatText')
        t.fill(text)
        with p.expect_response(lambda res:res.url==url+'chat') as response:
            t.press('Enter')
        expect(t).to_be_enabled()
        return response.value
    def shot(name):
        p.wait_for_timeout(300)
        assert not errors,errors
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
        p.screenshot(path=out/(name+'.jpg'),quality=90)
    def download(id,name):
        with p.expect_download() as item:
            click(id)
        item.value.save_as(out/name)
    def connect():
        click('agentToggle')
        expect(el('agentStatus')).to_contain_text('等待 Agent')
        return el('agentStatus').inner_text().split(' · ')[1]
    def state():
        return invoke('studio_state',workspace=workspace)
    def send(intent,plan):
        before=state()
        result=invoke('studio_apply',intent=intent,plan=plan,revision=before['revision'])
        assert result['revision']!=before['revision']
        expect(el('chatLog')).to_contain_text(intent)
        return result
    def boss(diameter):
        return dict(op='part',index=1,replaceFeatures=True,features=[
            dict(op='add',shape='cylinder',axis='z',center=[0,0,7.5],diameter=36,length=13),
            dict(op='cut',shape='cylinder',axis='z',center=[0,0,6],diameter=diameter,length=20)])
    try:
        p.goto(url)
        assert p.url==url and '3D Studio' in p.title()
        expect(el('closed')).to_have_text('边界闭合')
        shot('workbench')
        el('prompt').fill('宽 180，壁厚 3，分成 4 格')
        el('prompt').press('Enter')
        expect(el('dimensions')).to_contain_text('180 ×')
        click('toChat')
        expect(el('chatText')).to_be_visible()
        assert say('再加宽 10 毫米').ok
        assert say('进深改为 100').ok
        assert say('在左边加一个把手').ok
        expect(el('dimensions')).to_contain_text('212 × 100')
        shot('iterations')
        click('chatUndo')
        expect(el('dimensions')).to_contain_text('190 × 100')
        click('redo')
        expect(el('dimensions')).to_contain_text('212 × 100')
        el('choose').select_option('hinge')
        expect(p.locator('#aiTarget option')).to_have_count(4)
        expect(el('chatText')).to_be_visible()
        # Actual ray pick on the left leaf. This must not be a selection via DOM injection.
        el('view').click(position={'x':290,'y':490})
        expect(el('aiTarget')).to_have_value('1')
        assert not p.locator('input[type=password]').count()
        workspace=connect()
        current=state()['current']
        assert current['target']==1 and len(current['parts'])==1
        assert current['parts'][0]['stock'][0]==33.9
        try:
            send('越界保护',dict(op='part',index=2,values=dict(width=37)))
            raise AssertionError('scope bypass')
        except ValueError as e:
            assert '不属于选中零件' in str(e)
        send('只把左页加宽 2 毫米，右页和插销保持原样。',dict(op='part',index=1,values=dict(width=35.9)))
        expect(el('scopeHint')).to_contain_text('35.9')
        send('把这一件改名为左侧铰链。',dict(op='part',index=1,values=dict(name='左侧铰链')))
        download('aiSingle','left.stl')
        metrics=studio.metrics(studio.formats3d.decode((out/'left.stl').read_bytes(),'stl'),{})
        assert metrics['size']==[35.9,48.,8.6] and metrics['closed']
        shot('part')
        p.set_viewport_size({'width':390,'height':844})
        el('aiTarget').select_option('2')
        assert say('加厚 1').ok
        expect(el('scopeHint')).to_contain_text('9.6')
        shot('phone')
        p.set_viewport_size({'width':1280,'height':840})
        p.wait_for_timeout(750)
        assert state()['current']['target']==2
        click('agentToggle')
        expect(el('agentStatus')).to_contain_text('未连接')
        try:
            state()
            raise AssertionError('disconnected workspace still readable')
        except ValueError:
            pass
        click('export')
        download('json','review.json')
        d=json.loads((out/'review.json').read_text())
        assert 'history' not in d and 'session' not in d
        assert d['partEdits']['0']['size'][0]==35.9 and d['partEdits']['1']['size'][2]==9.6
        p.reload()
        expect(el('closed')).to_have_text('边界闭合')
        el('file').set_input_files(out/'review.json')
        expect(el('choose')).to_have_value('hinge')
        click('chatTab')
        expect(el('agentStatus')).to_contain_text('未连接')
        el('aiTarget').select_option('1')
        expect(el('scopeHint')).to_contain_text('35.9 ×')
        click('chatClear')
        expect(el('scopeHint')).to_contain_text('35.9 ×')
        el('choose').select_option('mount')
        expect(el('dimensions')).to_have_text('100 × 64 × 4 mm')
        p.set_viewport_size({'width':1360,'height':960})
        p.mouse.move(5,5)
        shot('connect')
        workspace=connect()
        assert state()['current']['type']=='mount'
        expect(el('agentStatus')).to_contain_text('已连接')
        send('板中央加圆形凸台，外径 36，高出板面 12，中心开直径 16 毫米的通孔。',boss(16))
        before=state()
        assert before['current']['parts'][0]['features'][1]['diameter']==16
        send('把通孔扩大到 20 毫米，保留凸台外径和高度。',boss(20))
        expect(el('dimensions')).to_have_text('100 × 64 × 16 mm')
        assert state()['current']['parts'][0]['features'][1]['diameter']==20
        p.mouse.move(5,5)
        shot('boss')
        click('chatUndo')
        p.wait_for_timeout(950)
        assert state()['current']['parts'][0]['features'][1]['diameter']==16
        try:
            invoke('studio_apply',revision=before['revision'],intent='失效版本',plan=boss(22))
            raise AssertionError('stale update')
        except ValueError as e:
            assert '变化' in str(e)
        click('redo')
        p.wait_for_timeout(950)
        assert state()['current']['parts'][0]['features'][1]['diameter']==20
        click('export')
        download('json','mount-boss.json')
        design=json.loads((out/'mount-boss.json').read_text())
        stats=studio.model(design,{})['stats']
        assert stats['closed'] and stats['size']==[100,64,16]
        click('chatTab')
        click('agentToggle')
        p.set_viewport_size({'width':1280,'height':840})
        p.locator('button[data-tab=edit]').click()
        click('startMulti');click('mvDemo');click('mvApply')
        expect(p.locator('#mvPick option')).to_have_count(3)
        el('mvPick').select_option('0')
        expect(el('mvEditor')).to_be_visible()
        click('chatTab')
        expect(el('aiTarget')).to_be_disabled()
        assert say('高度改为 15').ok
        assert say('在中心开一个直径 6 毫米的通孔').ok
        expect(el('scopeHint')).to_contain_text('15 mm')
        shot('reconstruction')
        assert not errors,errors
        print('CHAT_UI_OK local commands, stdio MCP, two rounds, scoped edits, undo/redo, stale revision, disconnect, ray pick, mobile, STL, JSON, four views',stats['size'],stats['volume'])
    except Exception:
        p.screenshot(path=out/'failure.png')
        raise
    finally:
        b.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    out=parser.parse_args().output
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        parser.error('请提供空输出目录')
    with ThreadingHTTPServer(('127.0.0.1',0),studio.Handler) as server:
        server.token=secrets.token_urlsafe(32)
        server.host='127.0.0.1:'+str(server.server_port)
        server.spec=studio.initial()
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                verify(pw,out,server)
        finally:
            server.shutdown()
            studio.agent_bridge.close(server)

if __name__=='__main__':
    main()
