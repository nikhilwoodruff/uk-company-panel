import test from 'node:test'
import assert from 'node:assert/strict'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import worker from './worker.mjs'

const file=name=>readFileSync(new URL(name,import.meta.url),'utf8')
const db=new DatabaseSync(':memory:')
db.exec(file('schema.sql'))
const limit={limit:()=>({success:true})}
const DB={prepare:sql=>({bind:(...args)=>({run:()=>db.prepare(sql).run(...args)})})}
const env={DB,NOTES:limit,EVENTS:limit,...JSON.parse(file('wrangler.json')).vars}
async function send(route,data,headers={}){
  const req=new Request('https://example.org/'+route,{method:'POST',body:JSON.stringify(data),
    headers:{origin:'https://nikhilwoodruff.github.io',...headers}})
  return (await worker.fetch(req,env)).status
}

test('only allowed dimensions are aggregated, no user input saved',async()=>{
  const data={event:'filter',measure:'net_assets',minimum:5,q:'secret',id:'12345678'}
  assert.equal(await send('event',data),204)
  assert.equal(await send('event',data),204)
  assert.equal(await send('event',data,{'Sec-GPC':'1'}),204)
  assert.equal(await send('event',data,{origin:'https://example.org'}),403)
  assert.equal(await send('event',{...data,measure:'private'}),400)
  const rows=db.prepare('select * from counts').all()
  assert.equal(rows.length,1)
  assert.equal(rows[0].hits,2)
  assert.doesNotMatch(JSON.stringify(rows),/secret|12345678/)
})

test('agent reports reject invalid input, deduplicate and expire',async t=>{
  const example={description:'Comparing payroll costs by sector'}
  for(const invalid of [{}, {...example,contact:'name'}, {description:'x'.repeat(2000)}, {description:'a@b.co'}])
    assert.equal(await send('purpose',invalid),400)
  for(let i=0;i<2;i++)assert.equal(await send('purpose',example),204)
  db.exec("insert into purposes values ('2000-01-01','old')")
  t.mock.method(globalThis,'fetch',async()=>Response.json({assets:[{name:'uk-company-panel-v1.0.zip',download_count:42}]}))
  await worker.scheduled({},env)
  assert.deepEqual(db.prepare('select description from purposes').all().map(r=>r.description),[example.description])
  assert.equal(db.prepare('select cumulative from downloads').get().cumulative,42)
})
