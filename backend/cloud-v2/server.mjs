import express from 'express';
import helmet from 'helmet';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { query, QueryError } from '../part5/queries.mjs';
import { loadSnapshot, snapshotDb } from './snapshot.mjs';

const frontend=fileURLToPath(new URL('../../frontend/dist/',import.meta.url));
if (!existsSync(join(frontend,'index.html'))) throw new Error('Missing frontend build');
const snapshot=loadSnapshot(process.env.MAAWA_PUBLIC_V2_SNAPSHOT);
const db=snapshotDb(snapshot);
const app=express();
app.disable('x-powered-by');
app.use(helmet());
app.get('/healthz',(_req,res)=>res.json({status:'ok',service:'maawa-v2-public',mode:'historical-aggregate-snapshot'}));
app.use('/api',(_req,res,next)=>{res.set('Cache-Control','no-store');next();});
app.use('/api/v2',async(req,res)=>{
  if (req.method!=='GET') return res.status(405).json({error:'METHOD_NOT_ALLOWED'});
  try {
    if (req.path==='/health') {
      if (Object.keys(req.query).length) return res.status(400).json({error:'INVALID_QUERY'});
      return res.json({status:'ok',mode:'public-historical-aggregate-snapshot',source:'local Spark / MongoDB analytical outputs'});
    }
    const result=await query(db,req.path.replace(/^\//,''),req.query);
    if (result===null) return res.status(404).json({error:'NOT_FOUND'});
    return res.json({...result,meta:{...result.meta,scope:'public historical aggregate snapshot',storage:'frozen analytical projection'}});
  } catch(e) {
    if (e instanceof QueryError) return res.status(400).json({error:'INVALID_QUERY',message:e.message});
    console.error('Public V2 query failed',e?.name);
    return res.status(500).json({error:'INTERNAL_ERROR'});
  }
});
// Retain the real, already public V1 backend rather than copying its database or secrets.
const upstream='https://maawa-research-atlas.onrender.com';
const v1Routes=new Set(['health','overview','governorates','camps','demolitions/monthly','demolitions/daily','protection/monthly','protection/daily','context','algorithms/minhash','algorithms/cms','algorithms/hll']);
app.use('/api',async(req,res)=>{
  if (req.method!=='GET') return res.status(405).json({error:'METHOD_NOT_ALLOWED'});
  const route=req.path.replace(/^\//,'');
  if (!v1Routes.has(route)) return res.status(404).json({error:'NOT_FOUND'});
  try {
    // The upstream origin and path are fixed by this allowlist, not supplied by callers.
    const target=new URL('/api/'+route,upstream);
    target.search=new URL(req.originalUrl,'http://localhost').search;
    const response=await fetch(target,{headers:{Accept:'application/json'},signal:AbortSignal.timeout(45000),redirect:'error'});
    const body=await response.json();
    return res.status(response.status).json(body);
  } catch {
    return res.status(502).json({error:'V1_UPSTREAM_UNAVAILABLE'});
  }
});
app.use(express.static(frontend));
app.use((_req,res)=>res.status(404).json({error:'NOT_FOUND'}));
const server=app.listen(Number(process.env.PORT??10000),'0.0.0.0',()=>console.log('Maawa V2 public snapshot ready'));
for(const signal of ['SIGINT','SIGTERM']) process.once(signal,()=>server.close());
