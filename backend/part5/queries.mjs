// Local research snapshot. Explicit projections; no raw text or binary sketches.
const REGIONS = ['West Bank', 'East Jerusalem'];
const THEMES = ['food', 'water', 'health'];
const MINHASH = ['scope','hash_tables','seed','similarity_threshold','possible_pairs','exact_pairs','retrieved_pairs','true_positives','false_positives','false_negatives','true_negatives','precision','recall','f1_score','vocabulary_size','exact_seconds','preparation_seconds','join_seconds'];
const CMS = ['scope','epsilon','confidence','seed','total_token_entries','unique_tokens','width','depth','mean_absolute_error','max_absolute_error','mean_relative_error','domain_mean_relative_error','error_bound','bound_violations','exact_payload_bytes','cms_serialized_bytes','exact_seconds','cms_seconds','query_seconds'];
const HLL = ['scope','lg_config_k','token_entries','exact_distinct','estimated_distinct','absolute_error','relative_error','exact_payload_bytes','hll_serialized_bytes','exact_seconds','hll_seconds'];
const DAMAGE = ['camp_name','governorate','assessment_date','report_date','destroyed_structures','severely_damaged_structures','moderately_damaged_structures','total_affected_structures','affected_share_pct_approx','field_validated','source_page','source_url'];
export class QueryError extends Error {}
export function parseFilters(params, allowed) {
  const q = {};
  for (const [k,v] of Object.entries(params)) {
    if (!allowed.includes(k) || typeof v !== 'string' || !v) throw new QueryError('Invalid or unknown query parameter: '+k);
    if ((k === 'from' || k === 'to') && !/^\d{4}-(0[1-9]|1[0-2])$/.test(v)) throw new QueryError('Expected YYYY-MM');
    if (k === 'region' && !REGIONS.includes(v)) throw new QueryError('Unknown region');
    if (k === 'theme' && !THEMES.includes(v)) throw new QueryError('Unknown theme');
    q[k] = v;
  }
  if (q.from && q.to && q.from > q.to) throw new QueryError('from must not exceed to');
  const filter = {};
  if (q.from || q.to) filter.month = {...(q.from ? {$gte:q.from}:{}), ...(q.to ? {$lte:q.to}:{})};
  if (q.region) filter.region = q.region;
  if (q.theme) filter.theme = q.theme;
  return filter;
}
function read(db, name, fields, sort, filter={}) {
  return db.collection(name).find(filter,{projection:{_id:0,...Object.fromEntries(fields.map(f=>[f,1]))}}).sort(sort).toArray();
}
function sum(rows, field) {
  if (!rows.length) return null;
  return rows.reduce((a,r)=>{const n=Number(r[field]); if(!Number.isSafeInteger(n)||n<0||!Number.isSafeInteger(a+n)) throw new Error('Invalid snapshot count');return a+n;},0);
}
export async function query(db, route, params={}) {
  const scope = 'private historical research snapshot';
  let data, note;
  if (route === 'overview') {
    parseFilters(params,[]);
    const [monthly,damage,reports] = await Promise.all([
      read(db,'ii_monthly_region',['distinct_publisher_ids'],{month:1,region:1}),
      read(db,'camp_damage_assessments',['total_affected_structures'],{camp_name:1}),
      read(db,'ocha_publication_counts',['candidate_texts'],{report_date:1})]);
    data={additional_publisher_ids:sum(monthly,'distinct_publisher_ids'),camp_assessments:damage.length,affected_structures:sum(damage,'total_affected_structures'),additional_candidate_texts:sum(reports,'candidate_texts'),report_count:reports.length};
    note='Different units; never add incident IDs, affected structures, and report texts.';
  } else if (route === 'thematic/monthly') {
    const f=parseFilters(params,['from','to','region']);
    data=await read(db,'ii_monthly_region',['month','region','distinct_publisher_ids'],{month:1,region:1},f);
    note='Additional distinct publisher IDs relative to Protection baseline, not verified unique incidents.';
  } else if (route === 'thematic/themes') {
    const f=parseFilters(params,['from','to','region','theme']);
    data=await read(db,'ii_monthly_theme',['month','region','theme','publisher_ids_in_theme'],{month:1,region:1,theme:1},f);
    note='Theme totals are non-additive: one ID can have multiple themes. Missing coverage is not zero.';
  } else if (route === 'camp-damage') {
    parseFilters(params,[]); data=await read(db,'camp_damage_assessments',DAMAGE,{camp_name:1,assessment_date:1});
    note='UNOSAT preliminary assessments, not field validated, not incident or displacement counts.';
  } else if (route === 'reports/publications') {
    parseFilters(params,[]); data=await read(db,'ocha_publication_counts',['report_date','candidate_texts'],{report_date:1});
    note='Keyword-selected candidate text; publication date is not incident date. Manual review pending.';
  } else if (route === 'algorithms/minhash') {
    parseFilters(params,[]); data=await read(db,'pds_minhash_metrics',MINHASH,{scope:1});
    note='Precision/recall relative to exact Jaccard threshold, not verified event linkage.';
  } else if (route === 'algorithms/cms') {
    parseFilters(params,[]); const [metrics,frequencies]=await Promise.all([read(db,'pds_cms_metrics',CMS,{scope:1}),read(db,'pds_cms_frequencies',['scope','token','exact_count','estimated_count','absolute_error','relative_error'],{scope:1,token:1},{is_domain_term:true})]);
    data={metrics,frequencies}; note='Document frequency with within-document token deduplication. Serialized bytes are not total heap.';
  } else if (route === 'algorithms/hll') {
    parseFilters(params,[]); const [metrics,merged]=await Promise.all([read(db,'pds_hll_metrics',HLL,{scope:1}),read(db,'pds_hll_merged',['scope','lg_config_k','exact_distinct','merged_estimate','absolute_error','relative_error'],{scope:1})]);
    data={metrics,merged}; note='Distinct tokens, not people or incidents. Binary sketches excluded.';
  } else return null;
  return {data,meta:{scope,note,...(Array.isArray(data)?{total:data.length}:{})}};
}
