// Ma'wa local MongoDB initialization. Run as the database administrator.
// Creates/updates key validators and indexes; does not delete or insert data.
(() => {
  const database = db.getSiblingDB('maawa');
  const S = { bsonType: 'string', minLength: 1 };
  const M = { bsonType: 'string', pattern: '^[0-9]{4}-(0[1-9]|1[0-2])$' };
  const D = { bsonType: 'date' };
  const I = { bsonType: ['int', 'long'] };
  const N = { bsonType: ['double', 'int', 'long', 'decimal'] };
  const configs = [
    ['daily_demolitions', {window_start:D, window_end:D, governorate:S}, 863],
    ['daily_protection', {window_start:D, window_end:D, camp_name:S}, 740],
    ['monthly_demolitions', {month:M, governorate:S}, 230],
    ['monthly_protection', {month:M, camp_name:S}, 116],
    ['monthly_regional_context', {month:M, governorate:S}, 90],
    ['minhash_matches', {incident_id:S, report_id:S}, 13],
    ['minhash_metrics', {hash_tables:I, seed:I, similarity_threshold:N}, 1],
    ['minhash_stability', {hash_tables:I, similarity_threshold:N}, 1],
    ['cms_frequencies', {token:S}, 4496],
    ['cms_domain_frequencies', {token:S}, 10],
    ['cms_metrics', {epsilon:N, confidence:N, seed:I}, 1],
    ['cms_sketch', {epsilon:N, confidence:N, seed:I}, 1],
    ['hll_metrics', {scope:S, lg_config_k:I}, 3],
    ['hll_sketches', {scope:S, lg_config_k:I}, 3],
    ['hll_merged', {lg_config_k:I}, 1],
    ['algorithm_manifest', {dataset:S}, 10]
  ];
  function check(result, context) {
    if (!result || result.ok !== 1) throw new Error(context + ': ' + EJSON.stringify(result));
  }
  for (const [name, fields, expected] of configs) {
    const keys = Object.keys(fields);
    const validator = {$jsonSchema: {bsonType:'object', required:keys, properties:fields}};
    const options = {validator, validationLevel:'strict', validationAction:'error'};
    if (database.getCollectionInfos({name}).length === 0) {
      check(database.createCollection(name, options), 'create ' + name);
    } else {
      check(database.runCommand({collMod:name, ...options}), 'validate ' + name);
    }
    const c = database.getCollection(name);
    const index = Object.fromEntries(keys.map(key => [key, 1]));
    c.createIndex(index, {name:'uq_business_key', unique:true});
    const found = c.getIndexes().find(x => x.name === 'uq_business_key');
    if (!found || found.unique !== true || JSON.stringify(found.key) !== JSON.stringify(index)) {
      throw new Error('Unique index mismatch: ' + name);
    }
    print(`${name}: ${c.countDocuments({})} documents (expected after loading: ${expected}), unique index OK`);
  }
  // Secondary indexes for expected API query patterns.
  database.daily_demolitions.createIndex({governorate:1, window_start:1}, {name:'idx_governorate_day'});
  database.daily_protection.createIndex({camp_name:1, window_start:1}, {name:'idx_camp_day'});
  database.monthly_demolitions.createIndex({governorate:1, month:1}, {name:'idx_governorate_month'});
  database.monthly_protection.createIndex({camp_name:1, month:1}, {name:'idx_camp_month'});
  database.monthly_regional_context.createIndex({governorate:1, month:1}, {name:'idx_region_month'});
  database.minhash_matches.createIndex({date_plausible:1, jaccard_similarity:-1}, {name:'idx_candidate_review'});
  print(`Collections verified: ${configs.length}`);
  print(`Expected total documents after loading: ${configs.reduce((sum, item) => sum + item[2], 0)}`);
  print('Maawa MongoDB schema initialization PASSED!');
})();
