import test from 'node:test'
import assert from 'node:assert/strict'
import {once} from 'node:events'
import {collector} from './server.mjs'

test('collector accepts only fixed dimensions, optional notes and GitHub counters',async t=>{
  const files=new Map()
  const server=collector(async(key,record)=>files.set(key,record)).listen(0,'127.0.0.1')
  await once(server,'listening')
  t.after(()=>server.close())
  const url='http://127.0.0.1:'+server.address().port
  const send=async(route,data,headers={})=>(await fetch(url+'/'+route,{method:'POST',body:JSON.stringify(data),
    headers:{origin:'https://nikhilwoodruff.github.io',...headers}})).status
  const input={event:'filter',minimum:5,measure:'net_assets',q:'secret',id:'12345678'}
  assert.equal(await send('event',input),204)
  assert.equal(await send('event',input,{'Sec-GPC':'1'}),204)
  assert.equal(await send('event',input,{origin:'https://example.org'}),403)
  assert.equal(await send('event',{...input,measure:'private'}),400)
  assert.equal(files.size,1)
  assert.doesNotMatch(JSON.stringify([...files]),/secret|12345678/)
  assert.equal((await fetch(url+'/events')).status,404)
  const example={description:'Comparing payroll costs by sector'}
  for(const invalid of [{}, {...example,contact:'name'}, {description:'x'.repeat(2000)}, {description:'a@b.co'}])
    assert.equal(await send('purpose',invalid),400)
  for(let i=0;i<2;i++)assert.equal(await send('purpose',example),204)
  assert.equal(files.size,2)
  assert.equal(await send('purpose',example),429)
  const original=globalThis.fetch
  t.mock.method(globalThis,'fetch',(u,options)=>u.startsWith(url)?original(u,options):
    Response.json({assets:[{name:'uk-company-panel-v1.0.zip',download_count:42}]}))
  assert.equal(await send('downloads',{cumulative:999}),204)
  assert.equal([...files.values()].at(-1).cumulative,42)
})

import {preview} from './cards.mjs'
test('chart metadata and PNG follow the selected column without JavaScript',async()=>{
  const row=['SC123456','A & B <test>',null,[
    ['2023-01-01',true,[-350,null]],['2024-01-01',true,[-150,5]]
  ]]
  for(const [i,key] of ['net_assets','employees'].entries()){
    const {html,png}=preview(row,key,i)
    const head=html.split('</head>')[0]
    assert.match(head,/A &amp; b &lt;test&gt;/)
    assert.ok(head.includes('/chart/SC123456/'+key+'.png'))
    assert.ok(html.includes('#id=SC123456&field='+key))
    assert.ok(head.includes(i?'Employees · 5':'Net assets · −£150'))
    if(i)assert.ok(!head.includes('£'))
    const b=await png()
    assert.equal(b.readUInt32BE(16),1200)
    assert.equal(b.readUInt32BE(20),630)
  }
  assert.equal(preview(row,'profit',2),undefined)
})
