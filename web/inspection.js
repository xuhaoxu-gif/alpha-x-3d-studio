import * as T from 'three'
const $=id=>document.getElementById(id)
const deg=Math.PI/180, V=T.Vector3
export const format=n=>Number(n.toFixed(3))
export const sizeOf=b=>b.getSize(new V()).toArray().map(format)
const centre=b=>b.getCenter(new V())
const validPose=p=>Array.isArray(p)&&p.length===6&&p.every((x,i)=>Number.isFinite(x)&&Math.abs(x)<=(i<3?100000:360))

// Preserve the print mesh. All placement is in scene space, around each part's centre.
export function placement(spec,model,objects){
 const boxes=objects.map(o=>{o.geometry.computeBoundingBox();return o.geometry.boundingBox.clone()})
 const stock=boxes.map(b=>[...centre(b).toArray(),0,0,0])
 const scale=Number(spec.params.scale??100)/100
 const mesh=spec.key==='mesh'
 const poses=mesh?spec.assembly?.poses:null
 const custom=stock.some((_,i)=>validPose(poses?.[i]))
 // V1 jars predate saved poses. Recognise only the matching pair of named stocks.
 const legacy=mesh&&boxes.length===2&&['罐身 · 内口 72 mm','旋盖 · 右旋 6 mm'].every((name,i)=>{
  const row=model.parts[i]
  return row.name.startsWith(name)&&(row.stock||row.dimensions).every((v,k)=>
   Math.abs(v-(k===2?(i?20.6:97):92)*scale)<.01)
 })
 const recipe=spec.assembly?.kind==='screw-cap'&&Number.isFinite(spec.assembly.roof)&&spec.assembly.roof>0&&spec.assembly.roof<1
 const jar=mesh&&boxes.length===2&&(legacy||recipe)
 const natural=stock.map(row=>row.slice())
 if(jar){
  const h=sizeOf(boxes[1])[2], roof=h*(recipe?spec.assembly.roof:3/20.6)
  natural[0]=[0,0,sizeOf(boxes[0])[2]/2,0,0,0]
  natural[1]=[0,0,sizeOf(boxes[0])[2]+roof-h/2,180,0,0]
 }
 const placed=natural.map((row,i)=>validPose(poses?.[i])?poses[i].map((v,j)=>j<3?v*scale:v):row)
 const known=!!(jar||custom||model.multiview||spec.key==='hinge')
 const cleanJar=jar&&!custom&&boxes.every((b,i)=>{
  const [w,d]=sizeOf(b),edit=spec.partEdits?.[i]
  return Math.abs(w-d)<.001&&!edit?.features?.length&&!edit?.bore
 })
 function position(mode){
  for(const [i,o] of objects.entries()){
   o.visible=true;o.rotation.set(0,0,0);o.position.set(0,0,0)
   if(mode==='bed')continue
   if(model.multiview&&objects.length>1){
    const {offsets,reference}=model.multiview
    o.position.fromArray(offsets[i]).sub(new V(reference[0]/2,reference[1]/2,0))
   }else if(mesh){
    const [x,y,z,rx,ry,rz]=placed[i]
    o.rotation.set(rx*deg,ry*deg,rz*deg)
    o.position.set(x,y,z).sub(centre(boxes[i]).applyQuaternion(o.quaternion))
   }
  }
  if(mode!=='explode')return
  if(jar&&!custom){
   // Raise the cover clear of the neck, leaving an actual gap.
   objects[1].position.z=sizeOf(boxes[0])[2]+sizeOf(boxes[1])[2]/2+sizeOf(boxes[0])[0]*.72
   return
  }
  // A line of non-overlapping parts is predictable even for concentric shells.
  const gap=Math.max(.5,Math.max(...boxes.map(b=>b.getSize(new V()).length()))*.15)
  let x=0
  for(const o of objects){
   const b=new T.Box3().setFromObject(o,true)
   o.position.add(new V(x-b.min.x,-centre(b).y,-b.min.z))
   x+=b.max.x-b.min.x+gap
  }
 }
 const r=spec.assembly?.mouthRatio
 const mouthRatio=Number.isFinite(r)&&r>0&&r<1?r:legacy?72/92:null
 return {known,jar,cleanJar,custom,scale,placed,position,mouthRatio}
}

export function poseEditor(get,apply){
 const part=$('posePart'), fields=$('poseFields')
 for(const [i,label] of ['X · mm','Y · mm','Z · mm','绕 X · °','绕 Y · °','绕 Z · °'].entries()){
  const row=document.createElement('label'),input=document.createElement('input')
  row.textContent=label
  Object.assign(input,{type:'number',step:'any',required:true,min:i<3?-100000:-360,max:i<3?100000:360})
  row.append(input);fields.append(row)
 }
 const values=[...fields.querySelectorAll('input')]
 function load(){
  const row=get().layout.placed[+part.value]
  values.forEach((el,i)=>el.value=format(row[i]))
 }
 function update(reset){
  const {layout,spec}=get(),i=+part.value
  const poses={...spec.assembly?.poses}
  if(reset)delete poses[i]
  else{
   if(!values.every(el=>el.reportValidity()))return
   poses[i]=values.map((el,k)=>el.valueAsNumber/(k<3?layout.scale:1))
   if(!validPose(poses[i])){
    const bad=poses[i].findIndex(n=>Math.abs(n)>100000)
    if(bad>=0){values[bad].setCustomValidity('坐标超出模型范围');values[bad].reportValidity();values[bad].setCustomValidity('')}
    return
   }
  }
  apply({...spec,assembly:{...spec.assembly,poses}})
 }
 part.onchange=load
 $('poseApply').onclick=()=>update(false)
 $('poseReset').onclick=()=>update(true)
 return function refresh(){
  const {model,spec}=get(),i=Number(part.value)
  $('posePanel').hidden=spec.key!=='mesh'||model.parts.length<2||!model.components
  if($('posePanel').hidden)return
  part.replaceChildren(...model.parts.map((p,i)=>new Option((i+1)+' · '+p.name,i)))
  part.value=i<model.parts.length?i:0
  load()
 }
}

// Witness lines, ticks and labels are projected every time the camera moves.
// Their values come from the physical boxes, never the screen pixels.
export function markDimensions({camera,view,box,boxes,jar,mouth,explode,selected,top,bottom}){
 const svg=$('measureLayer')
 if(svg.hidden||!box||box.isEmpty())return
 const w=view.clientWidth,h=view.clientHeight
 if(!w||!h)return
 const fragment=document.createDocumentFragment(),occupied=[]
 function node(name,attrs,text){
  const el=document.createElementNS('http://www.w3.org/2000/svg',name)
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v)
  if(text)el.textContent=text
  fragment.append(el)
 }
 function project(v){
  const q=v.clone().project(camera)
  return [(1+q.x)*w/2,(1-q.y)*h/2]
 }
 function line(a,b,color='#447aa6',dash='none'){
  node('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:color,'stroke-width':1.15,'stroke-dasharray':dash})
 }
 function tag(x,y,text){
  const width=14+Array.from(text).reduce((t,c)=>t+(/[^\x00-\xff]/.test(c)?12:c===' '?3.5:7.1),0)
  x=Math.max(width/2+4,Math.min(w-width/2-4,x))
  y=Math.max(top+11,Math.min(h-bottom-11,y))
  if(occupied.some(r=>Math.abs(r.x-x)<(width+r.width)/2+3&&Math.abs(r.y-y)<22))return
  occupied.push({x,y,width})
  node('rect',{x:x-width/2,y:y-10,width,height:20,rx:5,fill:'#ffffff','fill-opacity':.96,stroke:'#bed3e5'})
  node('text',{x,y:y+4,'text-anchor':'middle'},text)
 }
 function dim(a,b,d,off,label){
  const A=[a[0]+d[0]*off,a[1]+d[1]*off],B=[b[0]+d[0]*off,b[1]+d[1]*off]
  if(Math.hypot(A[0]-B[0],A[1]-B[1])<12)return
  for(const [p,q] of [[a,A],[b,B]]){
   line(p,q,'#89a9c7','3 2')
   line([q[0]-d[0]*3.5,q[1]-d[1]*3.5],[q[0]+d[0]*3.5,q[1]+d[1]*3.5])
  }
  line(A,B)
  tag((A[0]+B[0])/2,(A[1]+B[1])/2,label)
 }
 const c=centre(box),mid=project(c),dims=sizeOf(box)
 if(explode&&selected==null){
  for(const [i,b] of boxes.entries()){
   if(i>9)break
   const size=sizeOf(b),a=project(centre(b))
   const label=jar?(i===0?'罐身':'旋盖')+'  Ø'+size[0]+' × '+size[2]:(i+1)+'  ·  '+size.join(' × ')
   if(jar){
    const dir=i?1:-1,xx=a[0]+dir*Math.min((w/2)-64,w*.32)
    line([a[0]+dir*Math.min(Math.abs(xx-a[0])*.4,size[0]*w*camera.zoom/(camera.right-camera.left)*.48),a[1]],[xx,a[1]],'#447aa6','4 3')
    tag(xx,a[1],label)
   }else tag(a[0],a[1],label)
  }
 }else if(jar){
  const unit=w*camera.zoom/(camera.right-camera.left),r=dims[0]*unit/2
  const low=project(new V(c.x,c.y,box.min.z)),high=project(new V(c.x,c.y,box.max.z))
  const slope=Math.abs(camera.getWorldDirection(new V()).z)
  dim([mid[0]-r,low[1]],[mid[0]+r,low[1]],[0,1],r*slope+16,'Ø '+dims[0]+' mm')
  dim([mid[0]+r,high[1]],[mid[0]+r,low[1]],[1,0],w>450?42:32,'高 '+dims[2])
  if(mouth){
   const half=mouth*unit/2
   dim([mid[0]-half,high[1]],[mid[0]+half,high[1]],[0,-1],r*slope+15,'内径 '+mouth)
  }
 }else{
  const a=box.min.toArray(),b=box.max.toArray()
  for(const axis of [0,1,2]){
   let best
   for(let i=0;i<4;i++){
    const q=a.slice()
    for(let k=1;k<3;k++)if(i&(1<<(k-1)))q[(axis+k)%3]=b[(axis+k)%3]
    const start=project(new V(...q))
    q[axis]=b[axis]
    const end=project(new V(...q))
    const dx=end[0]-start[0],dy=end[1]-start[1],len=Math.hypot(dx,dy)
    if(len<12)continue
    const n=[-dy/len,dx/len]
    const dot=n[0]*(start[0]-mid[0])+n[1]*(start[1]-mid[1])
    if(dot<0){n[0]*=-1;n[1]*=-1}
    const score=Math.abs(dot)+(axis===2?n[0]:n[1])*.1
    if(!best||score>best.score)best={score,n,start,end}
   }
   if(best)dim(best.start,best.end,best.n,axis===2?25:16,['宽 ','深 ','高 '][axis]+dims[axis])
  }
 }
 svg.replaceChildren(fragment)
}
