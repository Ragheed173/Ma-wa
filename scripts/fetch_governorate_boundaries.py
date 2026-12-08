"""Download and validate a pinned geoBoundaries dataset. No database writes."""
import json, re, hashlib, math, urllib.request, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend/public/geography/west-bank.json'
API = 'https://www.geoboundaries.org/api/current/gbOpen/PSE/ADM2/'
PIN = 'https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/PSE/ADM2/geoBoundaries-PSE-ADM2_simplified.geojson'
CODES = dict(zip(('JEN','TBS','TKM','NBS','QQA','SLT','RBH','JRH','JEM','BTH','HBN'), ('Jenin','Tubas','Tulkarm','Nablus','Qalqiliya','Salfit','Ramallah','Jericho','Jerusalem','Bethlehem','Hebron')))
ALIASES = {'jenin':'Jenin','tubas':'Tubas','tubasandnorthernvalleys':'Tubas','tulkarm':'Tulkarm','tulkarem':'Tulkarm','nablus':'Nablus','qalqiliya':'Qalqiliya','qalqilya':'Qalqiliya','qalqilia':'Qalqiliya','salfit':'Salfit','salfeet':'Salfit','ramallah':'Ramallah','ramallahandalbireh':'Ramallah','ramallahwalbireh':'Ramallah','ramallahalbireh':'Ramallah','ramallahandbireh':'Ramallah','jericho':'Jericho','jerichoandalaghwar':'Jericho','jerichoandjordanvalley':'Jericho','ariha':'Jericho','jerusalem':'Jerusalem','alquds':'Jerusalem','bethlehem':'Bethlehem','beitlahm':'Bethlehem','hebron':'Hebron','alkhalil':'Hebron'}
GAZA = {'GZA','DEB','KYS','RFH','NGZ'}
GAZA_NAMES = {'gaza','northgaza','gazanorth','deiralbalah','deirelbalah','khanyunis','khanyounis','rafah'}
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'MaawaResearch/1.0'}), timeout=45) as r:
        data = r.read(20_000_001)
    if len(data)>20_000_000: raise ValueError('Unexpectedly large response')
    return data

def normalized(value):
    return re.sub('[^a-z]', '', unicodedata.normalize('NFKD',str(value)).encode('ascii','ignore').decode().lower().replace('&','and')).removesuffix('governorate')

def validate_geom(g):
    if g['type']=='Polygon': polygons=[g['coordinates']]
    elif g['type']=='MultiPolygon': polygons=g['coordinates']
    else: raise ValueError('Expected Polygon/MultiPolygon')
    if not polygons: raise ValueError('Empty geometry')
    for polygon in polygons:
        if not polygon: raise ValueError('Empty polygon')
        for ring in polygon:
            if len(ring)<4 or ring[0][:2]!=ring[-1][:2]: raise ValueError('Unclosed ring')
            for coord in ring:
                x,y=coord[:2]
                if not (math.isfinite(x) and math.isfinite(y) and 34<x<36 and 31<y<33): raise ValueError('Unexpected West Bank coordinates')

def main():
    metadata=json.loads(get(API))
    if metadata.get('boundaryID')!='PSE-ADM2-87354302' or metadata.get('simplifiedGeometryGeoJSON')!=PIN or 'CC BY 4.0' not in metadata.get('boundaryLicense',''):
        raise ValueError('Source metadata changed: review new release before using it')
    raw=get(PIN); source=json.loads(raw)
    if source.get('type')!='FeatureCollection' or len(source['features'])!=16: raise ValueError('Expected 16 governorate features')
    selected={}
    for f in source['features']:
        p=f['properties']; name=p.get('shapeName',''); iso=str(p.get('shapeISO','')).upper().removeprefix('PS-'); alias=normalized(name)
        key=CODES.get(iso) or ALIASES.get(alias)
        print(f'{name!r} {iso!r} -> {key or "excluded/unmapped"}')
        if key is None:
            if iso not in GAZA and alias not in GAZA_NAMES: raise ValueError(f'Unmapped feature: {p}')
            continue
        if key in selected: raise ValueError(f'Duplicate: {key}')
        validate_geom(f['geometry']); selected[key]={'type':'Feature','properties':{'governorate':key,'source_name':name,'shape_id':p.get('shapeID'),'shape_iso':p.get('shapeISO')},'geometry':f['geometry']}
    if set(selected)!=set(CODES.values()): raise ValueError(f'Missing governorates: {set(CODES.values())-set(selected)}')
    output={'type':'FeatureCollection','features':list(selected.values()),'provenance':{'source':'geoBoundaries / Open Data Watch','referenceYear':metadata['boundaryYearRepresented'],'boundaryID':metadata['boundaryID'],'license':metadata['boundaryLicense'],'url':PIN,'metadataUrl':API,'sourceSha256':hashlib.sha256(raw).hexdigest(),'processing':'Simplified source geometry; selected 11 West Bank governorates and normalized names for Maawa API.'}}
    OUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUT.with_suffix('.tmp'); tmp.write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); tmp.replace(OUT)
    print(f'PASS: 11 governorates; {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes)')
if __name__=='__main__': main()
