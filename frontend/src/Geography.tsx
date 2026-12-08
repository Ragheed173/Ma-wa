import { useLocale } from './locale';
import {useMemo,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {formatCount,type Governorate,type MonthRange} from './api';
type Position=number[];
type Polygon=Position[][];
type Feature={properties:{governorate:string};geometry:{type:'Polygon';coordinates:Polygon}|{type:'MultiPolygon';coordinates:Polygon[]}};
type Boundaries={type:'FeatureCollection';features:Feature[];provenance:{source:string;referenceYear:string;license:string;url:string}};
const measures=[['total_displaced','Recorded displacement'],['incident_records','Demolition records'],['total_structures','Structures affected']] as const;
type Measure=typeof measures[number][0];
const names=['Jenin','Tubas','Tulkarm','Nablus','Qalqiliya','Salfit','Ramallah','Jericho','Jerusalem','Bethlehem','Hebron'];
const colors=['#eff0e7','#cbd3bb','#9eae89','#6a805a','#354d34'];
function numeric(v:unknown){if(v==null)return null;const n=Number(v);return Number.isFinite(n)&&n>=0?n:null;}
function polygons(f:Feature):Polygon[]{return f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.coordinates;}
async function load(signal:AbortSignal):Promise<Boundaries>{
 const res=await fetch('/geography/west-bank.json',{signal});
 if(!res.ok)throw new Error('Boundary file is not available. Run the boundary acquisition script.');
 const data:Boundaries=await res.json();
 if(data.type!=='FeatureCollection'||data.features.length!==11||new Set(data.features.map(f=>f.properties.governorate)).size!==11||!names.every(n=>data.features.some(f=>f.properties.governorate===n)))throw new Error('Boundary validation failed.');
 return data;
}
export default function Geography({rows,range}:{rows:Governorate[];range:MonthRange}){
 const {lang,t}=useLocale();
 const [measure,setMeasure]=useState<Measure>('total_displaced');
 const [selected,setSelected]=useState('Jenin');
 const [hover,setHover]=useState<string|null>(null);
 const [zoom,setZoom]=useState(1);
 const [labels,setLabels]=useState(true);
 const q=useQuery({queryKey:['governorate-boundaries-v1'],queryFn:({signal})=>load(signal),staleTime:Infinity,retry:false});
 const byName=new Map(rows.map(r=>[r.governorate,r]));
 const max=Math.max(0,...rows.map(r=>numeric(r[measure])??0));
 const value=(name:string)=>numeric(byName.get(name)?.[measure]);
 const fill=(name:string)=>{const v=value(name);return v===null?'url(#maawa-no-data)':v===0?colors[0]:colors[1+Math.min(3,Math.max(0,Math.ceil(v/Math.max(max,1)*4)-1))];};
 const shapes=useMemo(()=>{
  if(!q.data)return [];
  const points=q.data.features.flatMap(f=>polygons(f).flatMap(p=>p.flatMap(r=>r)));
  const project=(p:Position)=>[p[0]*Math.cos(32*Math.PI/180),-p[1]];
  const xy=points.map(project);const xs=xy.map(p=>p[0]),ys=xy.map(p=>p[1]);
  const x0=xs.reduce((a,b)=>Math.min(a,b),Infinity),x1=xs.reduce((a,b)=>Math.max(a,b),-Infinity),y0=ys.reduce((a,b)=>Math.min(a,b),Infinity),y1=ys.reduce((a,b)=>Math.max(a,b),-Infinity);
  const scale=Math.min(320/(x1-x0),440/(y1-y0));
  const pos=(p:Position)=>{const [x,y]=project(p);return [210+(x-(x0+x1)/2)*scale,250+(y-(y0+y1)/2)*scale];};
  const inside=(x:number,y:number,ring:number[][])=>{let hit=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [xi,yi]=ring[i],[xj,yj]=ring[j];if((yi>y)!==(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)hit=!hit;}return hit;};
  return q.data.features.map(f=>{
   const projected=polygons(f).map(p=>p.map(r=>r.map(pos)));
   const main=projected.reduce((a,b)=>a[0].length>=b[0].length?a:b);
   const xs=main[0].map(p=>p[0]),ys=main[0].map(p=>p[1]);
   const left=Math.min(...xs),right=Math.max(...xs),top=Math.min(...ys),bottom=Math.max(...ys);
   let anchor=[(left+right)/2,(top+bottom)/2],best=-Infinity;
   for(let i=0;i<13;i++)for(let j=0;j<13;j++){
    const x=left+(right-left)*(i+.5)/13,y=top+(bottom-top)*(j+.5)/13;
    if(!inside(x,y,main[0])||main.slice(1).some(r=>inside(x,y,r)))continue;
    const score=-Math.hypot(x-(left+right)/2,y-(top+bottom)/2);
    if(score>best){best=score;anchor=[x,y];}
   }
   return {name:f.properties.governorate,anchor,path:projected.map(p=>p.map(r=>`M${r.map(v=>v.map(n=>n.toFixed(2)).join(',')).join('L')}Z`).join('')).join('')};
  });
 },[q.data]);
 const row=byName.get(selected);const total=rows.reduce((sum,r)=>sum+(numeric(r[measure])??0),0);
 const selectedValue=value(selected);
 const share=selectedValue===null||total===0?null:100*selectedValue/total;
 const label=measures.find(([k])=>k===measure)![1];
 const focus=shapes.find(s=>s.name===selected)?.anchor??[210,250];
 const w=420/zoom,h=500/zoom;
 const vx=Math.max(0,Math.min(420-w,focus[0]-w/2)),vy=Math.max(0,Math.min(500-h,focus[1]-h/2));
 const bins=Array.from({length:4},(_,i)=>({low:Math.floor(max*i/4)+1,high:Math.floor(max*(i+1)/4),color:colors[i+1]})).filter(b=>b.low<=b.high);
 return <section className="panel geo-panel notranslate" translate="no" lang={lang} dir={lang==='ar'?'rtl':'ltr'} aria-labelledby="geo-title"><header className="section-title geo-heading"><div><h2 id="geo-title">{t("Geographic distribution")}</h2><p>{t("West Bank governorates · historical recorded totals")}</p></div><label>{t("Map measure")}<select value={measure} onChange={e=>setMeasure(e.target.value as Measure)}>{measures.map(([k,l])=><option value={k} key={k}>{t(l)}</option>)}</select></label></header>
 {q.isPending&&<p role="status" className="empty">{t("Loading geographic boundaries…")}</p>}
 {q.isError&&<div className="geo-fallback"><p role="status">{t("Geographic boundaries unavailable. The analytical data remain accessible below.")}</p><button className="secondary" onClick={()=>void q.refetch()}>{t("Retry boundaries")}</button></div>}
 <div className="geo-layout"><div className="geo-map-area">{q.data&&<><div className="geo-toolbar"><div><button type="button" className="secondary" aria-label={t("Zoom in")} disabled={zoom>=2.5} onClick={()=>setZoom(z=>Math.min(2.5,z+.5))}>+</button><button type="button" className="secondary" aria-label={t("Zoom out")} disabled={zoom<=1} onClick={()=>setZoom(z=>Math.max(1,z-.5))}>−</button><button type="button" className="secondary" onClick={()=>setZoom(1)}>{t("Reset map")}</button></div><label className="geo-label-toggle"><input type="checkbox" checked={labels} onChange={e=>setLabels(e.target.checked)}/> {t("Names")}</label></div><svg viewBox={`${vx} ${vy} ${w} ${h}`} className="geo-map" style={{direction:"ltr"}} aria-label={t("Interactive West Bank governorate map")}><defs><pattern id="maawa-no-data" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#edece8"/><line y2="7" stroke="#a6a59c" strokeWidth="2"/></pattern></defs>{shapes.map(s=><path key={s.name} d={s.path} fill={fill(s.name)} fillRule="evenodd" stroke={selected===s.name?'#26382a':'#faf9f5'} strokeWidth={selected===s.name?2.4:1.2} vectorEffect="non-scaling-stroke" tabIndex={0} role="button" aria-label={`${t(s.name)}: ${formatCount(byName.get(s.name)?.[measure])}`} aria-pressed={selected===s.name} onClick={()=>setSelected(s.name)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(s.name);}}} onMouseEnter={()=>setHover(s.name)} onMouseLeave={()=>setHover(null)} onFocus={()=>setHover(s.name)} onBlur={()=>setHover(null)}><title>{t(s.name)} · {t(label)}: {formatCount(byName.get(s.name)?.[measure])}</title></path>)}{labels&&<g className="geo-labels" aria-hidden="true" pointerEvents="none">{shapes.map(s=><text key={s.name} x={s.anchor[0]} y={s.anchor[1]} textAnchor="middle" dominantBaseline="middle" fontSize={10/zoom} strokeWidth={2.4/zoom}>{t(s.name)}</text>)}</g>}</svg><p className="geo-hover" aria-live="polite">{hover?`${t(hover)} · ${t(label)}: ${formatCount(byName.get(hover)?.[measure])}`:t('Select a governorate to inspect its records.')}</p><div className="geo-scale"><span><i style={{background:colors[0]}}/> 0</span>{bins.map(b=><span key={b.low}><i style={{background:b.color}}/> {formatCount(b.low)}–{formatCount(b.high)}</span>)}<span className="geo-missing">▧ {t('No data')}</span></div></>}</div>
 <div className="geo-inspector"><label htmlFor="geo-governorate">{t("Governorate")}<select id="geo-governorate" aria-label={t("Governorate")} value={selected} onChange={e=>setSelected(e.target.value)}>{names.map(n=><option key={n} value={n}>{t(n)}</option>)}</select></label><p className="eyebrow">{t("Selected governorate")}</p><h3>{t(selected)}</h3><p className="chart-note">{range.from||range.to?`${range.from||t('Earliest')} — ${range.to||t('Latest')}`:t('All available months')}</p><dl>{measures.map(([k,l])=><div key={k}><dt>{t(l)}</dt><dd>{formatCount(row?.[k])}</dd></div>)}</dl><div className="geo-share"><span>{lang==='ar'?`${t('Share of filtered')} — ${t(label)}`:`Share of filtered ${label.toLowerCase()}`}</span><strong>{share===null?'—':`${share.toFixed(1)}%`}</strong><div className="track" aria-hidden="true"><div className="bar" style={{width:`${share??0}%`}}/></div><small>{t("Among governorates with recorded values; not a population rate.")}</small></div>{!row&&<p className="chart-note">{t("No records for this governorate in the selected range.")}</p>}<a className="source-link" href="#governorates">{t("Compare all governorates →")}</a></div></div>
 <p className="chart-note">{t('Absolute recorded totals, not rates or unique people. Colors rescale with the selected measure and month range. Zoom centers on the selected governorate; reset to select distant areas. Boundaries are not incident locations.')} {q.data&&<>{t("Geometry: geoBoundaries / Open Data Watch · 2017 ·")} <a className="source-link" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a> · <a className="source-link" href={q.data.provenance.url} target="_blank" rel="noreferrer">{t("Source")}</a>. {t('Simplified boundaries and normalized names; no camp boundaries inferred.')}</>}</p></section>;
}
