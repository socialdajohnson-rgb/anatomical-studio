"""Local pilot metadata checks. No downloads, age inference, pixel reads or case acceptance.

Keep returned private records and object keys local. Only counts, reason codes and
aggregate byte totals are suitable for reporting. Supply technical headers from
a reader that requests PatientAge and preserves missing keys vs empty values.
"""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from case_selection import choose
from series_gate import gate, age_years
from series_identity import verify_identity

ROOT = Path(__file__).resolve().parents[1]
ORDER = ROOT / 'private/as009/candidate-order.json'
INDEX = ROOT / 'private/as126/index.parquet'
FIRST = ROOT / 'private/as127/listing.xml'
ORDER_SHA = '52fec4167fb5d56ba60db78241449ef7cdcc8fa0162907f97d6ad839ae132f38'
INDEX_SHA = 'de495d7ee3fe167e9bb802337553f3542415bdf8e617719da9261ea4aa32c59b'
FIRST_SHA = '9f9fdaa30d899a9034272366041d7e6e71350ab8c1afaae6ec9aaecbe206a6fa'
UUID = r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}'
NS = '{http://s3.amazonaws.com/doc/2006-03-01/}'


class Refused(ValueError):
    """Opaque failure suitable for aggregate logs."""


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def pinned(path, expected):
    require(path.resolve(strict=True) == path and path.is_file(), 'source_path')
    with path.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == expected, 'source_hash')


def ab_member(slot, history):
    """Derive the next record from the pinned v2 order, never caller-provided UIDs."""
    import duckdb
    require(slot in ('A','B'), 'wrong_pool')
    pinned(ORDER, ORDER_SHA)
    pinned(INDEX, INDEX_SHA)
    order = json.loads(ORDER.read_bytes())
    selected = choose(order, slot, history)
    require(selected['ok'], 'order')
    record = order['pools']['AB'][selected['rank']-1]
    with duckdb.connect(':memory:', config={'threads':'2','memory_limit':'512MB',
            'autoload_known_extensions':'false','autoinstall_known_extensions':'false'}) as db:
        rows = db.execute("""
            SELECT crdc_series_uuid, series_aws_url, series_size_MB
            FROM read_parquet(?) WHERE collection_id='pancreas_ct' AND Modality='CT'
              AND source_DOI='10.7937/k9/tcia.2016.tnb1kqbu' AND license_short_name='CC BY 3.0'
              AND analysis_result_id IS NULL AND aws_bucket='idc-open-data'
              AND SeriesInstanceUID=? AND StudyInstanceUID=? AND PatientID=? AND instanceCount=?
            """, [str(INDEX),record['series'],record['study'],record['subject'],record['images']]).fetchall()
    require(len(rows)==1, 'catalog_membership')
    prefix, url, size = rows[0]
    require(re.fullmatch(UUID, prefix) and url==f's3://idc-open-data/{prefix}/*', 'catalog_location')
    require(Decimal(str(size))*1_000_000==record['bytes']<=250*1024**2, 'catalog_size')
    return record, prefix+'/'


def check_ab_headers(slot, history, headers):
    """Require identity, geometry and age evidence. Does not assess content or coverage."""
    record, _ = ab_member(slot, history)
    plan = dict(SeriesInstanceUID=record['series'],StudyInstanceUID=record['study'],count=record['images'])
    require(verify_identity(plan, headers)['ok'], 'identity')
    require(all(h.get('PatientID')==record['subject'] for h in headers), 'subject')
    result = gate(headers, record['images'])
    if all('PatientAge' not in h for h in headers):
        # The strict gate deliberately fails on missing age. No other error can be waived.
        require(result['reasons']==['age unknown or inconsistent'], 'geometry')
        return 'tcia_pancreas_ct_v2_cohort'
    require(result['ok'], 'geometry_or_age')
    # Reject mixed encodings even when age_years would round them to the same year.
    require(all(h.get('PatientAge')==headers[0].get('PatientAge') for h in headers), 'mixed_age')
    require(18 <= age_years(headers[0]['PatientAge']) <= 76, 'cohort_conflict')
    return 'individual_header'


def field(node, tag):
    matches = node.findall(NS+tag)
    require(len(matches)==1 and not len(matches[0]) and matches[0].text, 'listing_field')
    return matches[0].text


def objects(raw, prefix, count, total):
    """Validate a complete, single-page IDC listing. ETags are opaque validators."""
    require(0<len(raw)<=512*1024 and raw.isascii() and b'<!' not in raw and b'\x00' not in raw,
            'listing_encoding')
    require(re.fullmatch(UUID+'/',prefix) and 2<=count<=500, 'listing_plan')
    try:
        root=ET.fromstring(raw)
    except ET.ParseError:
        raise Refused('listing_xml') from None
    require(root.tag==NS+'ListBucketResult' and field(root,'Name')=='idc-open-data'
            and field(root,'Prefix')==prefix and field(root,'IsTruncated')=='false'
            and field(root,'KeyCount')==str(count) and field(root,'MaxKeys')==str(count+1)
            and root.find(NS+'NextContinuationToken') is None, 'listing_scope')
    entries=[]
    for node in root.findall(NS+'Contents'):
        key, size, etag = (field(node,tag) for tag in ('Key','Size','ETag'))
        require(re.fullmatch(re.escape(prefix)+UUID+r'\.dcm',key), 'object_path')
        require(re.fullmatch('[1-9][0-9]{0,7}',size) and int(size)<=16*1024**2, 'object_size')
        require(re.fullmatch('"[0-9a-f]{32}"',etag), 'object_validator')
        entries.append((key,int(size),etag))
    require(len(entries)==count==len({item[0] for item in entries}), 'object_count')
    require(sum(item[1] for item in entries)==total, 'total_size')
    return tuple(entries)


def first_manifest():
    record,prefix=ab_member('A',[])
    pinned(FIRST,FIRST_SHA)
    return objects(FIRST.read_bytes(),prefix,record['images'],record['bytes'])
