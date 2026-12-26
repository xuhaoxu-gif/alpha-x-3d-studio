import {fromFile,paint} from './multiview.js'
import {pixels} from './trace.js'

const $=name=>document.getElementById('orbit'+name)
const thumbs=new WeakMap()
const marks=['90','180','270']
const number=id=>$(id).value===''?null:$(id).valueAsNumber

function options(){
  return {count:+$('Count').value,start:number('Start')??0,end:number('End'),
    anchors:marks.map(number),calibrate:$('Calibrate').checked,threshold:number('Threshold')??0,fill:$('Fill').checked}
}
function restoreOptions(o={}){
  $('Calibrate').checked=o.calibrate!==false
  $('Count').value=o.count||16
  $('Start').value=o.start??'';$('End').value=o.end??''
  marks.forEach((id,i)=>$(id).value=o.anchors?.[i]??'')
  $('Threshold').value=o.threshold||'';$('Fill').checked=!!o.fill
}
function overlay(tile){
  const {image,canvas,row:{view}}=tile
  if(!image?.naturalWidth)return paint(canvas,null,view)
  const [w,h]=view.frameSize
  canvas.width=w;canvas.height=h
  const ctx=canvas.getContext('2d')
  ctx.drawImage(image,0,0,w,h)
  if(!$('Overlay').checked)return
  const [x,y,a,b]=view.crop
  ctx.beginPath()
  for(const ring of view.rings){
    ring.forEach(([u,v],i)=>ctx[i?'lineTo':'moveTo'](x+a*u,y+b*v))
    ctx.closePath()
  }
  ctx.strokeStyle='#0ad6b9';ctx.lineWidth=4;ctx.stroke()
}

export function createOrbit({api,token,apply}){
  const dialog=$('Dialog'),video=$('Video')
  let source,url,tiles=[],top,scan,request,applying=false,stale=false
  function message(text,bad=false){
    $('Status').textContent=text;$('Status').classList.toggle('error',bad)
  }
  function refresh(){
    const active=tiles.filter(t=>t.check.checked)
    const has=!!tiles.length
    $('Hint').hidden=!has
    $('Timing').hidden=!has
    const inferred=scan?.inferred
    $('Timing').textContent=Array.isArray(inferred)?
      '按轮廓估算经过侧面、背面和另一侧的时间为 '+inferred.join('、')+' 秒。请对照视频核实。':
      scan?.options?.anchors?.some?.(a=>a!=null)?'角度按手动标记的方位时间估算。':'按匀速环拍估算角度。走速不均时，请在「校准角度与背景」中填写方位时间。'
    $('OverlayLabel').hidden=!tiles.some(t=>t.image)
    $('Empty').hidden=has||!!source
    $('Rescan').hidden=$('Preview').hidden=!source
    $('ScanSettings').hidden=has&&!source
    $('RemoveTop').hidden=$('TopView').hidden=!top
    $('Busy').hidden=!request&&!applying
    $('Body').inert=!!request||applying
    $('Close').disabled=applying
    $('Apply').disabled=!!request||applying||stale||active.length<6
    const prefix=scan?.sampled?'已分析 '+scan.sampled+' 帧 · ':''
    $('Stats').textContent=has?prefix+'选用 '+active.length+' / '+tiles.length+' 帧'+(stale?' · 设置已变更':''):''
    if(stale)message('选帧设置已变更。请重新选帧，逐帧调整会重置。')
    else if(has&&active.length<6)message('请至少保留 6 帧。',true)
    else if(has)message('核对轮廓与拍摄方向，填写实测总宽后生成。')
    else message('请选择在本机保存的一圈环拍视频，或试用样例。')
  }
  function showFrames(frames){
    $('Frames').replaceChildren()
    tiles=frames.map((frame,i)=>{
      const {time,angle,focus,view}=frame
      const row={time,angle,focus,view}
      const card=document.createElement('div');card.className='orbitCard'
      card.innerHTML='<canvas></canvas><div class="row"><label><input type="checkbox" checked><span></span></label><label><input type="number" min="0" max="359.9999" required step="any">°</label></div>'
      const [check,input]=card.querySelectorAll('input')
      const tile={row,check,input,canvas:card.querySelector('canvas')}
      card.querySelector('span').textContent=Number(time.toFixed(2))+' s'
      check.setAttribute('aria-label','保留第 '+(i+1)+' 帧')
      input.setAttribute('aria-label','第 '+(i+1)+' 帧角度');input.value=angle
      check.onchange=()=>{
        input.disabled=!check.checked;card.classList.toggle('excluded',!check.checked);refresh()
      }
      const jpg=frame.thumbnail||thumbs.get(view)
      if(jpg&&view.frameSize){
        thumbs.set(view,jpg)
        tile.image=new Image()
        tile.image.onload=()=>overlay(tile)
        tile.image.src='data:image/jpeg;base64,'+jpg
      }
      overlay(tile)
      $('Frames').append(card)
      return tile
    })
    $('Frames').scrollTop=0
    refresh()
  }
  $('Overlay').onchange=()=>tiles.forEach(overlay)
  function clearVideo(){
    video.pause();video.removeAttribute('src');video.load()
    if(url)URL.revokeObjectURL(url)
    source=url=null
    $('Playback').textContent='';$('Preview').open=false
  }
  function stop(){
    request?.abort();request=null;clearVideo()
    top=scan=null;tiles=[];$('Frames').replaceChildren()
  }
  function setTop(view,image=null){
    top=view
    if(view)paint($('TopView'),image,view)
    refresh()
  }
  // The same dialog can reopen while a previous decode is finishing.
  async function job(text,fn){
    if(request||applying)return
    const controller=request=new AbortController()
    refresh();message(text)
    let error
    try{await fn(controller.signal)}
    catch(e){error=e.message}
    finally{
      if(request===controller){
        request=null;refresh()
        if(error)message(error,true)
      }
    }
  }
  function invalidScan(){
    return [...$('ScanSettings').querySelectorAll('input')].find(el=>!el.checkValidity())
  }
  async function decode(signal){
    const opts=options()
    const r=await fetch('/orbit-scan',{method:'POST',signal,headers:{
      'Content-Type':'application/octet-stream','X-Studio':token,'X-Orbit-Options':JSON.stringify(opts)
    },body:source})
    const result=await r.json()
    if(signal.aborted)return
    if(!r.ok)throw Error(result.error||'解码失败，请刷新工作台后重试。')
    stale=false
    scan={sampled:result.sampled,inferred:result.inferred,closureWarning:result.closureWarning,heightWarning:result.heightWarning,options:opts}
    $('Warnings').textContent=result.warnings.join(' ')
    showFrames(result.frames)
    $('Board').scrollTop=0;$('Body').scrollTop=0
  }
  function load(file,demo=false){
    if(!demo&&(!/\.(mp4|mov|m4v)$/i.test(file.name)||!file.size||file.size>512*1024*1024)){
      return message('请使用 512 MiB 以内的 MP4、M4V 或 MOV。',true)
    }
    return job('正在本机解码，筛选不同角度的清晰画面…',async signal=>{
      if(demo){
        const r=await fetch('/orbit-example.mp4',{signal})
        if(!r.ok)throw Error('未找到合成样例，请检查 02-assets 下的环拍测试视频。')
        file=await r.blob()
        if(signal.aborted)return
      }
      if(source||tiles.length||demo){
        restoreOptions();setTop(null)
        $('Width').value=demo?120:'';$('Height').value=demo?60:'';$('Depth').value=demo?84:''
        $('Direction').value='right';$('Straight').checked=$('Auto').checked=$('Snap').checked=true
      }
      clearVideo()
      source=file;url=URL.createObjectURL(file);video.src=url
      scan=null;stale=false;$('Warnings').textContent='';showFrames([])
      message('正在本机解码，筛选不同角度的清晰画面…')
      if(invalidScan())throw Error('请检查截取时间和背景色差后重新选帧。')
      await decode(signal)
    })
  }
  video.onerror=()=>{if(source)$('Playback').textContent='浏览器无法预览此格式。本机仍会尝试解码选帧。'}
  $('Demo').onclick=()=>load(null,true)
  $('Choose').onclick=()=>$('File').click()
  $('File').onchange=()=>{
    const f=$('File').files[0];$('File').value=''
    if(f)load(f)
  }
  $('ScanSettings').oninput=()=>{
    stale=!!tiles.length&&!!source&&JSON.stringify(options())!==JSON.stringify(scan.options)
    refresh()
  }
  $('Rescan').onclick=()=>{
    if(invalidScan())return message('请检查截取时间和背景色差。',true)
    job('正在根据新设置重新选帧…',decode)
  }
  $('Top').onclick=()=>$('TopFile').click()
  $('TopFile').onchange=()=>{
    const f=$('TopFile').files[0];$('TopFile').value=''
    if(!f)return
    job('正在提取顶部轮廓…',async signal=>{
      const image=await fromFile(f)
      const view=await api('silhouette',pixels(image))
      if(!signal.aborted)setTop(view,image)
    })
  }
  $('RemoveTop').onclick=()=>setTop(null)
  $('Apply').onclick=async()=>{
    for(const id of ['Width','Depth','Height']){
      if(!$(id).checkValidity()){
        $(id).focus();return message('请填写有效的总宽，尺寸以毫米计，最大 2000 mm。',true)
      }
    }
    const frames=[]
    for(const {row,check,input} of tiles){
      if(!check.checked)continue
      if(!input.checkValidity()){input.focus();return message('请填写 0° 到 360° 之间的角度，360° 请填 0°。',true)}
      frames.push({...row,angle:input.valueAsNumber})
    }
    const params={width:number('Width'),depth:number('Depth'),height:number('Height'),part:null,
      cuts:$('Auto').checked?null:[],edits:{},orbit:{...scan,frames,top,direction:$('Direction').value,snap:$('Snap').checked,straight:$('Straight').checked}}
    applying=true;refresh();message('正在合并 '+frames.length+' 个角度的轮廓并检查分件…')
    try{
      await apply(params,true)
      dialog.close()
    }catch(e){applying=false;refresh();message(e.message,true)}
    finally{applying=false;$('Close').disabled=false}
  }
  $('Close').onclick=()=>dialog.close()
  dialog.oncancel=e=>{if(applying)e.preventDefault()}
  dialog.onclose=()=>{if(!dialog.open)stop()}
  function open(p=null,file=null){
    stop()
    const saved=p?.orbit
    $('Width').value=p?.width??'';$('Depth').value=p?.depth??'';$('Height').value=p?.height??''
    $('Direction').value=saved?.direction||'right';$('Auto').checked=p?.cuts==null
    $('Straight').checked=saved?!!saved.straight:true
    $('Snap').checked=saved?.snap!==false;$('Overlay').checked=true;$('Options').open=false
    restoreOptions(saved?.options)
    stale=false
    if(saved){
      const {sampled,inferred,closureWarning,heightWarning,options}=saved
      scan={sampled,inferred,closureWarning,heightWarning,options}
    }
    $('Warnings').textContent=saved?'重建会重置切面和单件修改，可在主界面撤销。要重新选帧，请重新选择原视频。':''
    setTop(saved?.top||null)
    showFrames(saved?.frames||[])
    dialog.showModal()
    $('Body').scrollTop=$('Board').scrollTop=dialog.querySelector('.mvSettings').scrollTop=0
    if(file)load(file)
  }
  document.getElementById('startOrbit').onclick=()=>open()
  return {open}
}
