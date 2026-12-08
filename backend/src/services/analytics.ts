import { z } from 'zod';
import { Long, type Document } from 'mongodb';
import { AnalyticsRepository, demolitionFields, protectionFields } from '../repositories/analytics.js';

const governorate = z.enum(['Jerusalem','Tulkarm','Hebron','Jenin','Nablus','Bethlehem','Ramallah','Jericho','Tubas','Salfit','Qalqiliya']);
const camp = z.enum(['Jenin Camp','Nur Shams Camp','Tulkarm Camp']);
const month = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/);
const day = z.string().regex(/^\d{4}-\d{2}-\d{2}$/).refine(s => {
  const d = new Date(`${s}T00:00:00Z`);
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0,10) === s;
}, 'Invalid calendar date');
const pagination = {
  limit: z.string().regex(/^\d{1,4}$/).transform(Number).pipe(z.number().int().min(1).max(1000)).optional(),
  offset: z.string().regex(/^\d{1,7}$/).transform(Number).pipe(z.number().int().min(0).max(1000000)).optional(),
};
const monthRange = { from: month.optional(), to: month.optional() };
const dayRange = { from: day.optional(), to: day.optional() };
const ordered = (v: { from?: string; to?: string }) => !v.from || !v.to || v.from <= v.to;
const orderedDay = (v: { from?: string; to?: string }) => !v.from || !v.to || v.from < v.to;
export const schemas = {
  overview: z.strictObject(monthRange).refine(ordered, 'from must not exceed to'),
  governorates: z.strictObject(monthRange).refine(ordered, 'from must not exceed to'),
  camps: z.strictObject(monthRange).refine(ordered, 'from must not exceed to'),
  demolitionMonthly: z.strictObject({...monthRange, governorate: governorate.optional(), ...pagination}).refine(ordered, 'from must not exceed to'),
  demolitionDaily: z.strictObject({...dayRange, governorate: governorate.optional(), ...pagination}).refine(orderedDay, 'from must precede to'),
  protectionMonthly: z.strictObject({...monthRange, camp_name: camp.optional(), ...pagination}).refine(ordered, 'from must not exceed to'),
  protectionDaily: z.strictObject({...dayRange, camp_name: camp.optional(), ...pagination}).refine(orderedDay, 'from must precede to'),
  context: z.strictObject({...monthRange, governorate: z.enum(['Jenin','Tulkarm']).optional(), ...pagination}).refine(ordered, 'from must not exceed to'),
  minhash: z.strictObject({governorate: governorate.optional(), date_plausible: z.enum(['true','false']).optional(), ...pagination}),
  cms: z.strictObject({}),
  hll: z.strictObject({}),
};
type Range = { from?: string; to?: string };
type ListQuery = Range & { governorate?: string; camp_name?: string; limit?: number; offset?: number };
const historical = 'historical_snapshot';
const note = 'Monthly and algorithm outputs require separate refresh; missing source values are not zeros.';
function range(q: Range, daily = false): Document {
  const bounds: Document = {};
  if (q.from) bounds.$gte = daily ? new Date(`${q.from}T00:00:00Z`) : q.from;
  if (q.to) bounds[daily ? '$lt' : '$lte'] = daily ? new Date(`${q.to}T00:00:00Z`) : q.to;
  return Object.keys(bounds).length ? { [daily ? 'window_start' : 'month']: bounds } : {};
}
function page(q: { limit?: number; offset?: number }) { return {limit: q.limit ?? 200, offset: q.offset ?? 0}; }
function emptyTotals(fields: string[]) { return {source_rows: 0, ...Object.fromEntries(fields.map(f => [f, null]))}; }
// Convert BSON Long explicitly, preserving integers outside JS safe range as strings.
export function jsonSafe(value: unknown): unknown {
  if (Long.isLong(value)) {
    const n = value.toNumber();
    return Number.isSafeInteger(n) ? n : value.toString();
  }
  if (value instanceof Date) return value.toISOString();
  if (Array.isArray(value)) return value.map(jsonSafe);
  if (value !== null && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k,v]) => [k,jsonSafe(v)]));
  return value;
}
export class AnalyticsService {
  constructor(private readonly repo: AnalyticsRepository) {}
  async overview(q: Range) {
    const [d,p] = await Promise.all([
      this.repo.summarize('monthly_demolitions', range(q), demolitionFields),
      this.repo.summarize('monthly_protection', range(q), protectionFields),
    ]);
    return { data: {demolitions: d[0] ?? emptyTotals(demolitionFields), protection: p[0] ?? emptyTotals(protectionFields)}, meta: {mode:historical, filters:q, note, demolition_scope:'all covered governorates', protection_scope:'three target camps'} };
  }
  async grouped(q: Range, protection: boolean) {
    const data = await this.repo.summarize(protection ? 'monthly_protection':'monthly_demolitions',range(q),protection ? protectionFields:demolitionFields,protection ? 'camp_name':'governorate');
    return {data, meta:{mode:historical,filters:q,note}};
  }
  async timeline(q: ListQuery, collection: string, location: 'governorate'|'camp_name', daily: boolean) {
    const filter = range(q,daily);
    if (q[location]) filter[location] = q[location];
    const paging = page(q);
    const sort: Document = {[daily?'window_start':'month']:1,[location]:1};
    if (daily) sort.window_end = 1;
    const result = await this.repo.page(collection,filter,sort,paging);
    return {data:result.rows,meta:{mode:daily?'daily_aggregates':historical, filters:q, ...paging,total:result.total, note:collection==='monthly_regional_context'?'Same region/month is not incident matching. Missing source data remain null.':note}};
  }
  async minhash(q: z.infer<typeof schemas.minhash>) {
    const filter: Document = {};
    if(q.governorate) filter.governorate=q.governorate;
    if(q.date_plausible !== undefined) filter.date_plausible=q.date_plausible==='true';
    const paging = page(q);
    const [result, metrics, stability, nonnegative, negative] = await Promise.all([
      this.repo.page('minhash_matches',filter,{jaccard_similarity:-1,incident_id:1,report_id:1},paging),
      this.repo.one('minhash_metrics'),this.repo.one('minhash_stability'),
      this.repo.count('minhash_matches',{date_plausible:true}),this.repo.count('minhash_matches',{date_plausible:false}),
    ]);
    return {data:{candidates:result.rows,metrics,stability,publication_lags:{nonnegative,negative}},meta:{mode:historical,...paging,total:result.total,filters:q,note:'Unverified textual candidates. Metrics compare to exact Jaccard threshold, not verified incident matches. Metrics and lag totals are unfiltered.'}};
  }
  async cms() {
    const [frequencies,metrics]=await Promise.all([this.repo.all('cms_domain_frequencies',{exact_count:-1,token:1}),this.repo.one('cms_metrics')]);
    return {data:{frequencies,metrics},meta:{mode:historical,note:'Document frequency estimates, not counts of people or incidents.'}};
  }
  async hll() {
    const [metrics,merged]=await Promise.all([this.repo.all('hll_metrics',{scope:1}),this.repo.one('hll_merged',{_id:0,sketch:0})]);
    return {data:{metrics,merged},meta:{mode:historical,note:'Distinct token estimates, not unique people or incidents.'}};
  }
}
