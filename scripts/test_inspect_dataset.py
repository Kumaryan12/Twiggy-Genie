import json
import zipfile

import pytest

from scripts.inspect_dataset import FILES, LIMIT, PREFIX, analyze, unpack


def fixture(tmp_path, changes=None):
    path = tmp_path / "fixture.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.writestr(PREFIX+name, (changes or {}).get(name, "[]"))
    return path


def test_traversal(tmp_path):
    path = fixture(tmp_path)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("../escape", "blocked")
    with pytest.raises(ValueError, match="paths"):
        unpack(path)
    assert not (tmp_path.parent / "escape").exists()


def test_expansion(tmp_path):
    with pytest.raises(ValueError, match="expanded"):
        unpack(fixture(tmp_path, {"README.md": "x"*LIMIT}))


def test_bad_json(tmp_path):
    with pytest.raises(json.JSONDecodeError):
        analyze(fixture(tmp_path, {"restaurants.json": "["}))


def test_empty_dataset(tmp_path):
    with pytest.raises(ValueError, match="nonempty"):
        analyze(fixture(tmp_path))
