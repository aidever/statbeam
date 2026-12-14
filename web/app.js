import {amount, rate, pct, time, metrics, spark, draw, hideHint} from './charts.js?v=3'

const $ = id => document.getElementById(id)
const icon = name => '<svg aria-hidden="true"><use href="/icons.svg?v=3#'+name+'"/></svg>'
const cards = ['cpu','mem','disk','net']
const ranges = {900:'15 分钟',3600:'1 小时',21600:'6 小时',86400:'24 小时',604800:'7 天',2592000:'30 天'}
const root = document.documentElement
let data = null, key='cpu', span=900, paused=false, timer, toast, pending, lastSession=false
const mobile = matchMedia('(max-width: 670px), (max-height: 500px) and (max-width: 960px) and (pointer: coarse)')
const hostPanel = document.querySelector('.host')
const hostParts = ['处理器','逻辑核心','系统内核','网络接口','运行时间']
function pressed(button, on) { button.setAttribute('aria-pressed', String(on)) }
function control(el, graphic, text) {
  el.title = text
  el.setAttribute('aria-label',text)
  el.innerHTML = icon(graphic)
}
function alertUser(text) {
  $('notice').textContent=text
  $('notice').hidden=false
  clearTimeout(toast)
  toast=setTimeout(()=>$('notice').hidden=true,4000)
}
function theme() {
  const dark=root.dataset.theme==='dark'
  control($('theme'), dark?'sun':'moon', dark?'切换为浅色模式':'切换为深色模式')
  document.querySelector('meta[name=theme-color]').content = dark ? '#101216' : '#f6f7f9'
}
theme()
$('theme').onclick=()=>{
  root.dataset.theme=root.dataset.theme==='dark'?'light':'dark'
  try { localStorage.setItem('statbeam-theme',root.dataset.theme) } catch {}
  theme()
}
function setReveal(visible) {
  $('key').type=visible?'text':'password'
  const btn=$('reveal')
  btn.innerHTML=icon(visible?'eye-off':'eye')
  btn.title=visible?'隐藏密钥':'显示密钥'
  pressed(btn,visible)
}
setReveal(false)
$('reveal').onclick=()=>setReveal($('key').type==='password')
$('key').oninput=()=>{
  $('error').textContent=''
  $('key').removeAttribute('aria-invalid')
}
const container = document.querySelector('.summary')
const choices = document.querySelector('.range')
const cardButtons=cards.map(id=>{
  const m=metrics[id], el=document.createElement('button')
  el.className='card'
  el.dataset.key=id
  el.innerHTML='<span class="card-head row"><span class="badge">'+icon(m.icon)+'</span>'+m.name+icon('arrow-up-right')+'</span>'+
    '<span class="meter"><span class="value"></span><svg aria-hidden="true" class="spark"></svg></span><span class="caption"></span>'
  el.onclick=()=>select(id)
  container.append(el)
  return el
})
for(const [value,label] of Object.entries(ranges)){
  const btn=document.createElement('button')
  btn.innerHTML='<span class="wide-label">'+label+'</span><span class="phone">'+label.replace(' 分钟','分').replace(' ','')+'</span>'
  btn.title=label
  btn.value=value
  btn.onclick=()=>{
    if (span===+value && !pending) return
    refresh(+value)
  }
  choices.append(btn)
}
function updateRange(value){
  for(const btn of choices.children) pressed(btn,+btn.value===value)
}
function select(id) {
  hideHint()
  key=id
  const disk=id==='io'||id==='disk'
  for(const el of cardButtons) pressed(el,el.dataset.key===(disk?'disk':key))
  $('modes').hidden=!disk
  for(const btn of $('modes').children) pressed(btn,btn.dataset.mode===key)
  $('details').dataset.active=disk?'disk':id
  if(data) draw(data,key)
}
for(const btn of $('modes').children)btn.onclick=()=>select(btn.dataset.mode)
select('cpu')
function uptime(total) {
  const days=Math.floor(total/86400)
  return (days? days+' 天 ':'')+Math.floor(total%86400/3600)+' 小时 '+Math.floor(total%3600/60)+' 分'
}
function row(label,value) {
  const div=document.createElement('div')
  div.className='row'
  const dt=document.createElement('dt'),dd=document.createElement('dd')
  dt.textContent=label
  dd.textContent=value
  div.append(dt,dd)
  return div
}
function detail(id,label) {
  const div=document.createElement('section')
  div.className='detail'
  div.dataset.key=id
  div.innerHTML='<h3 class="row">'+icon(metrics[id].icon)+label+'</h3>'
  return div
}
function capacity(id,title,used,total,items) {
  const div=detail(id,title)
  const bar=document.createElement('div')
  bar.className='track'
  bar.setAttribute('aria-hidden','true')
  const fill=document.createElement('i')
  fill.style.width=(used/total*100)+'%'
  bar.append(fill)
  const list=document.createElement('dl')
  list.append(...items.map(pair=>row(...pair)))
  div.append(bar,list)
  return div
}
function details(d) {
  const cpu=detail('cpu','核心使用率')
  const cores=document.createElement('div')
  cores.className='cores'
  d.cores.forEach((v,i)=>{
    const col=document.createElement('span')
    col.className='core'
    col.title='CPU '+i+' · '+(v==null?'—':pct(v))
    col.setAttribute('aria-label',col.title)
    col.innerHTML='<span class="phone core-id">'+String(i).padStart(2,'0')+'</span><span>'+(v==null?'—':Math.round(v)+'<small>%</small>')+'</span>'
    col.style.backgroundColor='color-mix(in srgb,var(--accent) '+(v*.48+5)+'%,var(--tint))'
    cores.append(col)
  })
  const load=document.createElement('div')
  load.className='row load'
  load.innerHTML='<span class="wide-label">系统负载</span><b>'+[d.load1,d.load5,d.load15].map((n,i)=>
    '<span><span class="phone">'+[1,5,15][i]+' 分钟负载</span>'+n.toFixed(2)+'</span>').join(' ')+'</b>'
  load.title='1 分钟、5 分钟、15 分钟平均负载'
  cpu.append(cores,load)
  const mem=capacity('mem','内存分配',d.mem_total-d.mem_available,d.mem_total,[
    ['已用',amount(d.mem_total-d.mem_available)],['可用',amount(d.mem_available)],['交换空间',amount(d.swap_used)+' / '+amount(d.swap_total)]
  ])
  const disk=capacity('disk','根分区  /',d.disk_used,d.disk_total,[
    ['已用',amount(d.disk_used)],['可用',amount(d.disk_free)],['系统保留',amount(d.disk_total-d.disk_used-d.disk_free)]
  ])
  const net=detail('net','网络流量')
  const list=document.createElement('dl')
  list.append(row('接收速率',rate(d.rx_bps)),row('发送速率',rate(d.tx_bps)),row('累计接收',amount(d.rx_bytes)),row('累计发送',amount(d.tx_bytes)))
  net.append(list)
  $('details').replaceChildren(cpu,mem,disk,net)
}
function flows(rx,tx) {
  const [down,up]=[rate(rx),rate(tx)]
  const compact=n=>n.replace('iB/','/').replace(' ', '\u2009')
  function flow(direction,name,full,small) {
    return '<span class="flow">'+icon('arrow-'+direction)+'<span class="sr">'+name+' '+full+'</span>'+
      '<span class="full" aria-hidden="true">'+full+'</span><span class="compact" aria-hidden="true">'+small+'</span></span>'
  }
  return flow('down','接收',down,compact(down))+flow('up','发送',up,compact(up))
}
function render() {
  const {host,latest:d}=data
  const memUsed=d.mem_total-d.mem_available
  const values=[pct(d.cpu),pct(memUsed/d.mem_total*100),pct(d.disk_used/d.disk_total*100),rate(d.rx_bps+d.tx_bps)]
  const captions=[d.cores.length+' 核心 · 负载 '+d.load1.toFixed(2), amount(memUsed)+' / '+amount(d.mem_total),
    amount(d.disk_used)+' / '+amount(d.disk_total),
    flows(d.rx_bps, d.tx_bps)]
  cardButtons.forEach((el,i)=>{
    const [n,suffix]=values[i].match(/[\d.]+|[^\d.]+/g)
    el.querySelector('.value').innerHTML=n+'<small>'+suffix.trim()+'</small>'
    el.querySelector('.caption').innerHTML=captions[i]
    el.title='查看'+metrics[cards[i]].name+'趋势'
  })
  $('updated').textContent=time(d.ts,'seconds')
  $('updated').dateTime=new Date(d.ts*1000).toISOString()
  $('updated').title='本地时间 '+time(d.ts)
  $('device-name').textContent=host.hostname
  $('device-spec').textContent=[host.os.split(' (')[0].replace(' GNU/Linux',''), d.cores.length+' vCPU',amount(d.mem_total)].join('  ·  ')
  hostPanel.querySelector('.machine').classList.toggle('long',host.hostname.length>22 || location.hostname.length>32)
  $('host-title').textContent=host.hostname
  $('address').textContent=location.hostname
  $('os').textContent=host.os.split(' (')[0].replace(' GNU/Linux','')
  const parts=[host.model.replace(' Processor',''),d.cores.length+' vCPU',host.kernel,host.interface,uptime(d.uptime)]
  $('spec').replaceChildren(...parts.map((v,i)=>row(hostParts[i],v)))
  $('stamp').textContent='更新于 '+time(d.ts)+' · 本地时间'
  details(d)
  plots()
}
function plots(){
  if(!data || $('dash').hidden) return
  cardButtons.forEach(el=>spark(el.querySelector('.spark'),el.dataset.key,data))
  draw(data,key)
}
const observer=new ResizeObserver(plots)
observer.observe($('chart'))
observer.observe(container)
// Redraw immediately after rotation, including engines that defer ResizeObserver.
window.addEventListener('resize',plots)
document.fonts.ready.then(plots)
window.visualViewport?.addEventListener('resize',plots)
function switchView(signedIn,message='') {
  if(!signedIn) {
    pending?.abort()
    clearTimeout(timer)
    clearTimeout(toast)
    $('notice').hidden=true
    if ($('big').open) closePlot()
    document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close())
    $('error').textContent=message
    $('key').value=''
    $('key').removeAttribute('aria-invalid')
    setReveal(false)
    paused=false
    data=null
    lastSession=false
    for(const el of cardButtons){
      for(const field of ['.value','.caption','.spark'])el.querySelector(field).replaceChildren()
    }
    for(const id of ['device-name','device-spec','updated','host-title','address','os','stamp','legend','stats','chart-desc','hint']) $(id).replaceChildren()
    $('details').replaceChildren()
    $('plot').replaceChildren()
    $('spec').replaceChildren()
    hideHint()
    $('readout').replaceChildren()
  }
  $('gate').hidden=signedIn
  for(const id of ['dash','live','logout','more']) $(id).hidden=!signedIn
  if(signedIn && !lastSession) {
    lastSession=true
    window.scrollTo(0,0)
    $('overview').focus({preventScroll:true})
    document.title='资源概览 · Statbeam'
  } else if(!signedIn) document.title='访问监控面板 · Statbeam'
}
function status(msg,state) {
  $('live').dataset.state=state
  if ($('status').textContent!==msg) $('status').textContent=msg
  const label=paused?'恢复刷新':'暂停刷新'
  if (!$('pause').firstChild || $('pause').title!==label) control($('pause'),paused?'play':'pause',label)
}
function liveState() {
  if (paused) status('已暂停','paused')
  else if (data.server_time-data.latest.ts>16) status('采集延迟','bad')
  else status('实时更新','ok')
}
async function post(path, body) {
  const abort=new AbortController()
  const timeout=setTimeout(()=>abort.abort(),10000)
  try {
    return await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:abort.signal})
  } finally { clearTimeout(timeout) }
}
function disableExport(value){
  $('export').disabled=value
  document.querySelector('[data-for=export]').disabled=value
}
async function refresh(requested=span) {
  clearTimeout(timer)
  pending?.abort()
  const ctl=pending=new AbortController()
  const timeout=setTimeout(()=>ctl.abort(),10000)
  updateRange(requested)
  disableExport(requested!==span)
  try {
    const r=await fetch('/api/metrics?span='+requested,{cache:'no-store',signal:ctl.signal,headers:{'X-Statbeam-Session':'optional'}})
    if(pending!==ctl) return
    if(r.status===401 || r.status===204) return switchView(false,lastSession?'会话已过期，请重新输入密钥。':'')
    if(!r.ok) throw Error()
    const result=await r.json()
    if(pending!==ctl)return
    data=result
    if(span!==requested)hideHint()
    span=requested
    switchView(true)
    render()
    liveState()
  } catch (err) {
    if(pending!==ctl)return
    if (lastSession && data) {
      updateRange(span)
      status('连接中断','bad')
      if(requested!==span)alertUser('数据加载失败，请稍后重试。')
    } else {
      switchView(false,'暂时无法读取监控数据，请稍后重试。')
    }
  } finally {
    clearTimeout(timeout)
    if (pending===ctl) {
      pending=null
      disableExport(false)
      if (data && !paused && !document.hidden) timer=setTimeout(()=>refresh(),5000)
    }
  }
}
$('login').onsubmit=async e=>{
  e.preventDefault()
  const button=$('submit'),input=$('key')
  if (button.disabled) return
  button.disabled=true
  button.firstElementChild.textContent='正在连接…'
  $('error').textContent=''
  try {
    const r=await post('login',{key:input.value.trim()})
    if(!r.ok) {
      if(r.status===429) $('error').textContent='尝试次数过多，请稍后再试。'
      else if(r.status===401){
        $('error').textContent='密钥不正确，请检查后重试。'
        input.setAttribute('aria-invalid','true')
      }else throw Error()
      input.focus()
      input.select()
      return
    }
    setReveal(false)
    input.value=''
    await refresh()
  } catch {
    $('error').textContent='暂时无法连接，请稍后重试。'
  } finally {
    button.disabled=false
    button.firstElementChild.textContent='查看监控'
  }
}
$('logout').onclick=async()=>{
  $('logout').disabled=true
  try {
    const r=await post('logout',{})
    if(!r.ok)throw Error()
    location.replace('/')
  }catch {alertUser('退出未成功，请检查连接后重试。')}
  finally{$('logout').disabled=false}
}
$('pause').onclick=()=>{
  paused=!paused
  if (paused) {
    pending?.abort()
    pending=null
    updateRange(span)
    disableExport(false)
    clearTimeout(timer)
    liveState()
  } else {
    liveState()
    refresh()
  }
}
document.addEventListener('visibilitychange',()=>{
  if (document.hidden) clearTimeout(timer)
  else if(lastSession&&!paused)refresh()
})
window.addEventListener('pageshow',e=>{if(e.persisted)refresh()})
$('help').onclick=()=>$('guide').showModal()
$('more').onclick=()=>$('actions').showModal()
$('machine-summary').onclick=()=>$('device').showModal()
for (const sheet of document.querySelectorAll('.sheet')) {
  sheet.querySelector('.sheet-head button').onclick=()=>sheet.close()
}
for(const button of $('actions').querySelectorAll('[data-for]')) {
  button.onclick=()=>{
    $('actions').close()
    $(button.dataset.for).click()
  }
}
function adapt(){
  if(mobile.matches) {
    $('trend-range').append(choices)
    $('device').append(hostPanel)
  } else {
    if ($('device').open) $('device').close()
    if ($('actions').open) $('actions').close()
    $('export').before(choices)
    document.querySelector('.middle').append(hostPanel)
  }
  hideHint()
  plots()
}
mobile.addEventListener('change',adapt)
adapt()

// Keep the field and primary action above the on-screen keyboard on iOS.
function fitKeyboard(){
  const vv=window.visualViewport
  if (!vv || !mobile.matches || vv.scale>1.1) return
  const focused=document.activeElement===$('key')
  $('gate').classList.toggle('typing',focused && vv.height < innerHeight-100)
  if (!focused) return
  const bottom=$('submit').getBoundingClientRect().bottom
  const extra=bottom-vv.offsetTop-vv.height+16
  if(extra>0) window.scrollBy(0,Math.min(extra, Math.max(0,$('key').getBoundingClientRect().top-vv.offsetTop-16)))
}
window.visualViewport?.addEventListener('resize',fitKeyboard)
$('key').addEventListener('focus',()=>requestAnimationFrame(fitKeyboard))
$('key').addEventListener('blur',()=>setTimeout(fitKeyboard,200))
function closePlot(){
  $('big').close()
  document.querySelector('.middle').prepend($('trend'))
  control($('expand'),'expand','放大趋势图')
  plots()
  $('expand').focus({preventScroll:true})
  hideHint()
}
$('expand').onclick=()=>{
  if($('big').open) return closePlot()
  hideHint()
  $('big').append($('trend'))
  control($('expand'),'x','关闭放大视图')
  $('big').showModal()
  $('title').focus({preventScroll:true})
  plots()
}
$('big').oncancel=e=>{e.preventDefault();closePlot()}
for(const dialog of document.querySelectorAll('dialog'))dialog.onclick=e=>{
  if(e.target!==dialog)return
  const box=dialog.getBoundingClientRect()
  if(e.clientX<box.left || e.clientX>box.right || e.clientY<box.top || e.clientY>box.bottom) {
    if(dialog.id==='big')closePlot()
    else dialog.close()
  }
}
$('export').onclick=()=>{
  if(!data)return
  const fields='UTC_start,samples,cpu_percent,memory_percent,disk_percent,receive_Bps,send_Bps,read_Bps,write_Bps'
  const csv=[fields,...data.series.map(([ts,...values])=>[new Date(Math.max(ts,data.first,data.latest.ts-span)*1000).toISOString(),...values].join(','))].join('\r\n')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}))
  link.download='statbeam-'+data.latest.ts+'-'+data.span+'s.csv'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),2000)
}
refresh()
