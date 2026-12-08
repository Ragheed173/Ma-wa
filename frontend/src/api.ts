export type Count = number | string | null;
export type MonthRange = {from: string; to: string};
export type Demolition = {source_rows: number; incident_records: Count; total_structures: Count; total_displaced: Count};
export type Protection = {source_rows: number; protection_records: Count; destruction_reports: Count; damage_reports: Count; unknown_destruction_records: Count};
export type Overview = {demolitions: Demolition; protection: Protection};
export type Governorate = Demolition & {governorate: string};
export type Camp = Protection & {camp_name: string};
export type Envelope<T> = {data: T; meta: {mode: string; note?: string; filters?: Record<string, unknown>; total?: number; demolition_scope?: string; protection_scope?: string}};
export async function getAnalytics<T>(path: string, range: MonthRange, signal: AbortSignal): Promise<Envelope<T>> {
  const query = new URLSearchParams();
  if (range.from) query.set('from', range.from);
  if (range.to) query.set('to', range.to);
  const suffix = query.toString();
  const response = await fetch(`/api/${path}${suffix ? `?${suffix}` : ''}`, {signal, headers: {Accept: 'application/json'}});
  if (!response.ok) throw new Error(`Request failed (HTTP ${response.status}). Check that the backend is running and the filters are valid.`);
  const body: Envelope<T> = await response.json();
  if (!body || !('data' in body) || !body.meta) throw new Error('Unexpected API response. Check the Vite proxy and backend.');
  return body;
}
export function formatCount(value: Count | undefined): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'string' && /^-?\d+$/.test(value)) return BigInt(value).toLocaleString('en-US');
  return typeof value === 'number' ? value.toLocaleString('en-US') : value;
}

export async function getDetails<T>(path: string, params: Record<string, string>, signal: AbortSignal): Promise<Envelope<T>> {
  const query = new URLSearchParams(Object.entries(params).filter(([,value])=>value!==''));
  const response = await fetch(`/api/${path}${query.size ? `?${query}` : ''}`, {signal, headers:{Accept:'application/json'}});
  if (!response.ok) throw new Error(`Request failed (HTTP ${response.status}). Check the backend and your filters.`);
  const body: Envelope<T> = await response.json();
  if (!body || !('data' in body) || !body.meta) throw new Error('Unexpected API response.');
  return body;
}
