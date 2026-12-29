// GitHub Pages serves the same explorer from compressed v1 search blocks.
const key = s => s.normalize('NFKD').replace(/[^a-zA-Z0-9]/g,'').toUpperCase()
const cache = new Map()
const yearCounts = new Map()
let index
export async function summary(){
  if(!index){
    const res=await fetch('data/index.json')
    if(!res.ok)throw Error(res.status)
    index=await res.json()
  }
  return {fields:index.fields, companies:4319082, periods:13571676, definitions:{
  "shareholder_funds": "Shareholders’ funds (equity), which can be negative.",
  "other_operating_income": "Other operating income.",
  "cost_of_sales": "Cost of sales, positive deduction.",
  "administrative_expenses": "Administrative expenses, positive deduction.",
  "raw_materials_consumables": "Raw materials and consumables used, positive deduction.",
  "depreciation_and_writeoffs": "Combined depreciation and write-offs, including amortisation and impairment where reported.",
  "other_operating_charges": "Other operating charges in format 2 accounts, positive deduction.",
  "tax_on_profit": "Accounting tax expense on ordinary profit, negative for a credit. Not cash paid or CT liability."
}}
}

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

async function lookup(id){
  const i=index.numbers.findLastIndex(n=>n<=id)
  return i<0?null:(await block('c',i)).find(r=>r[0]===id)
}


export async function company(id){
  const hit=await lookup(id)
  if(!hit)return null
  const [,name,town,history]=hit
  const periods=history.slice().reverse().map(([period_end,own_filing_held,values])=>({
    company_number:id,period_end,own_filing_held,
    ...Object.fromEntries(index.fields.map((f,i)=>[f,values[i]??null]))
  }))
  return {name,town,periods}
}

// Sorted names need comparisons only at the two boundaries of a prefix range.
// Count matches from the byte index and fetch just the blocks for this page.
export async function search(query,page,min,field,shuffle=false){
  const q=key(query)
  if(/^[A-Z0-9]{2}\d{6}$/.test(q)){
    const hit=await company(q)
    if(!hit)return {rows:[],total:0}
    const matches=new Set(hit.periods.filter(r=>!field||r[field]!=null).map(r=>r.period_end.slice(0,4))).size
    const total=Number(matches>=min)
    return {total, rows:total && page===1 ? [{company_number:q,name:hit.name,town:hit.town,matches}] : []}
  }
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
  // Pick matching rows in three random blocks to limit the initial download.
  if(shuffle){
    const blocks=[]
    let total=0
    for(let i=0;i<keys.length;i++){
      const items=[]
      for(let j=0;j<2500;j++)if(counts[i*2500+j]>=min)items.push(j)
      total+=items.length
      if(items.length)blocks.push({i,items,rank:Math.random()**(1/items.length)})
    }
    blocks.sort((a,b)=>b.rank-a.rank)
    const groups=await Promise.all(blocks.slice(0,3).map(async ({i,items})=>{
      const data=await block(type,i)
      return items.map(j=>({company_number:data[j][0],name:data[j][1],town:data[j][2],
        matches:counts[i*2500+j],rank:Math.random()}))
    }))
    const rows=groups.flat().sort((a,b)=>Number(!!b.name)-Number(!!a.name)||a.rank-b.rank).slice(0,12)
    return {total,rows}
  }
  let total=0
  const found=[]
  for(let i=first;i<=last;i++){
    const boundary=edge.get(i)
    for(let j=0;j<2500;j++){
      const y=counts[i*2500+j]
      if(y<min || (boundary && !key(boundary[j][0]).startsWith(q)))continue
      if(total>=(page-1)*25 && found.length<25)found.push([i,j,y])
      total++
    }
  }
  const selected=new Map()
  await Promise.all([...new Set(found.map(r=>r[0]))].map(async i=>selected.set(i,await block(type,i))))
  const rows=found.map(([i,j,y])=>{
    const [a,b,town]=selected.get(i)[j]
    return {name:q?a:b,company_number:q?b:a,town,matches:y}
  })
  return {rows,total}
}
