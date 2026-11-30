"""Validate the four cleaned Ma'wa datasets before pipeline handoff."""
import csv
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'cleaned'
REPORT_COUNTS = {'189': 11, '192': 11, '219': 16, '240': 8, '242': 10,
                 '252': 18, '287': 17, '299': 20, '352': 18}
CAMPS = {'Jenin Camp': 400, 'Nur Shams Camp': 340, 'Tulkarm Camp': 324}
SCHEMAS = {
    'demolitions_clean': dict.fromkeys(['incident_id','source','event_date','governorate'], 'str') | {
        'gps_coordinates':'str?', 'structures_count':'int', 'displaced_count':'int',
        'men_displaced':'int', 'women_displaced':'int', 'children_displaced':'int', 'description':'str?'},
    'protection_clean': dict.fromkeys(['incident_id','source','source_id','event_date','region'], 'str') | {
        'camp_name':'str?', 'event_context':'str?', 'destruction_reports':'int?', 'damage_reports':'int', 'is_target_camp':'bool'},
    'idmc_clean': dict.fromkeys(['incident_id','source','source_id','event_id','event_name','event_date','start_date','end_date',
        'role','qualifier','displacement_type','combined_type','location_names','location_accuracy','location_type','description','source_names'], 'str') | {
        'displacement_figure':'int', 'latitude':'num', 'longitude':'num', 'has_camp_mention':'bool', 'is_target_camp':'bool', 'is_recommended':'bool'},
    'ocha_reports_clean': dict.fromkeys(['report_id','source','report_number','report_date','source_url','description'], 'str') | {'paragraph_index':'int'},
}
EXPECTED = {
    'demolitions_clean': (1117, 'ocha_via_savealmak', 'incident_id', 'DEM-', {'gps_coordinates':1109, 'description':4}),
    'protection_clean': (2781, 'insecurity_insight', 'incident_id', 'PRO-', {'camp_name':16, 'event_context':11, 'destruction_reports':11}),
    'idmc_clean': (442, 'idmc', 'incident_id', 'IDMC-', {}),
    'ocha_reports_clean': (129, 'ocha_humanitarian_updates', 'report_id', 'OCHA-', {}),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_type(value, kind):
    if value is None:
        return kind.endswith('?')
    kind = kind.rstrip('?')
    if kind == 'str':
        return type(value) is str and bool(value.strip())
    if kind == 'int':
        return type(value) is int and value >= 0
    if kind == 'bool':
        return type(value) is bool
    if kind == 'num':
        return type(value) in (int, float) and math.isfinite(value)
    return False


def csv_matches(raw, value, kind):
    if value is None:
        return raw == ''
    kind = kind.rstrip('?')
    if kind == 'str':
        return raw == value
    if kind == 'bool':
        return raw.lower() == str(value).lower()
    try:
        if kind == 'int':
            return int(raw) == value
        return math.isclose(float(raw), value, rel_tol=0, abs_tol=1e-9)
    except (ValueError, TypeError):
        return False


def load_and_validate(name):
    schema = SCHEMAS[name]
    count, source, id_col, prefix, expected_nulls = EXPECTED[name]
    with (DATA / f'{name}.csv').open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames is not None and len(reader.fieldnames) == len(schema)
                and set(reader.fieldnames) == set(schema), f'{name}: unexpected CSV columns')
        csv_rows = list(reader)
    with (DATA / f'{name}.jsonl').open(encoding='utf-8-sig') as f:
        rows = [json.loads(line) for line in f if line.strip()]
    require(len(rows) == len(csv_rows) == count, f'{name}: expected {count} rows; got CSV={len(csv_rows)}, JSONL={len(rows)}')
    ids, nulls = set(), Counter()
    for i, (row, csv_row) in enumerate(zip(rows, csv_rows), 1):
        label = f'{name} record {i}'
        require(isinstance(row, dict) and set(row) == set(schema), f'{label}: unexpected JSON fields')
        require(None not in csv_row, f'{label}: extra CSV columns')
        for field, kind in schema.items():
            value = row[field]
            require(valid_type(value, kind), f'{label}: invalid type/value for {field}: {value!r}')
            require(csv_matches(csv_row[field], value, kind), f'{label}: CSV/JSONL mismatch in {field}')
            if value is None:
                nulls[field] += 1
            if field in ('event_date','start_date','end_date','report_date'):
                require(date.fromisoformat(value).isoformat() == value, f'{label}: invalid ISO date')
        require(row['source'] == source, f'{label}: unexpected source')
        rid = row[id_col]
        require(rid.startswith(prefix) and len(rid) > len(prefix) and rid not in ids, f'{label}: duplicate or invalid ID')
        ids.add(rid)
        if 'source_id' in row:
            require(rid == prefix + row['source_id'], f'{label}: source ID mismatch')
    require(dict(nulls) == expected_nulls, f'{name}: unexpected null counts: {dict(nulls)}')
    if name != 'ocha_reports_clean':
        dates = [r['event_date'] for r in rows]
        require(dates == sorted(dates), f'{name}: not sorted by event date')
    return rows, {'records': len(rows), 'columns': len(schema), 'unique_ids': len(ids), 'null_counts': dict(nulls), 'csv_jsonl_match': True}


def check_business_rules(name, rows):
    if name == 'demolitions_clean':
        for r in rows:
            require(r['displaced_count'] == r['men_displaced'] + r['women_displaced'] + r['children_displaced'], 'Demolition: inconsistent displacement counts')
        totals = {f: sum(r[f] for r in rows) for f in ['structures_count','displaced_count','men_displaced','women_displaced','children_displaced']}
        require(totals == dict(structures_count=3588, displaced_count=6384, men_displaced=1844, women_displaced=1788, children_displaced=2752), f'Demolition: unexpected totals {totals}')
        return totals
    if name == 'protection_clean':
        regions = Counter(r['region'] for r in rows)
        require(regions == {'West Bank':2659,'East Jerusalem':122}, 'Protection: unexpected regions')
        require(all(r['is_target_camp'] == (r['camp_name'] in CAMPS) for r in rows), 'Protection: wrong target camp flag')
        targets = Counter(r['camp_name'] for r in rows if r['is_target_camp'])
        require(targets == CAMPS, 'Protection: unexpected camp totals')
        return {'regions':dict(regions), 'target_camps':dict(targets)}
    if name == 'idmc_clean':
        roles = Counter(r['role'] for r in rows)
        require(roles == {'Triangulation':334,'Recommended figure':108}, 'IDMC: unexpected roles')
        require(all(r['is_recommended'] == (r['role'] == 'Recommended figure') and r['start_date'] <= r['end_date'] and abs(r['latitude']) <= 90 and abs(r['longitude']) <= 180 and (not r['is_target_camp'] or r['has_camp_mention']) for r in rows), 'IDMC: inconsistent flags, dates or coordinates')
        camps = sum(r['has_camp_mention'] for r in rows)
        targets = sum(r['is_target_camp'] for r in rows)
        require((camps, targets) == (10, 6), 'IDMC: unexpected camp mentions')
        return {'roles':dict(roles), 'camp_mentions':camps, 'target_camp_mentions':targets}
    counts = Counter(r['report_number'] for r in rows)
    require(counts == REPORT_COUNTS, f'OCHA reports: unexpected counts {dict(counts)}')
    require(len({(r['report_number'],r['description'].casefold()) for r in rows}) == len(rows), 'OCHA reports: duplicate text within report')
    require(all(r['source_url'] == f"https://www.ochaopt.org/content/humanitarian-situation-update-{r['report_number']}-west-bank" for r in rows), 'OCHA reports: unexpected source URL')
    return {'reports':len(counts), 'blocks_by_report':dict(counts), 'confirmed_matches':None}


def main():
    results, failures = {}, []
    for name in SCHEMAS:
        try:
            rows, result = load_and_validate(name)
            result['metrics'] = check_business_rules(name, rows)
            results[name] = result
            print(f'[PASS] {name}: {len(rows)} records, CSV/JSONL match, unique IDs')
        except (ValueError, TypeError, KeyError, OSError, csv.Error) as exc:
            failures.append(name)
            print(f'[FAIL] {name}: {exc}')
    if failures:
        print('Validation failed:', ', '.join(failures))
        print('No new quality report exported.')
        return 1
    total = sum(r['records'] for r in results.values())
    output = ROOT / 'docs' / 'data_validation.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({'status':'passed','total_records':total,'datasets':results}, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('\nAll datasets passed validation!')
    print('Total records:', total)
    print('Quality report:', output.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
