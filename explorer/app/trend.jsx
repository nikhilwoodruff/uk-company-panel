import {useLayoutEffect, useRef, useState} from 'react'
import {bisector, extent} from 'd3-array'
import {format} from 'd3-format'
import {scaleLinear, scaleUtc} from 'd3-scale'
import {line} from 'd3-shape'

const compact = format('.3~s')
const nearest = bisector(d=>d.date).center

export default function Trend({rows,field,detail=false}){
  const ref=useRef(null)
  const [width,resize]=useState(600)
  const [hover,setHover]=useState(null)
  useLayoutEffect(()=>{
    if(!detail || !ref.current)return
    resize(ref.current.clientWidth)
    const observer=new ResizeObserver(([entry])=>resize(entry.contentRect.width))
    observer.observe(ref.current)
    return ()=>observer.disconnect()
  },[detail])

  const data=rows.filter(r=>r[field]!=null).reverse().map(r=>({date:new Date(r.period_end),value:r[field]}))
  if(!data.length)return '—'
  const w=detail?width:144, h=detail?206:36
  const left=detail?72:4, right=w-(detail?12:4), bottom=h-(detail?30:4)
  const x=scaleUtc(extent(data,d=>d.date),[left,right])
  const y=scaleLinear(extent(data,d=>d.value),[bottom,detail?14:4])
  if(detail)y.nice(4)
  const path=line().x(d=>x(d.date)).y(d=>y(d.value))
  const currency=field==='employees'?'':'£'
  const amount=n=>(n<0?'−':'')+currency+Math.abs(n).toLocaleString('en-GB',{maximumFractionDigits:2})
  const describe=d=>d.date.toISOString().slice(0,10)+' · '+amount(d.value)
  const active=data[hover]??data.at(-1)
  const title=data.map(describe).join('\n')
  const ticks=detail?y.ticks(4):y.domain()[0]<0 && y.domain()[1]>0?[0]:[]
  const step=Math.max(1,Math.ceil(data.length*75/(right-left)))
  function move(e){
    const rect=e.currentTarget.getBoundingClientRect()
    setHover(nearest(data,x.invert((e.clientX-rect.left)*w/rect.width)))
  }
  return <div className={detail?'plot':'spark'} ref={ref}>
    {detail && <output>{describe(active)}</output>}
    <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={title}
      onPointerMove={detail?move:undefined} onPointerLeave={()=>setHover(null)}>
      {!detail && <title>{title}</title>}
      {ticks.map(n=><g key={n} transform={`translate(0,${y(n)})`}>
        <line x1={left} x2={right} stroke="var(--line)" strokeDasharray={detail?'':'3 3'}/>
        {detail && <text x={left-10} dy=".35em" textAnchor="end">{n<0?'−':''}{currency}{compact(Math.abs(n))}</text>}
      </g>)}
      {detail && data.map((d,i)=>i%step===0 &&
        <text key={i} x={x(d.date)} y={h-6} textAnchor={i===data.length-1?'end':'middle'}>{d.date.getUTCFullYear()}</text>)}
      <path pathLength="1" d={path(data)} fill="none" stroke="currentColor" strokeWidth={detail?2:1.7} strokeLinejoin="round"/>
      {detail && data.map((d,i)=><circle key={i} cx={x(d.date)} cy={y(d.value)} r="3" fill="currentColor"
        tabIndex={0} aria-label={describe(d)} onFocus={()=>setHover(i)} onBlur={()=>setHover(null)}/>)}
      <circle className="marker" cx={x(active.date)} cy={y(active.value)} r={detail?5:2.6} fill="currentColor"/>
    </svg>
  </div>
}
