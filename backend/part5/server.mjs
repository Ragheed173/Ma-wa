import express from 'express';
import helmet from 'helmet';
import cors from 'cors';
import { MongoClient } from 'mongodb';
import { query, QueryError } from './queries.mjs';

// V2 is intentionally a separate, loopback-only Express service.
const uri=process.env.MAAWA_V2_URI;
if (!uri) throw new Error('Set MAAWA_V2_URI to the local read-only account URI');
const url = new URL(uri);
if (url.protocol!=='mongodb:' || url.hostname!=='127.0.0.1' || url.port!=='27017' || url.pathname!=='/maawa_v2' || decodeURIComponent(url.username)!=='maawa_v2_backend' || !url.password || url.searchParams.get('authSource')!=='maawa_v2') throw new Error('Expected loopback maawa_v2 read-only URI');
const client=new MongoClient(uri,{serverSelectionTimeoutMS:5000});
await client.connect();
const db=client.db('maawa_v2');
await db.command({ping:1});
const app=express();
app.disable('x-powered-by'); app.use(helmet({contentSecurityPolicy:{directives:{upgradeInsecureRequests:null}}}));
app.use(cors({origin:['http://localhost:5173','http://127.0.0.1:5173'],methods:['GET']}));
app.use((req,res,next)=>{res.set('Cache-Control','no-store'); if(req.method!=='GET')return res.status(405).json({error:'METHOD_NOT_ALLOWED'});next();});
app.get('/api/v2/health',async(req,res)=>{if(Object.keys(req.query).length)return res.status(400).json({error:'INVALID_QUERY'});try{await db.command({ping:1});res.json({status:'ok',database:'maawa_v2',mode:'local-private'});}catch{res.status(503).json({status:'unavailable'});}});
app.use('/api/v2',async(req,res,next)=>{try{const result=await query(db,req.path.replace(/^\//,''),req.query);if(result===null)return next();res.json(result);}catch(e){if(e instanceof QueryError)return res.status(400).json({error:'INVALID_QUERY',message:e.message});console.error('V2 request failed',e?.name);res.status(500).json({error:'INTERNAL_ERROR'});}});
app.use((_req,res)=>res.status(404).json({error:'NOT_FOUND'}));
const server=app.listen(3001,'127.0.0.1',()=>console.log('Maawa V2 local API: http://127.0.0.1:3001/api/v2/health'));
server.on('error',async e=>{console.error('V2 listen failed',e.code);await client.close();process.exitCode=1;});
for(const signal of ['SIGINT','SIGTERM']) process.once(signal,()=>server.close(async()=>{await client.close();}));
