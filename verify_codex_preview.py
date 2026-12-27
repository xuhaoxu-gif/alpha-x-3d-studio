"""Run live only on explicit request. Each prompt uses the local Codex login."""
import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

import codex_studio
from plugin.studio_mcp import call


def verify(out, live):
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        raise ValueError('请选择空的验证目录')
    link=codex_studio.launch()['url']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
        p=browser.new_page(viewport={'width':1230,'height':840})
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('request',lambda r:errors.append('unexpected URL') if not r.url.startswith(('blob:','data:',link.split('#')[0])) else None)
        def el(id):return p.locator('#'+id)
        def shot(name):
            p.mouse.move(1,1)
            assert not errors, errors
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            p.screenshot(path=out/(name+'.jpg'),quality=90)
        def ask(text):
            el('chatText').fill(text)
            with p.expect_response(lambda r:r.url.endswith('/codex-chat'),timeout=120000) as wait:
                el('chatSend').click()
            expect(el('chatText')).to_be_enabled(timeout=10000)
            response=wait.value.json()
            if not wait.value.ok:raise ValueError(response['error'])
            print('Codex',text,response.get('answer','')[:160],flush=True)
            return response
        try:
            p.goto(link)
            expect(el('agentStatus')).to_contain_text('Codex 已连接')
            ws=el('agentStatus').inner_text().split(' · ')[1]
            expect(el('chatSend')).to_be_enabled()
            assert call('studio_state',dict(workspace=ws))['current']['type']=='tray'
            shot('desktop')
            if live:
                r=ask('这个盘子想用来分别放四种颜色的回形针，帮我做成一排等宽的四格，整体宽度十八厘米，其他尺寸不变。')
                assert r['changed'] and r['spec']['params']['width']==180 and r['spec']['params']['cells']==4
                r=ask('刚才那个再加宽一厘米，其他都保持原样。')
                assert r['changed'] and r['spec']['params']['width']==190 and r['spec']['params']['cells']==4
                r=ask('先别修改，告诉我现在一共几格、整体有多宽？')
                assert not r['changed'] and '190' in r['answer']
                shot('conversation')
            el('choose').select_option('hinge')
            expect(p.locator('#aiTarget option')).to_have_count(4)
            expect(el('agentStatus')).to_contain_text('Codex 已连接')
            el('aiTarget').select_option('1')
            expect(el('scopeHint')).to_contain_text('已锁定第 1 件')
            deadline=time.monotonic()+3
            while True:
                current=call('studio_state',dict(workspace=ws))['current']
                if current['type']=='hinge' and current['target']==1:break
                if time.monotonic()>deadline:raise AssertionError('selection did not sync')
                time.sleep(.06)
            assert current['target']==1 and len(current['parts'])==1
            if live:
                r=ask('Please make just this part two millimeters wider. Leave everything else alone.')
                assert r['changed'] and set(r['spec']['partEdits'])=={'0'}
                expect(el('scopeHint')).to_contain_text('35.9')
            p.set_viewport_size({'width':390,'height':844})
            expect(el('chatSend')).to_be_visible()
            shot('phone')
            el('agentToggle').click()
            expect(el('agentStatus')).to_contain_text('未连接')
            expect(el('chatSend')).to_be_disabled()
            el('choose').select_option('mount')
            p.wait_for_timeout(1800)
            expect(el('agentStatus')).to_contain_text('未连接')
            p.reload()
            expect(el('agentStatus')).to_contain_text('Codex 已连接')
            print('PREVIEW_OK', 'live CLI' if live else 'no model calls',errors)
        finally:
            browser.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('out',type=Path)
    ap.add_argument('--live',action='store_true')
    opts=ap.parse_args()
    verify(opts.out,opts.live)
