const $ = s => document.querySelector(s)
const view = $('#view'), input = $('input'), statusLine = $('#status')
const fmt = n => n.toLocaleString('en-GB',{maximumFractionDigits:2})
const esc = s => String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const key = s => s.normalize('NFKD').replace(/[^a-zA-Z0-9]/g,'').toUpperCase()
const title = s => s[0].toUpperCase()+s.slice(1).replaceAll('_',' ')
const labels = {employees:'Average employees', property_plant_equipment:'Property, plant and equipment',
  depreciation_and_writeoffs:'Depreciation and write-offs', accruals_deferred_income:'Accruals inside creditors', profit:'Profit for the period'}
const label = f => labels[f] || title(f)
const coverage = [8, 128, 1423, 85250, 162243, 151588, 151326, 431208, 637611, 522777, 431128, 1227817, 1788715, 758411, 259142, 747620, 1160442, 1237978, 988251, 1179772, 1241494, 373682]
let index, revision = 0

function chart(points, unit) {
  const values = points.map(p=>p[1]??0)
  const lo = Math.min(...values,0), hi = Math.max(...values,0), scale = 100/(hi-lo||1)
  return '<div class="chart">'+points.map(([date,v])=>{
    const text = date+' · '+(v==null?'No value':unit+fmt(v))
    return `<div class="bar" tabindex="0" title="${text}" aria-label="${text}">
      <div class="track">${v==null?'':`<div class="fill ${v<0?'neg':''}" style="bottom:${(Math.min(v,0)-lo)*scale}%;height:${Math.abs(v)*scale}%"></div>`}</div>
      <span>${date.slice(0,4)}</span></div>`
  }).join('')+'</div>'
}

function home(){
  view.innerHTML = `<div class="box"><div class="row"><h3>Companies by accounting year</h3><small id="readout">Hover or focus a year for the count</small></div>
    ${chart(coverage.map((v,i)=>[String(2005+i),v]),'')}
    <small>Coverage varies with archive availability. 2026 is incomplete.</small></div>
    <h3>Browse by registered name</h3><div id="letters">${[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'].map(c=>`<a href="#q=${c}">${c}</a>`).join('')}</div>
    <a href="#id=00000086">View a sample company →</a>`
  document.querySelectorAll('.bar').forEach(b=>b.onfocus=b.onmouseenter=()=>$('#readout').textContent=b.title)
}

const cache = new Map()
const years=$('#years'), measure=$('#measure')
for(let y=2;y<=17;y++)years.add(new Option(y+'+ years',y))

async function load(file){
  const res=await fetch(file)
  if(!res.ok)throw Error(res.status)
  const bytes=await res.arrayBuffer()
  const stream=new Blob([bytes]).stream()
  return new Response(new Uint8Array(bytes)[0]===31 ?
    stream.pipeThrough(new DecompressionStream('gzip')) : stream)
}
async function block(type,i){
  const file='data/'+type+i+'.gz'
  if(!cache.has(file)){
    const rows=await (await load(file)).json()
    if(cache.size>=12)cache.delete(cache.keys().next().value)
    cache.set(file,rows)
  }
  return cache.get(file)
}

async function configure(){
  index=await (await fetch('data/index.json')).json()
  for(const f of [...index.fields].sort((a,b)=>label(a).localeCompare(label(b))))
    measure.add(new Option(label(f),f))
}
const ready=configure()
const yearCounts=new Map()
const countYears=(periods,col=-1)=>new Set(periods.filter(p=>col<0 || p[2][col]!=null).map(p=>p[0].slice(0,4))).size
async function company(id){
  const i=index.numbers.findLastIndex(n=>n<=id)
  return i<0?null:(await block('c',i)).find(r=>r[0]===id)
}

// Sorted names need comparisons only at the two boundaries of a prefix range.
// Count matches from the byte index and fetch just the blocks for this page.
async function search(q,page,min,field){
  const type=q?'n':'c', keys=q?index.names:index.numbers
  const first=q?Math.max(0,keys.findLastIndex(k=>k<q)):0
  const last=q?keys.findLastIndex(k=>k<q+'~'):keys.length-1
  if(last<first)return {rows:[],total:0}
  const edge=new Map()
  if(q)await Promise.all([...new Set([first,last])].map(async i=>edge.set(i,await block(type,i))))
  const file='years/'+type+(field?'-'+field:'')+'.gz'
  if(!yearCounts.has(file)){
    const bytes=new Uint8Array(await (await load(file)).arrayBuffer())
    if(yearCounts.size>=3)yearCounts.delete(yearCounts.keys().next().value)
    yearCounts.set(file,bytes)
  }
  const counts=yearCounts.get(file)
  if(counts.length!==keys.length*2500)throw Error('Incompatible year index')
  let total=0
  const found=[]
  for(let i=first;i<=last;i++){
    const boundary=edge.get(i)
    for(let j=0;j<2500;j++){
      const y=counts[i*2500+j]
      if(y<min || (boundary && !key(boundary[j][0]).startsWith(q)))continue
      if(total>=page*25 && found.length<25)found.push([i,j,y])
      total++
    }
  }
  const selected=new Map()
  await Promise.all([...new Set(found.map(r=>r[0]))].map(async i=>selected.set(i,await block(type,i))))
  const rows=found.map(([i,j,y])=>{
    const [a,b,town]=selected.get(i)[j]
    return q?[a,b,town,y]:[b||'Name unavailable',a,town,y]
  })
  return {rows,total}
}

function details([id,name,town,periods],col){
  const fields=index.fields.map((f,i)=>[f,i]).filter(([,i])=>periods.some(p=>p[2][i]!=null))
  const cols=[...periods].reverse()
  view.innerHTML=`<div class="label">${id} &nbsp; ${esc(town)} · ${countYears(periods)} ACCOUNTING YEARS</div><h2>${esc(name||'Company '+id)}</h2>
    <div class="row"><a href="https://find-and-update.company-information.service.gov.uk/company/${id}/filing-history" target="_blank" rel="noopener">Original filings ↗</a><button id="csv">Download CSV ↓</button></div>
    <div class="box"><div class="row"><h3>Period history</h3><select aria-label="Measure">${fields.map(([f,i])=>`<option value="${i}">${label(f)}</option>`).join('')}</select></div><div id="plot"></div></div>
    <h3>Reported figures</h3><p class="note">Pounds, except average employees. A dash means unavailable. * Only a subsequent filing is held for this period.</p>
    <div class="scroll"><table><thead><tr><th>Period ending</th>${cols.map(([d,own])=>`<th>${d}${own?'':'*'}</th>`).join('')}</tr></thead><tbody>
    ${fields.map(([f,i])=>`<tr><td>${label(f)}</td>${cols.map(p=>`<td>${p[2][i]==null?'—':fmt(p[2][i])}</td>`).join('')}</tr>`).join('')}
    </tbody></table></div><p class="note">Some amounts are calculated, inferred or taken from later comparative columns. The bulk download contains sources and correction flags.</p>`
  const select=$('#view select')
  if(col>=0)select.value=col
  select.onchange=()=>{
    const i=+select.value, unit=i===1?'':'£'
    const pts=periods.map(([d,,a])=>[d,a[i]])
    const last=pts.findLast(p=>p[1]!=null)
    $('#plot').innerHTML=last?chart(pts,unit)+`<small>${countYears(periods,i)} years with data · Latest available · ${last[0]} · ${unit}${fmt(last[1])}</small>`:'No figures available'
  }
  select.onchange()
  $('#csv').onclick=()=>{
    const csv=[['company_number','period_end','own_filing_held',...index.fields],...periods.map(([d,o,a])=>[id,d,o,...index.fields.map((_,i)=>a[i])])].map(r=>r.join(',')).join('\r\n')
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}))
    a.download=id+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
}

async function route(){
  const current=++revision
  const params=new URLSearchParams(location.hash.slice(1))
  const raw=params.get('id')||params.get('q')||''
  const min=Math.min(17,Math.max(1,parseInt(params.get('min'))||1))
  const q=key(raw),page=Math.max(0,parseInt(params.get('page'))||0)
  const browse=!!q || params.has('min') || params.has('field')
  years.value=min
  input.value=raw
  $('#intro').hidden=browse
  view.replaceChildren();statusLine.textContent=''
  if(!browse){measure.value='';return home()}
  statusLine.textContent='Looking up companies…'
  try{
    await ready
    if(current!==revision)return
    const col=index.fields.indexOf(params.get('field'))
    const field=index.fields[col]||''
    measure.value=field
    const suffix=field?'&field='+field:''
    const metric=field?' of '+label(field).toLowerCase():' of data'
    const hit=/^(?:\d{5,8}|[A-Z]{2}\d{6})$/.test(q)?await company(q.padStart(8,'0')):null
    if(current!==revision)return
    if(hit){
      const n=countYears(hit[3],col)
      statusLine.textContent=n<min?'This company has '+n+' qualifying years. Change the measure or minimum to view it.':''
      if(n>=min)details(hit,col)
      return
    }
    const {rows,total}=await search(q,page,min,field)
    if(current!==revision)return
    statusLine.textContent=total?fmt(total)+(total===1?' company':' companies')+(q?' beginning with “'+raw+'”':'')+
      (min>1||field?' with at least '+min+(min===1?' year':' years')+metric:''):'No match. Try fewer years, a shorter name or the full company number.'
    if(col>=32)statusLine.textContent+=' · This measure covers 108 of 354 archive batches.'
    const link=p=>'#q='+encodeURIComponent(raw)+'&min='+min+suffix+'&page='+p
    view.innerHTML=rows.map(([name,id,town,y])=>`<a class="result" href="#id=${id}&min=${min}${suffix}"><span class="id">${id}</span><b>${esc(name)}</b><small>${esc(town)}</small><span class="years">${y} ${y===1?'year':'years'} →</span></a>`).join('')+
      `<p class="row">${page?`<a href="${link(page-1)}">← Previous</a>`:'<span></span>'}${total?'Page '+fmt(page+1)+' of '+fmt(Math.ceil(total/25)):''}${total>(page+1)*25?`<a href="${link(page+1)}">Next 25 →</a>`:''}</p>`
  }catch(e){if(current===revision)statusLine.textContent='Could not load the index. Please retry in a recent browser.'}
}
$('form').onsubmit=e=>{
  e.preventDefault()
  const hash='#q='+encodeURIComponent(input.value.trim())+'&min='+years.value+(measure.value?'&field='+measure.value:'')
  if(location.hash===hash)route();else location.hash=hash
}
measure.onchange=years.onchange=()=>$('form').requestSubmit()
window.onhashchange=()=>{scrollTo(0,0);route()}
route()
