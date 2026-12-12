export type Count = number | string | null | undefined;
export type Scope = { from: string; to: string; region: string; theme: string };
export type Monthly = { month: string; region: string; distinct_publisher_ids: Count };
export type Themed = { month: string; region: string; theme: string; publisher_ids_in_theme: Count };
export const emptyScope: Scope = {from:'', to:'', region:'', theme:''};
export function numeric(value: Count): number | null {
  if (value === null || value === undefined || (typeof value === 'string' && value.trim() === '')) return null;
  const n = Number(value); return Number.isFinite(n) && n >= 0 ? n : null;
}
export function sumKnown<T>(rows: T[], pick: (row: T) => Count): number | null {
  if (!rows.length) return null;
  const nums = rows.map(r=>numeric(pick(r)));
  if (nums.some(n=>n===null)) return null;
  return nums.reduce<number>((sum,n)=>sum+(n??0),0);
}
export function filterParams(scope: Scope, withTheme = false): string {
  const params = new URLSearchParams();
  for(const key of ['from','to','region',...(withTheme?['theme']:[])] as (keyof Scope)[]) if(scope[key]) params.set(key,scope[key]);
  return params.size?'?'+params.toString():'';
}
export function validScope(scope: Scope): boolean {
  const month=/^\d{4}-(0[1-9]|1[0-2])$/;
  return (!scope.from||month.test(scope.from)) && (!scope.to||month.test(scope.to)) && (!scope.from||!scope.to||scope.from<=scope.to) && ['','West Bank','East Jerusalem'].includes(scope.region) && ['','food','water','health'].includes(scope.theme);
}
function index(month: string): number {const [y,m]=month.split('-').map(Number);return y*12+m-1;}
function monthAt(i:number): string {return `${String(Math.floor(i/12)).padStart(4,'0')}-${String(i%12+1).padStart(2,'0')}`;}
// Last 24 calendar months of the selected/observed range. A gap is null, never zero.
export function monthlySeries(rows: Monthly[], scope: Pick<Scope,'from'|'to'>, maxMonths=24) {
  if(!rows.length) return [];
  const months=rows.map(r=>r.month).sort();
  const end=index(scope.to||months[months.length-1]);
  const start=Math.max(index(scope.from||months[0]),end-maxMonths+1);
  if(!Number.isFinite(start)||!Number.isFinite(end)||start>end) return [];
  const grouped=new Map<string,Monthly[]>();
  for(const r of rows){const group=grouped.get(r.month)??[];group.push(r);grouped.set(r.month,group);}
  return Array.from({length:end-start+1},(_,j)=>{const month=monthAt(start+j);return {month,value:sumKnown(grouped.get(month)??[],r=>r.distinct_publisher_ids)};});
}
export function themeTotals(rows:Themed[]) {
  return ['food','water','health'].map(theme=>({theme,value:sumKnown(rows.filter(r=>r.theme===theme),r=>r.publisher_ids_in_theme)}));
}
