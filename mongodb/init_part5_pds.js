// Local MongoDB only. Add PDS collections; never drop or replace existing data.
const v2 = db.getSiblingDB('maawa_v2');
const base = ['ii_additional','ii_monthly_region','ii_monthly_theme','camp_damage_assessments','ocha_additional_candidates','ocha_publication_counts'];
const str = {bsonType:'string',minLength:1};
const count = {bsonType:['int','long'],minimum:0};
const number = {bsonType:['double','int','long'],minimum:0};
const fraction = {bsonType:['double','int','long'],minimum:0,maximum:1};
const scopeMH = {enum:['v1','v2']};
const scopeCMS = {enum:['demolitions','combined_v1','combined_v2']};
const scopeHLL = {enum:['demolitions','reports_v1','reports_v2','combined_v1','combined_v2']};
const specs = [
 ['pds_minhash_metrics',['scope'],{scope:scopeMH,possible_pairs:count,exact_pairs:count,retrieved_pairs:count,true_positives:count,false_positives:count,false_negatives:count,precision:fraction,recall:fraction,f1_score:fraction}],
 ['pds_minhash_matches',['scope','incident_id','report_id'],{scope:scopeMH,incident_id:str,report_id:str,jaccard_similarity:fraction,report_set:{enum:['baseline','additional']},review_status:{enum:['unverified']}}],
 ['pds_minhash_exact',['scope','incident_id','report_id'],{scope:scopeMH,incident_id:str,report_id:str,exact_similarity:fraction}],
 ['pds_cms_metrics',['scope'],{scope:scopeCMS,total_token_entries:count,unique_tokens:count,mean_absolute_error:number,mean_relative_error:number,cms_serialized_bytes:count,bound_violations:count}],
 ['pds_cms_frequencies',['scope','token'],{scope:scopeCMS,token:str,exact_count:count,estimated_count:count,absolute_error:count,relative_error:number,is_domain_term:{bsonType:'bool'}}],
 ['pds_cms_sketches',['scope'],{scope:scopeCMS,sketch_bytes:{bsonType:'binData'}}],
 ['pds_hll_metrics',['scope'],{scope:scopeHLL,exact_distinct:count,estimated_distinct:count,absolute_error:count,relative_error:number,hll_serialized_bytes:count}],
 ['pds_hll_sketches',['scope'],{scope:scopeHLL,sketch:{bsonType:'binData'}}],
 ['pds_hll_merged',['scope'],{scope:{enum:['combined_v2']},exact_distinct:count,merged_estimate:count,absolute_error:count,relative_error:number,sketch:{bsonType:'binData'}}]
];
const existing = v2.getCollectionNames();
if (!base.every(n=>existing.includes(n))) throw new Error('Initialize and load Part 5 batch collections first');
if (existing.some(n=>!base.includes(n)&&!specs.some(s=>s[0]===n))) throw new Error('Unexpected V2 collection; inspect before continuing');
for (const [name,keys,properties] of specs) {
 const validator={$jsonSchema:{bsonType:'object',required:Object.keys(properties),properties}};
 if (!v2.getCollectionNames().includes(name)) {
   const r=v2.createCollection(name,{validator,validationLevel:'strict',validationAction:'error'});
   if(r.ok!==1) throw new Error('Create failed: '+name);
 } else {
   const opts=v2.getCollectionInfos({name})[0].options;
   if(EJSON.stringify(opts.validator)!==EJSON.stringify(validator) || opts.validationLevel!=='strict' || opts.validationAction!=='error') throw new Error('Existing validator differs: '+name);
 }
 v2.getCollection(name).createIndex(Object.fromEntries(keys.map(k=>[k,1])),{name:'uq_business_key',unique:true});
 print('[PASS] '+name);
}
print('PART5_PDS_INIT_PASSED: 9 algorithm collections in maawa_v2');
