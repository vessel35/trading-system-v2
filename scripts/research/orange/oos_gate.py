"""Procedural out-of-sample gate (plan 5.3, 6.16, 7.9); the only module opening the OOS cache."""

from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .artifacts import json_bytes
from .cache_read import CacheReader, _oos_token, _open_oos
from .config import (
    CACHE_REL,
    DOCS_DIR,
    IS_ARTIFACTS,
    MANIFEST_IS_FILE,
    MANIFEST_OOS_FILE,
    MAX_GATE_JSON_BYTES,
    OOS_ARTIFACTS,
    OPEN_RECORD_FILE,
    SELECTION_FILE,
    VERDICT_FILE,
)
from .selection import compute_binding, sha256_bytes

LABELS = ("효과 있음", "양수이나 불확실", "효과 없음", "효과 없음(선택 불가)")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


class GateBusyError(Exception):
    pass


class OosAlreadyOpenedError(Exception):
    pass


class OosGuardError(Exception):
    pass


class OosNotOpenedError(Exception):
    pass


class OosIncompleteError(Exception):
    pass


class SelectionFrozenError(Exception):
    pass


class GateLock:
    def __init__(self, repo: Path) -> None:
        self.path = repo / CACHE_REL / "gate.lock"
        self.fh: Any = None

    def __enter__(self) -> GateLock:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "w")
        try:
            fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            self.fh.close()
            raise GateBusyError(str(self.path)) from e
        return self

    def __exit__(self, *exc: object) -> None:
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def head_of(repo: Path) -> str:
    r = git(repo, "rev-parse", "HEAD")
    if r.returncode != 0:
        raise OosGuardError("git rev-parse HEAD failed")
    return r.stdout.decode().strip()


def record_path(repo: Path) -> Path:
    return repo / DOCS_DIR / OPEN_RECORD_FILE


def already_opened(repo: Path, head: str | None = None) -> bool:
    if record_path(repo).exists():
        return True
    h = head or head_of(repo)
    r = git(repo, "log", "-1", "--format=%H", h, "--", f"{DOCS_DIR}/{OPEN_RECORD_FILE}")
    return bool(r.stdout.strip())


def guard_selection_frozen(repo: Path) -> None:
    if already_opened(repo):
        raise SelectionFrozenError(OPEN_RECORD_FILE)


def load_object(data: bytes) -> dict[str, Any]:
    """Strict read: size, BOM, UTF-8, duplicate keys, deep nesting, object on top."""
    if len(data) > MAX_GATE_JSON_BYTES or data.startswith(b"\xef\xbb\xbf"):
        raise OosGuardError("size or bom")

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [k for k, _ in pairs]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate key")
        return dict(pairs)

    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=hook)
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise OosGuardError(str(e)) from e
    if not isinstance(obj, dict):
        raise OosGuardError("top level is not an object")
    return obj


def gate_paths(repo: Path) -> list[str]:
    paths = [
        "docs/research/orange-approximation-plan.md",
        f"{DOCS_DIR}/{MANIFEST_IS_FILE}",
        f"{DOCS_DIR}/{MANIFEST_OOS_FILE}",
    ]
    paths += sorted(
        str(p.relative_to(repo)) for p in (repo / "scripts/research/orange").glob("*.py")
    )
    paths += [f"{DOCS_DIR}/{n}" for n in IS_ARTIFACTS]
    return paths


@dataclass(frozen=True)
class GateResult:
    reader: CacheReader
    selection: dict[str, Any]
    selection_sha256: str
    head: str


def committed_bytes(repo: Path, head: str, rel: str) -> bytes:
    r = git(repo, "show", f"{head}:{rel}")
    if r.returncode != 0:
        raise OosGuardError(f"not committed: {rel}")
    return r.stdout


def _check_selection(repo: Path, cache_root: Path, head: str) -> tuple[dict[str, Any], bytes]:
    for rel in gate_paths(repo):
        if git(repo, "ls-files", "--error-unmatch", rel).returncode != 0:
            raise OosGuardError(f"untracked: {rel}")
        if git(repo, "diff", "--quiet", head, "--", rel).returncode != 0:
            raise OosGuardError(f"modified: {rel}")
    rel_sel = f"{DOCS_DIR}/{SELECTION_FILE}"
    data = (repo / rel_sel).read_bytes()
    if committed_bytes(repo, head, rel_sel) != data:
        raise OosGuardError("selection differs from head")
    sel = load_object(data)
    validate_selection(sel)
    # only the in-sample manifest is compared here; the out-of-sample cache is never read before
    # the gate has passed every check (its manifest hash is verified by the opener afterwards)
    local = (cache_root / "cache/is/manifest.json").read_bytes()
    if (repo / DOCS_DIR / MANIFEST_IS_FILE).read_bytes() != local:
        raise OosGuardError("in-sample manifest copy differs from the local cache")
    recomputed = _binding_now(repo, cache_root)
    if sel.get("binding") != recomputed:
        raise OosGuardError("binding differs")
    return sel, data


def validate_selection(sel: dict[str, Any]) -> None:
    """Shape check before the opening record is written or any OOS file is touched."""
    from .config import enumerate_combos

    if sel.get("status") not in ("selected", "none_eligible") or not isinstance(
        sel.get("binding"), dict
    ):
        raise OosGuardError("selection status or binding")
    if "selected" not in sel:
        raise OosGuardError("selection has no selected field")
    d = sel["selected"]
    if sel["status"] == "none_eligible":
        if d is not None:
            raise OosGuardError("none_eligible with a selection")
        return
    if not isinstance(d, dict) or type(d.get("combo_id")) is not int:
        raise OosGuardError("selected combo shape")
    combos = enumerate_combos()
    if not 0 <= d["combo_id"] < len(combos) or combos[d["combo_id"]].label != d.get("label"):
        raise OosGuardError("selected combo is not one of the 144")


def _binding_now(repo: Path, cache_root: Path) -> dict[str, object]:
    # the in-sample manifest hashed here is the one the evaluation verifies its files against
    is_manifest = sha256_bytes((cache_root / "cache/is/manifest.json").read_bytes())
    files = {n: sha256_bytes((repo / DOCS_DIR / n).read_bytes()) for n in IS_ARTIFACTS[:-1]}
    return compute_binding(repo, files, is_manifest)


def open_gate(repo: Path, cache_root: Path, lock: GateLock) -> GateResult:
    _ = lock
    head = head_of(repo)
    if already_opened(repo, head):
        raise OosAlreadyOpenedError(OPEN_RECORD_FILE)
    sel, data = _check_selection(repo, cache_root, head)
    rec = {
        "opened_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "head_commit": head,
        "selection_sha256": sha256_bytes(data),
        "binding": sel["binding"],
    }
    path = record_path(repo)
    try:
        with open(path, "xb") as fh:
            fh.write(json_bytes(rec))
            fh.flush()
            os.fsync(fh.fileno())
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except FileExistsError as e:
        raise OosAlreadyOpenedError(OPEN_RECORD_FILE) from e
    reader = _open_oos(cache_root, sel["binding"]["oos_manifest_sha256"], _oos_token())
    return GateResult(reader, sel, sha256_bytes(data), head)


def _complete(repo: Path, head: str, rec_bytes: bytes, sel_sha: str) -> None:
    ver_rel = f"{DOCS_DIR}/{VERDICT_FILE}"
    vpath = repo / ver_rel
    if not vpath.exists():
        raise OosIncompleteError("no verdict")
    vdata = vpath.read_bytes()
    if committed_bytes(repo, head, ver_rel) != vdata:
        raise OosGuardError("verdict differs from head")
    v = load_object(vdata)
    label = v.get("label")
    if not isinstance(label, str) or label.replace(" [underpowered]", "") not in LABELS:
        raise OosGuardError("label")
    c = v.get("completion")
    ok = (
        isinstance(c, dict)
        and set(c) == {"open_record_sha256", "selection_sha256", "oos_files"}
        and all(
            isinstance(c[k], str) and HEX64.match(c[k])
            for k in ("open_record_sha256", "selection_sha256")
        )
        and isinstance(c["oos_files"], list)
        and all(
            isinstance(e, list)
            and len(e) == 2
            and isinstance(e[0], str)
            and isinstance(e[1], str)
            and HEX64.match(e[1])
            for e in c["oos_files"]
        )
    )
    if not ok:
        raise OosIncompleteError("completion malformed")
    assert isinstance(c, dict)
    if c["open_record_sha256"] != sha256_bytes(rec_bytes) or c["selection_sha256"] != sel_sha:
        raise OosIncompleteError("completion mismatch")
    paths = [f"{DOCS_DIR}/{n}" for n in OOS_ARTIFACTS[:-1]]
    if [e[0] for e in c["oos_files"]] != paths:
        raise OosIncompleteError("completion paths")
    for rel, digest in c["oos_files"]:
        p = repo / rel
        if not p.exists():
            raise OosIncompleteError(rel)
        data = p.read_bytes()
        if sha256_bytes(data) != digest or committed_bytes(repo, head, rel) != data:
            raise OosIncompleteError(rel)


def reader_for_rerun(repo: Path, cache_root: Path, lock: GateLock) -> GateResult:
    _ = lock
    head = head_of(repo)
    rpath = record_path(repo)
    if not rpath.exists():
        raise OosNotOpenedError(OPEN_RECORD_FILE)
    rec_bytes = rpath.read_bytes()
    rel_rec = f"{DOCS_DIR}/{OPEN_RECORD_FILE}"
    if committed_bytes(repo, head, rel_rec) != rec_bytes:
        raise OosGuardError("record differs from head")
    rec = load_object(rec_bytes)
    for k in ("opened_at_utc", "head_commit", "selection_sha256"):
        if not isinstance(rec.get(k), str):
            raise OosGuardError(f"record field {k}")
    if not isinstance(rec.get("binding"), dict):
        raise OosGuardError("record binding")
    if git(repo, "merge-base", "--is-ancestor", rec["head_commit"], head).returncode != 0:
        raise OosGuardError("record head is not an ancestor")
    sel, data = _check_selection(repo, cache_root, head)
    sel_sha = sha256_bytes(data)
    old = git(repo, "show", f"{rec['head_commit']}:{DOCS_DIR}/{SELECTION_FILE}")
    if (
        sel_sha != rec["selection_sha256"]
        or old.returncode != 0
        or sha256_bytes(old.stdout) != sel_sha
        or sel["binding"] != rec["binding"]
    ):
        raise OosGuardError("selection or binding differs from the record")
    _complete(repo, head, rec_bytes, sel_sha)
    reader = _open_oos(cache_root, sel["binding"]["oos_manifest_sha256"], _oos_token())
    return GateResult(reader, sel, sel_sha, head)
