import {createLibrary} from './library.js'
import {placement,poseEditor,markDimensions,sizeOf,format} from './inspection.js'
import {createChat} from './chat.js'
import {createOrbit} from './orbit.js'
import {createMultiview} from './multiview.js'
import {createTracer} from './trace.js'
import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
const $=id=>document.getElementById(id),{profile,templates,token,examples}=window.boot, demo=!!examples, clone=structuredClone
let spec,model,changing=false,seq=0,busy=false,past=[],future=[],color='#3886dc',timer,pinning=false,assembled=false
const icons={import:'M12 16V3m-5 5 5-5 5 5M3 14v6h18v-6',save:'M4 3h13l4 4v14H3V3zM8 3v6h8V3M7 21v-8h10v8',download:'M12 3v13m-5-5 5 5 5-5M3 15v6h18v-6',undo:'M9 5 3 11l6 6M3 11h12a6 6 0 0 1 6 6v2',redo:'M15 5l6 6-6 6m6-6H9a6 6 0 0 0-6 6v2',fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M9 9h6v6H9z',plan:'M3 4h18v16H3zM7 8h10v8H7z',edges:'M12 2 2 7v10l10 5 10-5V7zM2 7l10 5 10-5m-10 5v10M2 17l10-5 10 5',pin:'M19 10c0 6-7 12-7 12S5 16 5 10a7 7 0 1 1 14 0M15 10a3 3 0 1 0-6 0 3 3 0 0 0 6 0',up:'M12 20V4m-7 7 7-7 7 7',open:'M14 3h7v7M21 3l-11 11M9 5H3v16h16v-6'}
document.querySelectorAll('[data-i]').forEach(b=>b.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 24 24"><path d="'+icons[b.dataset.i]+'"/></svg>'))
function say(s,e=false){clearTimeout(timer);$('msg').textContent=s;$('msg').className='float'+(e?' error':'');$('msg').hidden=false;timer=setTimeout(()=>$('msg').hidden=true,e?6500:3500)}
const codexPanel=!demo&&!!window.boot.codexPanel&&/^#codex(?:\/saved\/[0-9a-z_-]+)?$/.test(location.hash)
if(codexPanel){
 document.body.classList.add('codex')
 $('mode').textContent='Codex · 本机预览'
 $('chatTab').textContent='Codex'
}
let chat
function tab(t){
 if(t==='chat')$('msg').hidden=true
 document.querySelector('main').classList.toggle('talking',t==='chat')
 for(let b of document.querySelectorAll('nav button')){let on=b.dataset.tab===t;b.classList.toggle('on',on);$(b.dataset.tab).hidden=!on}$('inspector').scrollTop=0;chat?.show(t==='chat')}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>tab(b.dataset.tab))
$('export').onclick=()=>{tab('build');if(innerWidth<=720)$('inspector').scrollIntoView({behavior:'smooth'})}
$('printer').textContent=profile.printer||'机型待确认';$('nozzle').textContent=profile.nozzle?profile.nozzle+' mm 喷嘴':''
$('bed').textContent=profile.bed?profile.bed.join(' × ')+' mm · 预设':'请在拓竹选择机型'
const labels={custom:'自定义分层',mesh:'导入模型',trace:'手绘 / 照片模型',multiview:'四视图重建'}
for(let [k,t] of Object.entries(templates))$('choose').add(new Option(t.name,k))
if(!demo){
 $('choose').add(new Option('自定义分层','custom'))
 $('choose').add(new Option(labels.trace,'trace'))
 $('choose').add(new Option(labels.multiview,'multiview'))
}else $('startOrbit').hidden=$('startMulti').hidden=$('traceEntry').hidden=true
if(demo){$('chatTab').hidden=true;$('mode').textContent='离线样例 · 完整版请运行「启动工作台」';for(const id of ['command','save','load','slice','step','bambu','reset'])$(id).hidden=true}
const view=$('view'),scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,0.01,500000)
camera.up.set(0,0,1)
let renderer
try{renderer=new T.WebGLRenderer({canvas:view,antialias:true,alpha:true})}catch(e){say('当前浏览器未启用 WebGL 2，请换用支持硬件加速的浏览器。',true)}
const controls=new OrbitControls(camera,view)
controls.screenSpacePanning=true;controls.minZoom=.07;controls.maxZoom=70
const group=new T.Group();scene.add(group)
scene.add(new T.HemisphereLight(0xeaf5ff,0x91a1b2,1.85))
const key=new T.DirectionalLight(0xfff6ea,2.1);key.position.set(-100,-120,240);scene.add(key)
const back=new T.DirectionalLight(0xd2e6ff,1);back.position.set(80,180,90);scene.add(back)
let mode='bed',layout,focus=null,solo=false,boxes=[],sceneBox,topPad=0,bottomPad=0,defaultColors=true
let grid,span=200,fitHeight=0,fitWidth=0,shadow,center=new T.Vector3()
const canvas=document.createElement('canvas');canvas.width=canvas.height=256
const ctx=canvas.getContext('2d'),grad=ctx.createRadialGradient(128,128,5,128,128,128)
grad.addColorStop(0,'#16273966');grad.addColorStop(.7,'#16273932');grad.addColorStop(1,'#16273900');ctx.fillStyle=grad;ctx.fillRect(0,0,256,256)
shadow=new T.Mesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({map:new T.CanvasTexture(canvas),transparent:true,depthWrite:false}));scene.add(shadow)
function draw(){
 if(!model)return
 renderer?.render(scene,camera)
 if(layout&&sceneBox&&$('measureToggle').classList.contains('on')){
  const selected=focus==null?null:boxes[focus]
  const round=layout.cleanJar&&(!!selected||(mode==='assembly'&&boxes[0].min.x===boxes[1].min.x))
  const ratio=layout.mouthRatio
  const mouth=round&&ratio&&focus===0&&(mode!=='assembly'||solo)?format(sizeOf(selected)[0]*ratio):null
  markDimensions({camera,view,box:selected||sceneBox,boxes,jar:round||layout.cleanJar&&mode==='explode',
   selected:focus,explode:mode==='explode',mouth,top:topPad,bottom:bottomPad})
 }
 for(let [i,el] of [...$('pins').children].entries()){
  let note=spec.notes[i],obj=group.children[note.part];el.hidden=!obj?.visible;if(el.hidden)continue
  let pt=obj.localToWorld(new T.Vector3(...note.xyz)).project(camera)
  el.style.left=(pt.x+1)*50+'%';el.style.top=(1-pt.y)*50+'%'
 }
}
controls.addEventListener('change',draw)
function resize(){
 let w=view.clientWidth,h=view.clientHeight
 if(!w||!h)return
 renderer?.setPixelRatio(Math.min(2,devicePixelRatio));renderer?.setSize(w,h,false)
 // Leave room above and below the model for the toolbars.
 topPad=$('top').offsetTop+$('top').offsetHeight+3
 bottomPad=h-($('command').offsetHeight?$('command'):$('bottom')).offsetTop+3
 $('scene').style.setProperty('--refY',topPad+'px')
 const extra=$('measureToggle').classList.contains('on')?54:10
 const s=Math.max(span*.88,fitWidth*h/Math.max(90,w-2*extra-14),fitHeight*h/Math.max(65,h-topPad-bottomPad-extra-8))
 const shift=(topPad-bottomPad)*s/2/h
 Object.assign(camera,{top:s/2+shift,bottom:-s/2+shift,left:-s*w/h/2,right:s*w/h/2})
 camera.updateProjectionMatrix();draw()
}
const watcher=new ResizeObserver(resize)
for(const el of [view,$('top'),$('command'),$('bottom')])watcher.observe(el)
function fit(plan=false){
 if(!sceneBox)return
 let box=sceneBox,size=box.getSize(new T.Vector3())
 center=box.getCenter(new T.Vector3())
 span=Math.max(.1,Math.hypot(size.x,size.y,size.z))
 camera.zoom=1;camera.position.copy(center).addScaledVector(plan?new T.Vector3(0,-.00001,1):new T.Vector3(.78,-1.26,mode==='explode'&&layout.jar&&!solo ? .57 : 1.06),span*2)
 controls.target.copy(center);controls.update()
 const up=new T.Vector3(0,1,0).applyQuaternion(camera.quaternion),point=new T.Vector3()
 const right=new T.Vector3(1,0,0).applyQuaternion(camera.quaternion)
 fitHeight=fitWidth=0
 for(const mesh of group.children){
  if(!mesh.visible)continue
  const vertices=mesh.geometry.attributes.position
  for(let i=0;i<vertices.count;i++){
   point.fromBufferAttribute(vertices,i).applyMatrix4(mesh.matrixWorld).sub(center)
   fitHeight=Math.max(fitHeight,2*Math.abs(point.dot(up)))
   fitWidth=Math.max(fitWidth,2*Math.abs(point.dot(right)))
  }
 }
 resize()
}
$('fit').onclick=()=>fit();$('plan').onclick=()=>fit(true)
$('edges').onclick=()=>{let on=$('edges').classList.toggle('on');group.children.forEach(m=>m.material.wireframe=on);draw()}
function clearGroup(){
 for(let m of [...group.children]){m.geometry.dispose();m.material.dispose();group.remove(m)}
 if(grid){scene.remove(grid);grid.geometry.dispose();grid.material.dispose();grid=null}
}
function hinge(angle){
 if(spec.key!=='hinge')return
 let [l,r,p]=group.children,{pin,gap,length}=spec.params,R=pin/2+gap+2
 assembled=angle!==null
 for(let o of group.children){o.position.set(0,0,0);o.rotation.set(0,0,0)}
 if(assembled){
  l.position.x=R+4
  r.rotation.y=-angle*Math.PI/180
  r.position.set(-R-4,0,-R).applyEuler(r.rotation);r.position.z+=R
  p.rotation.x=Math.PI/2;p.position.set(0,length/2+2+gap,-length/2-6)
 }
 $('deg').textContent=assembled?angle+'°':'铺板';$('resetAngle').textContent=assembled?'铺板':'装配'
}
$('angle').oninput=()=>useMode('assembly')
$('resetAngle').onclick=()=>useMode(assembled?'bed':'assembly')
let photoAssembly=false
function previewColor(i){
 if(layout?.jar&&defaultColors)return i?'#1f6459':'#89beaa'
 return model?.multiview&&model.parts.length>1&&i%3!==0?
  ['','#e79a43','#3ca391'][i%3]:(i===2?'#df9947':color)
}
const refreshPoses=poseEditor(()=>({spec,model,layout}),next=>{
 if(changing)return
 chat?.select(null)
 change(next,true,true,false,'pose')
})
function styleSelection(){
 const picker=$('partFocus')
 picker.value=focus==null?'':String(focus)
 $('soloView').disabled=$('partDownload').disabled=focus==null
 $('soloView').classList.toggle('on',solo)
 $('soloView').textContent=solo?'返回':'单看'
 $('soloView').title=solo?'返回全部零件':'单独查看选中的零件'
 group.children.forEach((m,i)=>{
  const dim=focus!=null&&focus!==i
  m.visible=!solo||!dim
  m.material.opacity=dim ? .24 : 1
  m.material.transparent=dim
  m.material.depthWrite=!dim
  m.material.emissive.set(focus===i?'#08203a':'#000000')
  m.material.needsUpdate=true
 })
}
function arrange(reset=true){
 if(!layout)return
 const many=group.children.length>1
 const unsplit=spec.key==='mesh'&&!model.components
 const selectedMode=solo?'bed':mode
 photoAssembly=!!(model.multiview&&mode==='assembly')
 layout.position(selectedMode)
 if(spec.key==='hinge'&&selectedMode!=='explode')hinge(selectedMode==='assembly'?+$('angle').value:null)
 else assembled=false
 $('assembly').hidden=spec.key!=='hinge'||solo||mode==='explode'
 $('partBar').hidden=!many||demo||unsplit
 $('backToSet').hidden=!(spec.params.part!=null&&(model.components||model.multiview))
 $('combineView').hidden=!many||unsplit
 $('combineView').textContent=layout.known?'组合':'原位'
 $('combineView').title=layout.known?'查看组装后的尺寸':'文件未提供装配位置。可在「设计」设置组合位置'
 $('bedView').hidden=!many||unsplit||!layout.known
 $('explodeView').hidden=!many&&!unsplit
 $('explodeView').textContent=unsplit?'拆分零件':'拆分'
 for(const [id,key] of [['combineView','assembly'],['explodeView','explode'],['bedView','bed'],['mvAssemble','assembly'],['mvBed','bed']]){
  const on=mode===key&&!solo
  $(id).classList.toggle('on',on)
  $(id).setAttribute('aria-pressed',String(on))
 }
 styleSelection()
 boxes=group.children.map(o=>new T.Box3().setFromObject(o,true))
 sceneBox=new T.Box3()
 boxes.forEach((b,i)=>{if(group.children[i].visible)sceneBox.union(b)})
 const mid=sceneBox.getCenter(new T.Vector3()),[w,d,h]=sceneBox.getSize(new T.Vector3()).toArray()
 if(grid){scene.remove(grid);grid.geometry.dispose();grid.material.dispose()}
 const unit=Math.max(.1,10**Math.floor(Math.log10(Math.max(w,d,h)/4)))
 grid=new T.GridHelper(80*unit,80,0xa8bacd,0xb7c4d4);grid.rotation.x=Math.PI/2;grid.position.set(mid.x,mid.y,sceneBox.min.z-.002)
 grid.material.transparent=true;grid.material.opacity=.38;grid.material.depthWrite=false;scene.add(grid)
 shadow.position.set(mid.x,mid.y,sceneBox.min.z-.001);shadow.scale.set(w*1.48,d*1.55,1)
 shadow.visible=!assembled&&mode!=='explode'
 showDimensions()
 if(reset||Math.hypot(w,d,h)>span*1.25||Math.hypot(w,d,h)<span*.6)fit()
 else resize()
}
function buildMeshes(reset,restart,reason){
 clearGroup()
 for(const p of model.parts){
  const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(p.vertices.flat(),3));g.setIndex(p.faces.flat());g.computeVertexNormals()
  group.add(new T.Mesh(g,new T.MeshStandardMaterial({roughness:.62,metalness:.08,flatShading:true,side:T.DoubleSide,wireframe:$('edges').classList.contains('on')})))
 }
 layout=placement(spec,model,group.children)
 if(restart||model.parts.length===1){
  focus=null;solo=false
  mode=(model.parts.length>1&&(model.multiview||layout.custom||layout.jar&&model.components))?'assembly':'bed'
  if(restart)defaultColors=true
 }
 if(focus>=model.parts.length){focus=null;solo=false}
 if(reason==='pose'){solo=false;mode='assembly'}
 if(!layout.known&&mode==='bed'&&model.components)mode='assembly'
 if(reason==='explode'&&model.parts.length>1){mode='explode';solo=false}
 if(reason==='explode'&&model.parts.length===1)say('只找到一个连续实体，未找到可拆开的独立零件。')
 const list=$('partFocus')
 list.replaceChildren(new Option('全部 · '+model.parts.length+' 件',''))
 for(const [i,o] of group.children.entries()){
  const part=model.parts[i]
  o.material.color.set(previewColor(i))
  list.add(new Option((i+1)+' · '+part.name.split(' · ')[0],i))
  list.lastChild.title=part.name+' / '+part.dimensions.join(' × ')+' mm'
 }
 refreshPoses()
 arrange(reset)
}
function useMode(next){
 if(!model||changing)return
 if(next==='explode'&&spec.key==='mesh'&&!model.components){
  return change({...spec,notes:[],params:{...spec.params,split:true,part:null}},true,true,false,'explode')
 }
 if(solo)solo=false
 mode=next
 chat?.select(null)
 arrange()
}
$('backToSet').onclick=()=>change({...spec,notes:[],params:{...spec.params,part:null}})
$('combineView').onclick=()=>useMode('assembly')
$('explodeView').onclick=()=>useMode('explode')
$('bedView').onclick=()=>useMode('bed')
$('measureToggle').onclick=()=>{
 const on=$('measureToggle').classList.toggle('on')
 $('measureToggle').setAttribute('aria-pressed',String(on))
 $('measureLayer').replaceChildren()
 resize()
}
$('partFocus').onchange=e=>chat?.select(e.target.value===''?null:Number(e.target.value)+1)
$('soloView').onclick=()=>{if(focus!=null){solo=!solo;arrange()}}
$('partDownload').onclick=()=>$('aiSingle').click()
function nodes(id,values,tag='div'){$(id).replaceChildren(...values.map(v=>{let n=document.createElement(tag);n.textContent=v;return n}))}
function notes(){let ns=spec.notes||[];nodes('pins',ns.map((_,i)=>'● '+(i+1)),'span');nodes('pinlist',ns.map((n,i)=>(i+1)+'. '+n.text));draw()}
$('pin').onclick=()=>{pinning=$('pin').classList.toggle('on');if(pinning)say('请点选模型表面，添加修改意见')}
let down
view.addEventListener('pointerdown',e=>{down=[e.clientX,e.clientY]})
view.addEventListener('click',e=>{
 if((!pinning&&(!chat||(!chat.active&&model?.parts.length===1)))||!model||!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>5)return
 let r=new T.Raycaster();r.setFromCamera({x:2*e.offsetX/view.clientWidth-1,y:1-2*e.offsetY/view.clientHeight},camera)
 let hit=r.intersectObjects(group.children.filter(o=>o.visible))[0]
 if(!pinning){
  if(spec.key==='mesh'&&!model.components&&model.parts.length>1){say('请先点「拆分零件」以独立选择和修改。');return}
  chat.select(hit?group.children.indexOf(hit.object)+1:null)
  return
 }
 if(!hit)return
 let text=prompt('标注内容（会随设计 JSON 保存）')
 if(text){push();(spec.notes??=[]).push({text,part:group.children.indexOf(hit.object),xyz:hit.object.worldToLocal(hit.point).toArray()});notes();chat?.dirty()}
 $('pin').click()
})
for(let c of ['#3886dc','#f0a143','#50a99a','#424f60','#e8e9e6']){
 let b=document.createElement('button');b.style.background=c;b.title=c;b.className=color===c?'active':''
 b.onclick=()=>{color=c;defaultColors=false;for(let a of $('colors').children)a.classList.toggle('active',a===b);group.children.forEach((m,i)=>m.material.color.set(previewColor(i)));draw()};$('colors').append(b)
}
function fields(k){return k==='mesh'?{scale:['缩放 %',100,1,1000,1]}:templates[k]?.params||{}}
function defaults(k){return k==='custom'?{layers:[{height:5,add:[['rect',0,0,88,46,6]],cut:[['circle',0,0,15]]}]}:Object.fromEntries(Object.entries(fields(k)).map(([k,v])=>[k,v[1]]))}
function param(parent,label,v,min,max,step,change){
 let row=document.createElement('label');row.className='param'
 let name=document.createElement('span');name.textContent=label;row.append(name)
 let r=document.createElement('input'),n=document.createElement('input')
 Object.assign(r,{type:'range',min,max,step,value:v});Object.assign(n,{type:'number',min,max,step:'any',value:v})
 r.setAttribute('aria-label',label+' 滑杆');r.oninput=()=>n.value=r.value;r.onchange=()=>change(+r.value);n.onchange=()=>change(n.value===''?NaN:+n.value)
 n.disabled=r.disabled=demo&&parent==='params'
 row.append(r,n);$(parent).append(row)
}
function reconstructionPanel(){
 const {key,params:p}=spec
 $('traceLabel').textContent=key==='trace'?'编辑草图 / 照片':'手绘 / 照片建模'
 $('meshSplit').hidden=key!=='mesh'
 if(key==='mesh'){
  const list=$('meshParts'),parts=model.components
  $('splitMesh').hidden=!!parts;list.hidden=!parts
  $('meshInfo').textContent='按共边连接拆分闭合网格。已连成一体的结构无法自动拆开。'
  if(parts){
   list.replaceChildren(new Option('全部零件 · '+parts.length+' 件',''))
   parts.forEach((part,i)=>list.add(new Option((i+1)+'  '+part.name+'  /  '+part.size.join(' × ')+' mm',i)))
   list.value=p.part??''
   $('meshInfo').textContent=parts.length===1?'仅找到一个独立实体。':p.part==null?
    (layout.known?'可在视图中选中单件并导出 STL。':'当前使用文件原始位置。请展开「组合位置」设置装配坐标。')+' 下拉框切换单件打印。':
    '当前零件已居中落床。模型文件只导出所选件，设计 JSON 保留完整样例。'
  }
 }
 if(key==='trace'){
  const name=p.points?'标尺长度':'实体总宽'
  param('params',name,p.mm,.1,2000,.1,mm=>change({...spec,params:{...p,mm}}))
  const text=document.createElement('p');text.className='note'
  text.textContent=p.rows.filter(r=>r.op==='add').length+' 个实体轮廓 · '+p.rows.filter(r=>r.op==='cut').length+' 处贯穿切除。点击「编辑草图 / 照片」调整孔位和高度。'
  const btn=document.createElement('button');btn.className='plain';btn.textContent='新建空白草图';btn.onclick=()=>tracer.open()
  $('params').append(text,btn)
 }
}
function panel(){
 $('params').replaceChildren()
 if(spec.key==='custom'){
  let ta=document.createElement('textarea');ta.value=JSON.stringify(spec.params,null,2)
  let btn=document.createElement('button');btn.textContent='应用分层';btn.onclick=()=>{try{change({...spec,params:JSON.parse(ta.value)},true)}catch{say('请检查 JSON 格式',true)}}
  $('params').append(ta,btn)
 }
 for(let [k,[label,d,a,b,s]] of Object.entries(fields(spec.key)))param('params',label,spec.params[k],a,b,s,v=>change({...spec,params:{...spec.params,[k]:v}},false))
 reconstructionPanel()
 multi.panel(spec.params,model.multiview,photoAssembly)
 $('prompt').placeholder=window.boot.codexChat?'告诉 Codex 你想做什么…':({multiview:'在右侧选择零件并修改尺寸',trace:'点击「编辑草图 / 照片」修改轮廓',tray:'试试「宽 180，壁厚 3，分成 4 格」',mount:'试试「板厚 5，孔径 6」',spacer:'试试「外径 30，内径 12」',hinge:'试试「间隙 0.4，销轴直径 5」',mesh:'试试「缩放 120」'})[spec.key]||'编辑右侧分层 JSON，或交给 Agent 修改'
 $('reset').disabled=['mesh','trace','multiview'].includes(spec.key)
}
const beam={L:80,b:20,h:5,F:5,E:2500}
function calc(){
 let {L,b,h,F,E}=beam,s=6*F*L/(b*h*h),d=4*F*L**3/(E*b*h**3)
 $('stress').textContent=Object.values(beam).every(v=>v>0&&Number.isFinite(v))?'根部名义弯应力 '+s.toFixed(2)+' MPa · 端部挠度 '+d.toFixed(3)+' mm'+(d>L/10||L/h<10?'\n超出细长梁或小挠度近似范围，请勿采用。':''):'请输入有效正数'
}
for(let [k,label,max] of [['L','长度 mm',300],['b','宽度 mm',100],['h','厚度 mm',30],['F','端力 N',100],['E','模量 MPa',5000]])param('beam',label,beam[k],.1,max,.1,v=>{beam[k]=v;calc()})
calc()
function showDimensions(){
 if(!sceneBox)return
 const single=model.parts.length===1, selected=focus!=null&&boxes[focus]&&!single
 let prefix=selected?'第 '+(focus+1)+' 件 ':single?'':mode==='bed'?'铺板 ':layout.known?'装配 ':'原位 '
 const dims=selected?sizeOf(boxes[focus]):(mode==='bed'||single?model.stats.size:sizeOf(sceneBox))
 $('dimensions').textContent=mode==='explode'&&!selected?'拆分预览 · 点击零件查看尺寸 (mm)':prefix+dims.join(' × ')+' mm'
 $('dimensions').title='宽 × 深 × 高，单位毫米。打印布局 '+model.stats.size.join(' × ')+' mm'
 $('counter').textContent=(solo?'单件':model.stats.parts+' 件')+' · '+(solo?model.parts[focus].faces.length:model.stats.faces).toLocaleString()+' 面'
}
function report(){
 let s=model.stats
 showDimensions()
 $('volume').textContent=s.volume+' cm³'
 $('closed').textContent=s.closed?'边界闭合':'需修复';$('closed').classList.toggle('warn',!s.closed)
 $('fits').textContent=s.fits===null?'待核对':s.fits?'尺寸适配':'超出范围';$('fits').classList.toggle('warn',!s.fits)
 $('warn').textContent=s.warnings.join('\n')
 $('stats').textContent=[(s.parts>1?'打印布局 ':'')+s.size.join(' × ')+' mm',s.parts+' 件 · '+s.faces.toLocaleString()+' 面',$('closed').textContent+' · '+$('fits').textContent].join('\n')
 $('report').textContent='';$('slice').disabled=$('bambu').disabled=!profile.installed||s.fits===false
 nodes('parts',model.parts.map(p=>p.name+' × 1'));nodes('steps',model.steps||templates[spec.key]?.steps||['核对单位和摆放方向。','检查每一层轮廓与支撑，先做小样。'],'li')
 notes()
}
async function api(action,data,signal,keepalive=false){
 let r=await fetch('/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':token},body:JSON.stringify(data),signal,keepalive})
 if(!r.ok)throw Error((await r.json()).error||'工作台连接失效，请刷新')
 return r.headers.get('Content-Type').includes('json')?r.json():r.blob()
}
function sync(){$('undo').disabled=!past.length;$('redo').disabled=!future.length}
function push(){if(spec){past.push({...spec,notes:spec.notes?.slice()});if(past.length>24)past.shift();future=[];sync()}}
async function change(next,reset=true,history=true,strict=false,reason='manual',signal){
 let id=++seq;changing=true
 try{
  if(!Object.hasOwn(templates,next.key)&&!Object.hasOwn(labels,next.key))throw Error('无法识别设计类型')
  next={...next,params:{...defaults(next.key),...next.params}}
  if(next.notes&&(!Array.isArray(next.notes)||next.notes.some(n=>!Array.isArray(n.xyz)||n.xyz.length!==3||!n.xyz.every(Number.isFinite)||!Number.isInteger(n.part)||typeof n.text!=='string')))throw Error('标注格式错误')
  let m=demo?examples[next.key]:await api('preview',next,signal)
  signal?.throwIfAborted()
  if(id!==seq)return
  if(history)push()
  const restart=!spec||spec.key!==next.key||reason==='open'||spec.data!==next.data||m.parts.length!==model.parts.length
  spec=next;model=m
  if(next.key==='mesh'&&!$('choose').querySelector('[value="mesh"]'))$('choose').add(new Option(labels.mesh,'mesh'))
  const photoOption=$('choose').querySelector('[value="multiview"]')
  if(photoOption)photoOption.textContent=m.multiview?.orbit?'视频环拍重建':labels.multiview
  $('choose').value=next.key
  $('pins').replaceChildren()
  buildMeshes(reset,restart,reason);panel();report();sync()
  if(next.key==='mesh')$('choose').selectedOptions[0].textContent=layout.jar?'茶叶罐':labels.mesh
  chat?.refresh(reason)
  return true
 }catch(e){if(strict)throw e;if(id===seq){say(e.message,true);if(spec){$('choose').value=spec.key;panel()}}}
 finally{if(id===seq)changing=false}
}
$('undo').onclick=()=>{if(past.length){future.push(spec);change(past.pop(),true,false,false,'undo')}}
$('redo').onclick=()=>{if(future.length){past.push(spec);change(future.pop(),true,false,false,'redo')}}
$('reset').onclick=()=>change({key:spec.key})
const library=demo?null:createLibrary({api,change,say,tab,photo:f=>tracer.photo(f),video:f=>orbit.open(null,f)})
$('choose').onchange=e=>{
 const value=e.target.value
 if(library?.choose(value)){$('choose').value=spec?.key||'tray';return}
 if(value==='multiview'||value==='trace'){
  $('choose').value=spec.key
  if(value==='trace')tracer.open()
  else multi.open()
 }else{
  change({key:value},true,true,false,'open')
  if(!chat?.active)tab('edit')
 }
}
if(!demo)chat=createChat({
 api,tab,say,download,codexPanel,state:()=>({spec,model,seq,changing}),
 apply:(next,reason)=>change(next,true,true,true,reason),
 highlight(index){
  const refit=solo&&focus!==index
  focus=index
  if(index==null)solo=false
  if(refit){arrange();return}
  styleSelection();showDimensions()
  if(index!=null&&!$('posePanel').hidden&&$('posePart').value!==String(index)){
   $('posePart').value=index;$('posePart').onchange()
  }
  draw()
 }
})
function download(name,blob){
 let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
for(let [id,action] of Object.entries({three:'3mf',stl:'stl',step:'step',save:'save',bambu:'open',slice:'slice'}))$(id).onclick=async()=>{
 if(busy||!model)return
 let current=spec;busy=true;let el=$(id),orig=el.innerHTML;el.disabled=true;el.textContent='处理中…'
 try{
  let data=demo?new Blob([Uint8Array.from(atob(model.files[action]),c=>c.charCodeAt(0))]):await api(action,current)
  if(action==='save')library?.refresh()
  if(data instanceof Blob)download(current.key+'.'+action,data)
  else if(action==='slice'){
   let text=[data.printer,data.process,data.filament,...data.preview.map(p=>p.layers+' 层 · '+p.filament_g+' g · '+p.estimate),...data.warnings,'未发送打印'].join('\n')
   if(spec===current)$('report').textContent=text;else say('上个版本的切片报告已保存')
  }else say(action==='open'?'已请求打开几何模型，请在拓竹核对预设。':'版本已保存，可从「打开与导入」的近期保存中找到。')
 }catch(e){say(e.message,true)}finally{busy=false;el.innerHTML=orig;el.disabled=(id==='slice'||id==='bambu')&&(!profile.installed||model.stats.fits===false)}
}
$('json').onclick=()=>download(spec.key+'.json',new Blob([JSON.stringify(spec,null,2)]))
$('guide').onclick=()=>download(spec.key+'.txt',new Blob([[$('choose').selectedOptions[0].text,$('dimensions').textContent,$('parts').innerText,$('steps').innerText,$('warn').textContent,$('pinlist').textContent].join('\n')]))
async function applyViews(params,reset){
 await change({key:'multiview',params},reset,true,true)
 tab('edit')
 if(innerWidth<=720)window.scrollTo(0,0)
}
const orbit=createOrbit({api,token,apply:applyViews})
const multi=createMultiview({
 api,download,orbit,apply:applyViews,
 layout(on){
  useMode(on?'assembly':'bed')
 }
})
const tracer=createTracer({
 api,
 apply:async (next,editing)=>{
  if(editing&&spec.notes?.length)next.notes=spec.notes
  await change(next,true,true,true)
  if(next.notes?.length)say('已保留原标注。轮廓发生变化，请复核标注位置。')
  tab('edit')
  if(innerWidth<=720)window.scrollTo(0,0)
 },
 reference:src=>{$('ref').querySelector('img').src=src;$('ref').hidden=false}
})
$('startTrace').onclick=()=>tracer.open(spec?.key==='trace'?spec.params:null)
$('splitMesh').onclick=()=>useMode('explode')
$('meshParts').onchange=e=>change({...spec,notes:[],params:{...spec.params,part:e.target.value===''?null:+e.target.value}})
$('meshOutline').onclick=()=>{try{tracer.outline(model)}catch(e){say(e.message,true)}}
function loadMesh(blob,format,split=false){
 const reader=new FileReader()
 reader.onload=()=>{tab('edit');change({key:'mesh',format,data:reader.result.split(',')[1],params:{split}},true,true,false,'open')}
 reader.onerror=()=>say('无法读取模型',true)
 reader.readAsDataURL(blob)
}
$('splitExample').onclick=async()=>{
 try{loadMesh(await api('3mf',{key:'hinge'}),'3mf',true)}catch(e){say(e.message,true)}
}
$('dismiss').onclick=()=>{$('ref').hidden=true;$('ref').querySelector('img').removeAttribute('src')}
async function start(){
 const saved=codexPanel&&location.hash.split('/saved/')[1]
 if(saved){
  await library.openId(saved,'保存的版本')
  if(!spec)await change(window.boot.spec)
 }else await change(window.boot.spec)
 if(spec&&codexPanel){tab('chat');chat.connect()}
}
start()
