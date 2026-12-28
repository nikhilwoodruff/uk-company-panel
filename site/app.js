const $ = s => document.querySelector(s)
const view = $('#view'), input = $('input'), statusLine = $('#status')
const fmt = n => n.toLocaleString('en-GB',{maximumFractionDigits:2})
const esc = s => String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const key = s => s.normalize('NFKD').replace(/[^a-zA-Z0-9]/g,'').toUpperCase()
const title = s => s[0].toUpperCase()+s.slice(1).replaceAll('_',' ')
const labels = {employees:'Average employees', property_plant_equipment:'Property, plant and equipment',
  accruals_deferred_income:'Accruals inside creditors', profit:'Profit for the period'}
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
async function block(type,i){
  const file = 'data/'+type+i+'.gz'
  if(cache.has(file)) return cache.get(file)
  const res = await fetch(file)
  if(!res.ok) throw Error(res.status)
  const bytes = await res.arrayBuffer()
  const stream = new Blob([bytes]).stream()
  const data = await new Response(new Uint8Array(bytes)[0]===31 ?
    stream.pipeThrough(new DecompressionStream('gzip')) : stream).json()
  if(cache.size>=6) cache.delete(cache.keys().next().value)
  cache.set(file,data)
  return data
}
function position(keys,q){
  const i=keys.findIndex(k=>k>=q)
  return i<0?keys.length-1:Math.max(0,i-1)
}
async function company(id){
  const i=index.numbers.findLastIndex(n=>n<=id)
  return i<0?null:(await block('c',i)).find(r=>r[0]===id)
}
async function search(q,page){
  const rows=[]
  const start=page*25
  let i=position(index.names,q)
  for(;i<index.names.length && rows.length<=start+25;i++){
    if(index.names[i]>q && !index.names[i].startsWith(q)) break
    for(const r of await block('n',i)) if(key(r[0]).startsWith(q)) rows.push(r)
  }
  return rows.slice(start,start+26)
}

function details([id,name,town,periods]){
  const fields=index.fields.map((f,i)=>[f,i]).filter(([,i])=>periods.some(p=>p[2][i]!=null))
  const cols=[...periods].reverse()
  view.innerHTML=`<div class="label">${id} &nbsp; ${esc(town)}</div><h2>${esc(name||'Company '+id)}</h2>
    <div class="row"><a href="https://find-and-update.company-information.service.gov.uk/company/${id}/filing-history" target="_blank" rel="noopener">Original filings ↗</a><button id="csv">Download CSV ↓</button></div>
    <div class="box"><div class="row"><h3>Period history</h3><select aria-label="Measure">${fields.map(([f,i])=>`<option value="${i}">${label(f)}</option>`).join('')}</select></div><div id="plot"></div></div>
    <h3>Reported figures</h3><p class="note">Pounds, except average employees. A dash means unavailable. * Only a subsequent filing is held for this period.</p>
    <div class="scroll"><table><thead><tr><th>Period ending</th>${cols.map(([d,own])=>`<th>${d}${own?'':'*'}</th>`).join('')}</tr></thead><tbody>
    ${fields.map(([f,i])=>`<tr><td>${label(f)}</td>${cols.map(p=>`<td>${p[2][i]==null?'—':fmt(p[2][i])}</td>`).join('')}</tr>`).join('')}
    </tbody></table></div><p class="note">Some amounts are calculated, inferred or taken from later comparative columns. The bulk download contains sources and correction flags.</p>`
  const select=$('select')
  select.onchange=()=>{
    const i=+select.value, unit=i===1?'':'£'
    const pts=periods.map(([d,,a])=>[d,a[i]])
    const last=pts.findLast(p=>p[1]!=null)
    $('#plot').innerHTML=last?chart(pts,unit)+`<small>Latest available · ${last[0]} · ${unit}${fmt(last[1])}</small>`:'No figures available'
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
  const q=key(raw), page=Math.min(2000,Math.max(0,parseInt(params.get('page'))||0))
  input.value=raw
  $('#intro').hidden=!!q
  view.replaceChildren();statusLine.textContent=''
  if(!q) return home()
  statusLine.textContent='Looking up companies…'
  try{
    index ||= await (await fetch('data/index.json')).json()
    const number=/^(?:\d{5,8}|[A-Z]{2}\d{6})$/.test(q)
    const hit=number?await company(q.padStart(8,'0')):null
    if(current!==revision)return
    if(hit){statusLine.textContent='';return details(hit)}
    const rows=await search(q,page)
    if(current!==revision)return
    statusLine.textContent=rows.length?'Registered names beginning with “'+raw+'”':'No match. Try a shorter name or the full company number.'
    const link=p=>'#q='+encodeURIComponent(raw)+'&page='+p
    view.innerHTML=rows.slice(0,25).map(([name,id,town])=>`<a class="result" href="#id=${id}"><span class="id">${id}</span><b>${esc(name)}</b><small>${esc(town)}</small> →</a>`).join('')+
      `<p class="row">${page?`<a href="${link(page-1)}">← Previous</a>`:'<span></span>'}${rows.length>25?`<a href="${link(page+1)}">Next 25 →</a>`:''}</p>`
  }catch(e){if(current===revision)statusLine.textContent='Could not load the index. Please retry in a recent browser.'}
}
$('form').onsubmit=e=>{
  e.preventDefault()
  const hash='#q='+encodeURIComponent(input.value.trim())
  if(location.hash===hash)route();else location.hash=hash
}
window.onhashchange=()=>{scrollTo(0,0);route()}
route()
