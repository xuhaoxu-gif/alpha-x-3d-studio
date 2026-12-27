// Connections and conversations belong to this page, never to an exported design.
const $=id=>document.getElementById(id)
export function createChat({api,state,apply,tab,say,highlight,download}){
  const log=$('chatLog'),input=$('chatText'),target=$('aiTarget')
  let history=[],running=null,scope=null,modelKey=null,locked=null,visible=false
  let connection=null,generation=0
  const toggle=$('agentToggle'),status=$('agentStatus')
  const initialHint=$('agentInfo').textContent
  function snapshot(){return {spec:state().spec,target:scope}}
  function dirty(){generation++}
  function connectionUI(){
    status.classList.toggle('online',!!connection?.read)
    $('chatTab').classList.toggle('linked',!!connection)
    status.textContent=connection?(connection.read?'已连接':'等待 Agent')+' · '+connection.workspace:'本机插件 · 未连接'
    toggle.textContent=connection?'断开连接':'连接本机 Agent'
    toggle.classList.toggle('primary',!connection)
    $('agentInfo').textContent=connection?'在 Codex 或 Claude Code 里提要求，这里显示修改结果。':initialHint
    if(log.querySelector('.chatIntro')){log.replaceChildren();welcome()}
  }
  function disconnect(){
    const c=connection
    if(!c)return
    connection=null
    clearTimeout(c.timer)
    api('agent-disconnect',{session:c.session},undefined,true).catch(()=>{})
    connectionUI()
  }
  window.addEventListener('pagehide',disconnect)
  toggle.onclick=async()=>{
    if(connection){disconnect();return}
    if(!state().spec||state().changing)return
    toggle.disabled=true
    const version=generation
    try{
      const c=await api('agent-connect',snapshot())
      connection=c;c.version=version;connectionUI()
      pump(c)
    }catch(e){line('error',e.message)}
    finally{toggle.disabled=false}
  }
  async function pump(c){
    if(c!==connection)return
    const {session}=c
    try{
      if(state().changing||running)return
      const version=generation
      if(c.version!==version){
        const sync=await api('agent-sync',{session,...snapshot()})
        c.version=version;c.revision=sync.revision
        return
      }
      const {edit,read}=await api('agent-poll',{session})
      if(c===connection&&!c.read&&(read||edit)){c.read=true;connectionUI()}
      if(c!==connection||!edit)return
      if(version!==generation||state().changing||running||edit.revision!==c.revision){
        await api('agent-ack',{session,id:edit.id,ok:false})
        return
      }
      const task={agent:true}
      running=task;busy(true);$('chatStop').hidden=true
      let ok=false
      try{
        line('user',edit.intent,scope?'第 '+scope+' 件':'')
        ok=!edit.changed||!!(await apply(edit.spec,'agent'))
        if(ok){
          history=[]
          line('answer',edit.answer,'本机 Agent · MCP')
          if(!visible)say(edit.answer)
        }
      }catch(e){line('error',e.message,'未应用修改')}
      finally{
        const v=generation
        try{
          const ack=await api('agent-ack',{session,id:edit.id,ok,...snapshot()})
          c.version=v;c.revision=ack.revision
        }finally{running=null;busy(false)}
      }
    }catch(e){
      if(c===connection){disconnect();line('error',e.message,'本机插件连接中断')}
    }finally{
      if(connection===c)c.timer=setTimeout(()=>pump(c),c.version===generation?450:0)
    }
  }
  function welcome(){
    if(log.childElementCount)return
    const intro=document.createElement('div')
    intro.className='chatIntro'
    const title=document.createElement('b')
    title.textContent=scope?'只修改选中零件':'想怎么改这个模型？'
    intro.append(title)
    const about=connection?'返回 Agent 对话，试试「先读取当前设计，再把它加宽 2 毫米」。也可点下方示例在本机调整。':'安装插件后点「连接本机 Agent」，在原对话里继续建模。也可以直接试试这些本地指令。'
    intro.append(document.createTextNode(about))
    const samples=scope?['高度改为 15','再加宽 2','改名为支架底座']:
      ({tray:['宽 180，分成 4 格','再加宽 10 毫米','在左边加一个把手'],mount:['板厚改为 5','孔径改为 6'],hinge:['间隙改为 0.4','销轴直径 5'],spacer:['外径 30，内径 12','加厚 1'],mesh:['缩放 110']})[modelKey]||[]
    for(const sample of samples){
      const btn=document.createElement('button')
      btn.textContent=sample
      btn.onclick=()=>{input.value=sample;input.focus()}
      intro.append(btn)
    }
    log.append(intro)
  }
  function line(type,text,label=''){
    log.querySelector('.chatIntro')?.remove()
    const node=document.createElement('div')
    node.className='chatLine '+type
    if(label){
      const name=document.createElement('small');name.textContent=label;node.append(name)
    }
    node.append(document.createTextNode(text));log.append(node)
    while(log.childElementCount>60)log.firstElementChild.remove()
    log.scrollTop=log.scrollHeight
    return node
  }
  function clear(){
    history=[];log.replaceChildren();input.value=''
  }
  $('chatClear').onclick=()=>{clear();welcome()}
  $('chatUndo').onclick=()=>$('undo').click()
  function busy(value){
    for(const id of ['aiTarget','agentToggle','chatClear','chatUndo','chatText','prompt'])$(id).disabled=value
    target.disabled=value||locked!=null
    $('chatUndo').disabled=value||$('undo').disabled
    $('chatSend').hidden=value;$('chatStop').hidden=!value||!!running?.agent
    $('command').querySelector('button.primary').disabled=value
  }
  function paint(){
    const row=target.selectedOptions[0]
    $('aiSingle').hidden=scope==null
    $('scopeHint').classList.toggle('locked',scope!=null)
    $('scopeHint').textContent=scope?'已锁定第 '+scope+' 件 · '+(row?.dataset.size||'')+(locked!=null?' · 在「设计」切回全部零件':''):
       '点击模型选中单件，也可用上方列表指定。'
    highlight(visible&&scope!=null?(locked!=null?0:scope-1):null)
    if(log.querySelector('.chatIntro'))log.replaceChildren()
    welcome()
  }
  function select(value){
    if(locked!=null||running)return
    const next=value==null?null:Number(value)
    if(scope!==next){
      scope=next;target.value=next??''
      history=[];dirty()
      if(log.querySelector('.chatLine'))line('pending','已切换到 '+target.selectedOptions[0].textContent)
      paint()
    }
  }
  $('aiSingle').onclick=async()=>{
    const n=scope,req={spec:state().spec,index:n}
    try{
      const blob=await api('part-stl',req)
      download('part-'+String(n).padStart(2,'0')+'.stl',blob)
    }catch(e){say(e.message,true)}
  }
  target.onchange=()=>select(target.value||null)
  function refresh(reason){
    const {spec,model}=state()
    const p=spec.params
    const isolated=(spec.key==='multiview'||(spec.key==='mesh'&&p.split))&&p.part!=null
    const oldKey=modelKey,wasLocked=locked
    modelKey=spec.key;locked=isolated?p.part+1:null
    dirty()
    if(reason==='open')disconnect()
    if(reason!=='chat'&&reason!=='agent'){
      if(running&&!running.agent&&reason!=='quick')stop('设计已改变，已忽略之前的请求。')
      history=[]
      if(reason==='open'||oldKey!==modelKey)clear()
      else if(log.querySelector('.chatLine'))line('pending',reason==='undo'?'已撤销修改，以当前模型为准。':reason==='redo'?'已重做修改。':'设计已更新，以当前模型为准。')
    }
    if(locked!=null)scope=locked
    else if(oldKey!==modelKey||wasLocked!=null||reason==='open'||scope>model.parts.length)scope=null
    target.replaceChildren(new Option('整个模型 · '+model.parts.length+' 件',''))
    for(const [i,part] of model.parts.entries()){
      const id=locked??(i+1)
      const opt=new Option(id+' · '+part.name,id)
      opt.dataset.size=part.dimensions.join(' × ')+' mm'
      target.add(opt)
    }
    target.value=scope??''
    busy(!!running);paint()
  }
  function stop(why){
    if(!running||running.agent)return
    const r=running;running=null;r.controller.abort();r.wait?.remove()
    if(!r.quick){line('pending',why);input.value=r.text}
    busy(false)
  }
  $('chatStop').onclick=()=>stop('已停止等待，本次修改未应用。')
  async function send(quick=false){
    const box=quick?$('prompt'):input
    const text=box.value.trim()
    const {spec,seq}=state()
    if(running||!text||!spec)return
    const selection=quick?(connection?scope:locked):scope
    if(!quick){
      $('msg').hidden=true
      line('user',text,selection?'第 '+selection+' 件':'')
    }
    const task={controller:new AbortController(),quick,text,wait:quick?null:line('pending','正在重建模型…')}
    running=task;busy(true);box.value=''
    try{
      const data=await api('chat',{text,spec,target:selection,history:quick?[]:history},task.controller.signal)
      if(running!==task)return
      if(seq!==state().seq)throw Error('设计已更新，请按新版本重试。')
      if(data.changed){
        if(!quick)$('chatStop').hidden=true
        const ok=await apply(data.spec,quick?'quick':'chat')
        if(!ok||running!==task)return
      }
      task.wait?.remove()
      if(quick){
        if(!data.changed)box.value=text
        say(data.answer,!data.changed)
      }else{
        line('answer',data.answer,'本地指令')
        history.push({user:text,answer:data.answer});history=history.slice(-8)
      }
    }catch(err){
      if(task!==running)return
      task.wait?.remove();box.value=text
      if(quick)say(err.message,true)
      else line('error',err.message,'未应用修改')
    }finally{
      if(task===running){running=null;busy(false);if(!quick&&visible&&innerWidth>720)input.focus()}
    }
  }
  $('command').onsubmit=e=>{e.preventDefault();send(true)}
  $('chatForm').onsubmit=e=>{e.preventDefault();send()}
  input.onkeydown=e=>{
    if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();send()}
  }
  $('toChat').onclick=()=>{
    if($('prompt').value&&!input.value){input.value=$('prompt').value;$('prompt').value=''}
    tab('chat')
  }
  new ResizeObserver(()=>{if(visible)log.scrollTop=log.scrollHeight}).observe(log)
  return {refresh,dirty,select,
    get active(){return visible},
    show(on){
      visible=on
      if(state().model)paint()
      if(on){
        log.scrollTop=log.scrollHeight
        if(innerWidth>720)input.focus()
        else window.scrollTo(0,0)
      }
    }}
}
