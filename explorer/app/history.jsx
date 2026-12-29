'use client'

import {label,sentence} from './display'
import {track} from './analytics'
import Trend from './trend'
import {useState} from 'react'

const fmt = v => v == null ? '—' : v.toLocaleString('en-GB',{maximumFractionDigits:2})

export default function History({id,field,meta,result,pages}) {
  const rows = result.periods
  const fields = meta.fields.filter(f => rows.some(r => r[f]!=null))
  const [selected,set] = useState(fields.includes(field) ? field : fields[0])
  const annual = new Set(rows.filter(r=>r[selected]!=null).map(r=>r.period_end.slice(0,4)))
  function choose(f){set(f);track('chart',f)}
  function download() {
    track('csv')
    const columns = ['company_number','period_end','own_filing_held',...meta.fields]
    const csv = [columns,...rows.map(row=>columns.map(c=>row[c]))].map(r=>r.join(',')).join('\r\n')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([csv],{type:'text/csv'}))
    a.download = id+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
  return <section id="view">
    <div className="label">{id} · {sentence(result.town)}</div>
    <h2 title={result.name}>{sentence(result.name) || id}</h2>
    <div className="actions">
      <a href={'https://find-and-update.company-information.service.gov.uk/company/'+id+'/filing-history'}>Companies House</a>
      {!pages && <a href={'/api/company/'+id+'/sources'}>Source records</a>}
      <button onClick={download}>Download CSV</button>
    </div>
    {fields.length>0 && <div className="box">
      <div className="row"><h3>{annual.size} years with data</h3>
        <select aria-label="Chart measure" value={selected} onChange={e=>choose(e.target.value)}>
          {fields.map(f=><option key={f} value={f}>{label(f)}</option>)}
        </select></div>
      <Trend key={selected} rows={rows} field={selected} detail/>
      <small>{meta.definitions[selected]}</small>
    </div>}
    <p className="note">Pounds except employee counts. A dash means unavailable. * Comparative period only.</p>
    <div className="scroll"><table><thead><tr><th>Period ending</th>
      {rows.map(r=><th key={r.period_end}>{r.period_end}{!r.own_filing_held && '*'}</th>)}</tr></thead>
      <tbody>{fields.map(f=><tr key={f} className={f===selected?'selected':''}>
        <td><button className="metric" onClick={()=>choose(f)}>{label(f)}</button></td>
        {rows.map(r=><td key={r.period_end}>{fmt(r[f])}</td>)}
      </tr>)}</tbody></table></div>
  </section>
}
