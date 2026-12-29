'use client'

import {useEffect, useRef, useState} from 'react'
import {label,sentence} from './display'
import Trend from './trend'
import {available,disabled,optOut,track} from './analytics'
import History from './history'
import * as indexes from './indexes'

const pages = process.env.NEXT_PUBLIC_PAGES === 'true'
const repo = 'https://github.com/nikhilwoodruff/uk-company-panel'
const fmt = n => n == null ? '—' : n.toLocaleString('en-GB',{maximumFractionDigits:2})
const money = (n,field) => n==null || field==='employees' ? fmt(n) : (n<0?'−£':'£')+fmt(Math.abs(n))
const defaults = {field:'net_assets',minimum:5,q:'',page:1}

async function read(path) {
  const response = await fetch('/api'+path)
  if (!response.ok) throw new Error('Could not read the company panel')
  return response.json()
}

const company = id => pages ? indexes.company(id) : read('/company/'+id)
const search = ({q,page,minimum,field},shuffle=false) => pages
  ? indexes.search(q,page,minimum,field,shuffle)
  : read('/search?'+new URLSearchParams({q,page,minimum,field,shuffle}))

function Search({open,ready}) {
  const [text,setText]=useState('')
  const [active,setActive]=useState(0)
  const [rows,setRows]=useState()
  const [focused,setFocused]=useState(false)
  const input=useRef(null)
  const searched=useRef(false)
  const q=text.trim()
  useEffect(()=>{
    function shortcut(e){
      if(e.key==='/' && !document.querySelector('dialog') && document.activeElement!==input.current){
        e.preventDefault()
        input.current.focus()
      }
    }
    window.addEventListener('keydown',shortcut)
    return ()=>window.removeEventListener('keydown',shortcut)
  },[])
  useEffect(()=>{
    if(!q || !focused){searched.current=false;return}
    let stale=false
    const timer=setTimeout(async()=>{
      try{
        if(!searched.current){track('search');searched.current=true}
        const term=/^\d{5,7}$/.test(q)?q.padStart(8,'0'):q
        const hits=await search({q:term,page:1,field:'',minimum:1})
        if(!stale)setRows(hits.rows.slice(0,7))
      }catch{if(!stale)setRows(null)}
    },160)
    return ()=>{stale=true;clearTimeout(timer)}
  },[q,focused])
  function pick(row){
    if(!row)return
    setText('')
    input.current.blur()
    open(row.company_number)
  }
  function key(e){
    if(e.key==='Escape')input.current.blur()
    if(!rows?.length)return
    if(e.key==='Enter')pick(rows[active])
    if(['ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault()
      setActive((active+(e.key==='ArrowDown'?1:-1)+rows.length)%rows.length)
    }
  }
  const visible=!!q && focused
  return <div className="search">
    <input disabled={!ready} ref={input} type="search" role="combobox" placeholder="Search by company name or number" aria-label="Company name or number"
      aria-expanded={visible} aria-controls="suggestions" aria-autocomplete="list" maxLength={120}
      aria-activedescendant={visible && rows?.[active]?'hit'+active:undefined}
      value={text} onFocus={()=>setFocused(true)} onBlur={()=>setFocused(false)} onKeyDown={key}
      onChange={e=>{setText(e.target.value);setActive(0);if(e.target.value.trim())setRows(undefined)}}/>
    <div id="suggestions" role="listbox" hidden={!visible}>
      {rows?.length ? rows.map((r,i)=><div role="option" key={r.company_number} id={'hit'+i}
        aria-selected={i===active} onMouseEnter={()=>setActive(i)} onMouseDown={e=>e.preventDefault()} onClick={()=>pick(r)}>
        <b>{sentence(r.name)||r.company_number}</b><small>{r.company_number} · {sentence(r.town)}</small>
      </div>) : <p>{rows===undefined?'Searching…':rows===null?'Search unavailable. Try again.':'No matches. Try the start of a name or a company number.'}</p>}
    </div>
  </div>
}

function Loading({detail=false}){
  return <div className={detail?'loading detail':'loading'} role="status" aria-label={detail?'Loading accounts':'Loading companies'}>
    <div/>{Array.from({length:detail?4:12},(_,i)=><span key={i}/>)}
  </div>
}

function Detail({id,field,meta,close}){
  const ref=useRef(null)
  const [result,set]=useState()
  useEffect(()=>{
    ref.current.showModal()
    track('open')
    company(id).then(r=>set(r||null)).catch(()=>set(null))
  },[id])
  function dismiss(e){
    e.preventDefault()
    const dialog=ref.current
    if(dialog.classList.contains('leaving'))return
    dialog.classList.add('leaving')
    Promise.allSettled(dialog.getAnimations().map(a=>a.finished)).then(()=>{
      if(dialog.isConnected){dialog.close();close()}
    })
  }
  return <dialog ref={ref} onCancel={dismiss} onClick={e=>{if(e.target===ref.current)dismiss(e)}} aria-label="Company accounts">
    <article>
      <button className="close" aria-label="Close" onClick={dismiss}>Close</button>
      {result ? <History {...{id,field,meta,result,pages}}/> : result===null ? <p>Company unavailable.</p> : <Loading detail/>}
    </article>
  </dialog>
}

export default function Explorer(){
  const [off,setOff]=useState(false)
  useEffect(()=>{
    if(!available)return
    setOff(disabled())
    track('visit')
    const error=()=>track('error')
    window.addEventListener('error',error)
    window.addEventListener('unhandledrejection',error)
    return ()=>{
      window.removeEventListener('error',error)
      window.removeEventListener('unhandledrejection',error)
    }
  },[])
  const [meta,setMeta]=useState()
  const [filter,setFilter]=useState(null)
  const [id,setId]=useState('')
  const [batch,setBatch]=useState()
  const [seed,shuffle]=useState(0)
  const {field,minimum,q,page}=filter||defaults
  const busy=!!batch && (batch.filter!==filter || batch.seed!==seed)
  const measure=(batch?.filter.field??field)||'net_assets'
  useEffect(()=>{
    function route(){
      const p=new URLSearchParams(location.hash.slice(1)||location.search)
      setId(/^[A-Z0-9]{8}$/.test(p.get('id'))?p.get('id'):'')
      const legacy=p.has('min')
      const f=p.get('field')??(legacy?'':defaults.field)
      const next={field:!f||meta.fields.includes(f)?f:defaults.field,
        minimum:Math.min(17,Math.max(1,Number(p.get('min')||p.get('minimum'))||5)),
        q:(p.get('q')||'').slice(0,120),page:Math.max(1,(Number(p.get('page'))||0)+Number(legacy))}
      setFilter(old=>old && Object.keys(next).every(k=>old[k]===next[k])?old:next)
    }
    if(!meta)return
    route()
    window.addEventListener('hashchange',route)
    return ()=>window.removeEventListener('hashchange',route)
  },[meta])
  useEffect(()=>{
    const request=pages?indexes.summary():read('/summary')
    request.then(setMeta).catch(()=>setMeta(null))
  },[])
  useEffect(()=>{
    if(!meta || !filter)return
    let stale=false
    async function load(){
      const result=await search(filter,!q)
      if(stale)return
      const rows=await Promise.all(result.rows.map(async r=>({...r,...await company(r.company_number)})))
      if(!stale)setBatch({total:result.total,rows,filter,seed})
    }
    load().catch(()=>{if(!stale){track('error');setBatch(null)}})
    return ()=>{stale=true}
  },[filter,seed,meta])
  const go=extra=>{location.hash=new URLSearchParams({...filter,...extra}).toString()}
  const open=id=>go({id})
  function change(extra){
    track('filter',extra.field??field,Number(extra.minimum??minimum))
    go({...extra,page:1})
  }
  return <>
    <header>
      <a className="brand" href="./">UK company accounts</a>
      <nav><a onClick={()=>track('download')} href={repo+'/releases/download/v1.0/uk-company-panel-v1.0.zip'}>Download v1.0</a></nav>
    </header>
    <main>
      <p className="intro">
        I've cleaned and standardised public accounts for 4.3 million UK companies, using filings from Companies House and the Internet Archive.
        Most figures were already machine-readable. I used Claude to help develop and check the extraction rules.
        The full dataset is available to download.
      </p>
      <Search open={open} ready={!!meta}/>
      <div className="toolbar">
        <h1>{sentence(q) || 'Companies'} {batch && <small>{fmt(batch.total)}</small>}</h1>
        <div className="controls" style={{visibility:meta?"visible":"hidden"}}>
          <select aria-label="Required measure" value={field} onChange={e=>change({field:e.target.value})}>
            <option value="">Any measure</option>
            {[...(meta?.fields||[])].sort().map(f=><option key={f} value={f}>{label(f)}</option>)}
          </select>
          <select aria-label="Minimum years" value={minimum} onChange={e=>change({minimum:e.target.value})}>
            {Array.from({length:17},(_,i)=><option key={i} value={i+1}>{i+1}+ {i?'years':'year'}</option>)}
          </select>
          {q?<a href="./">Reset</a>:<button onClick={()=>{track('shuffle',field,minimum);shuffle(seed+1)}}>Shuffle</button>}
        </div>
      </div>
      {meta===null || batch===null ? <p role="alert">Could not load accounts. <a href="./">Retry</a></p> :
        !batch ? <Loading/> : !batch.total ? <p>No matches. Try fewer years.</p> :
        <table className="companies" aria-busy={busy}>
          <thead><tr><th>Company</th><th>Registered town</th><th>Years</th><th>Period end</th><th>{measure==='employees'?'Net assets':'Employees'}</th><th>{label(measure)}</th><th>History</th></tr></thead>
          <tbody key={JSON.stringify([batch.filter,batch.seed])}>{batch.rows.map((r,i)=>{
            const latest=r.periods.find(p=>p[measure]!=null)||r.periods[0]
            const other=measure==='employees'?'net_assets':'employees'
            return <tr key={r.company_number} style={{'--delay':Math.min(i,6)*12+'ms'}} onClick={()=>open(r.company_number)}>
              <td><button title={r.name} onClick={e=>{e.stopPropagation();open(r.company_number)}}>{sentence(r.name)||r.company_number}</button><small>{r.company_number}</small></td>
              <td>{sentence(r.town)||'—'}</td><td>{r.matches}</td><td>{latest.period_end}</td>
              <td>{money(latest[other],other)}</td><td>{money(latest[measure],measure)}</td>
              <td><Trend rows={r.periods} field={measure}/></td>
            </tr>
          })}</tbody>
        </table>}
      {q && batch && <div className="row">{page>1 && <button onClick={()=>go({page:page-1})}>Previous</button>}{page*25<batch.total && <button onClick={()=>go({page:page+1})}>Next</button>}</div>}
      {id && meta && <Detail key={id} {...{id,field,meta}} close={()=>go({})}/>}
      {available && <p className="note privacy">
        {off ? 'Usage analytics are off in this browser.' : <>To improve the explorer, we count visits and actions by device type and referral category. We exclude search terms and company IDs. Google Cloud request logs may include IP addresses and company numbers in shared chart links. <button className="metric" onClick={()=>{optOut();setOff(true)}}>Turn off analytics</button></>}
      </p>}
    </main>
  </>
}
