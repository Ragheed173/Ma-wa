import test from 'node:test';
import assert from 'node:assert/strict';
import {query,QueryError} from '../part5/queries.mjs';
import {snapshotDb,loadSnapshot} from './snapshot.mjs';
test('public projected data support validated month and region filters',async()=>{
 const db=snapshotDb({ii_monthly_region:[{month:'2025-01',region:'West Bank',distinct_publisher_ids:1},{month:'2025-02',region:'East Jerusalem',distinct_publisher_ids:2}]});
 assert.deepEqual((await query(db,'thematic/monthly',{region:'West Bank',from:'2025-01',to:'2025-01'})).data,[{month:'2025-01',region:'West Bank',distinct_publisher_ids:1}]);
 assert.deepEqual((await query(db,'thematic/monthly',{from:'1900-01',to:'1900-12'})).data,[]);
 await assert.rejects(query(db,'thematic/monthly',{region:['West Bank']}),QueryError);
 assert.throws(()=>db.collection('ii_additional'),/Restricted/);
});
test('missing or corrupt public snapshot fails closed',()=>{
 assert.throws(()=>loadSnapshot(''));
 assert.throws(()=>loadSnapshot('invalid-data'));
});
test('configured aggregate snapshot matches archived release counts',{skip:!process.env.MAAWA_PUBLIC_V2_SNAPSHOT},async()=>{
 const db=snapshotDb(loadSnapshot(process.env.MAAWA_PUBLIC_V2_SNAPSHOT));
 assert.deepEqual((await query(db,'overview')).data,{additional_publisher_ids:3028,camp_assessments:3,affected_structures:1521,additional_candidate_texts:64,report_count:5});
 for (const r of ['thematic/monthly','thematic/themes','camp-damage','reports/publications','algorithms/minhash','algorithms/cms','algorithms/hll']) assert.ok((await query(db,r)).data);
});
