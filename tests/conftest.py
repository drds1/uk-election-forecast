"""Shared test settings."""
import hashlib

import pytest

from ukge.config import ROOT

GUARDED = ["outputs", "site", "data/processed", "data/manual"]


def _fingerprint():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for d in GUARDED for p in sorted((ROOT / d).rglob("*")) if p.is_file()}


@pytest.fixture(scope="session", autouse=True)
def repository_data_is_untouched():
    """Tests must write to temporary folders only. Fail the run if any committed output or data file changed."""
    before = _fingerprint()
    yield
    after = _fingerprint()
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    assert not changed, f"tests modified committed files: {changed}"
