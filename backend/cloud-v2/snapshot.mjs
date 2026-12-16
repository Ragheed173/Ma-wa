import { gunzipSync } from 'node:zlib';

// Immutable allowlisted analytical rows, extracted from the reviewed local V2
// MongoDB snapshot. No raw events, narrative text, IDs or binary sketches.
const schemas = Object.freeze({
  ii_monthly_region: 'month region distinct_publisher_ids',
  ii_monthly_theme: 'month region theme publisher_ids_in_theme',
  camp_damage_assessments: 'camp_name governorate assessment_date report_date destroyed_structures severely_damaged_structures moderately_damaged_structures total_affected_structures affected_share_pct_approx field_validated source_page source_url',
  ocha_publication_counts: 'report_date candidate_texts',
  pds_minhash_metrics: 'scope hash_tables seed similarity_threshold possible_pairs exact_pairs retrieved_pairs true_positives false_positives false_negatives true_negatives precision recall f1_score vocabulary_size exact_seconds preparation_seconds join_seconds',
  pds_cms_metrics: 'scope epsilon confidence seed total_token_entries unique_tokens width depth mean_absolute_error max_absolute_error mean_relative_error domain_mean_relative_error error_bound bound_violations exact_payload_bytes cms_serialized_bytes exact_seconds cms_seconds query_seconds',
  pds_cms_frequencies: 'scope token exact_count estimated_count absolute_error relative_error is_domain_term',
  pds_hll_metrics: 'scope lg_config_k token_entries exact_distinct estimated_distinct absolute_error relative_error exact_payload_bytes hll_serialized_bytes exact_seconds hll_seconds',
  pds_hll_merged: 'scope lg_config_k exact_distinct merged_estimate absolute_error relative_error',
});
const literals = {
  region: ['West Bank', 'East Jerusalem'],
  theme: ['food','water','health'],
  scope: ['combined_v1','combined_v2','demolitions','reports_v1','reports_v2','v1','v2'],
  token: ['camp','demolished','demolition','displaced','house','jenin','palestinian','shams','structures','tulkarm'],
  camp_name: ['Jenin Camp','Nur Shams Camp','Tulkarm Camp'],
  governorate: ['Jenin','Tulkarm'],
  source_url: ['https://unosat.org/static/unosat_filesystem/4242/OCHA-CBPF-OPT-035_UNOSAT_CE20231007PSE_WestBank_RefugeeCamps_CDA_SA_20260205.pdf'],
};
function validateField(key, value) {
  if (Object.hasOwn(literals,key)) return literals[key].includes(value);
  if (key==='month') return typeof value==='string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(value);
  if (key==='assessment_date'||key==='report_date') return typeof value==='string' && /^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00))?$/.test(value);
  if (key==='is_domain_term') return value===true;
  if (key==='field_validated') return typeof value==='boolean';
  return value===null || (typeof value==='number' && Number.isFinite(value));
}
export function loadSnapshot(encoded) {
  if (!encoded || encoded.length>200000) throw new Error('Public aggregate snapshot missing or oversized');
  const data=JSON.parse(gunzipSync(Buffer.from(encoded,'base64'),{maxOutputLength:1000000}));
  const tables={};
  if (Object.keys(data).length!==Object.keys(schemas).length) throw new Error('Unexpected collections');
  for (const [name,schema] of Object.entries(schemas)) {
    const fields=schema.split(' ');
    if (!Array.isArray(data[name])||!data[name].length||data[name].length>2000) throw new Error('Missing or oversized public collection: '+name);
    tables[name]=Object.freeze(data[name].map(row=>{
      if (row===null||typeof row!=='object'||Object.keys(row).length!==fields.length||
          !fields.every(f=>Object.hasOwn(row,f)&&validateField(f,row[f]))) throw new Error('Disallowed public snapshot row in '+name);
      return Object.freeze(Object.fromEntries(fields.map(f=>[f,row[f]])));
    }));
  }
  return Object.freeze(tables);
}
function matching(row,filter) {
  return Object.entries(filter).every(([k,v])=>{
    if (typeof v==='object'&&v!==null) {
      return (v.$gte===undefined||row[k]>=v.$gte)&&(v.$lte===undefined||row[k]<=v.$lte);
    }
    return row[k]===v;
  });
}
export function snapshotDb(tables) {
  return {collection(name) {
    if (!Object.hasOwn(tables,name)) throw new Error('Restricted public collection');
    return {find(filter,{projection}) {
      const filtered=tables[name].filter(row=>matching(row,filter));
      return {sort(order) {
        const sorted=filtered.sort((a,b)=>{
          for (const [k,direction] of Object.entries(order)) {
            if (a[k]<b[k]) return -direction;
            if (a[k]>b[k]) return direction;
          }
          return 0;
        });
        return {async toArray() {
          return sorted.map(row=>Object.fromEntries(Object.keys(projection).filter(k=>projection[k]===1&&Object.hasOwn(row,k)).map(k=>[k,row[k]])));
        }};
      }};
    }};
  }};
}
