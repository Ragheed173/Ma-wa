// Read-only regression against a running backend with the frozen historical snapshot.
import assert from 'node:assert/strict';
const base = (process.env.API_BASE_URL ?? 'http://127.0.0.1:3000').replace(/\/$/, '');
let passed = 0;
async function get(path, status = 200) {
  const res = await fetch(base + path, {signal: AbortSignal.timeout(20000)});
  assert.equal(res.status,status,`${path}: expected HTTP ${status}, got ${res.status}`);
  return res.json();
}
async function test(name,fn) { await fn(); passed++; console.log(`${name}: PASSED`); }
await test('Health',async()=>assert.equal((await get('/api/health')).database,'connected'));
await test('Overview',async()=>{
  const {data}=await get('/api/overview');
  assert.deepEqual([data.demolitions.incident_records,data.demolitions.total_structures,data.demolitions.total_displaced],[1117,3588,6384]);
  assert.deepEqual([data.protection.protection_records,data.protection.destruction_reports,data.protection.damage_reports],[1064,4,403]);
});
await test('Governorates',async()=>{
  const {data}=await get('/api/governorates'); assert.equal(data.length,11); assert.equal(data.reduce((a,x)=>a+x.total_displaced,0),6384); assert.equal(data[0].governorate,'Jerusalem');
});
await test('Camps',async()=>{
  const {data}=await get('/api/camps'); assert.equal(data.length,3); assert.deepEqual(data.map(x=>x.protection_records),[400,340,324]);
});
for (const [path,total] of [['/api/demolitions/monthly',230],['/api/demolitions/daily',863],['/api/protection/monthly',116],['/api/protection/daily',740],['/api/context',90]]) {
  await test(path,async()=>{ const r=await get(path+'?limit=1000'); assert.equal(r.meta.total,total); assert.equal(r.data.length,total); });
}
await test('MinHash',async()=>{
  const r=await get('/api/algorithms/minhash'); assert.equal(r.meta.total,13); assert.equal(r.data.candidates.length,13); assert.equal(r.data.metrics.recall,1); assert.deepEqual(r.data.publication_lags,{nonnegative:11,negative:2}); assert.ok(r.data.candidates.every(x=>x.review_status==='unverified'));
});
await test('CMS',async()=>{
  const {data}=await get('/api/algorithms/cms'); assert.equal(data.frequencies.length,10); assert.equal(data.metrics.cms_serialized_bytes,74780); assert.equal(data.frequencies.find(x=>x.token==='demolition').estimated_count,924);
});
await test('HLL',async()=>{
  const {data}=await get('/api/algorithms/hll'); assert.equal(data.metrics.length,3); assert.equal(data.metrics.find(x=>x.scope==='combined').estimated_distinct,4981); assert.equal(data.merged.merged_estimate,4981); assert.ok(!('sketch' in data.merged));
});
await test('Monthly filtering and pagination',async()=>{
  const q='/api/demolitions/monthly?governorate=Jenin&from=2025-01&to=2025-12'; const first=await get(q+'&limit=2'); const second=await get(q+'&limit=2&offset=2'); assert.equal(first.meta.total,10); assert.equal(first.data.length,2); assert.equal(second.data.length,2); assert.ok(first.data.every(x=>x.governorate==='Jenin'&&x.month.startsWith('2025-'))); assert.ok(first.data[1].month<second.data[0].month);
});
await test('UTC day range',async()=>{
  const {data}=await get('/api/demolitions/daily?governorate=Jenin&from=2025-01-15&to=2025-01-16'); assert.equal(data.length,1); assert.equal(data[0].window_start,'2025-01-15T00:00:00.000Z');
});
await test('Candidate filter',async()=>{ const r=await get('/api/algorithms/minhash?date_plausible=false'); assert.equal(r.meta.total,2); assert.ok(r.data.candidates.every(x=>x.date_plausible===false)); });
await test('Null source coverage',async()=>{const {data}=await get('/api/context?limit=1000'); assert.equal(data.filter(x=>x.has_demolition_data&&x.has_protection_data).length,32); assert.equal(data.filter(x=>!x.has_demolition_data&&x.has_protection_data).length,55); assert.ok(data.filter(x=>!x.has_demolition_data).every(x=>x.total_displaced===null));});
await test('Empty results',async()=>{const r=await get('/api/demolitions/monthly?from=1900-01&to=1900-12'); assert.equal(r.meta.total,0); assert.deepEqual(r.data,[]); const o=await get('/api/overview?from=1900-01&to=1900-12'); assert.equal(o.data.demolitions.total_displaced,null);});
await test('Invalid query rejection',async()=>{
  for(const q of ['/api/demolitions/monthly?from=2025-13','/api/demolitions/monthly?from=2025-12&to=2025-01','/api/demolitions/daily?from=2025-02-30','/api/demolitions/daily?from=2025-01-01&to=2025-01-01','/api/demolitions/monthly?limit=1001','/api/demolitions/monthly?governorate=unknown','/api/algorithms/minhash?date_plausible=yes','/api/camps?unknown=1','/api/demolitions/monthly?limit=1&limit=2']) assert.equal((await get(q,400)).error,'INVALID_QUERY');
});
await test('Unknown route',async()=>assert.equal((await get('/api/nonexistent',404)).error,'NOT_FOUND'));
console.log(`Maawa analytical API smoke tests PASSED (${passed} groups)`);
