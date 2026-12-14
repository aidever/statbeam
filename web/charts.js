const $ = id => document.getElementById(id)
const two = n => String(n).padStart(2, '0')
export const pct = n => n.toFixed(n>0 && n<1 ? 2:1) + '%'
export function amount(n, speed = false, decimals) {
  const units = ['B','KiB','MiB','GiB','TiB','PiB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) {
    i++
    n /= 1024
  }
  return n.toFixed(decimals ?? (i && n < 100 ? 1 : 0)) + ' ' + units[i] + (speed ? '/s' : '')
}
export const rate = n => amount(n, true)
export function time(ts, kind = 'full') {
  const d = new Date(ts * 1000)
  const date = two(d.getMonth()+1) + '/' + two(d.getDate())
  const clock = two(d.getHours()) + ':' + two(d.getMinutes())
  const seconds = clock + ':' + two(d.getSeconds())
  return ({date, clock, seconds, full:date + ' ' + seconds, short:date + ' ' + clock})[kind]
}
export const metrics = {
  cpu: {name:'CPU 使用率', title:'CPU 使用率', icon:'cpu', fields:[2], names:['CPU 使用率']},
  mem: {name:'内存使用率', title:'内存使用率', icon:'memory-stick', fields:[3], names:['内存使用率']},
  disk:{name:'磁盘使用率', title:'磁盘使用率', icon:'hard-drive', fields:[4], names:['根分区使用率']},
  net: {name:'网络速率', title:'网络速率', icon:'arrow-down-up', fields:[5,6], names:['接收','发送']},
  io:  {title:'磁盘读写', fields:[7,8], names:['读取','写入']}
}
const sum = (row, fields) => fields.reduce((v,f) => v + row[f], 0)
const round = n => Math.round(n * 10) / 10
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi,v))
function line(points) {
  let d = 'M' + points[0]
  for (let k=1;k<points.length;k++) {
    const [l,a] = points[k-1], [r,b] = points[k]
    const pad = round((r-l)*.27)
    d += 'C' + [round(l+pad),a,round(r-pad),b,r,b]
  }
  return d
}
function curve(data, field, x, y, bottom, color, id, width) {
  const chunks = []
  let chunk
  data.series.forEach((row, i) => {
    if (!i || row[0] - data.series[i-1][0] > data.step * 1.65) {
      chunk = []
      chunks.push(chunk)
    }
    chunk.push([round(x(row)),round(y(field(row)))])
  })
  const last = chunks.at(-1).at(-1)
  return '<defs><linearGradient id="'+id+'" x2="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".24"/><stop offset="1" stop-color="'+color+'" stop-opacity=".015"/></linearGradient></defs>' +
    chunks.map(chunk => {
      const d = line(chunk)
      if (chunk.length === 1) return '<circle cx="'+chunk[0][0]+'" cy="'+chunk[0][1]+'" r="2" fill="'+color+'"/>'
      return '<path fill="url(#'+id+')" d="'+d+' L'+chunk.at(-1)[0]+','+bottom+' H'+chunk[0][0]+'Z"/>'+
             '<path stroke="'+color+'" stroke-width="'+width+'" fill="none" d="'+d+'" stroke-linecap="round" stroke-linejoin="round"/>'
    }).join('') +
    '<circle cx="'+last[0]+'" cy="'+last[1]+'" r="'+(width>1.8?4.1:2.4)+'" fill="'+color+'" stroke="var(--paper)" stroke-width="1.2"/>'
}

export function spark(el, key, data) {
  const fields = metrics[key].fields
  const value = row => sum(row,fields)
  const samples = data.series.map(value)
  const max = Math.max(...samples), min = Math.min(...samples)
  const range = Math.max(max-min, fields.length > 1 ? 1 : .5)
  const start = data.series[0][0]
  const end = data.series.at(-1)[0]
  const w = el.clientWidth, h = el.clientHeight
  if(w<1 || h<1)return
  el.setAttribute('viewBox','0 0 '+w+' '+h)
  el.setAttribute('preserveAspectRatio','none')
  const x = row => w - (end-row[0]) / Math.max(data.step,end-start) * w
  const y = v => h-6-(v-min) / range * (h-11)
  el.innerHTML = curve(data,value,x,y,h,'currentColor','tiny-'+key,1.65)
}

function nice(n) {
  const k = 10 ** Math.floor(Math.log10(n))
  return [1,1.5,2,2.5,3,4,5,6,8,10].find(f=>f*k >= n) * k
}
const plot = $('plot'), chart = $('chart'), hint = $('hint')
let state, hoverTime = null
export function draw(data,key) {
  const spec = metrics[key]
  const dual = spec.fields.length === 2
  const fmt = dual ? rate : pct
  const {series, step, latest, first, span, peaks} = data
  const count = series.reduce((n,r) => n + r[1], 0)
  const mean = series.reduce((v,r) => v + sum(r, spec.fields)*r[1],0) / count
  const meanText = fmt(mean), peakText = fmt(peaks[key])
  $('trend').dataset.key = key === 'io' ? 'disk' : key
  $('title').textContent = spec.title + '趋势'
  $('stats').innerHTML = '<span>平均<b>'+meanText+'</b></span><span>峰值<b>'+peakText+'</b></span>'
  $('readout').innerHTML=$('stats').innerHTML
  $('readout').dataset.active='false'
  $('stats').title = dual ? '双向合计，峰值为同一次采样的合计最大值' : '峰值取自原始采样'
  $('chart-desc').textContent = spec.title+'平均 '+meanText+'，峰值 '+peakText+'。按左右方向键查看各时间点的数据。'
  const unit = step < 60 ? step+' 秒采样' : step/60+' 分钟均值'
  const short = latest.ts-first < span-step
  const coverage = short ? time(first,latest.ts-first < 86400?'clock':'short')+' 起 · ' : ''
  const rates=key==='io'?[latest.read_bps,latest.write_bps]:[latest.rx_bps,latest.tx_bps]
  $('legend').innerHTML = spec.names.map((name,i)=>'<span class="row"><i></i>'+name+
    (dual?'<b>'+rate(rates[i])+'</b>':'')+'</span>').join('')+
    '<small>'+coverage+unit+'</small>'
  const w=chart.clientWidth, h=chart.clientHeight
  if (w < 1 || h < 1) return
  // Scale the last frame with its container during a viewport transition.
  plot.setAttribute('viewBox','0 0 '+w+' '+h)
  plot.setAttribute('preserveAspectRatio','none')
  const compact = w<490
  const top=10, bottom=h-29, right=w-(compact?6:20)
  const major = Math.max(...series.flatMap(r=>spec.fields.map(f=>r[f])))
  const speedUnit = dual ? clamp(Math.floor(Math.log(major)/Math.log(1024)),0,5) : 0
  const factor = 1024**speedUnit
  const ceiling = dual ? factor * 4 * nice(Math.max(.25,major*1.06/(4*factor))) :
    [1,2,4,10,20,40,60,80,100].find(v => v >= major*1.12) || 100
  const suffix = dual ? ['B','KiB','MiB','GiB','TiB','PiB'][speedUnit]+'/s' : '%'
  const label = n => Number((n / factor).toFixed(2)) + (dual?' ':'') + suffix
  const labels=Array.from({length:5},(_,i)=>label(ceiling*(1-i/4)))
  const axisSize=parseFloat(getComputedStyle(chart).getPropertyValue('--axis-size')) || 11.2
  const left=Math.ceil(Math.max(...labels.map(s=>s.length))*axisSize*.61)+9
  const end=latest.ts, start=Math.min(end-step,Math.max(end-span,first))
  const offset=step===data.interval?0:step/2
  const x = r => left + (right-left) * clamp((r[0]+offset-start)/(end-start),0,1)
  const y = v => bottom - (bottom-top)*v/ceiling
  let svg = labels.map((l,i)=>{
    const yy=round(top+i/4*(bottom-top))
    return '<text text-anchor="end" x="'+(left-10)+'" y="'+(yy+4)+'">'+l+'</text>'+
      '<line x1="'+left+'" x2="'+right+'" y1="'+yy+'" y2="'+yy+'" stroke="var(--line)" stroke-dasharray="'+(i<4?'3 4':'none')+'"/>'
  }).join('')
  const duration=end-start
  const axisTime=duration>=604800?'date':duration>=86400?'short':duration<480?'seconds':'clock'
  const room=Math.max(2,Math.floor((right-left)/(axisTime==='short'?130:axisTime==='seconds'?90:68)))
  const ideal=({900:5,3600:6,21600:6,86400:6,604800:7,2592000:6})[span]
  const labelSpace=({short:11,clock:5,seconds:8,date:5})[axisTime]*axisSize*.61
  const ticks=right-left<3*labelSpace+18?1:Math.min(room,(span===900 && room<5?3:ideal),Math.max(2,Math.floor(duration/step)))
  for(let i=0;i<=ticks;i++) {
    const stamp=start+duration*i/ticks
    const anchor=i===0?'start':i===ticks?'end':'middle'
    svg+='<text x="'+round(left+i/ticks*(right-left))+'" y="'+(h-4)+'" text-anchor="'+anchor+'">'+time(stamp,axisTime)+'</text>'
  }
  const colors=['var(--accent)','var(--alt)']
  spec.fields.forEach((field,i)=>{
    svg+=curve(data,r=>r[field],x,y,bottom,colors[i],'color-'+i,2)
  })
  plot.innerHTML=svg+'<g id="cross"></g>'
  state={x,y,top,bottom,right,left,w,h,colors,data,spec,fmt,start,end,offset}
  if (hoverTime!==null) {
    if(hoverTime<series[0][0]) hideHint()
    else show(nearest(hoverTime))
  }
}
function nearest(ts) {
  const points=state.data.series
  let lo=0,hi=points.length-1
  while (lo<hi) {
    const mid=(lo+hi)>>1
    if (points[mid][0] < ts) lo=mid+1
    else hi=mid
  }
  if(lo && ts - points[lo-1][0] < points[lo][0] - ts) lo--
  return lo
}
function show(index) {
  const {x,y,top,bottom,w,data,spec,fmt,colors}=state
  const row=data.series[index]
  hoverTime=row[0]
  const pos=round(x(row))
  let html='<line x1="'+pos+'" x2="'+pos+'" y1="'+top+'" y2="'+bottom+'" stroke="var(--border)" stroke-dasharray="4 4"/>'
  const start=Math.max(row[0],data.first,data.latest.ts-data.span)
  let text='<time>'+time(start)+(data.step>5?' – '+time(Math.min(row[0]+data.step,data.latest.ts),'clock'):'')+'</time>'
  spec.fields.forEach((field,i)=>{
    html+='<circle cx="'+pos+'" cy="'+round(y(row[field]))+'" r="4.5" fill="'+colors[i]+'" stroke="var(--paper)" stroke-width="1.5"/>'
    text+='<div class="row">'+spec.names[i]+'<b>'+fmt(row[field])+'</b></div>'
  })
  $('cross').innerHTML=html
  const displayTime=data.step===5?time(start,'seconds'):time(start,'short')
  $('readout').dataset.active='true'
  $('readout').innerHTML='<time>'+displayTime+'</time>'+spec.fields.map((f,i)=>
    '<span>'+spec.names[i]+'<b>'+fmt(row[f])+'</b></span>').join('')
  hint.innerHTML=text
  hint.hidden=false
  $('chart-desc').textContent=hint.textContent
  if(!hint.offsetWidth) return
  const size=hint.offsetWidth
  hint.style.left=clamp(pos + size+16 > w ? pos-size-14:pos+14,0,w-size)+'px'
  hint.style.top='6px'
}
export function hideHint() {
  hoverTime=null
  $('readout').dataset.active='false'
  $('readout').innerHTML=$('stats').innerHTML
  if ($('cross')) $('cross').replaceChildren()
  hint.hidden=true
}
function inspect(e) {
  if (!state) return
  const {start,end,left,right,offset}=state
  const x=e.clientX-chart.getBoundingClientRect().left
  const ts=start+(end-start)*clamp((x-left)/(right-left),0,1)-offset
  show(nearest(ts))
}
let touch=null
chart.addEventListener('pointerdown',e=>{
  if(e.pointerType==='mouse') return inspect(e)
  if(!e.isPrimary) { touch=null; return hideHint() }
  touch={id:e.pointerId,x:e.clientX,y:e.clientY,scrub:false}
  chart.setPointerCapture(e.pointerId)
})
chart.addEventListener('pointermove',e=>{
  if(e.pointerType==='mouse') return inspect(e)
  if(!touch || touch.id!==e.pointerId) return
  const dx=Math.abs(e.clientX-touch.x),dy=Math.abs(e.clientY-touch.y)
  if(!touch.scrub && (dx<5 || dx<=dy)) return
  touch.scrub=true
  inspect(e)
})
chart.addEventListener('pointerup',e=>{
  if(touch && touch.id===e.pointerId) {
    if(touch.scrub || Math.abs(e.clientY-touch.y)<8) inspect(e)
    touch=null
  }
})
chart.addEventListener('pointercancel',()=>{touch=null;hideHint()})
document.addEventListener('pointerdown',e=>{
  if(!chart.contains(e.target) && hoverTime!==null) hideHint()
})
chart.addEventListener('pointerleave',e=>{if(e.pointerType!=='touch')hideHint()})
chart.addEventListener('blur',hideHint)
chart.addEventListener('keydown',e=>{
  if (!state) return
  if(e.key==='Escape') return hideHint()
  const last=state.data.series.length-1, index=hoverTime===null ? last:nearest(hoverTime)
  const next={ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:last}[e.key]
  if(next===undefined)return
  e.preventDefault()
  show(clamp(next,0,last))
})
