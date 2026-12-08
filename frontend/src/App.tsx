import Geography from './Geography';
import Advanced from './Advanced';
import { useState, useEffect, type FormEvent, type ReactNode } from 'react';
import { useQuery, useQueryClient, useIsFetching } from '@tanstack/react-query';
import { getAnalytics, formatCount, type Count, type MonthRange, type Overview, type Governorate, type Camp } from './api';
const sections = [ ['overview','Overview'], ['governorates','Governorates'], ['camps','Camp protection'], ['demolition-timeline','Demolition timeline'], ['protection-timeline','Protection timeline'], ['context','Source coverage'], ['minhash','MinHash LSH'], ['cms','Count-Min Sketch'], ['hll','HyperLogLog'], ['methodology','Methodology'] ] as const;

const navigation = [
  { title: 'Explore', links: sections.slice(0, 3) },
  { title: 'Time & coverage', links: sections.slice(3, 6) },
  { title: 'Algorithm evaluation', links: sections.slice(6, 9) },
  { title: 'Research', links: sections.slice(9) },
];
const pageDetails: Record<string, {title:string; description:string; category:string}> = {
  overview: {title:'Displacement overview', description:'Demolition records and protection indicators from separate humanitarian data sources.', category:'Explore'},
  governorates: {title:'Governorate comparison', description:'Compare recorded displacement across the covered governorates. These are not camp-level totals.', category:'Explore'},
  camps: {title:'Camp protection', description:'Protection report indicators for Jenin, Tulkarm and Nur Shams, kept separate from demolition measures.', category:'Explore'},
  'demolition-timeline': {title:'Demolition timeline', description:'Explore daily or monthly recorded demolition and displacement measures.', category:'Time & coverage'},
  'protection-timeline': {title:'Protection timeline', description:'Explore observed camp protection reports over time.', category:'Time & coverage'},
  context: {title:'Regional source coverage', description:'Compare source availability by month and governorate, without treating co-occurrence as an incident match.', category:'Time & coverage'},
  minhash: {title:'MinHash LSH', description:'Review textual candidates and retrieval evaluation against exact Jaccard similarity.', category:'Algorithm evaluation'},
  cms: {title:'Count-Min Sketch', description:'Inspect approximate document frequencies against exact counts.', category:'Algorithm evaluation'},
  hll: {title:'HyperLogLog', description:'Compare estimated and exact distinct token counts, including the merged sketch.', category:'Algorithm evaluation'},
  methodology: {title:'Methodology', description:'Understand the scope, interpretation and limitations of the historical analytics.', category:'Research'},
};

function selectedSection(){const id=window.location.hash.slice(1);return sections.some(([key])=>key===id)?id:'overview';}
const emptyRange = {from:'',to:''};
function Metric({label,value,caption}: {label:string;value:Count;caption:string}) {
  return <article className="metric"><span className="metric-label">{label}</span><strong>{formatCount(value)}</strong><small>{caption}</small></article>;
}
function Section({id,title,subtitle,children}: {id:string;title:string;subtitle:string;children:ReactNode}) {
  return <section id={id} className="panel"><header className="section-title"><div><h2>{title}</h2><p>{subtitle}</p></div></header>{children}</section>;
}
function GovernorateChart({rows}: {rows:Governorate[]}) {
  const max = Math.max(1,...rows.map(r=>Number(r.total_displaced??0)));
  return <div className="bars" aria-label="Recorded displacement by governorate">{rows.map(r=><div className="bar-row" key={r.governorate}><span>{r.governorate}</span><div className="track" aria-hidden="true"><div className="bar" style={{width:`${Number(r.total_displaced??0)/max*100}%`}}/></div><strong>{formatCount(r.total_displaced)}</strong></div>)}</div>;
}
function CampTable({rows}: {rows:Camp[]}) {
  return <div className="table-wrap"><table><thead><tr><th>Camp</th><th>Records</th><th>Destruction reports</th><th>Damage reports</th></tr></thead><tbody>{rows.map(r=><tr key={r.camp_name}><th scope="row">{r.camp_name}</th><td>{formatCount(r.protection_records)}</td><td>{formatCount(r.destruction_reports)}</td><td>{formatCount(r.damage_reports)}</td></tr>)}</tbody></table></div>;
}

function GovernorateDetail({rows}: {rows:Governorate[]}) {
  const ranked=[...rows].sort((a,b)=>Number(b.total_displaced??-1)-Number(a.total_displaced??-1));
  return <section className="panel research-detail"><header className="section-title"><h2>Governorate records</h2><p>Recorded totals within the selected month range. Source incidents are not cross-source unique events.</p></header><div className="table-wrap"><table><thead><tr><th>Governorate</th><th>Demolition records</th><th>Structures affected</th><th>Recorded displacement</th></tr></thead><tbody>{ranked.map(r=><tr key={r.governorate}><th scope="row">{r.governorate}</th><td>{formatCount(r.incident_records)}</td><td>{formatCount(r.total_structures)}</td><td>{formatCount(r.total_displaced)}</td></tr>)}</tbody></table></div></section>;
}
function CampComparison({rows}: {rows:Camp[]}) {
  const measures=[['protection_records','Protection records'],['damage_reports','Damage reports'],['destruction_reports','Destruction reports']] as const;
  return <section className="panel research-detail"><header className="section-title"><h2>Camp comparison by measure</h2><p>Separate scales for each measure. Report indicators are not building counts.</p></header><div className="camp-comparison">{measures.map(([key,label])=>{const max=Math.max(1,...rows.map(r=>Number(r[key]??0)));return <div key={key} className="camp-measure"><h3>{label}</h3>{rows.map(r=><div className="camp-measure-row" key={r.camp_name}><div><span>{r.camp_name}</span><strong>{formatCount(r[key])}</strong></div><div className="track" aria-hidden="true"><div className="bar" style={{width:`${Number(r[key]??0)/max*100}%`}}/></div></div>)}</div>})}</div></section>;
}
function Methodology(){return <section id="methodology" className="methodology research-method"><div className="method-intro"><h2>How to read Ma’wa</h2><p>Historical replay, not a live humanitarian reporting service. Each measure must be interpreted in the scope of its original source.</p></div><div className="method-grid"><article><span className="eyebrow">01 / Sources</span><h3>Separate evidence streams</h3><p>Demolition records, protection reports, displacement estimates and humanitarian report text serve different analytical purposes. Governorate statistics are not camp-level counts. Protection reports and demolition measures must not be added together.</p></article><article><span className="eyebrow">02 / Processing</span><h3>Historical data pipeline</h3><p>Python cleaning → Apache Kafka replay → Spark SQL and Structured Streaming → MongoDB → REST API and React. Monthly and algorithm outputs require a separate refresh after new streaming data.</p></article><article><span className="eyebrow">03 / Interpretation</span><h3>Coverage is not completeness</h3><p>Missing source coverage is shown as a dash, not a zero. Time-series gaps are preserved. A shared month and governorate do not establish that two sources refer to the same incident.</p></article><article><span className="eyebrow">04 / Evaluation</span><h3>Approximation and uncertainty</h3><p>MinHash candidates need review; threshold precision is not incident-link accuracy. Count-Min Sketch measures document frequencies. HyperLogLog estimates distinct tokens, not people. Exact comparisons describe this frozen evaluation only.</p></article></div><p className="chart-note">An-Najah National University · Big Data Engineering · Historical analytics prototype</p></section>}

export default function App() {
  const queryClient = useQueryClient();
  const [active,setActive]=useState(selectedSection);
  const page = pageDetails[active];
  const summaryPage = ['overview','governorates','camps'].includes(active);
  const showMonthFilter = summaryPage || active==='context';
  useEffect(()=>{window.scrollTo(0,0);},[active]);
  useEffect(()=>{const update=()=>setActive(selectedSection());window.addEventListener('hashchange',update);return ()=>window.removeEventListener('hashchange',update);},[]);
  const [draft,setDraft] = useState<MonthRange>(emptyRange);
  const [range,setRange] = useState<MonthRange>(emptyRange);
  const [filterError,setFilterError] = useState('');
  const overview = useQuery({queryKey:['overview',range],queryFn:({signal})=>getAnalytics<Overview>('overview',range,signal)});
  const governors = useQuery({queryKey:['governorates',range],queryFn:({signal})=>getAnalytics<Governorate[]>('governorates',range,signal)});
  const camps = useQuery({queryKey:['camps',range],queryFn:({signal})=>getAnalytics<Camp[]>('camps',range,signal)});
  const queries = [overview,governors,camps];
  const pending = queries.some(q=>q.isPending);
  const failed = queries.find(q=>q.isError);
  const fetching = useIsFetching() > 0;
  const ready = !pending && !failed && overview.data && governors.data && camps.data;
  function apply(e:FormEvent<HTMLFormElement>) {e.preventDefault(); if(draft.from && draft.to && draft.from>draft.to){setFilterError('Start month must not follow end month.');return;}setFilterError('');setRange({...draft});}
  function reset(){setDraft(emptyRange);setRange(emptyRange);setFilterError('');}
  function refresh(){void queryClient.invalidateQueries();}
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark" aria-hidden="true"><svg viewBox="0 0 40 40" fill="none"><path d="M6 20 20 7 34 20v14H6V20Z" stroke="currentColor" strokeWidth="2.4" strokeLinejoin="round"/><path d="M14 34V24h12v10M12 19h16" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"/></svg></div><div><b>Ma’wa <span lang="ar">مأوى</span></b><small>DISPLACEMENT ANALYTICS</small></div></div>
        <nav aria-label="Dashboard sections">
          {navigation.map(group=><div className="nav-group" key={group.title}>
            <div className="nav-label">{group.title}</div>
            {group.links.map(([id,label])=><a key={id} href={`#${id}`} aria-current={active===id?'location':undefined} onClick={()=>setActive(id)}>{label}</a>)}
          </div>)}
        </nav>
        <div className="side-footer"><small>RESEARCH PROJECT</small><p>An-Najah National University<br/>Big Data Engineering</p></div>
      </aside>
      <main id="workspace">
        <div className="topbar"><span>Research workspace / {page.category} / {sections.find(([id])=>id===active)?.[1]}</span><button className="secondary" onClick={refresh} disabled={fetching}>{fetching?'Refreshing…':'Refresh data'}</button></div>
        <header className="hero"><div><span className="eyebrow">WEST BANK · HISTORICAL DATA</span><h1>{page.title}</h1><p>{page.description}</p></div><span className="snapshot"><i/> Historical snapshot</span></header>
        {showMonthFilter&&<form className="filter" onSubmit={apply}><label>From month<input type="month" value={draft.from} onChange={e=>setDraft({...draft,from:e.target.value})}/></label><label>To month<input type="month" value={draft.to} onChange={e=>setDraft({...draft,to:e.target.value})}/></label><button type="submit" className="primary">Apply filters</button><button type="button" className="secondary" onClick={reset}>Reset</button><span className="range-label">{range.from||range.to?`${range.from||'Earliest'} — ${range.to||'Latest'}`:'All available months'}</span>{filterError&&<p className="filter-error" role="alert">{filterError}</p>}</form>}
        {summaryPage&&<>
          {pending && !failed && <div className="notice" role="status">Loading analytical data…</div>}{failed && <div className="notice error" role="alert"><h2>Unable to load dashboard</h2><p>{failed.error?.message}</p><button className="secondary" onClick={refresh}>Try again</button></div>}
          {ready&&<>
            {active==='overview'&&<><div className="source-heading"><h2>Demolition & displacement</h2><span>All covered governorates · {overview.data.data.demolitions.source_rows} monthly rows</span></div><div className="metrics"><Metric label="Demolition records" value={overview.data.data.demolitions.incident_records} caption="Recorded source incidents"/><Metric label="Structures affected" value={overview.data.data.demolitions.total_structures} caption="Recorded demolition structures"/><Metric label="Recorded displacement" value={overview.data.data.demolitions.total_displaced} caption="Not deduplicated people"/></div><div className="source-heading"><h2>Camp protection</h2><span>Three target camps · {overview.data.data.protection.source_rows} monthly rows</span></div><div className="metrics protection"><Metric label="Protection records" value={overview.data.data.protection.protection_records} caption="Target camps only"/><Metric label="Destruction reports" value={overview.data.data.protection.destruction_reports} caption="Report indicators, not buildings"/><Metric label="Damage reports" value={overview.data.data.protection.damage_reports} caption="Report indicators, not buildings"/></div></>}
            {active==='overview'&&<Geography rows={governors.data.data} range={range}/>}
            <div className={`sections${active!=='overview'?' sections-single':''}`}>{active!=='camps'&&<Section id="governorates" title="Recorded displacement by governorate" subtitle="Demolition dataset · ranked by recorded displacement">{governors.data.data.length?<GovernorateChart rows={governors.data.data}/>:<p className="empty">No recorded data for this month range.</p>}</Section>}{active!=='governorates'&&<Section id="camps" title="Protection by camp" subtitle="Jenin, Tulkarm and Nur Shams · separate source">{camps.data.data.length?<CampTable rows={camps.data.data}/>:<p className="empty">No protection records for this month range.</p>}</Section>}</div>
            {active==='governorates'&&governors.data.data.length>0&&<GovernorateDetail rows={governors.data.data}/>}
            {active==='camps'&&camps.data.data.length>0&&<CampComparison rows={camps.data.data}/>}
            {active==='overview'&&<div className="overview-notes"><p>Recorded measures from separate sources are not additive. Missing coverage is not zero.</p><a className="source-link" href="#methodology">Read methodology →</a></div>}
          </>}
        </>}
        <Advanced range={range} active={active}/>
        {active==='methodology'&&<Methodology/>}
        <footer>Ma’wa · Big Data Engineering · Historical analytics prototype</footer>
      </main>
    </div>
  );
}
