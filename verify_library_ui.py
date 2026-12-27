"""Verify recent projects, reload, abort, a dropped design and the optional picker."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import secrets
import tempfile
import threading
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
import studio


def verify(browser, server, out):
    page = browser.new_page(viewport={'width':1050, 'height':796})
    page.set_default_timeout(24000)
    errors, choosers = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('filechooser', lambda c: choosers.append(c))
    el = lambda key: page.locator('#'+key)
    url = 'http://'+server.host+'/#codex'
    page.goto(url)
    expect(el('dimensions')).to_contain_text('156 × 96 × 28')
    el('load').click()
    expect(el('recentList')).to_contain_text('还没有版本')
    assert not choosers
    el('teaExample').click()
    expect(el('dimensions')).to_contain_text('92 × 92 × 100', timeout=18000)
    el('save').click()
    expect(el('choose').locator('[value^="saved:"]')).to_have_count(1, timeout=35000)
    page.reload()
    expect(el('dimensions')).to_contain_text('156 × 96 × 28')
    el('load').click()
    expect(el('recentList')).to_contain_text('茶叶罐')
    el('recentList').locator('button').first.click()
    expect(el('dimensions')).to_contain_text('92 × 92 × 100', timeout=18000)
    el('load').click()
    expect(el('recentList')).to_contain_text('茶叶罐')
    page.mouse.move(1,1)
    page.screenshot(path=out/'tea-recent.jpg', quality=90)
    for w,h in [(735,913),(350,670)]:
        page.set_viewport_size({'width':w,'height':h})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1 && document.querySelector('#library').scrollWidth<=document.querySelector('#library').clientWidth+1")
    el('openCancel').click()
    el('choose').select_option('tray')
    expect(el('dimensions')).to_contain_text('156 × 96 × 28')
    key = el('choose').locator('[value^="saved:"]').first.get_attribute('value')
    # Stall the read to check that dismissing the panel retains the previous design.
    waiting, release = threading.Event(), threading.Event()
    original = studio.open_design
    def delayed(root, key):
        waiting.set()
        release.wait(12)
        return original(root, key)
    with patch.object(studio, 'open_design', delayed):
        el('choose').select_option(key)
        expect(el('openCancel')).to_have_text('取消加载')
        assert waiting.wait(5)
        el('openCancel').click()
        release.set()
    expect(el('library')).not_to_be_visible()
    expect(el('dimensions')).to_contain_text('156 × 96 × 28')
    el('choose').select_option(key)
    expect(el('dimensions')).to_contain_text('92 × 92 × 100', timeout=18000)
    assert not choosers
    el('load').click()
    with page.expect_file_chooser() as fc:
        el('browseFile').click()
    fc.value.set_files(dict(name='broken.json',mimeType='application/json',buffer=b'{'))
    expect(el('openStatus')).to_contain_text('JSON 格式错误')
    expect(el('dimensions')).to_contain_text('92 × 92 × 100')
    page.evaluate("""() => {
      const dt=new DataTransfer()
      dt.items.add(new File([JSON.stringify({key:'mount'})], 'board.json',{type:'application/json'}))
      document.querySelector('#dropBox').dispatchEvent(new DragEvent('drop',{dataTransfer:dt,bubbles:true}))
    }""")
    expect(el('library')).not_to_be_visible()
    expect(el('choose')).to_have_value('mount')
    assert not errors and len(choosers)==1,(errors,len(choosers))
    print('LIBRARY_UI_OK save/reopen, cancel, select, malformed JSON, drag/drop, picker, mobile',out)
    page.close()


if __name__=='__main__':
    out=Path(tempfile.mkdtemp(prefix='alpha-library-'))
    with patch.object(studio,'OUT',out/'projects'), ThreadingHTTPServer(('127.0.0.1',0),studio.Handler) as server:
        server.token=secrets.token_urlsafe(32)
        server.host='127.0.0.1:'+str(server.server_port)
        server.spec=studio.initial()
        server.codex=server.auto_link=True
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
                verify(browser,server,out)
                browser.close()
        finally:
            server.shutdown()
            studio.agent_bridge.close(server)
