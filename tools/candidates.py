"""AS-009 | Predeclare the order in which public CT series will be tried.

Reads TCIA getSeries JSON for the two pilot pools, applies metadata-only
gates and orders each pool by SHA-256 of a fixed seed and the series UID.
The order is fixed before any download, so later choices cannot be tuned.
Writes the full order to a private file and prints counts and a hash only.

    python3 tools/candidates.py OUT.json PANCREAS.json FDG.json

Stdlib only. No network. Refuses to overwrite an existing order.
"""
import hashlib, json, os, sys
from collections import Counter

SEED = "anatomical-studio/pilot-0.1/AS-009"
MIB = 2 ** 20
POOLS = {
    # A and B come from one pool. C stays reserved and is ordered separately.
    "AB": dict(collection="Pancreas-CT", doi="10.7937/k9/tcia.2016.tnb1kqbu",
               licence="Attribution 3.0", max_bytes=250 * MIB, expect=(80, 80)),
    "C": dict(collection="FDG-PET-CT-Lesions", doi="10.7937/gkr0-xv29",
              licence="Attribution 4.0", max_bytes=500 * MIB, expect=(1014, 900),
              released="2026-08-17", single_visit=True),
}


def _doi(value):
    v = str(value or "").strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        v = v.removeprefix(prefix)
    return v


def _count(row, key):
    v = row.get(key)
    if type(v) is not int or v <= 0:
        raise ValueError(f"{key} must be a positive integer")
    return v


def _text(row, key):
    v = row.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"{key} must be non-empty text")
    return v.strip()


def rank_key(pool, uid):
    return hashlib.sha256(f"{SEED}|{pool}|{uid}".encode()).hexdigest()


def screen(pool, rows):
    """Return (ordered candidates, exclusion counts) for one pool."""
    rule = POOLS[pool]
    if not isinstance(rows, list):
        raise ValueError("expected a JSON list of series")
    uids = [_text(r, "SeriesInstanceUID") for r in rows]
    if len(set(uids)) != len(uids):
        raise ValueError("duplicate SeriesInstanceUID")
    subjects = Counter(_text(r, "PatientID") for r in rows)
    if (len(rows), len(subjects)) != rule["expect"]:
        raise ValueError(f"{pool}: expected {rule['expect']} series and subjects, "
                         f"found {(len(rows), len(subjects))}")
    keep, why = [], Counter()
    for r in rows:
        size, images = _count(r, "FileSize"), _count(r, "ImageCount")
        reason = None
        if r.get("Collection") != rule["collection"] or r.get("Modality") != "CT":
            reason = "collection or modality"
        elif _doi(r.get("CollectionURI")) != rule["doi"]:
            reason = "collection DOI"
        elif rule["licence"] not in str(r.get("LicenseName", "")):
            reason = "licence"
        elif "released" in rule and not str(r.get("DateReleased", "")).startswith(rule["released"]):
            reason = "release date"
        elif str(r.get("ThirdPartyAnalysis", "NO")).upper() == "YES":
            reason = "third-party analysis"
        elif rule.get("single_visit") and subjects[r["PatientID"].strip()] > 1:
            reason = "repeat visit"
        elif size > rule["max_bytes"]:
            reason = "over size limit"
        if reason:
            why[reason] += 1
            continue
        keep.append(dict(series=r["SeriesInstanceUID"].strip(), study=_text(r, "StudyInstanceUID"),
                         subject=r["PatientID"].strip(), bytes=size, images=images,
                         key=rank_key(pool, r["SeriesInstanceUID"].strip())))
    keep.sort(key=lambda c: c["key"])
    for i, c in enumerate(keep, 1):
        c["rank"] = i
    return keep, dict(sorted(why.items()))


def build(pancreas_rows, fdg_rows, inputs):
    ab, ab_out = screen("AB", pancreas_rows)
    c, c_out = screen("C", fdg_rows)
    if {x["subject"] for x in ab} & {x["subject"] for x in c}:
        raise ValueError("a subject appears in both pools")
    rules = {k: {f: v for f, v in r.items() if f != "expect"} for k, r in POOLS.items()}
    return dict(task="AS-009", seed=SEED, inputs=inputs, rules=rules,
                pools=dict(AB=ab, C=c), excluded=dict(AB=ab_out, C=c_out))


def write_once(path, report):
    data = (json.dumps(report, indent=1, sort_keys=True) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return hashlib.sha256(data).hexdigest()


def summary(report, digest):
    """Counts and hashes only. Never series UIDs or subject aliases."""
    out = {"order_sha256": digest, "seed": report["seed"], "inputs": report["inputs"]}
    for pool, rows in report["pools"].items():
        out[pool] = dict(eligible=len(rows), subjects=len({r["subject"] for r in rows}),
                         excluded=report["excluded"][pool],
                         first_two_bytes=[r["bytes"] for r in rows[:2]])
    return out


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    out, *sources = argv
    loaded, inputs = [], {}
    for p in sources:
        raw = open(p, "rb").read()
        inputs[os.path.basename(p)] = hashlib.sha256(raw).hexdigest()
        loaded.append(json.loads(raw))
    report = build(*loaded, inputs)
    print(json.dumps(summary(report, write_once(out, report)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
