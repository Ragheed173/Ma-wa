// One-time initialization, local V2 only. Never run against Atlas.
const v2 = db.getSiblingDB('maawa_v2');
const specs = [
  ['ii_additional', ['source_id'], {source_id:{bsonType:'string'},event_id:{bsonType:'string'},source:{enum:['insecurity_insight']},in_baseline:{enum:[false]},event_date:{bsonType:'string'},region:{enum:['West Bank','East Jerusalem']},themes:{bsonType:'array',minItems:1,uniqueItems:true,items:{enum:['food','water','health']}}}],
  ['ii_monthly_region', ['month','region'], {month:{bsonType:'string',pattern:'^[0-9]{4}-[0-9]{2}$'},region:{enum:['West Bank','East Jerusalem']},distinct_publisher_ids:{bsonType:['int','long'],minimum:1}}],
  ['ii_monthly_theme', ['month','region','theme'], {month:{bsonType:'string',pattern:'^[0-9]{4}-[0-9]{2}$'},region:{enum:['West Bank','East Jerusalem']},theme:{enum:['food','water','health']},publisher_ids_in_theme:{bsonType:['int','long'],minimum:1}}],
  ['camp_damage_assessments', ['assessment_id'], {assessment_id:{bsonType:'string'},source:{enum:['unosat']},product_id:{enum:['4242']},camp_name:{enum:['Jenin Camp','Tulkarm Camp','Nur Shams Camp']},assessment_date:{bsonType:'string'},field_validated:{enum:[false]},total_affected_structures:{bsonType:['int','long'],minimum:0}}],
  ['ocha_additional_candidates', ['report_id'], {report_id:{bsonType:'string'},source:{enum:['ocha_humanitarian_situation_reports']},region:{enum:['West Bank']},report_date:{bsonType:'string'},description:{bsonType:'string',minLength:1},exact_text_in_baseline:{enum:[false]}}],
  ['ocha_publication_counts', ['report_date'], {report_date:{bsonType:'string'},candidate_texts:{bsonType:['int','long'],minimum:1}}]
];
if (v2.getCollectionNames().length !== 0) throw new Error('Expected empty maawa_v2; existing collections left unchanged. Do not drop them.');
for (const [name, keys, properties] of specs) {
  const validator = {$jsonSchema:{bsonType:'object',required:Object.keys(properties),properties}};
  const result = v2.createCollection(name,{validator,validationLevel:'strict',validationAction:'error'});
  if (result.ok !== 1) throw new Error(`Create failed: ${name}`);
  v2.getCollection(name).createIndex(Object.fromEntries(keys.map(k=>[k,1])),{name:'uq_business_key',unique:true});
  print(`[PASS] ${name}: validator and unique business key`);
}
v2.ii_additional.createIndex({event_date:1,region:1});
v2.ii_additional.createIndex({themes:1,event_date:1});
v2.camp_damage_assessments.createIndex({camp_name:1,assessment_date:1});
v2.ocha_additional_candidates.createIndex({report_date:1});
print('PART5_MONGO_INIT_PASSED: 6 collections in maawa_v2');
