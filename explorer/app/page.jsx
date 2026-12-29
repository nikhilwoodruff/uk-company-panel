import History from './history'

const origin = 'http://127.0.0.1:8087/api'
const repo = 'https://github.com/nikhilwoodruff/uk-company-panel'
const fmt = n => n.toLocaleString('en-GB')
export const dynamic = 'force-dynamic'

async function read(path) {
  const response = await fetch(origin + path, {cache: 'no-store'})
  if (response.status === 404) return null
  if (!response.ok) throw new Error('Could not read the company panel')
  return response.json()
}

export default async function Explorer({searchParams}) {
  const params = await searchParams
  const meta = await read('/summary')
  const field = meta.fields.includes(params.field) ? params.field : ''
  const minimum = Math.min(17, Math.max(1, parseInt(params.minimum) || 1))
  const page = Math.min(200000, Math.max(1, parseInt(params.page) || 1))
  const q = String(params.q || '').trim().slice(0,120)
  const id = /^[A-Z0-9]{8}$/.test(params.id) ? params.id : ''
  const url = extra => '?' + new URLSearchParams({q,field,minimum,page,...extra})
  const result = id ? await read('/company/'+id) : await read('/search'+url({}))
  return <>
    <header><a className="brand" href="/">UK Company Panel</a>
      <nav><a href={repo+'/blob/main/METHOD.md'}>Method</a><a href="/api/summary">API</a>
        <a className="button" href={repo+'/releases/tag/v1.0'}>Download v1.0 ↓</a>
      </nav>
    </header>
    <main>
      {!id && <><div className="label">UK ACCOUNTS · V1.0 PRERELEASE</div>
        <h1>Explore company accounts</h1>
        <p>{fmt(meta.companies)} companies · {fmt(meta.periods)} reporting periods · {meta.fields.length} measures</p></>}
      <form action="/" role="search" key={url({})}>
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
        {result ? <History {...{id,field,meta,result}}/> : <p>Company unavailable.</p>}
      </> : <>
        <div className="row"><h3>{fmt(result.total)} matching companies</h3><small>Ordered by company number</small></div>
        {result.rows.map(row=><a key={row.company_number} className="result" href={url({id:row.company_number})}>
          <span className="id">{row.company_number}</span><b>{row.name || 'Name unavailable'}</b>
          <small>{row.town}</small><span className="years">{row.matches} {row.matches===1?'year':'years'} →</span>
        </a>)}
        <p className="row">
          {page>1 && <a href={url({page:page-1})}>← Previous</a>}
          {result.total>0 && <small>Page {fmt(page)} of {fmt(Math.ceil(result.total/25))}</small>}
          {result.total>page*25 && <a href={url({page:page+1})}>Next 25 →</a>}
          {!result.rows.length && <a href="/">Clear filters</a>}
        </p>
      </>}
    </main>
    <footer>Companies House · 27 December 2026 · Coverage varies by year. The seven added income statement fields draw on 108 of 354 archives.</footer>
  </>
}
