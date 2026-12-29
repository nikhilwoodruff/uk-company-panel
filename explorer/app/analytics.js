const endpoint = process.env.NEXT_PUBLIC_ANALYTICS
const key = 'uk-accounts-opt-out'
export const available = Boolean(endpoint)
let stopped = false

export function disabled(){
  if(stopped || navigator.globalPrivacyControl || navigator.doNotTrack==='1')return true
  try{return localStorage.getItem(key)==='1'}catch{return true}
}

export function optOut(){
  stopped=true
  try{localStorage.setItem(key,'1')}catch{}
}

function source(){
  if(!document.referrer)return 'direct'
  const host=new URL(document.referrer).hostname
  if(/(^|\.)github\.(com|io)$/.test(host))return 'github'
  if(/(^|\.)(google|bing|duckduckgo)\./.test(host))return 'search'
  if(/(^|\.)(t\.co|x\.com|linkedin\.com|bsky\.app|reddit\.com)$/.test(host))return 'social'
  return 'other'
}

export function track(event,measure='',minimum=0){
  if(!endpoint || location.origin!=='https://nikhilwoodruff.github.io' || disabled())return
  try{
    const body=JSON.stringify({event,measure,minimum,source:source()})
    fetch(endpoint+'/event',{method:'POST',body,keepalive:true,credentials:'omit',referrerPolicy:'no-referrer'}).catch(()=>{})
  }catch{}
}
