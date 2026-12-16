import { useLocale, LocaleProvider } from './locale';
import Geography from './Geography';
import {Pipeline, Sources} from './Research';
import Advanced from './Advanced';
import AtlasV2 from './AtlasV2';
import { useState, useEffect, type FormEvent, type ReactNode } from 'react';
import { useQuery, useQueryClient, useIsFetching } from '@tanstack/react-query';
import { getAnalytics, formatCount, type Count, type MonthRange, type Overview, type Governorate, type Camp } from './api';
const legacySections = [ ['overview','Overview'], ['governorates','Governorates'], ['camps','Camp protection'], ['demolition-timeline','Demolition timeline'], ['protection-timeline','Protection timeline'], ['context','Source coverage'], ['minhash','MinHash LSH'], ['cms','Count-Min Sketch'], ['hll','HyperLogLog'], ['methodology','Methodology'], ['pipeline','Pipeline architecture'], ['sources','Data sources'] ] as const;

// V2 data are a private local research snapshot. Production builds retain V1 only.
const publicV2 = import.meta.env.VITE_MAAWA_PUBLIC_V2 === 'true';
const v2Enabled = import.meta.env.DEV || publicV2;
const v2Sections = [['v2-overview','Expansion overview'],['v2-thematic','Thematic analysis'],['v2-damage','Satellite damage'],['v2-reports','OCHA publications'],['v2-algorithms','V1 / V2 comparison']] as const;
const sections = [...legacySections, ...(v2Enabled ? v2Sections : [])];
const navigation = [
  { title: 'Explore', links: legacySections.slice(0, 3) },
  { title: 'Time & coverage', links: legacySections.slice(3, 6) },
  { title: 'Algorithm evaluation', links: legacySections.slice(6, 9) },
  ...(v2Enabled ? [{ title: 'Research expansion', links: v2Sections }] : []),
  { title: 'Research', links: legacySections.slice(9) },
];
const pageDetails: Record<string, {title:string; description:string; category:string}> = {
  'v2-overview': {title:'Research expansion',description:'Explore complementary thematic records, satellite assessments and humanitarian publications.',category:'Research expansion'},
  'v2-thematic': {title:'Thematic analysis',description:'Study additional publisher identifiers across food, water and health systems.',category:'Research expansion'},
  'v2-damage': {title:'Satellite damage',description:'Compare preliminary UNOSAT assessments across three refugee camps.',category:'Research expansion'},
  'v2-reports': {title:'OCHA publications',description:'Explore narrative candidates by publication date, not incident date.',category:'Research expansion'},
  'v2-algorithms': {title:'V1 / V2 comparison',description:'Compare probabilistic methods with exact references on expanded text data.',category:'Research expansion'},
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
  pipeline: {title:'Pipeline architecture',description:'Explore the historical processing stages and their validated outputs.',category:'Research'},
  sources: {title:'Data sources',description:'Review source provenance, record units and redistribution limitations.',category:'Research'},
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
  const {t}=useLocale();
  const max = Math.max(1,...rows.map(r=>Number(r.total_displaced??0)));
  return <div className="bars" aria-label={t("Recorded displacement by governorate")}>{rows.map(r=><div className="bar-row" key={r.governorate}><span>{t(r.governorate)}</span><div className="track" aria-hidden="true"><div className="bar" style={{width:`${Number(r.total_displaced??0)/max*100}%`}}/></div><strong>{formatCount(r.total_displaced)}</strong></div>)}</div>;
}
function CampTable({rows}: {rows:Camp[]}) {
  const {t}=useLocale();
  return <div className="table-wrap"><table><thead><tr><th>{t("Camp")}</th><th>{t("Records")}</th><th>{t("Destruction reports")}</th><th>{t("Damage reports")}</th></tr></thead><tbody>{rows.map(r=><tr key={r.camp_name}><th scope="row">{t(r.camp_name)}</th><td>{formatCount(r.protection_records)}</td><td>{formatCount(r.destruction_reports)}</td><td>{formatCount(r.damage_reports)}</td></tr>)}</tbody></table></div>;
}

function GovernorateDetail({rows}: {rows:Governorate[]}) {
  const {t}=useLocale();
  const ranked=[...rows].sort((a,b)=>Number(b.total_displaced??-1)-Number(a.total_displaced??-1));
  return <section className="panel research-detail"><header className="section-title"><h2>{t("Governorate records")}</h2><p>{t("Recorded totals within the selected month range. Source incidents are not cross-source unique events.")}</p></header><div className="table-wrap"><table><thead><tr><th>{t("Governorate")}</th><th>{t("Demolition records")}</th><th>{t("Structures affected")}</th><th>{t("Recorded displacement")}</th></tr></thead><tbody>{ranked.map(r=><tr key={r.governorate}><th scope="row">{t(r.governorate)}</th><td>{formatCount(r.incident_records)}</td><td>{formatCount(r.total_structures)}</td><td>{formatCount(r.total_displaced)}</td></tr>)}</tbody></table></div></section>;
}
function CampComparison({rows}: {rows:Camp[]}) {
  const {t}=useLocale();
  const measures=[['protection_records','Protection records'],['damage_reports','Damage reports'],['destruction_reports','Destruction reports']] as const;
  return <section className="panel research-detail"><header className="section-title"><h2>{t("Camp comparison by measure")}</h2><p>{t("Separate scales for each measure. Report indicators are not building counts.")}</p></header><div className="camp-comparison">{measures.map(([key,label])=>{const max=Math.max(1,...rows.map(r=>Number(r[key]??0)));return <div key={key} className="camp-measure"><h3>{t(label)}</h3>{rows.map(r=><div className="camp-measure-row" key={r.camp_name}><div><span>{t(r.camp_name)}</span><strong>{formatCount(r[key])}</strong></div><div className="track" aria-hidden="true"><div className="bar" style={{width:`${Number(r[key]??0)/max*100}%`}}/></div></div>)}</div>})}</div></section>;
}
function Methodology(){const {t}=useLocale();return <section id="methodology" className="methodology research-method"><div className="method-intro"><h2>{t("How to read Ma’wa")}</h2><p>{t("Historical replay, not a live humanitarian reporting service. Each measure must be interpreted in the scope of its original source.")}</p></div><div className="method-grid"><article><span className="eyebrow">{t("01 / Sources")}</span><h3>{t("Separate evidence streams")}</h3><p>{t("Demolition records, protection reports, displacement estimates and humanitarian report text serve different analytical purposes. Governorate statistics are not camp-level counts. Protection reports and demolition measures must not be added together.")}</p></article><article><span className="eyebrow">{t("02 / Processing")}</span><h3>{t("Historical data pipeline")}</h3><p>{t("Python cleaning → Apache Kafka replay → Spark SQL and Structured Streaming → MongoDB → REST API and React. Monthly and algorithm outputs require a separate refresh after new streaming data.")}</p></article><article><span className="eyebrow">{t("03 / Interpretation")}</span><h3>{t("Coverage is not completeness")}</h3><p>{t("Missing source coverage is shown as a dash, not a zero. Time-series gaps are preserved. A shared month and governorate do not establish that two sources refer to the same incident.")}</p></article><article><span className="eyebrow">{t("04 / Evaluation")}</span><h3>{t("Approximation and uncertainty")}</h3><p>{t("MinHash candidates need review; threshold precision is not incident-link accuracy. Count-Min Sketch measures document frequencies. HyperLogLog estimates distinct tokens, not people. Exact comparisons describe this frozen evaluation only.")}</p></article></div><p className="chart-note">{t("An-Najah National University · Big Data Engineering · Historical analytics prototype")}</p></section>}

export default function App(){return <LocaleProvider><Workspace/></LocaleProvider>;}
function Workspace() {
  const {lang,setLang,t}=useLocale();
  const [dark,setDark]=useState(()=>{try{return localStorage.getItem('maawa-theme')==='dark';}catch{return false;}});
  const [collapsed,setCollapsed]=useState(()=>{try{return localStorage.getItem('maawa-sidebar')==='collapsed';}catch{return false;}});
  useEffect(()=>{document.documentElement.dataset.theme=dark?'dark':'light';try{localStorage.setItem('maawa-theme',dark?'dark':'light');}catch{/* storage unavailable */}},[dark]);
  useEffect(()=>{try{localStorage.setItem('maawa-sidebar',collapsed?'collapsed':'expanded');}catch{/* storage unavailable */}},[collapsed]);
  const queryClient = useQueryClient();
  const [active,setActive]=useState(selectedSection);
  const page = pageDetails[active];
  const isV2 = v2Enabled && active.startsWith('v2-');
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
    <div className={`shell notranslate${collapsed?' sidebar-collapsed':''}`} translate="no" lang={lang} dir={lang==='ar'?'rtl':'ltr'}>
      <a className="atlas-skip" href="#workspace" onClick={e=>{e.preventDefault();document.getElementById('workspace')?.focus();}}>{t('Skip to main content')}</a>
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark" aria-hidden="true"><svg viewBox="0 0 40 40" fill="none"><path d="M6 20 20 7 34 20v14H6V20Z" stroke="currentColor" strokeWidth="2.4" strokeLinejoin="round"/><path d="M14 34V24h12v10M12 19h16" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"/></svg></div><div><b>Ma’wa <span lang="ar">مأوى</span></b><small>{t("DISPLACEMENT ANALYTICS")}</small></div></div>
        <button type="button" className="secondary sidebar-toggle" aria-label={t(collapsed?'Expand navigation':'Collapse navigation')} aria-expanded={!collapsed} aria-controls="workspace-navigation" onClick={()=>setCollapsed(v=>!v)}><span aria-hidden="true">☰</span><span className="sidebar-toggle-label">{t(collapsed?'Expand navigation':'Collapse navigation')}</span></button>
        <nav id="workspace-navigation" hidden={collapsed} aria-label={t("Dashboard sections")}>
          {navigation.map(group=><div className="nav-group" key={group.title}>
            <div className="nav-label">{t(group.title)}</div>
            {group.links.map(([id,label])=><a key={id} href={`#${id}`} aria-current={active===id?'location':undefined} onClick={()=>setActive(id)}>{t(label)}</a>)}
          </div>)}
        </nav>
        <div className="side-footer"><small>{t("RESEARCH PROJECT")}</small><p>{t("An-Najah National University")}<br/>{t("Big Data Engineering")}</p></div>
      </aside>
      <main id="workspace" tabIndex={-1}>
        <div className="topbar"><span>{t('Research workspace')} / {t(page.category)} / {t(sections.find(([id])=>id===active)?.[1]??'')}</span><div className="workspace-actions"><button type="button" className="secondary theme-toggle" aria-label={t(dark?'Switch to light mode':'Switch to dark mode')} onClick={()=>setDark(v=>!v)}>{t(dark?'Light mode':'Dark mode')}</button><button type="button" className="secondary language-toggle" onClick={()=>setLang(lang==='en'?'ar':'en')} aria-label={lang==='en'?'Switch to Arabic':'Switch to English'}>{lang==='en'?'العربية':'English'}</button><button className="secondary" onClick={refresh} disabled={fetching}>{t(fetching?'Refreshing…':'Refresh data')}</button></div></div>
        <header className="hero"><div><span className="eyebrow">{t("WEST BANK · HISTORICAL DATA")}</span><h1>{t(page.title)}</h1><p>{t(page.description)}</p></div><span className="snapshot"><i/> {t(isV2?(publicV2?"Public aggregate snapshot":"Private research snapshot"):"Historical snapshot")}</span></header>
        {v2Enabled&&active==='overview'&&<a className="atlas-bridge" href="#v2-overview"><span className="atlas-bridge-index">02 / V2</span><span><strong>{t('Explore the expanded research atlas')}</strong><small>{t('Thematic evidence, satellite assessments and algorithm comparisons.')}</small></span><span className="atlas-bridge-arrow" aria-hidden="true">↗</span></a>}
        {showMonthFilter&&<form className="filter" onSubmit={apply}><label>{t("From month")}<input type="month" value={draft.from} onChange={e=>setDraft({...draft,from:e.target.value})}/></label><label>{t("To month")}<input type="month" value={draft.to} onChange={e=>setDraft({...draft,to:e.target.value})}/></label><button type="submit" className="primary">{t("Apply filters")}</button><button type="button" className="secondary" onClick={reset}>{t("Reset")}</button><span className="range-label">{range.from||range.to?`${range.from||t('Earliest')} — ${range.to||t('Latest')}`:t('All available months')}</span>{filterError&&<p className="filter-error" role="alert">{t(filterError)}</p>}</form>}
        {summaryPage&&<>
          {pending && !failed && <div className="notice" role="status">{t("Loading analytical data…")}</div>}{failed && <div className="notice error" role="alert"><h2>{t("Unable to load dashboard")}</h2><p>{failed.error?.message}</p><button className="secondary" onClick={refresh}>{t("Try again")}</button></div>}
          {ready&&<>
            {active==='overview'&&<><div className="source-heading"><h2>{t("Demolition & displacement")}</h2><span>{t('All covered governorates')} · {overview.data.data.demolitions.source_rows} {t('monthly rows')}</span></div><div className="metrics"><Metric label={t("Demolition records")} value={overview.data.data.demolitions.incident_records} caption={t("Recorded source incidents")}/><Metric label={t("Structures affected")} value={overview.data.data.demolitions.total_structures} caption={t("Recorded demolition structures")}/><Metric label={t("Recorded displacement")} value={overview.data.data.demolitions.total_displaced} caption={t("Not deduplicated people")}/></div><div className="source-heading"><h2>{t("Camp protection")}</h2><span>{t('Three target camps')} · {overview.data.data.protection.source_rows} {t('monthly rows')}</span></div><div className="metrics protection"><Metric label={t("Protection records")} value={overview.data.data.protection.protection_records} caption={t("Target camps only")}/><Metric label={t("Destruction reports")} value={overview.data.data.protection.destruction_reports} caption={t("Report indicators, not buildings")}/><Metric label={t("Damage reports")} value={overview.data.data.protection.damage_reports} caption={t("Report indicators, not buildings")}/></div></>}
            {active==='overview'&&<Geography rows={governors.data.data} range={range}/>}
            <div className={`sections${active!=='overview'?' sections-single':''}`}>{active!=='camps'&&<Section id="governorates" title={t("Recorded displacement by governorate")} subtitle={t("Demolition dataset · ranked by recorded displacement")}>{governors.data.data.length?<GovernorateChart rows={governors.data.data}/>:<p className="empty">{t("No recorded data for this month range.")}</p>}</Section>}{active!=='governorates'&&<Section id="camps" title={t("Protection by camp")} subtitle={t("Jenin, Tulkarm and Nur Shams · separate source")}>{camps.data.data.length?<CampTable rows={camps.data.data}/>:<p className="empty">{t("No protection records for this month range.")}</p>}</Section>}</div>
            {active==='governorates'&&governors.data.data.length>0&&<GovernorateDetail rows={governors.data.data}/>}
            {active==='camps'&&camps.data.data.length>0&&<CampComparison rows={camps.data.data}/>}
            {active==='overview'&&<div className="overview-notes"><p>{t("Recorded measures from separate sources are not additive. Missing coverage is not zero.")}</p><a className="source-link" href="#methodology">{t("Read methodology →")}</a></div>}
          </>}
        </>}
        <Advanced range={range} active={active}/>
        {isV2&&<AtlasV2 active={active}/>}
        {active==='methodology'&&<Methodology/>}
        {active==='pipeline'&&<Pipeline/>}
        {active==='sources'&&<Sources/>}
        <footer>{t("Ma’wa · Big Data Engineering · Historical analytics prototype")}</footer>
      </main>
    </div>
  );
}
