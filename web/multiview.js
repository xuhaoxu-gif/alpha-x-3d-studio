import {paper,pixels} from './trace.js'

const $=id=>document.getElementById(id)
const shots=[['front','正面','保持竖直'],['back','背面','自动镜像'],['side','侧面','右侧或左侧'],['top','顶部','正面朝下方']]
const display=n=>Number(n.toFixed(3))
const dimensions=size=>size.map(display).join(' × ')+' mm'
const inputs=['mvX','mvY','mvZ'],shifts=['mvShiftX','mvShiftY','mvShiftZ']
const images=new WeakMap()

// Synthetic photographs are rasterised locally, then use the same recognition
// endpoint as imports. The asymmetric shoulder makes a reversed back visible.
function demoPhoto(key){
  const top=key==='top',side=key==='side'
  const w=side?64:120,h=top?64:60
  const c=paper((w+20)*6,(h+20)*6),ctx=c.getContext('2d')
  ctx.scale(6,6);ctx.translate(10,10)
  if(key==='back'){ctx.translate(w,0);ctx.scale(-1,1)}
  const hole=(x,y,r)=>{ctx.moveTo(x+r,y);ctx.arc(x,y,r,0,2*Math.PI)}
  ctx.fillStyle='#385979'
  ctx.beginPath()
  if(top){
    ctx.roundRect(0,0,120,64,6);hole(11,32,4);hole(106,32,4)
  }else{
    const points=side?[[0,60],[64,60],[64,48],[44,48],[44,0],[20,0],[20,48],[0,48]]:
      [[0,60],[120,60],[120,48],[78,48],[78,10],[68,0],[32,0],[22,10],[22,48],[0,48]]
    ctx.moveTo(...points[0])
    for(const p of points.slice(1))ctx.lineTo(...p)
    ctx.closePath()
    if(!side)hole(50,20,10)
  }
  ctx.fill('evenodd')
  if(top){
    ctx.fillStyle='#25425d';ctx.fillRect(22,20,56,24)
    ctx.fillStyle='#4d7496';ctx.fillRect(32,20,36,24)
  }
  return c
}
export async function fromFile(file){
  if(file.size>32*1024*1024||!/[.](jpe?g|png|webp)$/i.test(file.name))throw Error('请用 32 MiB 以内的 JPG、PNG、WebP。')
  const image=await createImageBitmap(file).catch(()=>{throw Error('无法读取图片，请检查格式。')})
  try{
    const scale=Math.min(960/image.width,640/image.height)
    const c=paper(Math.round(scale*image.width),Math.round(scale*image.height))
    if(Math.min(c.width,c.height)<16)throw Error('图片过窄，请重新取景。')
    c.getContext('2d').drawImage(image,0,0,c.width,c.height)
    return c
  }finally{image.close()}
}
function rotated(c){
  const k=Math.min(960/c.height,640/c.width,1)
  const result=paper(Math.round(c.height*k),Math.round(c.width*k))
  const t=result.getContext('2d')
  t.translate(result.width,0);t.rotate(Math.PI/2)
  t.drawImage(c,0,0,result.height,result.width)
  return result
}
export function paint(canvas,image,view){
  if(!image&&!view)return
  const aspect=view?.aspect||1
  canvas.width=image?.width||Math.round(640*Math.min(1,aspect))
  canvas.height=image?.height||Math.round(640*Math.min(1,1/aspect))
  const ctx=canvas.getContext('2d')
  if(image)ctx.drawImage(image,0,0)
  if(view){
    const [x,y,w,h]=image?view.crop:[0,0,canvas.width,canvas.height]
    ctx.beginPath()
    for(const path of view.rings){
      path.forEach(([a,b],i)=>ctx[i?'lineTo':'moveTo'](x+w*a,y+h*b))
      ctx.closePath()
    }
    ctx.fillStyle=image?'#0ca9ad25':'#b2d1ed'
    ctx.fill('evenodd')
    ctx.lineWidth=Math.max(2,canvas.width/165)
    ctx.strokeStyle=image?'#14bdad':'#175eda';ctx.stroke()
  }
}

export function createMultiview({api,apply,download,layout,orbit}){
  const dialog=$('mvDialog'),cards={}
  let slots={},current,waiting=false
  function status(text,bad=false){
    $('mvStatus').textContent=text;$('mvStatus').classList.toggle('error',bad)
  }
  function update(){
    const count=shots.filter(([k])=>slots[k]?.view).length
    const busy=shots.some(([k])=>slots[k]?.busy)
    $('mvApply').disabled=busy||count!==4||waiting
    const w=+$('mvWidth').value
    const est=count===4&&w>0
    $('mvEstimate').textContent=est?'照片估算进深 '+display(w/slots.top.view.aspect)+' mm，高度 '+
      display(2*w/(slots.front.view.aspect+slots.back.view.aspect))+' mm。实测值优先。':'留空时，根据正背面和顶部照片估算进深与高度。'
    status(busy?'正在本机提取轮廓…':count===4?'请核对青色轮廓、孔位和方向。误识别的孔可勾选「填孔」。':'已就绪 '+count+' / 4 · 每个方向需要一张正对物体的照片。')
  }
  function show(key){
    const d=cards[key],s=slots[key]
    const filled=!!(s.image||s.view)
    d.canvas.hidden=!filled;d.placeholder.hidden=filled
    d.button.classList.toggle('filled',filled)
    d.button.title=filled?'点击替换照片':'选择照片'
    d.tools.hidden=!s.image
    d.threshold.value=s.threshold;d.fill.checked=s.fill
    d.value.textContent=s.threshold||'自动'
    d.bad.hidden=!s.error;d.bad.textContent=s.error||''
    d.hint.textContent=s.busy?'识别中…':s.view?s.view.rings.length+' 条轮廓':d.guide
    d.rotate.disabled=d.threshold.disabled=d.fill.disabled=s.busy
    paint(d.canvas,s.image,s.view)
    update()
  }
  async function recognise(key,image,same=false){
    const old=slots[key]
    const s=slots[key]={threshold:same?+cards[key].threshold.value:0,fill:same&&cards[key].fill.checked,busy:true}
    show(key)
    try{
      s.image=await image
      if(slots[key]!==s)return
      s.view=await api('silhouette',{...pixels(s.image),threshold:s.threshold,fill:s.fill})
    }catch(e){
      s.error=e.message
      if(!s.image&&old?.view){s.image=old.image;s.view=old.view;s.error+=' 已保留上张图。'}
    }finally{
      s.busy=false
      if(slots[key]===s&&dialog.open)show(key)
    }
  }
  for(const [key,label,guide] of shots){
    const tile=document.createElement('div')
    tile.className='mvCard'
    tile.innerHTML='<div class="row mvHead"><b></b><span></span></div>'+
     '<input type="file" accept=".jpg,.jpeg,.png,.webp" hidden>'+
     '<button class="mvSlot"><div><span>＋</span><br>选择照片</div><canvas hidden></canvas></button>'+
     '<div class="row mvBar" hidden><button class="plain">旋转</button>色差<input type="range" min="0" max="254"><output></output><label><input type="checkbox">填孔</label></div>'+
     '<small class="error" hidden></small>'
    $('mvCards').append(tile)
    const find=q=>tile.querySelector(q)
    find('b').textContent=label
    const d=cards[key]={guide,button:find('.mvSlot'),canvas:find('canvas'),placeholder:find('.mvSlot div'),
      hint:find('.mvHead span'),tools:find('.mvBar'),rotate:find('.plain'),threshold:find('[type=range]'),
      value:find('output'),fill:find('[type=checkbox]'),bad:find('.error')}
    const file=find('[type=file]')
    file.id='mvFile-'+key;d.button.setAttribute('aria-label','导入'+label+'照片')
    d.threshold.setAttribute('aria-label',label+'色差')
    d.fill.setAttribute('aria-label',label+'填孔')
    d.button.onclick=()=>file.click()
    file.onchange=()=>{const f=file.files[0];file.value='';if(f)recognise(key,fromFile(f))}
    d.rotate.onclick=()=>recognise(key,rotated(slots[key].image),true)
    d.threshold.oninput=()=>{d.value.textContent=+d.threshold.value||'自动'}
    d.threshold.onchange=d.fill.onchange=()=>{if(slots[key]?.image)recognise(key,slots[key].image,true)}
  }
  $('mvDemo').onclick=()=>{
    $('mvWidth').value=120;$('mvDepth').value=64;$('mvHeight').value=60
    $('mvSide').value='right';$('mvAuto').checked=true
    for(const [key] of shots)recognise(key,demoPhoto(key))
  }
  $('mvWidth').oninput=update
  $('mvClose').onclick=()=>dialog.close()
  dialog.oncancel=e=>{if(waiting)e.preventDefault()}
  dialog.onclose=()=>{if(!dialog.open)slots={}}
  function open(p){
    slots={}
    $('mvWidth').value=p?.width??'';$('mvDepth').value=p?.depth??'';$('mvHeight').value=p?.height??''
    $('mvAuto').checked=p?.cuts==null;$('mvSide').value=p?.side||'right'
    dialog.showModal();dialog.querySelector('.mvBody').scrollTop=0
    for(const [key] of shots){
      slots[key]={threshold:0,fill:false,...images.get(p?.views)?.[key],view:p?.views?.[key]}
      show(key)
    }
    if(p)status('重新生成会重置切面与单件修改。原版本可从主界面撤销。')
  }
  $('mvApply').onclick=async()=>{
    for(const id of ['mvWidth','mvDepth','mvHeight']){
      const el=$(id)
      if(!el.checkValidity()||(id==='mvWidth'&&!el.value)){
        el.focus();return status('请填写有效的总宽，所有尺寸以毫米计，最大 2000 mm。',true)
      }
    }
    const views=Object.fromEntries(shots.map(([key])=>[key,slots[key].view]))
    images.set(views,slots)
    const params={views,side:$('mvSide').value,width:+$('mvWidth').value,depth:+$('mvDepth').value||null,
      height:+$('mvHeight').value||null,cuts:$('mvAuto').checked?null:[],part:null,edits:{}}
    waiting=true;$('mvClose').disabled=true;$('mvApply').disabled=true
    dialog.querySelector('.mvBody').inert=true;status('正在对齐四个视图并检查分件…')
    try{
      await apply(params,true);dialog.close()
    }catch(e){status(e.message,true)}
    finally{
      waiting=false;$('mvClose').disabled=false;$('mvApply').disabled=false;dialog.querySelector('.mvBody').inert=false
    }
  }
  async function revise(p,reset=true){
    const panel=$('mvPanel')
    panel.inert=true
    try{await apply(p,reset)}
    catch(e){
      $('mvFeedback').textContent=e.message
      $('mvPick').value=current.part??''
    }finally{panel.inert=false}
  }
  $('startMulti').onclick=()=>open()
  $('mvRevise').onclick=()=>current.orbit?orbit.open(current):open(current)
  $('mvAssemble').onclick=()=>layout(true)
  $('mvBed').onclick=()=>layout(false)
  $('mvPick').onchange=e=>revise({...current,part:e.target.value===''?null:+e.target.value})
  function cut(cuts){
    return revise({...current,part:null,cuts,edits:{}})
  }
  $('mvNone').onclick=()=>cut([])
  $('mvSuggest').onclick=()=>cut(null)
  $('mvUpdate').onclick=()=>{
    const values=[...inputs,'mvBore','mvDX','mvDY',...shifts].map(id=>$(id).valueAsNumber)
    if(!values.every(Number.isFinite)){$('mvFeedback').textContent='请填全尺寸、孔径、孔心和装配偏移。不打孔时孔径填 0。';return}
    const edit={...current.edits?.[current.part],name:$('mvName').value.trim(),size:values.slice(0,3),bore:values[3],x:values[4],y:values[5],offset:values.slice(6)}
    revise({...current,edits:{...current.edits,[current.part]:edit}})
  }
  $('mvRestore').onclick=()=>{
    const edits={...current.edits};delete edits[current.part]
    revise({...current,edits})
  }
  $('mvPack').onclick=async()=>{
    $('mvPack').disabled=true
    try{download('multiview-parts.zip',await api('part-files',{key:'multiview',params:{...current,part:null}}))}
    catch(e){$('mvFeedback').textContent=e.message}
    finally{$('mvPack').disabled=false}
  }
  function panel(params,info,assembly){
    $('mvPanel').hidden=!info
    if(!info)return
    current=params
    const {components,cuts,automatic,suggestion}=info
    const single=params.part!=null
    $('mvHeading').textContent=info.orbit?'视频环拍重建':'四视图重建'
    $('mvRevise').textContent=info.orbit?'调整关键帧':'调整视图'
    const detail=info.orbit?info.orbit.count+' 帧 · 最大间隔约 '+info.orbit.maxGap+'°'+(info.orbit.top?' · 含顶部':''):'正背轮廓重合 '+info.overlap+'%'
    $('mvSummary').textContent='分件前 '+dimensions(info.size)+'\n'+detail+' · '+info.disconnected+' 个独立实体'
    $('mvAlert').textContent=info.warnings.join('\n')
    $('mvFeedback').textContent=''
    $('mvPack').title='整件保留分件前的外形，单件文件包含修改，设计 JSON 可重新导入'
    $('mvLayout').hidden=single||components.length===1
    $('mvAssemble').classList.toggle('on',assembly)
    $('mvBed').classList.toggle('on',!assembly)
    $('mvCuts').querySelector('summary').textContent='调整切面 · '+(automatic?'自动 ':'手动 ')+cuts.length+' 处'
    $('mvPlanes').replaceChildren()
    cuts.forEach(({axis,at},i)=>{
      const row=document.createElement('div');row.className='line'
      row.textContent=axis.toUpperCase()+' = '+display(at)+' mm'
      const del=document.createElement('button');del.className='plain';del.textContent='移除'
      del.onclick=()=>cut(cuts.filter((_,j)=>j!==i))
      row.append(del);$('mvPlanes').append(row)
    })
    $('mvCut').onclick=()=>cut([...cuts,{axis:$('mvAxis').value,at:+$('mvAt').value}])
    $('mvSuggest').disabled=!suggestion
    $('mvNone').disabled=!cuts.length
    $('mvPick').replaceChildren(new Option('全部零件 · '+components.length+' 件',''))
    components.forEach((c,i)=>$('mvPick').add(new Option((i+1)+'　'+c.name+' · '+dimensions(c.size),i)))
    $('mvPick').value=params.part??''
    $('mvEditor').hidden=!single
    if(single){
      const c=components[params.part],edit=params.edits?.[params.part]||{}
      $('mvName').value=c.name
      inputs.forEach((id,i)=>$(id).value=(edit.size||c.size)[i])
      shifts.forEach((id,i)=>$(id).value=edit.offset?.[i]||0)
      $('mvBore').value=edit.bore||0;$('mvDX').value=edit.x||0;$('mvDY').value=edit.y||0
    }
  }
  return {open,panel}
}
