"""Local Playwright. Load jar, measure assembled, explode, isolate, export and restore."""
import base64,secrets,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
import studio,formats3d,numpy as np
import tempfile
base=Path(tempfile.mkdtemp(prefix='alpha-x-inspect-'))
jar=studio.initial(studio.ROOT/'examples'/'tea-jar.json')
(base/'tea.3mf').write_bytes(base64.b64decode(jar['data']))
print('Screenshots',base)
def run(pw,s):
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
 p=b.new_page(viewport={'width':1320,'height':860},accept_downloads=True)
 p.set_default_timeout(12000)
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('console',lambda e:errors.append(e.text) if e.type=='error' or (e.type=='warning' and 'GPU stall' not in e.text) else None)
 def el(x):return p.locator('#'+x)
 def click(x):el(x).click()
 def val(x):return el(x).inner_text()
 def check(x,t):expect(el(x)).to_contain_text(t)
 def size(w,h):p.set_viewport_size(dict(width=w,height=h))
 def shot(k):
    p.mouse.move(0,0)
    p.wait_for_timeout(240)
    print(k,val('dimensions'),el('measureLayer').text_content(),errors,flush=True)
    assert not errors,errors
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    p.screenshot(path=base/(k+'.jpg'),quality=85)
    assert not p.locator('vite-error-overlay,nextjs-portal').count()
 try:
    url='http://'+s.host+'/tea-jar#codex'
    p.goto(url)
    assert p.url==url and 'Studio' in p.title()
    check('dimensions','92 × 92 × 100 mm')
    check('agentStatus','已连接')
    shot('assembly')
    click('explodeView');shot('explode')
    # Use a real canvas pick in the lower portion of the separated body.
    view=el('view').bounding_box()
    el('view').click(position={'x':view['width']/2,'y':view['height']*.69})
    expect(el('aiTarget')).to_have_value('1')
    click('soloView');shot('body')
    assert '内径 72' in el('measureLayer').text_content()
    click('measureToggle');assert el('measureLayer').text_content()==''
    click('measureToggle')
    el('aiTarget').select_option('2');shot('cap')
    with p.expect_download() as saved:click('partDownload')
    data=formats3d.decode(saved.value.path().read_bytes(),'stl')
    assert len(data)==1 and np.allclose(np.ptp(data[0]['vertices'],axis=0),[92,92,20.6])
    click('soloView');click('bedView');check('dimensions','194 × 92 × 97')
    shot('bed')
    click('combineView');check('dimensions','92 × 92 × 100')
    size(390,844);shot('mobile')
    click('explodeView');shot('mobile-split')
    el('partFocus').select_option('0');click('soloView');shot('mobile-one')
    click('combineView');size(512,805);shot('narrow')
    size(350,720);shot('small')
    size(1280,850);p.click('[data-tab=edit]');el('posePanel').locator('summary').click()
    el('posePart').select_option('1')
    inputs=el('poseFields').locator('input')
    z=float(inputs.nth(2).input_value())
    inputs.nth(2).fill(str(z+10));click('poseApply');check('dimensions','92 × 92 × 110')
    click('undo');check('dimensions','92 × 92 × 100')
    el('meshParts').select_option('1')
    expect(el('backToSet')).to_be_visible();click('backToSet')
    check('dimensions','92 × 92 × 100')
    click('chatTab')
    el('choose').select_option('tray');check('dimensions','156 × 96 × 28')
    shot('tray')
    el('choose').select_option('hinge');expect(el('combineView')).to_be_visible()
    click('combineView');shot('hinge')
    click('explodeView');shot('hinge-split')
    el('file').set_input_files(base/'tea.3mf')
    check('explodeView','拆分零件');click('explodeView')
    check('dimensions','拆分预览')
    click('combineView');check('dimensions','92 × 92 × 100')
    click('chatTab')
    check('agentStatus','已连接')
    click('export')
    with p.expect_download() as sav:click('three')
    bed=formats3d.decode(sav.value.path().read_bytes(),'3mf')
    assert len(bed)==2 and np.allclose(np.ptp(np.vstack([e['vertices'] for e in bed]),axis=0),[194,92,97])
    print('RENDER_OK parts, views, mouth, sizes, isolated STL, poses, original export, hinge, import',errors)
 finally:
    print('errors:',errors);b.close()
with ThreadingHTTPServer(('127.0.0.1',0),studio.Handler) as s:
 s.token=secrets.token_urlsafe(32);s.host='127.0.0.1:'+str(s.server_port)
 s.spec=studio.initial();s.codex=s.auto_link=True
 threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
    with sync_playwright() as pw:run(pw,s)
 finally:s.shutdown();studio.agent_bridge.close(s)
