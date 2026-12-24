import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import io
import zipfile

import pytest


class _ArchiveResponse:
    def __init__(self, data):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self._data


@pytest.fixture
def cleveland_official_shaped_archive_bytes():
    """Offline, official-schema-shaped test fixture. It is not UCI source data."""
    targets = ([0] * 164 + [1] * 55 + [2] * 36 + [3] * 35 + [4] * 13)
    ca_missing = {192, 302, 166, 287}
    thal_missing = {266, 87}
    lines = []
    for i, target in enumerate(targets):
        ca = "?" if i in ca_missing else str(i % 4)
        thal = "?" if i in thal_missing else ("3.0" if i % 3 == 0 else ("6.0" if i % 3 == 1 else "7.0"))
        lines.append(",".join([
            str(29 + i % 49), str(i % 2), str(i % 4 + 1),
            str(94 + i % 107), str(126 + i % 438), str(i % 2),
            str(i % 3), str(71 + i % 132), str(i % 2),
            str(round((i % 62) / 10, 1)), str(i % 3 + 1),
            ca, thal, str(target),
        ]))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("processed.cleveland.data", "\n".join(lines))
    return archive.getvalue()


@pytest.fixture
def mock_urlopen(cleveland_official_shaped_archive_bytes, monkeypatch):
    def fake_urlopen(*args, **kwargs):
        return _ArchiveResponse(cleveland_official_shaped_archive_bytes)
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    return fake_urlopen
