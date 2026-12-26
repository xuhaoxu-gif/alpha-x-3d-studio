"""Local browser acceptance. Pass the loopback Studio URL and an empty output directory."""
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import sys,json,zipfile
from orbit_fixture import SAMPLE,PERSPECTIVE,render
import cv2 as cv
if len(sys.argv)!=3 or urlsplit(sys.argv[1]).hostname!='127.0.0.1' or not sys.argv[1].endswith('/'):
 raise SystemExit('python3 -B verify_orbit_ui.py http://127.0.0.1:PORT/ OUTPUT_DIRECTORY')
out=Path(sys.argv[2])
out.mkdir(parents=True,exist_ok=True)
if any(out.iterdir()):
 raise SystemExit('请指定空的截图输出目录')
top=out/'orbit-top.png'
cv.imwrite(str(top),render()[:,:,::-1])
errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
 def page(w,h):
  p=b.new_page(viewport={'width':w,'height':h})
  p.set_default_timeout(8000)
  p.on('pageerror',lambda e: errors.append(str(e)))
  p.on('request',lambda req:errors.append(req.url) if not req.url.startswith((sys.argv[1],'blob:','data:')) else None)
  p.goto(sys.argv[1])
  expect(p.locator('#closed')).to_have_text('边界闭合')
  return p
 def click(s):p.click('#'+s)
 def shot(name):
  p.wait_for_timeout(250);p.screenshot(path=out/('orbit-'+name+'.png'))
  print(name,p.inner_text('#orbitStatus'),p.inner_text('#orbitStats'),p.inner_text('#mvSummary'))
 def download(id,name):
  with p.expect_download() as ev:click(id)
  ev.value.save_as(out/('orbit-'+name))
 def ready(n):
  expect(p.locator('#orbitFrames .orbitCard')).to_have_count(n,timeout=20000)
  expect(p.locator('#orbitApply')).to_be_enabled(timeout=10000)
 def apply():
  click('orbitApply');expect(p.locator('#orbitDialog')).not_to_be_visible(timeout=10000)
  expect(p.locator('#mvHeading')).to_have_text('视频环拍重建')
  expect(p.locator('#closed')).to_have_text('边界闭合')
 try:
  p=page(1440,970)
  click('startOrbit');shot('empty');click('orbitDemo');ready(16);shot('frames')
  apply();shot('model')
  expect(p.locator('#mvPick option')).to_have_count(3)
  download('mvPack','parts.zip')
  click('export');download('json','design.json')
  data=(out/'orbit-design.json').read_text()
  assert 'thumbnail' not in data and 'data:' not in data and 'blob:' not in data
  with zipfile.ZipFile(out/'orbit-parts.zip') as z:
   assert json.loads(z.read('design.json'))==json.loads(data)
   print(z.namelist())
  p.click('[data-tab=edit]');click('mvBed');shot('bed')
  p.select_option('#mvPick','0');expect(p.locator('#mvEditor')).to_be_visible()
  p.fill('#mvName','椭圆底座');p.fill('#mvZ','15');click('mvUpdate')
  expect(p.locator('#dimensions')).to_contain_text('× 15 mm')
  click('export');download('json','edit.json');download('stl','base.stl')
  p.reload();expect(p.locator('#closed')).to_have_text('边界闭合')
  p.set_input_files('#file',out/'orbit-edit.json')
  expect(p.locator('#mvName')).to_have_value('椭圆底座')
  p.select_option('#mvPick','1');expect(p.locator('#mvName')).to_have_value('零件 02')
  click('mvRevise');ready(16);shot('reload')
  assert p.locator('#orbitPreview').is_hidden()
  p.locator('.orbitCard input[type=checkbox]').nth(1).uncheck()
  p.locator('.orbitCard input[type=number]').nth(2).fill('0')
  click('orbitApply');expect(p.locator('#orbitStatus')).to_contain_text('角度过于接近')
  p.locator('.orbitCard input[type=number]').nth(2).fill('46')
  p.set_input_files('#orbitTopFile',top)
  expect(p.locator('#orbitTopView')).to_be_visible()
  apply();expect(p.locator('#mvSummary')).to_contain_text('15 帧');expect(p.locator('#mvSummary')).to_contain_text('含顶部')
  click('undo');expect(p.locator('#mvSummary')).to_contain_text('16 帧')
  p.set_input_files('#file',PERSPECTIVE);ready(16)
  expect(p.locator('#orbitTiming')).to_contain_text('按轮廓估算')
  p.fill('#orbitWidth','120');p.fill('#orbitDepth','84');p.fill('#orbitHeight','60')
  apply();expect(p.locator('#mvAlert')).to_contain_text('根据多帧直壁')
  expect(p.locator('#mvPick option')).to_have_count(3)
  download('mvPack','perspective.zip')
  p.set_input_files('#file',SAMPLE);ready(16)
  p.select_option('#orbitCount','12');expect(p.locator('#orbitApply')).to_be_disabled()
  p.click('#orbitOptions summary');p.fill('#orbit90','2');p.fill('#orbit180','4');p.fill('#orbit270','6')
  click('orbitRescan');ready(12)
  p.select_option('#orbitDirection','left');p.fill('#orbitWidth','120')
  apply();expect(p.locator('#mvSummary')).to_contain_text('12 帧')
  click('startOrbit');p.set_input_files('#orbitFile',dict(name='bad.mp4',mimeType='video/mp4',buffer=b'bad'))
  expect(p.locator('#orbitStatus')).to_contain_text('无法解码')
  expect(p.locator('#orbitApply')).to_be_disabled()
  click('orbitClose');p.close()
  p=page(390,844)
  click('startOrbit');shot('phone');click('orbitDemo');ready(16);shot('phone-frames')
  assert p.evaluate("['orbitDialog','orbitBody','orbitBoard','orbitFrames'].every(id=>{let e=document.getElementById(id);return e.scrollWidth<=e.clientWidth+1})")
  apply();shot('phone-model');p.close()
  assert not errors,errors
  print('ORBIT_UI_OK')
 except Exception:
  if not p.is_closed():shot('failure')
  raise
 finally:print('errors',errors);b.close()
