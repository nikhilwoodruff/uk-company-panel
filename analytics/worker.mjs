const origin = 'https://nikhilwoodruff.github.io'
const release = 'https://api.github.com/repos/nikhilwoodruff/uk-company-panel/releases/tags/v1.0'
const events = new Set(['visit','search','open','filter','shuffle','chart','csv','download','error'])
const sources = new Set(['direct','github','search','social','other'])
const day = (ms=Date.now()) => new Date(ms).toISOString().slice(0,10)
const reply = (status, message) => new Response(message, {status, headers:{
  'Access-Control-Allow-Origin':origin, 'Cache-Control':'no-store'
}})

async function body(request){
  if (Number(request.headers.get('content-length'))>1024) throw Error()
  const reader=request.body.getReader()
  const bytes=new Uint8Array(1024)
  let length=0
  while(true){
    const {done,value}=await reader.read()
    if(done)break
    if(length+value.length>1024){await reader.cancel();throw Error()}
    bytes.set(value,length)
    length+=value.length
  }
  return JSON.parse(new TextDecoder().decode(bytes.subarray(0,length)))
}

export default {
  async fetch(request,env){
    const route=new URL(request.url).pathname
    if(route!='/purpose' && route!='/event')return reply(404)
    if(request.method==='GET' && route==='/purpose')
      return reply(200,'Optional: POST JSON {"description":"Brief public purpose"} (max 240 characters). No personal, user-specific or confidential information. Stored privately for up to 90 days. No effect on access.')
    if(request.method!=='POST')return reply(405)
    const purpose=route==='/purpose'
    if(!purpose && request.headers.get('origin')!==origin)return reply(403)
    if(!purpose && (request.headers.get('sec-gpc')==='1'||request.headers.get('dnt')==='1'))return reply(204)
    const limiter=purpose?env.NOTES:env.EVENTS
    if(!(await limiter.limit({key:route})).success)return reply(429)
    let data
    try{data=await body(request)}catch{return reply(400)}
    if(!data || typeof data!=='object'||Array.isArray(data))return reply(400)
    if(purpose){
      const text=typeof data.description==='string'?data.description.trim():''
      if(Object.keys(data).length!==1 || !text || text.length>240 || /[@<>\x00-\x1f]|https?:|\d{7}/i.test(text))
        return reply(400,'Send one short description without links or personal details.')
      await env.DB.prepare('INSERT OR IGNORE INTO purposes VALUES (?,?)').bind(day(),text).run()
    }else{
      const {event,measure='',minimum=0,source='direct'}=data
      if(!events.has(event)||!sources.has(source)||typeof measure!=='string'||
        (measure && !env.FIELDS.includes(measure))||!Number.isInteger(minimum)||minimum<0||minimum>17)return reply(400)
      const country=request.cf?.country||'XX'
      const device=/Mobi|Android|iPad/i.test(request.headers.get('user-agent'))?'mobile':'desktop'
      await env.DB.prepare(`INSERT INTO counts VALUES (?,?,?,?,?,?,?,1)
        ON CONFLICT DO UPDATE SET hits=hits+1`).bind(day(),event,country,source,device,measure,minimum).run()
    }
    return reply(204)
  },

  async scheduled(controller,env){
    await env.DB.prepare('DELETE FROM purposes WHERE day<=?').bind(day(Date.now()-90*86400000)).run()
    const res=await fetch(release,{headers:{'User-Agent':'uk-company-accounts'}})
    if(!res.ok)throw Error('Release unavailable')
    const zip=(await res.json()).assets.find(a=>a.name==='uk-company-panel-v1.0.zip')
    if(!Number.isInteger(zip?.download_count))throw Error('Missing release count')
    await env.DB.prepare('INSERT OR REPLACE INTO downloads VALUES (?,?)').bind(day(),zip.download_count).run()
  }
}
