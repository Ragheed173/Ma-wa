// Ma'wa: read-only analytical queries and regression checks for the historical snapshot.
// Run with maawa_backend. No inserts, updates, deletes, or aggregation write stages.
(() => {
  const d = db.getSiblingDB('maawa');
  const fail = message => { throw new Error(message); };
  const check = (condition, message) => { if (!condition) fail(message); };
  const n = value => Number(value);
  const show = (title, data) => { print('\n' + title); printjson(data); };
  const status = d.runCommand({connectionStatus:1});
  check(status.ok === 1 && status.authInfo.authenticatedUsers.some(u => u.user === 'maawa_backend' && u.db === 'maawa'), 'Use the backend account');
  check(status.authInfo.authenticatedUserRoles.length === 1 && status.authInfo.authenticatedUserRoles[0].role === 'read' && status.authInfo.authenticatedUserRoles[0].db === 'maawa', 'Unexpected backend role');
  print('Backend read role verified');

  const expectedCounts = {daily_demolitions:863,daily_protection:740,monthly_demolitions:230,monthly_protection:116,monthly_regional_context:90,minhash_matches:13,minhash_metrics:1,minhash_stability:1,cms_frequencies:4496,cms_domain_frequencies:10,cms_metrics:1,cms_sketch:1,hll_metrics:3,hll_sketches:3,hll_merged:1,algorithm_manifest:10};
  let total = 0;
  for (const [name, expected] of Object.entries(expectedCounts)) {
    const count = d.getCollection(name).countDocuments({});
    check(count === expected, name + ': unexpected count ' + count);
    total += count;
  }
  check(total === 6579, 'Unexpected total documents');
  print('Historical counts: 16 collections, 6579 documents PASSED');

  // Q1: headline totals, never sum daily and monthly tables together.
  function totals(collection, fields) {
    const group = {_id:null};
    for (const field of fields) group[field] = {$sum:'$' + field};
    const row = d.getCollection(collection).aggregate([{$group:group},{$project:{_id:0}}]).toArray()[0];
    return fields.map(field => n(row[field]));
  }
  const df = ['incident_records','total_structures','total_displaced'];
  const pf = ['protection_records','destruction_reports','damage_reports','unknown_destruction_records'];
  const demolition = totals('monthly_demolitions',df);
  const protection = totals('monthly_protection',pf);
  check(JSON.stringify(demolition) === '[1117,3588,6384]', 'Demolition totals');
  check(JSON.stringify(protection) === '[1064,4,403,0]', 'Protection totals');
  check(JSON.stringify(totals('daily_demolitions',df)) === JSON.stringify(demolition),'Daily demolition mismatch');
  check(JSON.stringify(totals('daily_protection',['protection_records','total_destruction_reports','total_damage_reports','unknown_destruction_records'])) === JSON.stringify(protection),'Daily protection mismatch');
  show('Q1 | Demolition totals (all covered governorates)',Object.fromEntries(df.map((k,i)=>[k,demolition[i]])));
  show('Q1 | Protection totals (target camps only)',Object.fromEntries(pf.map((k,i)=>[k,protection[i]])));

  // Q2: camp breakdown; reports are indicators, not counts of destroyed homes.
  const camps = d.monthly_protection.aggregate([
    {$group:{_id:'$camp_name',protection_records:{$sum:'$protection_records'},destruction_reports:{$sum:'$destruction_reports'},damage_reports:{$sum:'$damage_reports'}}},
    {$sort:{protection_records:-1}},{$project:{_id:0,camp_name:'$_id',protection_records:1,destruction_reports:1,damage_reports:1}}
  ]).toArray();
  const expectedCamps = {'Jenin Camp':[400,2,155],'Nur Shams Camp':[340,2,136],'Tulkarm Camp':[324,0,112]};
  check(camps.length === 3,'Camp count');
  for(const c of camps) check(JSON.stringify([n(c.protection_records),n(c.destruction_reports),n(c.damage_reports)]) === JSON.stringify(expectedCamps[c.camp_name]),'Camp totals: '+c.camp_name);
  show('Q2 | Camp breakdown',camps);

  // Q3: governorate ranking and time-series filter example.
  show('Q3 | Displacement totals by governorate',d.monthly_demolitions.aggregate([
    {$group:{_id:'$governorate',incident_records:{$sum:'$incident_records'},total_structures:{$sum:'$total_structures'},total_displaced:{$sum:'$total_displaced'}}},
    {$sort:{total_displaced:-1,_id:1}},{$project:{_id:0,governorate:'$_id',incident_records:1,total_structures:1,total_displaced:1}}
  ]).toArray());
  const filter = {governorate:'Jenin',month:{$gte:'2025-01',$lte:'2025-12'}};
  const timeline = d.monthly_demolitions.find(filter,{_id:0}).sort({month:1}).toArray();
  show('Q4 | Jenin monthly demolition series, 2025 (governorate, not camp)',timeline);
  const daily = d.daily_demolitions.find({governorate:'Jenin',window_start:{$gte:new Date('2025-01-01T00:00:00Z'),$lt:new Date('2026-01-01T00:00:00Z')}},{_id:0}).sort({window_start:1}).limit(5).toArray();
  show('Q5 | Jenin daily series, first 5 matching rows',daily);

  // Q6: separate sources; null denotes unavailable source coverage.
  const regional = d.monthly_regional_context.find({},{_id:0}).sort({governorate:1,month:1}).toArray();
  let both=0, demolitionOnly=0, protectionOnly=0;
  for (const r of regional) {
    check(typeof r.has_demolition_data === 'boolean' && typeof r.has_protection_data === 'boolean','Missing source flags');
    check(r.has_demolition_data || r.has_protection_data,'Neither source present');
    for(const field of df) check(r.has_demolition_data ? r[field] != null : r[field] == null,'Demolition coverage mismatch');
    for(const field of pf.slice(0,3)) check(r.has_protection_data ? r[field] != null : r[field] == null,'Protection coverage mismatch');
    if(r.has_demolition_data && r.has_protection_data) both++;
    else if(r.has_demolition_data) demolitionOnly++;
    else protectionOnly++;
  }
  show('Q6 | Regional source coverage',{both,demolitionOnly,protectionOnly});
  show('Q6 | Regional context sample (not matched incidents)',regional.slice(0,5));

  // Q7: similarity candidates only, never confirmed real-world linkages.
  const plausible = d.minhash_matches.find({date_plausible:true},{_id:0}).sort({jaccard_similarity:-1,incident_id:1,report_id:1}).toArray();
  const implausible = d.minhash_matches.countDocuments({date_plausible:false});
  check(plausible.length === 11 && implausible === 2,'MinHash lag split');
  check(d.minhash_matches.countDocuments({review_status:'unverified'}) === 13,'MinHash review status');
  show('Q7 | Nonnegative publication lag candidates (unverified)',plausible);
  show('Q7 | MinHash threshold retrieval metrics',d.minhash_metrics.findOne({},{_id:0}));

  // Q8: document frequency, not number of incidents or people.
  const cms = d.cms_domain_frequencies.find({},{_id:0,token:1,exact_count:1,estimated_count:1,absolute_error:1}).sort({exact_count:-1,token:1}).toArray();
  const expectedWords = {demolition:[917,924],demolished:[907,909],palestinian:[490,492],displaced:[457,461],structures:[456,466],house:[395,396],camp:[63,63],jenin:[55,56],tulkarm:[41,42],shams:[12,13]};
  check(cms.length === 10,'CMS domain size');
  for (const r of cms) check(JSON.stringify([n(r.exact_count),n(r.estimated_count)]) === JSON.stringify(expectedWords[r.token]),'CMS word: '+r.token);
  show('Q8 | CMS domain document frequencies',cms);
  show('Q8 | CMS selected metrics',d.cms_metrics.findOne({},{_id:0}));

  // Q9: distinct tokens, not distinct people or incidents.
  const hll = d.hll_metrics.find({lg_config_k:14},{_id:0,scope:1,exact_distinct:1,estimated_distinct:1,relative_error:1,hll_serialized_bytes:1}).sort({scope:1}).toArray();
  const expectedHll = {demolitions:[4496,4512],ocha_reports:[1926,1930],combined:[4981,4981]};
  check(hll.length === 3,'HLL scope count');
  for (const r of hll) check(JSON.stringify([n(r.exact_distinct),n(r.estimated_distinct)]) === JSON.stringify(expectedHll[r.scope]),'HLL scope: '+r.scope);
  const merged = d.hll_merged.findOne({lg_config_k:14},{_id:0,merged_estimate:1});
  check(merged && n(merged.merged_estimate) === 4981,'HLL merged estimate');
  show('Q9 | HLL distinct token estimates',hll);
  show('Q9 | HLL merged estimate',merged);

  // Q10: inspect natural query plan and explicit index availability; no timing claims.
  function summarize(ex) {
    const indexes = new Set();
    function walk(x) { if (!x || typeof x !== 'object') return; if (x.indexName) indexes.add(x.indexName); for (const value of Object.values(x)) walk(value); }
    walk(ex.queryPlanner.winningPlan);
    return {indexes:[...indexes],nReturned:ex.executionStats.nReturned,totalKeysExamined:ex.executionStats.totalKeysExamined,totalDocsExamined:ex.executionStats.totalDocsExamined,executionTimeMillis:ex.executionStats.executionTimeMillis};
  }
  const natural = summarize(d.monthly_demolitions.find(filter).sort({month:1}).explain('executionStats'));
  const hinted = summarize(d.monthly_demolitions.find(filter).sort({month:1}).hint('idx_governorate_month').explain('executionStats'));
  check(hinted.indexes.includes('idx_governorate_month'),'Expected index not used with hint');
  check(n(natural.nReturned) === timeline.length && n(hinted.nReturned) === timeline.length,'Explain row count');
  show('Q10 | Natural query plan',natural);
  show('Q10 | Explicit index plan',hinted);
  print('\nDaily/monthly totals, camp totals, source coverage, algorithm metrics and query plans PASSED');
  print('Maawa MongoDB Analytical Queries PASSED!');
})();
