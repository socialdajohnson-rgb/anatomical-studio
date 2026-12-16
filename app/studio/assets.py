"""Pinned software and model files: hashes, sizes and verification. No network access here."""
import hashlib
import json
from pathlib import Path

LOCKS = Path(__file__).resolve().parents[1] / 'locks'
MODELS = json.loads((LOCKS / 'models.json').read_bytes())['models']


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def valid(path, item):
    path = Path(path)
    return (not path.is_symlink() and path.is_file() and path.stat().st_size == item['size']
            and sha(path) == item['sha'])


def model_members():
    for model in MODELS:
        yield from model['members'].items()


def check_models(folder):
    """True when every TotalSegmentator v2 'total' weight file is present with its pinned hash."""
    folder = Path(folder)
    return all(valid(folder / member, item) for member, item in model_members())
