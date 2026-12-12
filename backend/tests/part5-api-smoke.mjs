import assert from 'node:assert/strict';
const base='http://127.0.0.1:3001/api/v2';
async function get(path,status=200){const r=await fetch(base+'/'+path);assert.equal(r.status,status,path);return r.json();}
assert.equal((await get('health')).status,'ok');
assert.deepEqual((await get('overview')).data,{additional_publisher_ids:3028,camp_assessments:3,affected_structures:1521,additional_candidate_texts:64,report_count:5});
assert.equal((await get('thematic/monthly')).data.length,132);
assert.equal((await get('thematic/themes')).data.length,234);
assert.ok((await get('thematic/themes?theme=food')).data.every(r=>r.theme==='food'));
assert.equal((await get('camp-damage')).data.length,3);
assert.equal((await get('reports/publications')).data.length,5);
const mh=(await get('algorithms/minhash')).data;assert.equal(mh.length,2);assert.equal(mh.find(r=>r.scope==='v2').possible_pairs,214809);
const cms=(await get('algorithms/cms')).data;assert.equal(cms.metrics.length,3);assert.equal(cms.frequencies.length,30);
const hll=(await get('algorithms/hll')).data;assert.equal(hll.metrics.length,5);assert.equal(hll.merged[0].merged_estimate,5167);assert.ok(!('sketch' in hll.merged[0]));
await get('thematic/monthly?from=2026-13',400);await get('overview?foo=bar',400);await get('missing',404);
assert.equal((await fetch(base+'/overview',{method:'POST'})).status,405);
console.log('PART5_API_PASSED: snapshot totals, filters, algorithms and error handling');
