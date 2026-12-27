// Open saved designs without invoking a host file picker. Keep the live model
// until a new design has passed the same preview checks as an ordinary edit.
const $=id=>document.getElementById(id)
const group=(title,select)=>{
 const el=document.createElement('optgroup')
 el.label=title;select.append(el);return el
}
function read(file,format,signal){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader(),abort=()=>reader.abort()
  signal.addEventListener('abort',abort,{once:true})
  reader.onloadend=()=>signal.removeEventListener('abort',abort)
  reader.onerror=()=>reject(Error('无法读取文件，请确认文件已下载到本机。'))
  reader.onabort=()=>reject(signal.reason)
  reader.onload=()=>resolve(reader.result)
  if(format==='json')reader.readAsText(file)
  else reader.readAsDataURL(file)
 })
}
export function createLibrary({api,change,say,tab,photo,video}){
 const dialog=$('library'),select=$('choose'),status=$('openStatus'),recent=$('recentList')
 const entries=[...select.options]
 select.add(new Option('打开与导入…','open'))
 const saved=group('近期保存',select)
 if(window.boot.teaExample)group('内置样例',select).append(new Option('茶叶罐 · 样例','tea-jar'))
 else $('teaExample').hidden=true
 const templates=group('新建模板',select),sources=group('从素材建模',select)
 for(const item of entries)(['trace','multiview'].includes(item.value)?sources:templates).append(item)
 select.title='切换模板、打开样例或继续最近保存的设计'
 let pending=null,revision=0
 function message(text='',error=false){
  status.textContent=text;status.classList.toggle('error',error)
 }
 async function refresh(){
  const request=++revision
  try{
   if(!window.boot.library)throw Error('请用新版启动器打开工作台。')
   const rows=await api('recent',{})
   if(request!==revision)return
   saved.replaceChildren();recent.replaceChildren()
   for(const row of rows){
    saved.append(new Option(row.name+' · '+row.saved.slice(5),'saved:'+row.id))
    const button=document.createElement('button'),name=document.createElement('strong'),date=document.createElement('time')
    name.textContent=row.name;date.textContent=row.saved
    button.append(name,date);button.onclick=()=>openId(row.id,row.name)
    recent.append(button)
   }
   if(!rows.length)recent.textContent='还没有版本。点「保存版本」后可在这里继续。'
   saved.hidden=!rows.length
  }catch(e){if(request===revision)recent.textContent='无法读取近期保存。'+e.message}
 }
 function show(){
  if(dialog.open)return
  dialog.showModal()
  message()
  refresh()
 }
 function close(){
  pending?.abort()
  if(dialog.open)dialog.close()
 }
 function loading(on){
  dialog.classList.toggle('loading',on)
  $('openCancel').textContent=on?'取消加载':'关闭'
  $('libraryBody').inert=on
 }
 async function run(name,readDesign,keepTab=false){
  if(pending)return
  show()
  const task=new AbortController()
  pending=task;loading(true)
  message('正在打开「'+name+'」…')
  const timeout=setTimeout(()=>task.abort(new Error('读取超时，已保留原模型。')),90000)
  try{
   const next=await readDesign(task.signal)
   task.signal.throwIfAborted()
   message('正在检查模型和生成预览…')
   if(!await change(next,true,true,true,'open',task.signal))return
   if(!keepTab)tab('edit')
   dialog.close()
   if(!keepTab)say('已打开「'+name+'」')
  }catch(e){
   if(e.name!=='AbortError'&&dialog.open)message(e instanceof SyntaxError?'设计 JSON 格式错误，请检查文件。':e.message,true)
  }finally{
   clearTimeout(timeout);loading(false);pending=null
  }
 }
 const openId=(id,name)=>run(name,signal=>api('open-design',{id},signal),true)
 function openFile(file){
  if(!file||pending)return
  const format=file.name.split('.').pop().toLowerCase()
  if(['mov','mp4','m4v'].includes(format)){close();return video(file)}
  const limit=format==='json'?46:32
  if(!file.size||file.size>limit*1024*1024){
   show();return message('请选择非空且不超过 '+limit+' MB 的文件。',true)
  }
  if(['jpg','jpeg','png','webp'].includes(format)){close();return photo(file)}
  if(!['json','stl','3mf'].includes(format)){
   show();return message('请选择设计 JSON、STL、未切片的 3MF、照片或环拍视频。',true)
  }
  return run(file.name,async signal=>{
   const data=await read(file,format,signal)
   return format==='json'?JSON.parse(data):{key:'mesh',format,data:data.split(',')[1],params:{split:false}}
  })
 }
 $('load').onclick=show
 $('openCancel').onclick=close
 dialog.oncancel=e=>{e.preventDefault();close()}
 $('recentRefresh').onclick=refresh
 $('teaExample').onclick=()=>openId('tea-jar','茶叶罐样例')
 $('browseFile').onclick=()=>$('file').click()
 $('file').onchange=e=>{
  const file=e.target.files[0];e.target.value=''
  openFile(file)
 }
 // Drop on the dialog or canvas. Prevent navigation away from an unsaved design.
 for(const name of ['dragover','drop'])document.addEventListener(name,e=>{
  if(!e.dataTransfer?.types.includes('Files'))return
  e.preventDefault()
  if(pending||document.querySelector('dialog[open]:not(#library)'))return
  if(name==='drop')openFile(e.dataTransfer.files[0])
 })
 refresh()
 return {refresh,show,openId,choose(value){
  if(value==='open'||value==='mesh')show()
  else if(value==='tea-jar')openId(value,'茶叶罐样例')
  else if(value.startsWith('saved:'))openId(value.slice(6),select.selectedOptions[0].textContent.split(' · ')[0])
  else return false
  return true
 }}
}
