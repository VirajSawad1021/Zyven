"""Catalog.ensure: the approved repository is cloned at its pinned commit; nothing else."""
import json
import subprocess

import pytest

from zyven.catalog.catalog import Catalog


def _git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def upstream(tmp_path):
    src = tmp_path / "upstream"
    src.mkdir()
    _git("init", "-q", cwd=src)
    _git("config", "user.email", "t@example.invalid", cwd=src)
    _git("config", "user.name", "t", cwd=src)
    (src / "lib.py").write_text("V = 1\n")
    _git("add", ".", cwd=src)
    _git("commit", "-qm", "one", cwd=src)
    pinned = _git("rev-parse", "HEAD", cwd=src)
    (src / "lib.py").write_text("V = 2\n")
    _git("commit", "-qam", "two", cwd=src)  # upstream moves on; the catalog stays pinned
    return src, pinned


def _catalog(tmp_path, url, commit):
    (tmp_path / "repos.json").write_text(json.dumps({"repos": [{"name": "lib", "url": str(url), "commit": commit, "license": "MIT"}]}))
    return Catalog(tmp_path / "repos.json", tmp_path / "ws")


def test_ensure_clones_once_at_the_pinned_commit(tmp_path, upstream):
    src, pinned = upstream
    cat = _catalog(tmp_path, src, pinned)
    assert cat.ensure(cat.repos[0]) is True
    d = cat.checkout_dir(cat.repos[0])
    assert _git("rev-parse", "HEAD", cwd=d) == pinned and (d / "lib.py").read_text() == "V = 1\n"
    assert cat.ensure(cat.repos[0]) is False  # already there: no second clone


def test_ensure_refuses_a_pin_that_does_not_exist(tmp_path, upstream):
    src, _ = upstream
    cat = _catalog(tmp_path, src, "0" * 40)
    with pytest.raises(subprocess.CalledProcessError):
        cat.ensure(cat.repos[0])
