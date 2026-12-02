// Historical acceptance test. Run separately as maawa_spark and maawa_backend.
// No changes to the 16 historical collections. Stop concurrent writers first.
(() => {
  const d = db.getSiblingDB('maawa');
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const n = x => Number(x);
  const specs = [
    ['daily_demolitions',863,['window_start','window_end','governorate']],
    ['daily_protection',740,['window_start','window_end','camp_name']],
    ['monthly_demolitions',230,['month','governorate']],
    ['monthly_protection',116,['month','camp_name']],
    ['monthly_regional_context',90,['month','governorate']],
    ['minhash_matches',13,['incident_id','report_id']],
    ['minhash_metrics',1,['hash_tables','seed','similarity_threshold']],
    ['minhash_stability',1,['hash_tables','similarity_threshold']],
    ['cms_frequencies',4496,['token']],
    ['cms_domain_frequencies',10,['token']],
    ['cms_metrics',1,['epsilon','confidence','seed']],
    ['cms_sketch',1,['epsilon','confidence','seed']],
    ['hll_metrics',3,['scope','lg_config_k']],
    ['hll_sketches',3,['scope','lg_config_k']],
    ['hll_merged',1,['lg_config_k']],
    ['algorithm_manifest',10,['dataset']]
  ];
  const status = d.runCommand({connectionStatus:1});
  check(status.ok === 1, 'connectionStatus failed');
  const users = status.authInfo.authenticatedUsers;
  const roles = status.authInfo.authenticatedUserRoles;
  check(users.length === 1 && users[0].db === 'maawa', 'Use a Maawa application account');
  const user = users[0].user;
  const expectedRole = {maawa_spark:'readWrite',maawa_backend:'read'}[user];
  check(expectedRole && roles.length === 1 && roles[0].db === 'maawa' && roles[0].role === expectedRole, 'Unexpected account role');
  print(`Authenticated: ${user} (${expectedRole})`);
  function expectCode(action, expected, title) {
    let code;
    try { action(); } catch (e) { code = n(e.code); }
    check(code === expected, `${title}: expected error ${expected}, received ${code}`);
    print(`${title}: error ${code} PASSED`);
  }
  function snapshotCounts() {
    let total = 0;
    const names = d.getCollectionNames().filter(x => !x.startsWith('system.')).sort();
    check(JSON.stringify(names) === JSON.stringify(specs.map(x => x[0]).sort()), 'Unexpected collection names; inspect leftover test collections');
    for (const [name, expected] of specs) {
      const count = d.getCollection(name).countDocuments({});
      check(count === expected, `${name}: expected ${expected}, actual ${count}`);
      total += count;
    }
    check(total === 6579, 'Historical total mismatch');
    print(`Historical snapshot: ${specs.length} collections, ${total} documents PASSED`);
  }
  snapshotCounts();
  if (user === 'maawa_backend') {
    // No document can match this filter, even if the permission configuration is wrong.
    expectCode(() => d.daily_demolitions.updateMany({_id:{$in:[]}}, {$set:{_permission_probe:true}}, {upsert:false}), 13, 'Backend write denied');
    snapshotCounts();
    print('Backend read-only acceptance PASSED!');
    return;
  }
  for (const [name, expected, keys] of specs) {
    const info = d.getCollectionInfos({name})[0];
    check(info && info.options && info.options.validator && info.options.validator.$jsonSchema, `Missing validator: ${name}`);
    const opts = info.options;
    check(opts.validationLevel === 'strict' && opts.validationAction === 'error', `Validation options: ${name}`);
    const schema = opts.validator.$jsonSchema;
    check(keys.every(k => schema.required.includes(k) && schema.properties[k]), `Missing required key: ${name}`);
    const c = d.getCollection(name);
    const index = c.getIndexes().find(x => x.name === 'uq_business_key');
    check(index && index.unique === true && JSON.stringify(Object.keys(index.key)) === JSON.stringify(keys) && keys.every(k => n(index.key[k]) === 1), `Business key index mismatch: ${name}`);
    check(c.countDocuments({$nor:[opts.validator]}) === 0, `Existing schema violation: ${name}`);
    const groupKey = Object.fromEntries(keys.map(k => [k,'$'+k]));
    check(c.aggregate([{$group:{_id:groupKey,n:{$sum:1}}},{$match:{n:{$gt:1}}},{$limit:1}]).toArray().length === 0, `Duplicate business keys: ${name}`);
    print(`${name}: ${expected} documents; schema and unique key PASSED`);
  }
  const manifest = d.algorithm_manifest.find({}).toArray();
  const expectedManifest = specs.slice(5,-1);
  check(manifest.length === expectedManifest.length && expectedManifest.every(([name,count]) => manifest.some(r => r.dataset === name && n(r.row_count) === count)), 'Algorithm manifest mismatch');
  print('Algorithm manifest consistency PASSED');
  const cms = d.cms_sketch.aggregate([{$project:{_id:0,type:{$type:'$sketch_bytes'},bytes:{$binarySize:'$sketch_bytes'},total_count:1}}]).toArray();
  check(cms.length === 1 && cms[0].type === 'binData' && n(cms[0].bytes) === 74780 && n(cms[0].total_count) === 112665,'CMS binary mismatch');
  const hll = d.hll_sketches.aggregate([{$project:{_id:0,scope:1,lg_config_k:1,estimated_distinct:1,type:{$type:'$sketch'},bytes:{$binarySize:'$sketch'}}}]).toArray();
  const hllExpected = {demolitions:4512,ocha_reports:1930,combined:4981};
  check(hll.length === 3 && Object.keys(hllExpected).every(scope => hll.some(r => r.scope === scope && r.type === 'binData' && n(r.bytes) === 16424 && n(r.lg_config_k) === 14 && n(r.estimated_distinct) === hllExpected[scope])), 'HLL binary mismatch');
  const merged = d.hll_merged.aggregate([{$project:{_id:0,lg_config_k:1,merged_estimate:1,serialized_bytes:1,type:{$type:'$sketch'},bytes:{$binarySize:'$sketch'}}}]).toArray();
  check(merged.length === 1 && merged[0].type === 'binData' && n(merged[0].bytes) > 0 && n(merged[0].bytes) === n(merged[0].serialized_bytes) && n(merged[0].lg_config_k) === 14 && n(merged[0].merged_estimate) === 4981,'Merged HLL binary mismatch');
  print('Binary payloads: CMS=74780 bytes; HLL=3 x 16424 bytes; merged HLL size verified');
  // Copy a real validator/index definition to an isolated temporary collection.
  const name = '_acceptance_' + new ObjectId().toHexString();
  const c = d.getCollection(name);
  const opts = d.getCollectionInfos({name:'daily_demolitions'})[0].options;
  const key = d.daily_demolitions.getIndexes().find(x => x.name === 'uq_business_key').key;
  let created = false;
  try {
    const result = d.createCollection(name,{validator:opts.validator,validationLevel:'strict',validationAction:'error'});
    check(result.ok === 1,'Create acceptance collection failed');
    created = true;
    c.createIndex(key,{name:'uq_business_key',unique:true});
    const doc = {window_start:new Date('2025-01-01T00:00:00Z'),window_end:new Date('2025-01-02T00:00:00Z'),governorate:'SYNTHETIC_TEST',incident_records:1,total_structures:2,total_displaced:3};
    check(c.insertOne(doc).acknowledged,'Spark write failed');
    check(c.countDocuments({}) === 1,'Spark read-back failed');
    print('Spark actual write and read PASSED');
    const { _id, ...duplicate } = doc;
    expectCode(() => c.insertOne(duplicate),11000,'Compound unique index rejection');
    expectCode(() => c.insertOne({window_start:'invalid date',window_end:doc.window_end,governorate:'SYNTHETIC_INVALID'}),121,'Schema type rejection');
    expectCode(() => c.insertOne({window_start:doc.window_start,window_end:doc.window_end}),121,'Required key rejection');
    check(c.countDocuments({}) === 1,'Unexpected test document count');
  } finally {
    if (created) { check(c.drop() === true,'Temporary collection cleanup failed'); print('Temporary collection removed'); }
  }
  snapshotCounts();
  print('Spark storage and schema acceptance PASSED!');
})();
