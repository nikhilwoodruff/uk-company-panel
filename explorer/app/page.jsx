'use client'

import {useEffect, useState} from 'react'
import History from './history'
import * as indexes from './indexes'

const pages = process.env.NEXT_PUBLIC_PAGES === 'true'
const repo = 'https://github.com/nikhilwoodruff/uk-company-panel'
const fmt = n => n.toLocaleString('en-GB')

async function read(path) {
  const response = await fetch('/api'+path)
  if (response.status === 404) return null
  if (!response.ok) throw new Error('Could not read the company panel')
  return response.json()
}

async function load() {
  const params = Object.fromEntries(new URLSearchParams(location.hash.slice(1) || location.search))
  if (params.min) {
    params.minimum = params.min
    params.page = Number(params.page || 0) + 1
  }
  const meta = pages ? await indexes.summary() : await read('/summary')
  const field = meta.fields.includes(params.field) ? params.field : ''
  const minimum = Math.min(17, Math.max(1, parseInt(params.minimum) || 1))
  const page = Math.min(200000, Math.max(1, parseInt(params.page) || 1))
  const raw = String(params.q || '').trim().slice(0,120)
  const q = /^\d{5,7}$/.test(raw) ? raw.padStart(8,'0') : raw
  const id = /^[A-Z0-9]{8}$/.test(params.id) ? params.id : ''
  const url = extra => '#' + new URLSearchParams({q,field,minimum,page,...extra})
  let result
  if (id) result = pages ? await indexes.company(id) : await read('/company/'+id)
  else result = pages ? await indexes.search(q,page,minimum,field) : await read('/search?'+url({}).slice(1))
  return {id,q,field,page,minimum,url,meta,result}
}

export default function Explorer() {
  const [view,setView] = useState(null)
  useEffect(()=>{
    let revision = 0
    async function refresh() {
      const current = ++revision
      setView(null)
      try {
        const data = await load()
        if(current===revision) setView(data)
      } catch {
        if(current===revision) setView({error:true})
      }
    }
    refresh()
    window.addEventListener('hashchange',refresh)
    return ()=>{ revision++; window.removeEventListener('hashchange',refresh) }
  },[])
  if(!view) return <main role="status">Loading company accounts…</main>
  if(view.error) return <main role="alert">Could not load company accounts. <a href="./">Try again</a></main>
  const {id,q,field,page,minimum,url,meta,result} = view
  function submit(event) {
    event.preventDefault()
    location.hash = new URLSearchParams(new FormData(event.currentTarget)).toString()
  }
  return <>
    <header><a className="brand" href="./">UK Company Panel</a>
      <nav><a href={repo+'/blob/main/METHOD.md'}>Method</a>{!pages && <a href="/api/summary">API</a>}
        <a className="button" href={repo+'/releases/download/v1.0/uk-company-panel-v1.0.zip'}>Download v1.0 ↓</a>
      </nav>
    </header>
    <main>
      {!id && <><div className="label">UK ACCOUNTS · V1.0 PRERELEASE</div>
        <h1>Explore company accounts</h1>
        <p>{fmt(meta.companies)} companies · {fmt(meta.periods)} reporting periods · {meta.fields.length} measures</p></>}
      <form onSubmit={submit} role="search" key={url({})}>
        <input name="q" type="search" maxLength={120} aria-label="Company name or number" placeholder="Name prefix or company number" defaultValue={q}/>
        <select name="field" id="measure" aria-label="Required measure" defaultValue={field}>
          <option value="">Any measure</option>
          {[...meta.fields].sort().map(f=><option key={f} value={f}>{f.replaceAll('_',' ')}</option>)}
        </select>
        <select name="minimum" id="years" aria-label="Minimum years" defaultValue={minimum}>
          {Array.from({length:17},(_,i)=><option key={i} value={i+1}>{i+1}+ years</option>)}
        </select>
        <button>Search</button>
      </form>
      <p className="note">{meta.definitions[field] || 'Years count distinct period-end years. A zero counts and a missing value does not.'}</p>
      {id ? <>
        <a href={url({})}>← Back to results</a>
        {result ? <History {...{id,field,meta,result,pages}}/> : <p>Company unavailable.</p>}
      </> : <>
        <div className="row"><h3>{fmt(result.total)} matching companies</h3><small>{pages && q ? 'Name or number search' : 'Ordered by company number'}</small></div>
        {result.rows.map(row=><a key={row.company_number} className="result" href={url({id:row.company_number})}>
          <span className="id">{row.company_number}</span><b>{row.name || 'Name unavailable'}</b>
          <small>{row.town}</small><span className="years">{row.matches} {row.matches===1?'year':'years'} →</span>
        </a>)}
        <p className="row">
          {page>1 && <a href={url({page:page-1})}>← Previous</a>}
          {result.total>0 && <small>Page {fmt(page)} of {fmt(Math.ceil(result.total/25))}</small>}
          {result.total>page*25 && <a href={url({page:page+1})}>Next 25 →</a>}
          {!result.rows.length && <a href="./">Clear filters</a>}
        </p>
      </>}
    </main>
    <footer>Companies House · 27 December 2026 · Coverage varies by year. The seven added income statement fields draw on 108 of 354 archives.</footer>
  </>
}
