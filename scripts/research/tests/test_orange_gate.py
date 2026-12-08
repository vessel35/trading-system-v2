"""Out-of-sample gate: lock, strict parsing, opening record, completion checks (plan 6.16, 7.9)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from orange import oos_gate as g
from orange.artifacts import json_bytes
from orange.config import IS_ARTIFACTS, OOS_ARTIFACTS, SELECTION_FILE, VERDICT_FILE
from orange.selection import sha256_bytes


def run(repo: Path, *a: str) -> None:
    subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    docs = repo / "docs/research"
    docs.mkdir(parents=True)
    (repo / "scripts/research/orange").mkdir(parents=True)
    (repo / "scripts/research/orange/x.py").write_text("x = 1\n")
    (docs / "orange-approximation-plan.md").write_text("plan\n")
    cache = tmp_path / "cache_root"
    (cache / "cache/oos").mkdir(parents=True)
    manifest = json_bytes({"minute_files": [], "funding_files": []})
    (cache / "cache/oos/manifest.json").write_bytes(manifest)
    (docs / "orange-cache-manifest-is.json").write_text("{}\n")
    (docs / "orange-cache-manifest-oos.json").write_bytes(manifest)
    binding = {"oos_manifest_sha256": sha256_bytes(manifest), "k": 1}
    monkeypatch.setattr(g, "compute_binding", lambda *a, **k: binding)
    for name in IS_ARTIFACTS[:-1]:
        (docs / name).write_text("a\n")
    (docs / SELECTION_FILE).write_bytes(json_bytes({"selected": None, "binding": binding}))
    run(repo, "init", "-q")
    run(repo, "config", "user.email", "t@t")
    run(repo, "config", "user.name", "t")
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "init")
    return repo, cache


def test_load_object_rejects_bad_bytes() -> None:
    for bad in (
        b'{"a":1,"a":2}',
        b"\xef\xbb\xbf{}",
        b"[]",
        b"\xff\xfe",
        b"[" * 100000,
        b"{" + b" " * (1024 * 1024) + b"}",
    ):
        with pytest.raises(g.OosGuardError):
            g.load_object(bad)
    assert g.load_object(b'{"a": 1}') == {"a": 1}


def test_lock_is_exclusive(tmp_path: Path) -> None:
    with g.GateLock(tmp_path):
        with pytest.raises(g.GateBusyError):
            with g.GateLock(tmp_path):
                pass
    with g.GateLock(tmp_path):
        pass


def test_open_once_then_refuse(env: tuple[Path, Path]) -> None:
    repo, cache = env
    with g.GateLock(repo) as lock:
        res = g.open_gate(repo, cache, lock)
        assert res.selection["selected"] is None
        with pytest.raises(g.OosAlreadyOpenedError):
            g.open_gate(repo, cache, lock)
    assert g.already_opened(repo)
    with pytest.raises(g.SelectionFrozenError):
        g.guard_selection_frozen(repo)


def test_committed_then_deleted_record_still_counts(env: tuple[Path, Path]) -> None:
    repo, cache = env
    with g.GateLock(repo) as lock:
        g.open_gate(repo, cache, lock)
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "record")
    (repo / "docs/research/orange-oos-open.json").unlink()
    assert g.already_opened(repo)


@pytest.mark.parametrize("mode", ["modified", "untracked_gate_file"])
def test_guard_refuses_dirty_gate_paths(env: tuple[Path, Path], mode: str) -> None:
    repo, cache = env
    if mode == "modified":
        (repo / "docs/research/orange-approximation-plan.md").write_text("changed\n")
    else:
        (repo / "scripts/research/orange/y.py").write_text("y = 1\n")
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosGuardError):
            g.open_gate(repo, cache, lock)
    assert not (repo / "docs/research/orange-oos-open.json").exists()


def finish(repo: Path, sel_sha: str, *, good: bool = True) -> None:
    docs = repo / "docs/research"
    digests = []
    for name in OOS_ARTIFACTS[:-1]:
        (docs / name).write_text("r\n")
        digests.append([f"docs/research/{name}", sha256_bytes(b"r\n")])
    rec = sha256_bytes((docs / "orange-oos-open.json").read_bytes())
    comp = {"open_record_sha256": rec if good else "0" * 64, "selection_sha256": sel_sha,
            "oos_files": digests}  # fmt: skip
    (docs / VERDICT_FILE).write_bytes(json_bytes({"label": "효과 없음", "completion": comp}))
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "oos")


def test_rerun_paths(env: tuple[Path, Path]) -> None:
    repo, cache = env
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosNotOpenedError):
            g.reader_for_rerun(repo, cache, lock)
        res = g.open_gate(repo, cache, lock)
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "record")
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosIncompleteError):
            g.reader_for_rerun(repo, cache, lock)
    finish(repo, res.selection_sha256, good=False)
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosIncompleteError):
            g.reader_for_rerun(repo, cache, lock)
    finish(repo, res.selection_sha256, good=True)
    with g.GateLock(repo) as lock:
        again = g.reader_for_rerun(repo, cache, lock)
    assert again.selection == res.selection


def test_malformed_completion_is_incomplete_not_a_crash(env: tuple[Path, Path]) -> None:
    repo, cache = env
    with g.GateLock(repo) as lock:
        g.open_gate(repo, cache, lock)
    (repo / "docs/research" / VERDICT_FILE).write_text(
        json.dumps({"label": "효과 없음", "completion": {"oos_files": 3}})
    )
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "bad")
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosIncompleteError):
            g.reader_for_rerun(repo, cache, lock)
