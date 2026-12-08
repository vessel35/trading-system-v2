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
    (cache / "cache/is").mkdir(parents=True)
    (cache / "cache/is/manifest.json").write_text("{}\n")
    (docs / "orange-cache-manifest-is.json").write_text("{}\n")
    (docs / "orange-cache-manifest-oos.json").write_bytes(manifest)
    binding = {"oos_manifest_sha256": sha256_bytes(manifest), "k": 1}

    def stub(repo_: object, files: dict[str, str], is_sha: str) -> dict[str, object]:
        return {**binding, "is_manifest_sha256": is_sha}

    monkeypatch.setattr(g, "compute_binding", stub)
    binding["is_manifest_sha256"] = sha256_bytes(b"{}\n")
    for name in IS_ARTIFACTS[:-1]:
        (docs / name).write_text("a\n")
    (docs / SELECTION_FILE).write_bytes(
        json_bytes({"status": "none_eligible", "selected": None, "binding": binding})
    )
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


def test_selection_is_validated_before_the_record_is_written(env: tuple[Path, Path]) -> None:
    repo, cache = env
    for bad in (
        {"status": "selected", "selected": {"combo_id": -1, "label": "x"}},
        {"status": "selected", "selected": {"combo_id": 0, "label": "wrong"}},
        {"status": "selected"},
        {"status": "none_eligible", "selected": {"combo_id": 0}},
    ):
        sel = json.loads((repo / "docs/research" / SELECTION_FILE).read_text())
        sel.update(bad)
        sel.pop("selected", None) if "selected" not in bad else None
        (repo / "docs/research" / SELECTION_FILE).write_bytes(json_bytes(sel))
        run(repo, "add", "-A")
        run(repo, "commit", "-qm", "bad", "--allow-empty")
        with g.GateLock(repo) as lock:
            with pytest.raises(g.OosGuardError):
                g.open_gate(repo, cache, lock)
        assert not (repo / "docs/research/orange-oos-open.json").exists()


def test_local_manifest_must_equal_the_committed_copy(env: tuple[Path, Path]) -> None:
    repo, cache = env
    (cache / "cache/is/manifest.json").write_text('{"replaced": 1}\n')
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosGuardError):
            g.open_gate(repo, cache, lock)
    assert not (repo / "docs/research/orange-oos-open.json").exists()


def test_verdict_label_for_no_selection_is_accepted() -> None:
    assert "효과 없음(선택 불가)" in g.LABELS


def test_binding_covers_the_local_is_manifest(tmp_path: Path) -> None:
    from orange.selection import CODE_EXTRA, compute_binding

    repo = tmp_path / "r"
    (repo / "scripts/research/orange").mkdir(parents=True)
    (repo / "scripts/research/orange/a.py").write_text("a\n")
    for rel in CODE_EXTRA:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("x\n")
    docs = repo / "docs/research"
    docs.mkdir(parents=True)
    (docs / "orange-approximation-plan.md").write_text("p\n")
    (docs / "orange-cache-manifest-oos.json").write_text("o\n")
    a = compute_binding(repo, {"f": "1"}, "aa")
    b = compute_binding(repo, {"f": "1"}, "bb")
    c = compute_binding(repo, {"f": "2"}, "aa")
    assert a != b and a != c and a["code_sha256"] == b["code_sha256"]
    (repo / "scripts/research/orange/a.py").write_text("b\n")
    assert compute_binding(repo, {"f": "1"}, "aa")["code_sha256"] != a["code_sha256"]


def test_stale_binding_is_rejected_even_when_both_manifest_copies_match(
    env: tuple[Path, Path],
) -> None:
    repo, cache = env
    (cache / "cache/is/manifest.json").write_text('{"other": 1}\n')
    (repo / "docs/research/orange-cache-manifest-is.json").write_text('{"other": 1}\n')
    run(repo, "add", "-A")
    run(repo, "commit", "-qm", "same copies")
    with g.GateLock(repo) as lock:
        with pytest.raises(g.OosGuardError, match="binding"):
            g.open_gate(repo, cache, lock)
