import {gunzipSync} from 'node:zlib'
import {extent} from 'd3-array'
import {scaleLinear,scaleUtc} from 'd3-scale'
import {line} from 'd3-shape'
import sharp from 'sharp'
import fields from './fields.json' with {type:'json'}

const site='https://nikhilwoodruff.github.io/uk-company-panel/'
const base='https://uk-company-accounts-810520242843.europe-west2.run.app/chart/'
const escape=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const blocks=new Map()
let index,active=0
async function data(file){
  const res=await fetch(site+'data/'+file,{signal:AbortSignal.timeout(6000)})
  if(!res.ok)throw Error('Data unavailable')
  const b=Buffer.from(await res.arrayBuffer())
  return JSON.parse(b[0]===31?gunzipSync(b):b)
}

async function lookup(id){
  index ??= await data('index.json')
  const i=index.numbers.findLastIndex(n=>n<=id)
  if(i<0)return
  if(!blocks.has(i)){
    if(blocks.size>=3)blocks.delete(blocks.keys().next().value)
    blocks.set(i,data('c'+i+'.gz').catch(e=>{blocks.delete(i);throw e}))
  }
  return (await blocks.get(i)).find(r=>r[0]===id)
}

export function preview([id,name,,history],field,column){
  const points=history.filter(r=>Number.isFinite(r[2][column])).map(([date,,v])=>({date:new Date(date),v:v[column]}))
  if(!points.length)return
  const last=points.at(-1)
  const unit=field==='employees'?'':'£'
  const fmt=(n,notation='standard')=>(n<0?'−':'')+unit+Math.abs(n).toLocaleString('en-GB',{notation,maximumFractionDigits:2})
  const measure=field[0].toUpperCase()+field.slice(1).replaceAll('_',' ')
  const company=name?name.toLowerCase().replace(/\p{L}/u,c=>c.toUpperCase())
    .replace(/\b(uk|usa|eu|plc|llp|cic|nhs|bbc|bt|ibm|itv|hsbc|bmw|rbs|vat)\b/gi,s=>s.toUpperCase()):id
  const title=escape(company)
  const value=fmt(last.v)
  const desc=measure+' · '+value+' · '+last.date.toISOString().slice(0,10)
  const link=base+id+'/'+field
  const target=site+'#id='+id+'&field='+field
  const html=`<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<title>${title} · ${measure}</title>
<meta property="og:type" content="website"><meta property="og:url" content="${link}">
<meta name="twitter:card" content="summary_large_image">
${['og','twitter'].map(p=>Object.entries({title:title+' · '+measure,description:desc,image:link+'.png','image:alt':title+' · '+desc,'image:width':1200,'image:height':630})
.map(([k,v])=>`<meta ${p==='og'?'property':'name'}="${p}:${k}" content="${v}">`).join('\n')).join('\n')}
</head><body><a href="${escape(target)}">View ${title} · ${desc}</a>
<script>location.replace('${target}')</script>
<noscript><img width="100%" src="${link}.png" alt="${title} · ${desc}"></noscript></body></html>`
  function png(){
    const x=scaleUtc(extent(points,d=>d.date),[198,1100])
    const y=scaleLinear(extent(points,d=>d.v),[475,255]).nice(4)
    const path=line().x(d=>x(d.date)).y(d=>y(d.v))
    const text=(a,b,size,t,anchor='start',bold=false)=>`<text x="${a}" y="${b}" font-size="${size}" text-anchor="${anchor}" font-weight="${bold?700:400}">${escape(t)}</text>`
    const short=company.length>48?company.slice(0,47)+'…':company
    const ticks=y.ticks(4)
    const labels=ticks.map(n=>fmt(n,'compact'))
    const unique=new Set(labels).size===ticks.length
    const svg=`<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" font-family="DejaVu Sans,sans-serif" fill="#123e31">
    <rect width="1200" height="630" fill="#f6f8f5"/>
    ${text(60,68,26,'UK company accounts  /  '+id)}
    ${text(58,144,Math.min(60,Math.floor(1420/short.length)),short,'start',true)}
    ${text(60,199,Math.min(36,Math.floor(1630/desc.length)),desc)}
    <rect x="52" y="222" width="1096" height="352" rx="24" fill="#123e31"/>
    <g fill="#e2fff0">
    ${ticks.map((n,i)=>`<path d="M198 ${y(n)}H1100" stroke="#416758"/>`+text(180,y(n)+7,Math.min(20,Math.floor(178/fmt(n).length)),unique?labels[i]:fmt(n),'end')).join('')}
    <path d="${path(points)}" fill="none" stroke="#b1eed1" stroke-width="6" stroke-linejoin="round"/>
    ${points.map(d=>`<circle cx="${x(d.date)}" cy="${y(d.v)}" r="7"/>`).join('')}
    ${(points.length===1?[last]:[points[0],last]).map((d,i)=>text(x(d.date),538,24,d.date.toISOString().slice(0,10),points.length===1?'middle':i?'end':'start')).join('')}
    </g></svg>`
    return sharp(Buffer.from(svg)).png().toBuffer()
  }
  return {html,png}
}

export async function card(req,res){
  const m=/^\/chart\/([A-Z0-9]{8})\/([a-z_]+)(\.png)?$/.exec(req.url.split('?')[0])
  const fail=status=>{res.writeHead(status);res.end()}
  if(!m||!fields.includes(m[2]))return fail(404)
  if(!['HEAD','GET'].includes(req.method))return fail(405)
  if(active>=6)return fail(503)
  active++
  try{
    const row=await lookup(m[1])
    const result=row && preview(row,m[2],index.fields.indexOf(m[2]))
    if(!result)return fail(404)
    const body=m[3]?await result.png():result.html
    res.writeHead(200,{'Content-Type':m[3]?'image/png':'text/html; charset=utf-8',
      'Cache-Control':'public, max-age=86400','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff'})
    res.end(body)
  }catch{fail(503)}finally{active--}
}
