"""Private intake of one more public CT series for an unscored development run.

  plan CASE      resolve the series from the pinned local catalog (no network)
  fetch CASE     list and receive it once under the shared scan meter
  verify CASE    offline readback of every object against the stored listing

Cases:
  B1  same region as A1: the next eligible Pancreas-CT v2 subject in the pinned AS-009 order
      (first rank whose series and subject differ from A1). A1 has not been accepted, so this
      is a development candidate only, not a selected B slot.
  T1  new region (chest): one LIDC-IDRI CT series, CC BY 3.0, chosen by a fixed seeded order
      among single-series subjects with an uncompressed, 150-400 image, <= 250 MiB series.
      Exploratory: outside the A/B/C plan and never a scored case. Metered under the unchanged
      AB per-series limit (250 MiB); the ledger names it series-T1.

Identifiers, keys and hashes stay in private/pilot. Printed output is counts and sizes only.
The listing response is read with a 512 KiB bound and charged to the meter as its own attempt.
The reserved C collection is never touched.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import first_series as fs
from pilot_preflight import (ROOT, ORDER, ORDER_SHA, INDEX, INDEX_SHA, UUID, Refused, require,
                             pinned, objects)
from series_gate import gate, age_years
from transfer_guard import Meter, LIMITS
import storage

DIR = ROOT / 'private' / 'pilot'
HOST = 'idc-open-data.s3.amazonaws.com'
MIB = 2 ** 20
SEED = 'anatomical-studio T1 2026-12-15'
SOURCES = {
    'B1': dict(pool='AB', collection='pancreas_ct', doi='10.7937/k9/tcia.2016.tnb1kqbu',
               licence='CC BY 3.0',
               citation='Roth H. et al. (2016) Data From Pancreas-CT (Version 2). The Cancer Imaging '
                        'Archive. https://doi.org/10.7937/K9/TCIA.2016.tNB1kqBU'),
    'T1': dict(pool='AB', collection='lidc_idri', doi='10.7937/k9/tcia.2015.lo9ql9sx',
               licence='CC BY 3.0',
               citation='Armato S.G. III et al. (2015) Data From LIDC-IDRI. The Cancer Imaging '
                        'Archive. https://doi.org/10.7937/K9/TCIA.2015.LO9QL9SX'),
}
# Further regions (15 December): any open-licence (CC BY, not NC) adult CT from the pinned catalog,
# matched on body part or protocol text, chosen by the same seeded order. Never fdg_pet_ct_lesions
# (reserved C) or the pancreas_ct pool. Contents beyond the catalog text are unknown until run.
REGIONS = {
    'H1': ('Head (picked series proved to be chest CT, 16 Dec)', 'cmb_%', r'^HEAD \|', (100, 400), None),
    'R1': ('Breast (female chest)', 'acrin_flt_breast', r'^BREAST \|', (80, 400), 'F'),
    'P1': ('Male pelvis', 'tcga_prad', r'^PROSTATE \|', (80, 400), 'M'),
    'P2': ('Female pelvis', 'cptac_ucec', r'^PELVIS \|', (60, 400), 'F'),
    'L1': ('Legs, possibly feet', 'cmb_mel', r'\| CT (SLICES )?LEGS\b', (200, 400), None),
    'U1': ('Arm, possibly hand', 'soft_tissue_sarcoma', r'- ARMS -', (100, 400), None),
}
for _case, (_region, _col, _rx, _img, _sex) in REGIONS.items():
    SOURCES[_case] = dict(pool='AB', collection=_col, pattern=_rx, images=_img, sex=_sex, region=_region,
                          licence='CC BY', doi=None, citation=None)
ADULT = ("(PatientAge IS NULL OR PatientAge = '' OR (regexp_matches(PatientAge, '^[0-9]{3}Y$') "
         "AND CAST(substr(PatientAge, 1, 3) AS INT) >= 18))")
EXCLUDE = 'SCOUT|TOPO|LOCALI|MIP|MPR|SAG|COR|REFORMAT|DOSE|RANGE'


def paths(case):
    return dict(plan=DIR / f'{case}-plan.json', listing=DIR / f'{case}-listing.xml',
                blob=DIR / f'{case}.bin', inventory=DIR / f'{case}-inventory.json')


def _db():
    import duckdb
    pinned(INDEX, INDEX_SHA)
    return duckdb.connect(':memory:', config={'threads': '2', 'memory_limit': '1GB',
                          'autoload_known_extensions': 'false', 'autoinstall_known_extensions': 'false'})


def plan(case):
    src = SOURCES[case]
    p = paths(case)
    if p['plan'].exists():
        return json.loads(p['plan'].read_bytes())
    with _db() as db:
        if case == 'B1':
            pinned(ORDER, ORDER_SHA)
            rows = json.loads(ORDER.read_bytes())['pools']['AB']
            first = rows[0]
            pick = next(r for r in rows[1:] if r['series'] != first['series']
                        and r['subject'] != first['subject'])
            found = db.execute("""SELECT crdc_series_uuid, series_aws_url, series_size_MB FROM read_parquet(?)
                WHERE collection_id=? AND Modality='CT' AND source_DOI=? AND license_short_name=?
                  AND analysis_result_id IS NULL AND aws_bucket='idc-open-data'
                  AND SeriesInstanceUID=? AND StudyInstanceUID=? AND PatientID=? AND instanceCount=?""",
                [str(INDEX), src['collection'], src['doi'], src['licence'], pick['series'], pick['study'],
                 pick['subject'], pick['images']]).fetchall()
            require(len(found) == 1, 'catalog_membership')
            rec = dict(rank=pick['rank'], series=pick['series'], study=pick['study'],
                       subject=pick['subject'], images=pick['images'], bytes=pick['bytes'])
        elif case != 'T1':
            lo, hi = src['images']
            found = db.execute(f"""
                SELECT crdc_series_uuid, series_aws_url, series_size_MB, SeriesInstanceUID,
                       StudyInstanceUID, PatientID, instanceCount, collection_id, source_DOI, license_short_name
                FROM read_parquet(?) WHERE collection_id LIKE ? AND Modality='CT' AND analysis_result_id IS NULL
                  AND aws_bucket='idc-open-data' AND license_short_name LIKE 'CC BY %'
                  AND license_short_name NOT LIKE '%NC%' AND collection_id NOT IN ('fdg_pet_ct_lesions', 'pancreas_ct')
                  AND TransferSyntaxUID IN ('1.2.840.10008.1.2', '1.2.840.10008.1.2.1')
                  AND instanceCount BETWEEN ? AND ? AND series_size_MB * 1000000 <= ? AND {ADULT}
                  AND (? IS NULL OR PatientSex = ?)
                  AND regexp_matches(upper(coalesce(BodyPartExamined, '')) || ' | ' || upper(coalesce(SeriesDescription, ''))
                                     || ' | ' || upper(coalesce(StudyDescription, '')), ?)
                  AND NOT regexp_matches(upper(coalesce(SeriesDescription, '')), '{EXCLUDE}')
                ORDER BY sha256(? || ? || SeriesInstanceUID) LIMIT 1""",
                [str(INDEX), src['collection'], lo, hi, 250 * MIB, src['sex'], src['sex'], src['pattern'],
                 SEED, case]).fetchall()
            require(len(found) == 1, 'no_candidate')
            _, _, _, series, study, subject, images, collection, doi, licence = found[0]
            rec = dict(rank=1, series=series, study=study, subject=subject, images=images)
            src = dict(src, collection=collection, doi=doi, licence=licence,
                       citation=f'TCIA collection {collection}, https://doi.org/{doi}')
        else:
            found = db.execute("""
                WITH ct AS (SELECT * FROM read_parquet(?) WHERE collection_id=? AND Modality='CT'
                    AND source_DOI=? AND license_short_name=? AND analysis_result_id IS NULL
                    AND aws_bucket='idc-open-data'),
                single AS (SELECT PatientID FROM ct GROUP BY PatientID HAVING count(*)=1)
                SELECT crdc_series_uuid, series_aws_url, series_size_MB, SeriesInstanceUID,
                       StudyInstanceUID, PatientID, instanceCount
                FROM ct JOIN single USING (PatientID)
                WHERE TransferSyntaxUID IN ('1.2.840.10008.1.2', '1.2.840.10008.1.2.1')
                  AND instanceCount BETWEEN 150 AND 400 AND series_size_MB * 1000000 <= ?
                ORDER BY sha256(? || SeriesInstanceUID) LIMIT 1""",
                [str(INDEX), src['collection'], src['doi'], src['licence'], 250 * MIB, SEED]).fetchall()
            require(len(found) == 1, 'no_candidate')
            _, _, _, series, study, subject, images = found[0]
            rec = dict(rank=1, series=series, study=study, subject=subject, images=images)
        prefix, url, size = found[0][:3]
        from decimal import Decimal
        total = int(Decimal(str(size)) * 1_000_000)
        require(Decimal(str(size)) * 1_000_000 == total, 'catalog_size')
        if case == 'B1':
            require(total == rec['bytes'], 'catalog_size')
        rec.update(bytes=total, prefix=prefix + '/', case=case, pool=src['pool'], collection=src['collection'],
                   doi=src['doi'], licence=src['licence'], citation=src['citation'],
                   region=src.get('region'))
        require(__import__('re').fullmatch(UUID, prefix) and url == f's3://idc-open-data/{prefix}/*',
                'catalog_location')
        require(total <= LIMITS[src['pool']] and 2 <= rec['images'] <= 500, 'plan_limits')
    fd = os.open(p['plan'], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(rec, f)
    return rec


def _get(conn, path, headers):
    conn.request('GET', path, headers=headers)
    return conn.getresponse()


def fetch(case):
    rec = plan(case)
    p = paths(case)
    require(storage.check(1024 ** 3)['fits'], 'storage')
    for key in ('listing', 'blob', 'inventory'):
        require(not os.path.lexists(p[key]) and not os.path.lexists(str(p[key]) + '.part'), 'existing')
    with Meter(str(DIR / 'scan-meter.json'), cap=fs.LIMIT, tolerance=0) as meter:
        conn = http.client.HTTPSConnection(HOST, timeout=25)
        try:
            # 1. Listing: one bounded page for the exact series prefix, charged as its own attempt.
            q = f"/?list-type=2&prefix={rec['prefix']}&max-keys={rec['images'] + 1}"
            reply = _get(conn, q, {'Accept-Encoding': 'identity'})
            require(reply.status == 200, 'listing_status')
            raw = reply.read(512 * 1024 + 1)
            require(len(raw) <= 512 * 1024, 'listing_size')
            meter.receive(rec['pool'], rec['rank'], f'listing-{case}', len(raw), iter([raw]), str(p['listing']))
            entries = objects(raw, rec['prefix'], rec['images'], rec['bytes'])
            # 2. Objects: conditional GETs, exact lengths, MD5 validator and SHA-256 per object.
            hashes = []
            got = meter.receive(rec['pool'], rec['rank'], f'series-{case}', rec['bytes'],
                                fs.chunks(entries, lambda k, t: _get(conn, '/' + k, {
                                    'Accept-Encoding': 'identity', 'If-Match': t}), hashes),
                                str(p['blob']))
        finally:
            conn.close()
        require(got['received'] == rec['bytes'] and len(hashes) == len(entries), 'total')
        listing_sha = hashlib.sha256(raw).hexdigest()
        with p['inventory'].open('x') as f:
            json.dump(dict(listing=listing_sha, objects=hashes, sha256=got['sha256']), f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(p['inventory'], 0o600)
        return meter.summary()


def series(case):
    """Return (raw objects, headers, container sha256) after full readback and header gates."""
    rec = plan(case)
    p = paths(case)
    for key in ('listing', 'blob', 'inventory'):
        require(p[key].is_file() and not p[key].stat().st_mode & 0o077, 'private_file')
    raw_listing = p['listing'].read_bytes()
    inventory = json.loads(p['inventory'].read_bytes())
    require(hashlib.sha256(raw_listing).hexdigest() == inventory['listing'], 'listing_hash')
    entries = objects(raw_listing, rec['prefix'], rec['images'], rec['bytes'])
    digest = hashlib.sha256()
    raw, headers = [], []
    with p['blob'].open('rb') as stream:
        for (_, size, tag), item in zip(entries, inventory['objects'], strict=True):
            require(item['offset'] == stream.tell() and item['size'] == size, 'extent')
            data = stream.read(size)
            require(len(data) == size and hashlib.sha256(data).hexdigest() == item['sha256']
                    and hashlib.md5(data, usedforsecurity=False).hexdigest() == tag.strip('"'), 'digest')
            digest.update(data)
            raw.append(data)
            headers.append(fs.header(data))
        require(not stream.read(1) and digest.hexdigest() == inventory['sha256'], 'container')
    require(all(h.get('SeriesInstanceUID') == rec['series'] and h.get('StudyInstanceUID') == rec['study']
                and h.get('PatientID') == rec['subject'] for h in headers), 'identity')
    result = gate(headers, rec['images'])
    ages = {h.get('PatientAge') for h in headers}
    if result['reasons'] == ['age unknown or inconsistent'] and ages <= {None, ''}:
        # Same documented rule as A1: an absent or empty age is not invented. Both source
        # collections are published as adult cohorts. Any other gate failure stops.
        age = 'collection_cohort'
    else:
        require(result['ok'], 'geometry_or_age')
        require(len(ages) == 1 and age_years(headers[0]['PatientAge']) >= 18, 'age')
        age = 'individual_header'
    return raw, headers, inventory['sha256'], dict(objects=len(raw), bytes=rec['bytes'], age_evidence=age,
                                                   geometry='pass')


if __name__ == '__main__':
    os.umask(0o077)
    cmd, case = sys.argv[1], sys.argv[2]
    require(case in SOURCES, 'case')
    try:
        if cmd == 'plan':
            r = plan(case)
            print(json.dumps(dict(case=case, pool=r['pool'], images=r['images'], bytes=r['bytes'])))
        elif cmd == 'fetch':
            print(json.dumps(fetch(case)))
        elif cmd == 'verify':
            print(json.dumps(series(case)[3]))
    except Refused as err:
        print('held', str(err))
        sys.exit(1)
