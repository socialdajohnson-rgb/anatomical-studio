"""Rebuild only a missing private model directory from pinned offline archives."""
import hashlib
import os
import sys
from pathlib import Path
import shutil
import stat
import zipfile

base = Path("private/as327")
home = Path("private/totalseg")
if not __debug__ or not sys.flags.isolated:
    raise RuntimeError("Run with python3 -I, without optimization")
os.umask(0o077)
assert not home.exists() and base.resolve() == Path.cwd() / base
pins = Path("evidence/AS-327.sha256").read_text().splitlines()
assert len(pins) == 7
for line in pins:
    digest, name = line.split()
    path = Path(name)
    assert path.parent == base and not path.is_symlink()
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == digest

stage = base / "staging"
stage.mkdir()
(stage / "config.json").write_text('{"send_usage_stats":false,"prediction_counter":0,"totalseg_id":"offline-synthetic"}')
for number, line in zip((291,292,293,294,295,298), pins[:6], strict=True):
    path = Path(line.split()[1])
    assert path.name.startswith(f"Dataset{number}_") and path.suffix == ".zip"
    trainer = "nnUNetTrainer" + ("_4000epochs_" if number == 298 else "") + "NoMirroring__nnUNetPlans__3d_fullres"
    folder = Path(path.stem) / trainer
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        assert len(set(names)) == len(names) <= 100
        assert sum(info.file_size for info in archive.infolist()) < 300_000_000
        for info in archive.infolist():
            assert info.filename == info.orig_filename
            assert not info.filename.startswith("/") and ".." not in info.filename.split("/")
            assert stat.S_IFMT(info.external_attr >> 16) in (stat.S_IFREG, stat.S_IFDIR)
        assert archive.testzip() is None
        for item in ("plans.json", "dataset.json", "fold_0/checkpoint_final.pth"):
            relative = folder / item
            entry = archive.getinfo(str(relative))
            assert 0 < entry.file_size <= (260_000_000 if item.endswith(".pth") else 1_000_000)
            target = stage / "weights" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, target.open("xb") as out:
                shutil.copyfileobj(source, out)
                assert out.tell() == entry.file_size
stage.rename(home)
