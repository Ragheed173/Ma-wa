import test from 'node:test';
import assert from 'node:assert/strict';
import {parseFilters, query, QueryError} from '../part5/queries.mjs';
function mock(data={}) { const calls=[];return {calls,collection(name){return {find(filter,options){calls.push({name,filter,options});return {sort(){return {toArray:async()=>data[name]??[]};}};}};}}; }
test('validated filter',()=>assert.deepEqual(parseFilters({from:'2026-01',to:'2026-12',theme:'food'},['from','to','theme']),{month:{$gte:'2026-01',$lte:'2026-12'},theme:'food'}));
test('reject invalid and injection',()=>{for(const q of [{from:'2026-13'},{from:'2026-02',to:'2026-01'},{region:{$ne:'x'}},{theme:['food']},{extra:'x'}])assert.throws(()=>parseFilters(q,['from','to','region','theme']),QueryError);});
test('overview separate measures',async()=>{const db=mock({ii_monthly_region:[{distinct_publisher_ids:2},{distinct_publisher_ids:3}],camp_damage_assessments:[{total_affected_structures:7}],ocha_publication_counts:[{candidate_texts:4}]});assert.deepEqual((await query(db,'overview')).data,{additional_publisher_ids:5,camp_assessments:1,affected_structures:7,additional_candidate_texts:4,report_count:1});});
test('empty coverage is null',async()=>assert.equal((await query(mock(),'overview')).data.additional_publisher_ids,null));
test('explicit projections exclude binary and raw text',async()=>{const db=mock();for(const r of ['algorithms/hll','algorithms/cms','algorithms/minhash','reports/publications','camp-damage']) await query(db,r);for(const c of db.calls){assert.equal(c.options.projection._id,0);for(const k of ['sketch','sketch_bytes','description','occurrences'])assert.ok(!(k in c.options.projection));}assert.deepEqual(db.calls.find(c=>c.name==='pds_cms_frequencies').filter,{is_domain_term:true});});
test('unknown route and invalid query',async()=>{assert.equal(await query(mock(),'missing'),null);await assert.rejects(query(mock(),'overview',{from:'2026-01'}),QueryError);});
