import {useState, type FormEvent, type ReactNode} from 'react';
import {useLocale} from './locale';
import {useQuery} from '@tanstack/react-query';
import {formatCount, getDetails, type Count, type MonthRange} from './api';

const governors=['Jerusalem','Tulkarm','Hebron','Jenin','Nablus','Bethlehem','Ramallah','Jericho','Tubas','Salfit','Qalqiliya'];
const camps=['Jenin Camp','Nur Shams Camp','Tulkarm Camp'];
const interpolate=(template:string,values:Record<string,string|number>)=>template.replace(/\{(\w+)\}/g,(_,key:string)=>String(values[key]??''));
const num=(v:Count|undefined)=>v==null?null:Number.isFinite(Number(v))?Number(v):null;
const pct=(v:Count|undefined)=>num(v)===null?'—':`${(Number(v)*100).toFixed(2)}%`;
function Panel({id,title,subtitle,children}:{id:string;title:string;subtitle:string;children:ReactNode}){
 const {t,lang}=useLocale();
  return <section className="panel advanced-panel" id={id}><header className="section-title"><h2>{t(title)}</h2><p>{t(subtitle)}</p></header>{children}</section>;
}
function Wait({pending,error,retry}:{pending:boolean;error:Error|null;retry:()=>void}){
 const {t,lang}=useLocale();
  if(error)return <div className="notice error" role="alert"><p>{lang==='ar'?t('Analytics request failed. Check the connection and filters.'):error.message}</p><button className="secondary" onClick={retry}>{t("Try again")}</button></div>;
  return pending?<p className="empty" role="status">{t("Loading analytical data…")}</p>:null;
}
function Stats({items}:{items:{label:string;value:ReactNode}[]}){
 const {t,lang}=useLocale();
  return <div className="mini-stats">{items.map(x=><div key={t(x.label)}><span>{t(x.label)}</span><strong>{x.value}</strong></div>)}</div>;
}
function Table({headers,rows}:{headers:string[];rows:ReactNode[][]}){
 const {t,lang}=useLocale();
  const pageSize=10;
  const [page,setPage]=useState(0);
  const pageCount=Math.max(1,Math.ceil(rows.length/pageSize));
  const current=Math.min(page,pageCount-1);
  const start=current*pageSize;
  return <div className="paginated-table"><div className="table-wrap"><table><thead><tr>{headers.map(h=><th key={h} scope="col">{t(h)}</th>)}</tr></thead><tbody>{rows.slice(start,start+pageSize).map((r,i)=><tr key={start+i}>{r.map((v,j)=>j===0?<th scope="row" key={j}>{v}</th>:<td key={j}>{v}</td>)}</tr>)}</tbody></table></div>{rows.length>pageSize&&<div className="table-pagination" aria-label={t('Table pagination')}><span aria-live="polite">{interpolate(t('Showing {start}–{end} of {total}'),{start:start+1,end:Math.min(start+pageSize,rows.length),total:rows.length})}</span><div><button type="button" className="secondary" disabled={current===0} onClick={()=>setPage(current-1)}>{t("Previous")}</button><span>{interpolate(t('Page {page} of {total}'),{page:current+1,total:pageCount})}</span><button type="button" className="secondary" disabled={current===pageCount-1} onClick={()=>setPage(current+1)}>{t("Next")}</button></div></div>}</div>;
}
// Plot dates on a real UTC time axis. Only observed, adjacent periods are joined.
function TimelineChart({points,daily,label}:{points:{date:string;value:number|null}[];daily:boolean;label:string}){
 const {t,lang}=useLocale();
  const observed=points.filter((p):p is {date:string;value:number}=>p.value!==null).map(p=>({...p,t:Date.parse(p.date.length===7?p.date+'-01T00:00:00Z':p.date+'T00:00:00Z')})).filter(p=>Number.isFinite(p.t));
  if(!observed.length)return <p className="empty">{t("No observed values in this range.")}</p>;
  const min=observed[0].t,max=observed[observed.length-1].t;
  const ymax=Math.max(1,...observed.map(p=>p.value));
  const x=(t:number)=>66+(max===min?0.5:(t-min)/(max-min))*660;
  const y=(n:number)=>212-(n/ymax)*184;
  const next=(t:number)=>{const d=new Date(t);if(daily)d.setUTCDate(d.getUTCDate()+1);else d.setUTCMonth(d.getUTCMonth()+1);return d.getTime();};
  const tickDates=[...new Set([0,.25,.5,.75,1].map(f=>Math.round(min+(max-min)*f)))];
  return <div className="timeline-chart"><svg style={{direction:"ltr"}} viewBox="0 0 760 254" role="img" aria-label={interpolate(t('{label} over time; missing periods are gaps'),{label:t(label)})}>
    {[0,.25,.5,.75,1].map(f=><g key={f}><line x1="66" x2="726" y1={y(ymax*f)} y2={y(ymax*f)} className="gridline"/><text x="58" y={y(ymax*f)+4} textAnchor="end">{Math.round(ymax*f).toLocaleString('en-US')}</text></g>)}
    {tickDates.map((t,i)=><text key={t} x={x(t)} y="239" textAnchor={i===0?'start':i===tickDates.length-1?'end':'middle'}>{new Date(t).toISOString().slice(0,daily?10:7)}</text>)}
    {observed.slice(1).map((p,i)=>next(observed[i].t)===p.t?<line key={p.date} x1={x(observed[i].t)} y1={y(observed[i].value)} x2={x(p.t)} y2={y(p.value)} className="series-line"/>:null)}
    {observed.map(p=><circle key={p.date} cx={x(p.t)} cy={y(p.value)} r={daily?3:4} className="series-point"><title>{p.date}: {formatCount(p.value)}</title></circle>)}
  </svg><p className="chart-note">{t("Observed periods only. Missing dates are not zero. Hover over a point for its value, or expand the data table.")}</p></div>;
}
type TimelineRow={month?:string;window_start?:string;governorate?:string;camp_name?:string;[key:string]:Count|undefined};
const demolitionMetrics=[['incident_records','Demolition records'],['total_structures','Structures affected'],['total_displaced','Recorded displacement']];
const protectionMetrics=[['protection_records','Protection records'],['destruction_reports','Destruction reports'],['damage_reports','Damage reports']];
function TimelineSummary({points}:{points:{date:string;value:number|null}[]}){
 const {t,lang}=useLocale();
 const observed=points.filter((p):p is {date:string;value:number}=>p.value!==null);
 if(!observed.length)return null;
 const peak=observed.reduce((a,b)=>b.value>a.value?b:a);
 return <div className="timeline-summary"><div><span>{t("Observed periods in chart")}</span><strong>{formatCount(observed.length)}</strong></div><div><span>{t("Highest observed value")}</span><strong>{formatCount(peak.value)}</strong><small>{peak.date}</small></div><div><span>{t("Latest observed value")}</span><strong>{formatCount(observed[observed.length-1].value)}</strong><small>{observed[observed.length-1].date}</small></div></div>;
}
function Timeline({protection=false}:{protection?:boolean}){
 const {t,lang}=useLocale();
  const locations=protection?camps:governors;
  const metrics=protection?protectionMetrics:demolitionMetrics;
  const [daily,setDaily]=useState(false);
  const [location,setLocation]=useState(protection?'Jenin Camp':'Jenin');
  const [metric,setMetric]=useState(protection?'protection_records':'total_displaced');
  const [draft,setDraft]=useState<MonthRange>({from:'',to:''});
  const [range,setRange]=useState<MonthRange>({from:'',to:''});
  const [error,setError]=useState('');
  const path=`${protection?'protection':'demolitions'}/${daily?'daily':'monthly'}`;
  const params={...range,[protection?'camp_name':'governorate']:location,limit:'1000'};
  const q=useQuery({queryKey:[path,params],queryFn:({signal})=>getDetails<TimelineRow[]>(path,params,signal)});
  const field=protection&&daily&&metric!=='protection_records'?`total_${metric}`:metric;
  const label=metrics.find(m=>m[0]===metric)?.[1]??metric;
  function apply(e:FormEvent){e.preventDefault();if(draft.from&&draft.to&&(daily?draft.from>=draft.to:draft.from>draft.to)){setError(daily?'End day must follow start day.':'End month must not precede start month.');return;}setError('');setRange({...draft});}
  function reset(){setDraft({from:'',to:''});setRange({from:'',to:''});setError('');}
  return <Panel id={protection?'protection-timeline':'demolition-timeline'} title={protection?'Protection timeline':'Demolition & displacement timeline'} subtitle={protection?'Camp-level report indicators · separate source':'Governorate-level demolition data · not camp counts'}>
    <form className="detail-controls" onSubmit={apply}><label>{t("Granularity")}<select aria-label={t("Granularity")} value={daily?'daily':'monthly'} onChange={e=>{setDaily(e.target.value==='daily');reset();}}><option value="monthly">{t("Monthly")}</option><option value="daily">{t("Daily (UTC)")}</option></select></label><label>{t(protection?'Camp':'Governorate')}<select aria-label={t(protection?'Camp':'Governorate')} value={location} onChange={e=>setLocation(e.target.value)}>{locations.map(x=><option key={x} value={x}>{t(x)}</option>)}</select></label><label>{t("Measure")}<select aria-label={t("Measure")} value={metric} onChange={e=>setMetric(e.target.value)}>{metrics.map(([k,v])=><option key={k} value={k}>{t(v)}</option>)}</select></label><label>{t("From")}<input type={daily?'date':'month'} value={draft.from} onChange={e=>setDraft({...draft,from:e.target.value})}/></label><label>{t(daily?'To (exclusive)':'To (inclusive)')}<input type={daily?'date':'month'} value={draft.to} onChange={e=>setDraft({...draft,to:e.target.value})}/></label><button className="primary">{t("Apply dates")}</button><button type="button" className="secondary" onClick={reset}>{t("Reset dates")}</button>{error&&<p className="filter-error" role="alert">{t(error)}</p>}</form>
    <Wait pending={q.isPending} error={q.error} retry={()=>void q.refetch()}/>{q.data&& !q.isError&&<><p className="chart-note">{interpolate(t('{location} · {from} to {to} · {count} of {total} rows'),{location:t(location),from:range.from||t('Earliest'),to:range.to||t('Latest'),count:q.data.data.length,total:q.data.meta.total??q.data.data.length})}{(q.data.meta.total??0)>1000?t(' (first 1,000; narrow the range for a complete chart)'):''}</p><TimelineSummary points={q.data.data.map(r=>({date:daily?r.window_start!.slice(0,10):r.month!,value:num(r[field])}))}/><TimelineChart daily={daily} label={label} points={q.data.data.map(r=>({date:daily?r.window_start!.slice(0,10):r.month!,value:num(r[field])}))}/><details><summary>{interpolate(t('View underlying data ({count} rows)'),{count:q.data.data.length})}</summary><Table key={JSON.stringify([path,params])} headers={['Period',...metrics.map(m=>m[1])]} rows={q.data.data.map(r=>[daily?r.window_start?.slice(0,10):r.month,...metrics.map(([k])=>formatCount(r[protection&&daily&&k!=='protection_records'?`total_${k}`:k]))])}/></details></>}
  </Panel>;
}
type ContextRow={month:string;governorate:string;has_demolition_data:boolean;has_protection_data:boolean;total_displaced:Count;protection_records:Count;damage_reports:Count};
function CoverageDistribution({rows}:{rows:ContextRow[]}){
 const {t,lang}=useLocale();
  if(!rows.length)return null;
  const groups=[{label:'Both sources',count:rows.filter(r=>r.has_demolition_data&&r.has_protection_data).length,kind:'both'},{label:'Demolition only',count:rows.filter(r=>r.has_demolition_data&&!r.has_protection_data).length,kind:'demolition'},{label:'Protection only',count:rows.filter(r=>!r.has_demolition_data&&r.has_protection_data).length,kind:'protection'}];
  return <div className="coverage-distribution"><h3>{t("Distribution of displayed regional rows")}</h3><div className="coverage-strip" aria-hidden="true">{groups.map(g=><div key={g.kind} className={g.kind} style={{width:`${g.count/rows.length*100}%`}}/>)}</div><div className="coverage-legend">{groups.map(g=><div key={g.kind}><span><i className={g.kind}/>{t(g.label)}</span><strong>{(100*g.count/rows.length).toFixed(1)}%</strong></div>)}</div></div>;
}
function CoverageHeatmap({rows,location}:{rows:ContextRow[];location:string}){
 const {t,lang}=useLocale();
  if(!rows.length)return null;
  // Show every calendar month between first and last returned period; absence is not zero.
  const dates=rows.map(r=>r.month).filter(m=>/^\d{4}-(0[1-9]|1[0-2])$/.test(m)).sort();
  if(!dates.length)return null;
  const serial=(m:string)=>Number(m.slice(0,4))*12+Number(m.slice(5,7))-1;
  const first=serial(dates[0]),last=serial(dates[dates.length-1]);
  if(last-first>240)return <p className="chart-note">{t("Narrow the month range to view the coverage matrix.")}</p>;
  const months=Array.from({length:last-first+1},(_,i)=>{const n=first+i;return `${Math.floor(n/12)}-${String(n%12+1).padStart(2,'0')}`;});
  const places=location?[location]:['Jenin','Tulkarm'];
  const lookup=new Map(rows.map(r=>[`${r.governorate}|${r.month}`,r]));
  const kind=(r:ContextRow|undefined)=>!r?'missing':r.has_demolition_data&&r.has_protection_data?'both':r.has_demolition_data?'demolition':r.has_protection_data?'protection':'missing';
  const labels={both:'Both sources',demolition:'Demolition only',protection:'Protection only',missing:'No returned coverage row'};
  return <div className="coverage-heatmap"><h3>{t("Monthly coverage matrix")}</h3><p className="chart-note">{t("Calendar months between first and last returned row. Scroll horizontally to inspect each month. Missing rows do not establish zero incidents.")}</p><div className="table-wrap"><table><thead><tr><th scope="col">{t("Governorate")}</th>{months.map(m=><th scope="col" key={m}>{m}</th>)}</tr></thead><tbody>{places.map(place=><tr key={place}><th scope="row">{t(place)}</th>{months.map(m=>{const k=kind(lookup.get(`${place}|${m}`));return <td key={m}><span className={`coverage-cell ${k}`} title={`${t(place)} · ${m}: ${t(labels[k])}`} aria-label={`${t(place)} ${m}: ${t(labels[k])}`} role="img"/></td>;})}</tr>)}</tbody></table></div><div className="heatmap-legend">{Object.entries(labels).map(([k,label])=><span key={k}><i className={`coverage-cell ${k}`}/>{t(label)}</span>)}</div></div>;
}
function downloadCoverage(rows:ContextRow[]){
  const fields=['month','governorate','has_demolition_data','has_protection_data','total_displaced','protection_records','damage_reports'] as const;
  const cell=(v:unknown)=>{if(v==null)return '';let text=String(v);if(typeof v==='string'&&/^[=+@\-\t\r\n]/.test(text)&&!/^[-+]?\d+(\.\d+)?$/.test(text))text="'"+text;return '"'+text.replaceAll('"','""')+'"';};
  const csv=[fields.join(','),...rows.map(r=>fields.map(k=>cell(r[k])).join(','))].join('\r\n');
  const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='maawa-regional-coverage.csv';document.body.append(a);a.click();a.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function Context({range}:{range:MonthRange}){
 const {t,lang}=useLocale();
  const [location,setLocation]=useState('');const params={...range,governorate:location,limit:'1000'};
  const q=useQuery({queryKey:['context',params],queryFn:({signal})=>getDetails<ContextRow[]>('context',params,signal)});
  const rows=q.data?.data??[];
  return <Panel id="context" title="Regional source coverage" subtitle="Same governorate and month, not matched incidents · uses overview month filters"><div className="detail-controls"><label>{t("Governorate")}<select aria-label={t("Governorate")} value={location} onChange={e=>setLocation(e.target.value)}><option value="">{t("Jenin and Tulkarm")}</option><option value="Jenin">{t("Jenin")}</option><option value="Tulkarm">{t("Tulkarm")}</option></select></label></div><Wait pending={q.isPending} error={q.error} retry={()=>void q.refetch()}/>{q.data&&!q.isError&&<><Stats items={[{label:'Both sources',value:rows.filter(r=>r.has_demolition_data&&r.has_protection_data).length},{label:'Demolition only',value:rows.filter(r=>r.has_demolition_data&&!r.has_protection_data).length},{label:'Protection only',value:rows.filter(r=>!r.has_demolition_data&&r.has_protection_data).length}]}/><p className="chart-note">{interpolate(t('Coverage counts for {count} displayed rows of {total}. A dash means unavailable. Never sum the two sources.'),{count:rows.length,total:q.data.meta.total??rows.length})}</p><CoverageDistribution rows={rows}/><CoverageHeatmap rows={rows} location={location}/>{rows.length>0&&<div className="export-row"><button type="button" className="secondary" onClick={()=>downloadCoverage(rows)}>{t("Export coverage CSV")}</button><span>{interpolate(t('All {count} returned rows, not just the current table page. Missing values are blank.'),{count:rows.length})}</span></div>}{rows.length?<details><summary>{interpolate(t('View regional context ({count} rows)'),{count:rows.length})}</summary><Table key={JSON.stringify(params)} headers={['Month','Governorate','Displacement','Protection records','Damage reports','Coverage']} rows={rows.map(r=>[r.month,t(r.governorate),formatCount(r.total_displaced),formatCount(r.protection_records),formatCount(r.damage_reports),t(r.has_demolition_data&&r.has_protection_data?'Both':r.has_demolition_data?'Demolition':'Protection')])}/></details>:<p className="empty">{t("No matching regional rows.")}</p>}</>}</Panel>;
}
type Metrics=Record<string,Count>;
type Candidate={incident_id:string;report_id:string;governorate:string;event_date:string;report_date:string;report_number:string;source_url:string;jaccard_similarity:number;publication_lag_days:Count;review_status:string};
type MinHash={candidates:Candidate[];metrics:Metrics|null;stability:Metrics|null;publication_lags:{nonnegative:number;negative:number}};
function sourceLink(url:string){try{const u=new URL(url);return u.protocol==='https:'||u.protocol==='http:'?u.href:null;}catch{return null;}}
function MinHashPanel(){
 const {t,lang}=useLocale();
  const [location,setLocation]=useState('');const [lag,setLag]=useState('');const params={governorate:location,date_plausible:lag,limit:'1000'};
  const q=useQuery({queryKey:['minhash',params],queryFn:({signal})=>getDetails<MinHash>('algorithms/minhash',params,signal)});
  const d=q.data?.data;const m=d?.metrics;
  return <Panel id="minhash" title="MinHash LSH · textual candidates" subtitle="Frozen algorithm evaluation · independent of dashboard date filters"><Wait pending={q.isPending} error={q.error} retry={()=>void q.refetch()}/>{d&&!q.isError&&<><Stats items={[{label:'Possible pairs',value:formatCount(m?.possible_pairs)},{label:'Retrieved pairs',value:formatCount(m?.retrieved_pairs)},{label:'Threshold precision',value:pct(m?.precision)},{label:'Threshold recall',value:pct(m?.recall)},{label:'Candidate reduction',value:pct(m?.candidate_reduction_fraction)},{label:'Hash tables',value:formatCount(m?.hash_tables)}]}/><p className="chart-note">{interpolate(t('Precision and recall compare retrieval against exact Jaccard threshold ({threshold}), not verified incident links. All candidates require review. Global publication lags: {positive} nonnegative, {negative} negative.'),{threshold:formatCount(m?.similarity_threshold),positive:d.publication_lags.nonnegative,negative:d.publication_lags.negative})}</p><div className="detail-controls"><label>{t("Governorate")}<select aria-label={t("Governorate")} value={location} onChange={e=>setLocation(e.target.value)}><option value="">{t("All")}</option>{governors.map(x=><option key={x} value={x}>{t(x)}</option>)}</select></label><label>{t("Publication lag")}<select aria-label={t("Publication lag")} value={lag} onChange={e=>setLag(e.target.value)}><option value="">{t("All")}</option><option value="true">{t("Nonnegative")}</option><option value="false">{t("Negative")}</option></select></label></div><p className="chart-note">{interpolate(t('{count} of {total} candidates · metrics above are unfiltered'),{count:d.candidates.length,total:q.data?.meta.total??d.candidates.length})}</p>{d.candidates.length?<Table key={JSON.stringify(params)} headers={['Governorate','Event date','Report date','Similarity','Lag (days)','Review','Source']} rows={d.candidates.map(c=>{const link=sourceLink(c.source_url);return [t(c.governorate),c.event_date,c.report_date,pct(c.jaccard_similarity),formatCount(c.publication_lag_days),t(c.review_status),link?<a className="source-link" href={link} target="_blank" rel="noreferrer">{t('Report')} {c.report_number}</a>:c.report_number];})}/>:<p className="empty">{t("No candidates for these filters.")}</p>}</>}</Panel>;
}
type CMS={frequencies:{token:string;exact_count:Count;estimated_count:Count;absolute_error:Count}[];metrics:Metrics|null};
type HLL={metrics:(Metrics&{scope:string})[];merged:Metrics|null};
function ComparisonBars({rows}:{rows:{label:string;exact:Count;estimate:Count}[]}){
 const {t,lang}=useLocale();
 const max=Math.max(1,...rows.flatMap(r=>[num(r.exact)??0,num(r.estimate)??0]));
 return <div className="compare-bars"><div className="legend"><span><i className="exact-swatch"/> {t("Exact")}</span><span><i className="estimate-swatch"/> {t("Estimated")}</span></div>{rows.map(r=><div className="compare-row" key={r.label}><span>{r.label}</span><div>{([['exact',r.exact],['estimate',r.estimate]] as const).map(([k,v])=><div className="compare-track" key={k}><div className={`compare-fill ${k}`} style={{width:`${(num(v)??0)/max*100}%`}}/><span>{formatCount(v)}</span></div>)}</div></div>)}</div>;
}
function CMSPanel(){
 const {t,lang}=useLocale();const q=useQuery({queryKey:['cms'],queryFn:({signal})=>getDetails<CMS>('algorithms/cms',{},signal)});const d=q.data?.data,m=d?.metrics;return <Panel id="cms" title="Count-Min Sketch" subtitle="Document frequencies · ten selected domain terms · frozen evaluation"><Wait pending={q.isPending} error={q.error} retry={()=>void q.refetch()}/>{d&&!q.isError&&<><Stats items={[{label:'Epsilon',value:m?.epsilon==null?'—':String(m.epsilon)},{label:'Domain mean relative error',value:pct(m?.domain_mean_relative_error)},{label:'All-term mean relative error',value:pct(m?.mean_relative_error)},{label:'Serialized bytes',value:formatCount(m?.cms_serialized_bytes)}]}/><ComparisonBars rows={d.frequencies.map(r=>({label:r.token,exact:r.exact_count,estimate:r.estimated_count}))}/><Table headers={[lang==='ar'?'English token (original)':'Token','Exact','Estimated','Absolute error']} rows={d.frequencies.map(r=>[r.token,formatCount(r.exact_count),formatCount(r.estimated_count),formatCount(r.absolute_error)])}/><p className="chart-note">{t("Counts refer to documents containing terms, not people or incidents. Errors on rare terms can be substantial. Serialized payload is not total memory.")}</p></>}</Panel>;}
function HLLPanel(){
 const {t,lang}=useLocale();const q=useQuery({queryKey:['hll'],queryFn:({signal})=>getDetails<HLL>('algorithms/hll',{},signal)});const d=q.data?.data;return <Panel id="hll" title="HyperLogLog" subtitle="Distinct token cardinality · frozen evaluation"><Wait pending={q.isPending} error={q.error} retry={()=>void q.refetch()}/>{d&&!q.isError&&<><Stats items={[{label:'Combined exact',value:formatCount(d.metrics.find(r=>r.scope==='combined')?.exact_distinct)},{label:'Combined estimate',value:formatCount(d.metrics.find(r=>r.scope==='combined')?.estimated_distinct)},{label:'Merged estimate',value:formatCount(d.merged?.merged_estimate)}]}/><ComparisonBars rows={d.metrics.map(r=>({label:lang==='ar'?t(r.scope):r.scope.replaceAll('_',' '),exact:r.exact_distinct,estimate:r.estimated_distinct}))}/><Table headers={['Scope','Exact','Estimated','Relative error','Serialized bytes']} rows={d.metrics.map(r=>[t(r.scope),formatCount(r.exact_distinct),formatCount(r.estimated_distinct),pct(r.relative_error),formatCount(r.hll_serialized_bytes)])}/><p className="chart-note">{t("Unique tokens, not unique people. Zero observed error in one dataset does not guarantee exactness.")}</p></>}</Panel>;}
// Keep each analysis mounted to retain its local filters when navigating.
export default function Advanced({range,active}:{range:MonthRange;active:string}){
  const views = ['demolition-timeline','protection-timeline','context','minhash','cms','hll'];
  return <div className="advanced" hidden={!views.includes(active)}>
    <div hidden={active!=='demolition-timeline'}><Timeline/></div>
    <div hidden={active!=='protection-timeline'}><Timeline protection/></div>
    <div hidden={active!=='context'}><Context range={range}/></div>
    <div hidden={active!=='minhash'}><MinHashPanel/></div>
    <div hidden={active!=='cms'}><CMSPanel/></div>
    <div hidden={active!=='hll'}><HLLPanel/></div>
  </div>;
}
