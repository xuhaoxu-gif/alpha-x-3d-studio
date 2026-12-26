// The canvas is a fixed 960 × 640 sketch plane. Profiles keep their original
// coordinates, so changing the scale never compounds rounding errors.
const $ = id => document.getElementById(id)
const W = 960, H = 640
const colors = {add:'#1464cb',cut:'#cb5212',ignore:'#818a99'}
const names = {circle:'圆',rect:'矩形',poly:'轮廓'}
const distance = (a,b) => Math.hypot(a[0]-b[0],a[1]-b[1])
const clamp = (x,lo,hi) => Math.max(lo,Math.min(hi,x))
const fmt = n => Number(n.toFixed(2))
const hints = {
  free:'按住拖动，一笔画一圈，松手自动闭合。', rect:'从一个角拖到对角。',circle:'从圆心向外拖出半径。',
  move:'拖动轮廓可平移，拖动白色控制点可改形。',scale:'依次点两个端点，再填入它们的实测距离。'
}
function bounds(shape){
  const [kind,x,y,a,b]=shape
  if(kind==='circle') return [x-a,y-a,x+a,y+a]
  if(kind==='rect') return [x-a/2,y-b/2,x+a/2,y+b/2]
  const pts=shape.slice(1)
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1])
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]
}
function path(shape){
  const [kind,x,y,a,b,r=0]=shape, p=new Path2D()
  if(kind==='circle') p.arc(x,y,a,0,2*Math.PI)
  else if(kind==='rect') p.roundRect(x-a/2,y-b/2,a,b,r)
  else {
    p.moveTo(...x)
    for(const pt of shape.slice(2)) p.lineTo(...pt)
    p.closePath()
  }
  return p
}
function handles(shape){
  if(shape[0]==='circle')return [[shape[1]+shape[3],shape[2]]]
  if(shape[0]==='poly')return shape.slice(1)
  const [x,y,r,b]=bounds(shape)
  return [[x,y],[r,y],[r,b],[x,b]]
}
function moveShape(shape,p,start,handle){
  const [x,y,r,b]=bounds(shape)
  const s=structuredClone(shape)
  if(handle<0){
    const dx=clamp(p[0]-start[0],-x,W-r),dy=clamp(p[1]-start[1],-y,H-b)
    if(s[0]==='poly')return ['poly',...s.slice(1).map(([a,b])=>[a+dx,b+dy])]
    s[1]+=dx;s[2]+=dy
  }else if(s[0]==='poly')s[handle+1]=p
  else if(s[0]==='circle')s[3]=clamp(distance(s.slice(1,3),p),1,Math.min(s[1],W-s[1],s[2],H-s[2]))
  else {
    const [a,b]=handles(s)[(handle+2)%4]
    const w=Math.max(1,Math.abs(a-p[0])),h=Math.max(1,Math.abs(b-p[1]))
    return ['rect',(a+p[0])/2,(b+p[1])/2,w,h,Math.min(s[5]||0,w/2,h/2)]
  }
  return s
}

// Simplify a pointer stroke by its maximum deviation from each line segment.
function simplify(pts,tolerance){
  const stack=[[0,pts.length-1]], keep=new Set(stack[0])
  while(stack.length){
    const [a,b]=stack.pop(), [x,y]=pts[a], dx=pts[b][0]-x,dy=pts[b][1]-y
    let max=tolerance,index
    for(let i=a+1;i<b;i++){
      const u=pts[i][0]-x,v=pts[i][1]-y
      const t=clamp((u*dx+v*dy)/(dx*dx+dy*dy||1),0,1)
      const d=Math.hypot(u-t*dx,v-t*dy)
      if(d>max){max=d;index=i}
    }
    if(index!==undefined){keep.add(index);stack.push([a,index],[index,b])}
  }
  return pts.filter((_,i)=>keep.has(i))
}
function newShape(tool,pts){
  const first=pts[0], [x,y]=first, last=pts.at(-1), [a,b]=last
  if(tool==='circle'){
    const radius=Math.min(distance(first,last),x,y,W-x,H-y)
    return radius>=2?['circle',x,y,radius]:null
  }
  if(tool==='rect'){
    const w=Math.abs(a-x),h=Math.abs(b-y)
    return Math.min(w,h)>=2?['rect',(x+a)/2,(y+b)/2,w,h]:null
  }
  const line=pts.slice()
  // Trim an overshoot at the starting point instead of leaving a tiny loop.
  if(line.length>6){
    let nearest=line.length-1
    for(let i=Math.floor(line.length*.75);i<line.length;i++)
      if(distance(first,line[i])<distance(first,line[nearest]))nearest=i
    if(distance(first,line[nearest])<16)line.length=nearest
  }
  let tol=2,poly=simplify(line,tol)
  while(poly.length>256)poly=simplify(line,tol*=1.5)
  if(poly.length>2&&distance(poly[0],poly.at(-1))<3)poly.pop()
  return poly.length>=3?['poly',...poly]:null
}
export function pixels(canvas){
  const {width,height}=canvas, bytes=canvas.getContext('2d').getImageData(0,0,width,height).data
  const rgb=new Uint8Array(width*height*3)
  for(let i=0,j=0;i<bytes.length;i+=4){rgb[j++]=bytes[i];rgb[j++]=bytes[i+1];rgb[j++]=bytes[i+2]}
  let str=''
  for(let i=0;i<rgb.length;i+=16384) str+=String.fromCharCode(...rgb.subarray(i,i+16384))
  return {width,height,rgb:btoa(str)}
}
export function paper(w,h){
  const c=document.createElement('canvas')
  c.width=w;c.height=h
  const ctx=c.getContext('2d',{willReadFrequently:true})
  ctx.fillStyle='white';ctx.fillRect(0,0,w,h)
  return c
}
function projection(model){
  const [w,d]=model.stats.size
  if(!w||!d)throw Error('当前模型缺少有效的俯视面积')
  const canvas=paper(W,H),ctx=canvas.getContext('2d'),k=Math.min((W-80)/w,(H-80)/d)
  let x=Infinity,y=-Infinity
  for(const part of model.parts)for(const v of part.vertices){x=Math.min(x,v[0]);y=Math.max(y,v[1])}
  ctx.setTransform(k,0,0,-k,(W-w*k)/2-x*k,(H-d*k)/2+y*k)
  ctx.fillStyle='#19293b';ctx.strokeStyle=ctx.fillStyle;ctx.lineWidth=.75/k
  ctx.lineJoin='round'
  for(const {faces,vertices} of model.parts){
    for(const [i,j,l] of faces){
      const a=vertices[i],b=vertices[j],c=vertices[l]
      if((b[0]-a[0])*(c[1]-a[1])===(b[1]-a[1])*(c[0]-a[0]))continue
      ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);ctx.lineTo(c[0],c[1])
      ctx.closePath();ctx.fill();ctx.stroke()
    }
  }
  ctx.resetTransform()
  return canvas
}

export function createTracer({api,apply,reference}){
  const dialog=$('tracer'),canvas=$('trCanvas'),ctx=canvas.getContext('2d')
  const sources=new WeakMap()
  let state,tool,active,drag,firstPoint,undo,redo,epoch=0
  function message(s,error=false){
    $('trStatus').textContent=s;$('trStatus').classList.toggle('err',error)
  }
  function ratio(){
    if(!(+state.mm>0))return 0
    if(state.points)return state.mm/distance(...state.points)
    const pads=state.rows.filter(r=>r.op==='add').map(r=>bounds(r.shape))
    if(!pads.length)return 0
    return state.mm/(Math.max(...pads.map(b=>b[2]))-Math.min(...pads.map(b=>b[0])))
  }
  function dot(p,r,fill,border){
    ctx.beginPath();ctx.arc(...p,r,0,2*Math.PI);ctx.fillStyle=fill;ctx.fill()
    ctx.lineWidth=2.5;ctx.strokeStyle=border;ctx.stroke()
  }
  function paint(){
    ctx.clearRect(0,0,W,H)
    const img=state.image
    if(img&&$('trShow').checked){
      ctx.globalAlpha=.78;ctx.drawImage(img,Math.floor((W-img.width)/2),Math.floor((H-img.height)/2));ctx.globalAlpha=1
    }else{
      for(let i=20;i<W;i+=20)for(let j=20;j<H;j+=20){
        ctx.fillStyle=i%100||j%100?'#d9e3f0':'#93b4db';ctx.fillRect(i-1,j-1,2,2)
      }
    }
    if(!state.rows.length&&!img&&!drag){
      ctx.textAlign='center';ctx.fillStyle='#405d7a';ctx.font='500 26px sans-serif'
      ctx.fillText('在这里画出零件的外形',W/2,H/2-10)
      ctx.font='20px sans-serif';ctx.fillStyle='#72859a'
      ctx.fillText('也可以导入俯拍照片或纸上画的线稿',W/2,H/2+34)
    }
    state.rows.forEach(({shape,op},i)=>{
      const p=path(shape), color=colors[op]
      ctx.setLineDash(op==='ignore'?[6,6]:[])
      ctx.fillStyle=color+(active===i?'35':'19');ctx.strokeStyle=color
      ctx.lineWidth=active===i?4:2.5;ctx.fill(p);ctx.stroke(p);ctx.setLineDash([])
      const [x,y,r,b]=bounds(shape)
      const point=[clamp((x+r)/2,17,W-17),clamp(y+Math.min(24,(b-y)/2),17,H-17)]
      dot(point,15,color,'white')
      ctx.font='bold 17px sans-serif';ctx.textAlign='center';ctx.fillStyle='white';ctx.fillText(i+1,point[0],point[1]+6)
    })
    if(tool==='move'&&state.rows[active]){
      for(const p of handles(state.rows[active].shape))dot(p,6,'white',colors[state.rows[active].op])
    }
    if(drag&&tool!=='move'){
      const pts=drag.pts,p=new Path2D()
      ctx.strokeStyle=colors[$('trOp').value];ctx.lineWidth=4
      if(tool==='free'){
        p.moveTo(...pts[0]);for(const pt of pts.slice(1))p.lineTo(...pt)
        ctx.stroke(p);ctx.beginPath();ctx.setLineDash([6,6]);ctx.moveTo(...pts.at(-1));ctx.lineTo(...pts[0]);ctx.stroke();ctx.setLineDash([])
      }else{
        const shape=newShape(tool,pts)
        if(shape)ctx.stroke(path(shape))
      }
    }
    const ink='#006c60'
    if(firstPoint)dot(firstPoint,8,ink,'white')
    else if(state.points){
      const [a,b]=state.points
      ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.strokeStyle=ink;ctx.lineWidth=3;ctx.stroke()
      for(const p of state.points)dot(p,7,ink,'white')
      if(+state.mm>0){
        ctx.font='bold 18px sans-serif';ctx.textAlign='center'
        const x=clamp((a[0]+b[0])/2,65,W-65),y=clamp((a[1]+b[1])/2-12,24,H-10)
        ctx.lineWidth=5;ctx.strokeStyle='white';ctx.fillStyle=ink
        ctx.strokeText(state.mm+' mm',x,y);ctx.fillText(state.mm+' mm',x,y)
      }
    }
  }
  function remember(){
    const {image,...data}=state
    return {...structuredClone(data),image}
  }
  function push(before=remember()){
    undo.push(before);if(undo.length>24)undo.shift();redo=[]
    message('请核对蓝色实体和橙色通孔。')
  }
  function choose(next){
    firstPoint=null;tool=next
    for(const b of $('trTools').children){
      b.classList.toggle('on',b.dataset.tool===tool)
      b.setAttribute('aria-pressed',String(b.dataset.tool===tool))
    }
    $('trOp').disabled=['scale','move'].includes(tool)
    $('trHint').textContent=hints[tool]
    canvas.style.cursor=tool==='move'?'move':'crosshair'
    paint()
  }
  function refresh(){
    $('trUndo').disabled=!undo.length;$('trRedo').disabled=!redo.length
    $('trClear').disabled=!state.rows.length
    $('trApply').disabled=!state.rows.some(r=>r.op==='add')
    $('trCount').textContent='· '+state.rows.length
    $('trMeasure').textContent=state.points?'两点距离':'实体总宽'
    $('trWidth').hidden=!state.points
    $('trMM').value=state.mm;$('trHeight').value=state.height
    $('trImage').hidden=!state.image
    $('trKind').value=state.source==='sketch'?'sketch':'photo'
    $('trThreshold').value=state.threshold||0
    $('trValue').textContent=state.threshold||'自动'
    $('trScaleHint').textContent=state.points?'按绿色标尺等比换算，厚度另填。':'按切孔前全部实体的总宽换算。也可用标尺点选一段已知长度。'
    const k=ratio()
    $('trRows').replaceChildren()
    if(!state.rows.length)$('trRows').textContent='画出外形后，可逐个设置高度和通孔。'
    state.rows.forEach(({shape,op,height},i)=>{
      const item=document.createElement('div')
      item.className='trItem'+(active===i?' chosen':'');item.dataset.op=op
      const label=document.createElement('button'),size=document.createElement('small')
      const [x,y,r,b]=bounds(shape)
      label.textContent=(i+1)+' · '+names[shape[0]]
      size.textContent=k?(shape[0]==='circle'?'Ø '+fmt((r-x)*k):fmt((r-x)*k)+' × '+fmt((b-y)*k)):'待标定'
      label.append(size);label.title='选择并调整轮廓'
      label.onclick=()=>{active=i;choose('move');refresh()}
      const type=document.createElement('select')
      for(const [value,name] of [['add','实体'],['cut','通孔'],['ignore','忽略']])type.add(new Option(name,value))
      type.value=op;type.setAttribute('aria-label','轮廓 '+(i+1)+' 类型')
      type.onchange=()=>{push();state.rows[i].op=type.value;active=i;refresh()}
      const z=document.createElement('input')
      Object.assign(z,{type:'number',min:.01,max:1000,step:'any',value:op==='add'?height??'':'',placeholder:op==='add'?state.height:'—',disabled:op!=='add'})
      z.setAttribute('aria-label','轮廓 '+(i+1)+' 高度')
      z.title='从底面起算，留空使用默认厚度'
      z.onchange=()=>{
        push()
        if(z.value==='')delete state.rows[i].height
        else state.rows[i].height=+z.value
        active=i;refresh()
      }
      if(op==='cut'&&shape[0]==='circle'&&k){
        z.disabled=false;z.value=fmt(2*shape[3]*k);z.max=2000
        z.title='输入实测孔径（mm）'
        z.setAttribute('aria-label','轮廓 '+(i+1)+' 孔径')
        size.textContent='孔径 / mm'
        z.onchange=()=>{
          const radius=+z.value/(2*k),[,x,y]=shape
          if(!(radius>=.01&&radius<=Math.min(x,y,W-x,H-y))){
            z.value=fmt(2*shape[3]*k)
            return message('孔径过小或超出画布，请检查数值。',true)
          }
          push();shape[3]=radius;active=i;refresh()
        }
      }
      const remove=document.createElement('button')
      remove.textContent='×';remove.title='删除轮廓 '+(i+1)
      remove.onclick=()=>{push();state.rows.splice(i,1);active=-1;refresh()}
      item.append(label,type,z,remove);$('trRows').append(item)
    })
    paint()
  }
  for(const b of $('trTools').children)b.onclick=()=>choose(b.dataset.tool)
  function coords(e){
    const rect=canvas.getBoundingClientRect()
    return [clamp(Math.round((e.clientX-rect.left)*W/rect.width),0,W),
            clamp(Math.round((e.clientY-rect.top)*H/rect.height),0,H)]
  }
  canvas.onpointerdown=e=>{
    if(drag||e.button!==0)return
    const p=coords(e)
    if(tool==='scale'){
      if(!firstPoint){firstPoint=p;paint();message('再点一下，选定另一个端点。');return}
      if(distance(firstPoint,p)<4)return message('两点太近，请重新选择第二个端点。',true)
      push();state.points=[firstPoint,p];state.mm='';choose('move');refresh()
      $('trMM').focus();message('填入绿色标尺对应的实测距离，单位为毫米。');return
    }
    if(tool==='move'){
      const hit=state.rows[active]?handles(state.rows[active].shape).findIndex(a=>distance(a,p)<12):-1
      if(hit<0)active=state.rows.findLastIndex(row=>ctx.isPointInPath(path(row.shape),...p))
      refresh()
      if(active<0)return
      drag={before:remember(),start:p,handle:hit}
    }else{
      if(state.rows.length>=48)return message('最多保留 48 条轮廓，请先删除多余轮廓。',true)
      drag={pts:[p]}
    }
    canvas.setPointerCapture(e.pointerId);drag.id=e.pointerId
  }
  canvas.onpointermove=e=>{
    if(!drag||e.pointerId!==drag.id)return
    const p=coords(e)
    if(tool==='move')state.rows[active].shape=moveShape(drag.before.rows[active].shape,p,drag.start,drag.handle)
    else if(drag.pts.length<4096&&distance(p,drag.pts.at(-1))>=2)drag.pts.push(p)
    paint()
  }
  canvas.onpointerup=e=>{
    if(!drag||e.pointerId!==drag.id)return
    canvas.onpointermove(e)
    if(tool==='move'){
      if(distance(drag.start,coords(e))>0)push(drag.before)
    }else{
      const shape=newShape(tool,drag.pts)
      if(shape){
        push();active=state.rows.length;state.rows.push({shape,op:$('trOp').value})
      }else message('轮廓太小，请按住并拖动。',true)
    }
    drag=null;refresh()
  }
  canvas.onpointercancel=()=>{if(drag?.before)state=drag.before;drag=null;refresh()}
  function history(from,to){
    if(!from.length||drag)return
    to.push(remember());state=from.pop();active=-1;firstPoint=null;refresh();message('已更新画板')
  }
  $('trUndo').onclick=()=>history(undo,redo)
  $('trRedo').onclick=()=>history(redo,undo)
  $('trClear').onclick=()=>{push();state.rows=[];active=-1;firstPoint=null;refresh()}
  $('trWidth').onclick=()=>{push();state.points=null;state.mm='';choose('move');refresh();$('trMM').focus()}
  $('trMM').onchange=()=>{push();state.mm=$('trMM').value;refresh()}
  $('trHeight').onchange=()=>{push();state.height=$('trHeight').value;refresh()}
  $('trShow').onchange=paint
  $('trThreshold').oninput=()=>{$('trValue').textContent=+$('trThreshold').value||'自动'}
  $('trExample').onclick=()=>{
    push()
    state={source:'example',mm:120,height:4,rows:[
      {op:'add',shape:['rect',380,320,540,260,48]},
      {op:'add',shape:['circle',380,320,96],height:14},
      {op:'cut',shape:['circle',380,320,45]},
      {op:'cut',shape:['circle',177,320,19]},
      {op:'cut',shape:['circle',583,320,19]},
      {op:'add',shape:['circle',792,320,82]},
      {op:'cut',shape:['circle',792,320,45]}
    ]}
    active=1;choose('move');refresh();message('示例含支座和垫圈。试着修改第 2 个轮廓的凸台高度。')
  }
  function lock(value){
    dialog.querySelector('.trBody').inert=value
    $('trApply').disabled=value||!state.rows.some(r=>r.op==='add')
  }
  async function detect(){
    if(!state.image)return
    const id=++epoch, mode=$('trKind').value, threshold=+$('trThreshold').value
    message('正在本机提取轮廓…');lock(true)
    try{
      const result=await api('recognise',{...pixels(state.image),mode,threshold})
      if(id!==epoch)return
      push()
      if(state.source!=='mesh')state.source=mode
      state.threshold=threshold;state.rows=result.rows
      active=0;choose('move');refresh()
      const warning=result.skipped?'，跳过 '+result.skipped+' 条边缘或不完整轮廓':''
      message('提取 '+result.rows.length+' 条轮廓，色差 '+result.threshold+warning+'。'+
        (state.source==='mesh'?'俯视投影只保留外形和可见通孔，请复核厚度。':'请核对孔位和高度，纸上画的图可切换「手绘线稿」。'))
    }catch(e){if(id===epoch)message(e.message,true)}
    finally{if(id===epoch)lock(false)}
  }
  $('trDetect').onclick=detect
  $('trKind').onchange=detect
  $('trPhoto').onclick=()=>$('trFile').click()
  $('trFile').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)load(f)}
  $('trRef').onclick=()=>{reference(state.image.toDataURL());dialog.close()}
  async function load(file){
    const id=++epoch
    lock(true);message('正在读取图片…')
    try{
      if(file.size>32*1024*1024||!/[.](jpe?g|png|webp)$/i.test(file.name))throw Error('请使用 32 MB 以内的 JPG、PNG 或 WebP 图片。')
      const img=await createImageBitmap(file).catch(()=>{throw Error('无法解码图片，请检查文件或换用 PNG、JPG、WebP。')})
      try{
        if(id!==epoch)return
        const k=Math.min(W/img.width,H/img.height)
        const image=paper(Math.round(k*img.width),Math.round(k*img.height))
        if(Math.min(image.width,image.height)<16)throw Error('图片过窄，请先裁出要建模的部分。')
        image.getContext('2d').drawImage(img,0,0,image.width,image.height)
        push()
        state={source:'photo',mm:'',height:4,rows:[],image}
      }finally{img.close()}
      $('trShow').checked=true;active=-1;choose('free');refresh()
      await detect()
    }catch(e){if(id===epoch)message(e.message||'无法读取图片，请检查文件。',true)}
    finally{if(id===epoch)lock(false)}
  }
  $('trClose').onclick=()=>dialog.close()
  dialog.onclose=()=>{
    // A prior close event can be delivered after the next import opened the dialog.
    if(dialog.open)return
    epoch++;drag=null;firstPoint=null;undo=[];redo=[];state=null
    ctx.clearRect(0,0,W,H)
  }
  dialog.oncancel=e=>{if($('trClose').disabled)e.preventDefault()}
  $('trApply').onclick=async()=>{
    const mm=+$('trMM').value, height=+$('trHeight').value
    if(!mm||!$('trMM').checkValidity())return message('请填写参考长度，范围为 0.1 至 2000 mm。',true)
    if(!height||!$('trHeight').checkValidity())return message('请填写厚度，范围为 0.01 至 1000 mm。',true)
    if(firstPoint)return message('请选定第二个标定点。',true)
    const rows=state.rows.map(({shape,op,height:z})=>op==='add'?{shape,op,height:z??height}:{shape,op})
    const params={source:state.source,mm,points:state.points||null,defaultHeight:height,rows}
    if(state.image)sources.set(rows,{image:state.image,threshold:state.threshold})
    lock(true);$('trClose').disabled=true;message('正在生成实体并检查网格…')
    const id=++epoch
    try{
      await apply({key:'trace',params},state.editing)
      if(id===epoch)dialog.close()
    }catch(e){if(id===epoch)message(e.message,true)}
    finally{$('trClose').disabled=false;if(id===epoch)lock(false)}
  }
  function open(params){
    epoch++;undo=[];redo=[];active=-1;drag=null;firstPoint=null
    state={source:'hand',rows:[],mm:100,height:4}
    if(params){
      state={...structuredClone(params),editing:true,height:params.defaultHeight||4,...sources.get(params.rows)}
      for(const row of state.rows)if(row.height===state.height)delete row.height
    }
    $('trOp').value='add';$('trShow').checked=true
    dialog.showModal();dialog.querySelector('.trBody').scrollTop=0;dialog.querySelector('.trSettings').scrollTop=0
    lock(false);choose(params?'move':'free');refresh()
    message('蓝色为实体，橙色为通孔。照片请正对物体拍摄，四周留出纯色背景。')
  }
  return {open,photo(file){open();load(file)},outline(model){
    const image=projection(model)
    open()
    state={source:'mesh',mm:model.stats.size[0],height:model.stats.size[2],rows:[],image}
    refresh();detect()
  }}
}
