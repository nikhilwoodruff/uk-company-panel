import {card} from "./cards.mjs"
import {createServer} from 'node:http'
import {createHash,randomUUID} from 'node:crypto'
import {pathToFileURL} from 'node:url'
import fields from './fields.json' with {type:'json'}

const origin='https://nikhilwoodruff.github.io'
const release='https://api.github.com/repos/nikhilwoodruff/uk-company-panel/releases/tags/v1.0'
const events=new Set(['visit','search','open','filter','shuffle','chart','csv','download','error'])
const sources=new Set(['direct','github','search','social','other'])
const limits=new Map([['/event',120],['/purpose',6],['/downloads',1]])
const metadata='http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token'
let token,refresh=0

async function store(name,data){
  if(Date.now()>refresh){
    const res=await fetch(metadata,{headers:{'Metadata-Flavor':'Google'}})
    if(!res.ok)throw Error('Identity unavailable')
    const auth=await res.json()
    token=auth.access_token
    refresh=Date.now()+1000*(auth.expires_in-60)
  }
  const query=new URLSearchParams({name,uploadType:'media',ifGenerationMatch:'0'})
  const url='https://storage.googleapis.com/upload/storage/v1/b/'+process.env.BUCKET+'/o?'+query
  const result=await fetch(url,{method:'POST',headers:{Authorization:'Bearer '+token,
    'Content-Type':'application/json'},body:JSON.stringify(data)})
  if(!result.ok && result.status!==412)throw Error('Storage status '+result.status)
}

async function parse(req){
  if(Number(req.headers['content-length'])>1024)return
  const parts=[]
  let size=0
  for await(const chunk of req){
    size+=chunk.length
    if(size>1024)return
    parts.push(chunk)
  }
  try{return JSON.parse(Buffer.concat(parts))}catch{return null}
}

export function collector(save=store){
  const usage=new Map()
  return createServer(async(req,res)=>{
    const path=req.url
    const reply=(code,message='')=>{
      res.writeHead(code,{'Access-Control-Allow-Origin':origin,'Cache-Control':'no-store',
        'Content-Type':'text/plain; charset=utf-8','X-Content-Type-Options':'nosniff'})
      res.end(message)
    }
    if(path.startsWith("/chart/"))return card(req,res)
    if(!limits.has(path))return reply(404)
    if(path==='/purpose' && req.method==='GET')
      return reply(200,'Optional: POST JSON {"description":"Brief public purpose"} (max 240 characters). No personal, user-specific or confidential information. Private, scheduled for deletion after 80 days plus seven days of recovery. No effect on access.')
    if(req.method!=='POST')return reply(405)
    if(path==='/event'){
      if(req.headers.origin!==origin)return reply(403)
      if(req.headers['sec-gpc']==='1'||req.headers.dnt==='1')return reply(204)
    }
    const minute=Math.floor(Date.now()/60000)
    const prev=usage.get(path)
    const hits=prev?.minute===minute?prev.hits+1:1
    usage.set(path,{minute,hits})
    if(hits>limits.get(path))return reply(429)
    const day=new Date().toISOString().slice(0,10)
    try{
      if(path==='/downloads'){
        // Always read the counter directly from GitHub. Ignore caller input.
        const r=await fetch(release,{headers:{'User-Agent':'uk-company-accounts'}})
        if(!r.ok)return reply(502)
        const zip=(await r.json()).assets.find(a=>a.name==='uk-company-panel-v1.0.zip')
        if(!Number.isInteger(zip?.download_count))return reply(502)
        await save('downloads/'+day+'.json',{day,cumulative:zip.download_count})
        return reply(204)
      }
      const data=await parse(req)
      if(!data || typeof data!=='object'||Array.isArray(data))return reply(400)
      if(path==='/purpose'){
        const description=typeof data.description==='string'?data.description.trim():''
        if(Object.keys(data).length!==1 || !description || description.length>240 || /[@<>\x00-\x1f]|https?:|\d{7}/i.test(description))
          return reply(400,'Send one short description without links or personal details.')
        const id=createHash('sha256').update(description).digest('hex')
        await save('purposes/'+day+'/'+id+'.json',{day,description})
      }else{
        const {event,measure='',minimum=0,source='direct'}=data
        if(!events.has(event)||!sources.has(source)||typeof measure!=='string'||
          (measure && !fields.includes(measure))||!Number.isInteger(minimum)||minimum<0||minimum>17)return reply(400)
        const device=/Mobi|Android|iPad/i.test(req.headers['user-agent'])?'mobile':'desktop'
        await save('events/'+day+'/'+randomUUID()+'.json',{day,event,device,source,measure,minimum})
      }
      reply(204)
    }catch{
      reply(503,'Temporarily unavailable')
    }
  })
}

if(import.meta.url===pathToFileURL(process.argv[1]).href)collector().listen(Number(process.env.PORT||8080))
