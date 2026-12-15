"""Verify the frozen AS-125/126/231 setup receipts locally. Never fetch or install."""
from hashlib import file_digest
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from install_plan import check_install_plan

SETUP_LIMIT = 6 * 1024**3
# The archive and its release metadata were separate transfers. The derived
# index and candidate list were generated locally and have no transfer charge.
BATCHES = {
    125: (81_701_192, ("idc-index-data", "pydicom")),
    126: (29_494_359, ("duckdb",)),
    231: (16_638_255, ("numpy",)),
}


def require(ok):
    if not ok:
        raise ValueError("setup evidence mismatch")


def checked_file(root, relative, digest):
    path = root / relative
    require(path.resolve(strict=True) == path and path.is_file())
    with path.open("rb") as stream:
        require(file_digest(stream, "sha256").hexdigest() == digest)
        return path.stat().st_size


def audit(root=ROOT):
    wheels, pins, batches = [], [], {}
    for n, (expected, names) in BATCHES.items():
        lines = (root / "evidence" / f"AS-{n}.sha256").read_text().splitlines()
        entries = {}
        folder = Path("private") / f"as{n}"
        for line in lines:
            digest, name = line.split("  ", 1)
            p = Path(name)
            if n == 126 and name in ("private/as126/index.parquet", "private/as009/candidate-order.json"):
                continue
            require(p.parent == folder and p.name not in entries)
            entries[p.name] = (digest, checked_file(root, p, digest))
        total = sum(size for _, size in entries.values())
        require(total == expected and len(entries) == 2*len(names))
        batches[str(n)] = total
        for package in names:
            metadata = package + ".json"
            require(metadata in entries)
            entries.pop(metadata)
            record = json.loads((root / folder / metadata).read_bytes())
            require(record["info"]["name"].lower().replace("_","-") == package)
            candidates = [item for item in record["urls"] if item["filename"] in entries
                          and item["filename"].endswith(".whl")
                          and item["filename"].startswith(package.replace("-","_")+"-")]
            require(len(candidates) == 1)
            item = candidates[0]
            digest, size = entries.pop(item["filename"])
            require(item["digests"]["sha256"] == digest and size == item["size"])
            require(item["packagetype"] == "bdist_wheel" and item["yanked"] is False)
            if package != "idc-index-data":
                pins.append(f'{package}=={record["info"]["version"]} --hash=sha256:{digest}')
            wheels.append(dict(artifact=package, kind="wheel", sha256=digest,
                               size=size, present=True, verified=True))
        require(not entries)
    require((root / "plan/readers.lock").read_text().splitlines() == pins)
    prior = sum(batches.values())
    result = check_install_plan(wheels,SETUP_LIMIT,prior)
    require(result["fits"] and result["count"] == len(wheels) and result["needed_bytes"] == 0)
    return dict(through="AS-231", setup_limit_bytes=SETUP_LIMIT, batch_bytes=batches,
                setup_payload_bytes=prior, verified_wheels=len(wheels),
                remaining_at_baseline_bytes=result["remaining_bytes"])


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
