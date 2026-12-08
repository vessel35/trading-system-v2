"""Cache reader. The public constructor opens the in-sample cache only (plan section 3)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from .bars import MinuteRow


class CacheIntegrityError(Exception):
    pass


class CacheReader:
    def __init__(self, root: Path, window: str, _token: object = None) -> None:
        if window.upper() == "OOS" and _token is not _OOS_TOKEN:
            raise PermissionError("the out-of-sample cache is opened only by oos_gate")
        if window.upper() not in ("IS", "OOS"):
            raise ValueError(window)
        self.dir = root / "cache" / window.lower()
        self.window = window.upper()
        self.manifest: dict[str, Any] = json.loads((self.dir / "manifest.json").read_text())

    @classmethod
    def for_is(cls, root: Path) -> CacheReader:
        r = cls(root, "IS")
        r.verify()
        return r

    def manifest_sha256(self) -> str:
        return hashlib.sha256((self.dir / "manifest.json").read_bytes()).hexdigest()

    def verify(self) -> None:
        for meta in (*self.manifest["minute_files"], *self.manifest["funding_files"]):
            path = self.dir.parent / meta["path"]
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
                raise CacheIntegrityError(meta["path"])

    def minutes(self, symbol: str) -> list[MinuteRow]:
        out: list[MinuteRow] = []
        for meta in sorted(self.manifest["minute_files"], key=lambda m: m["path"]):
            if meta["symbol"] != symbol:
                continue
            with gzip.open(self.dir.parent / meta["path"], "rt", encoding="utf-8") as fh:
                for line in fh:
                    t, o, h, lo, c, v = line.rstrip("\n").split(",")
                    out.append(MinuteRow(int(t), float(o), float(h), float(lo), float(c), float(v)))
        return out

    def funding(self, symbol: str) -> list[tuple[int, str]]:
        for meta in self.manifest["funding_files"]:
            if meta["symbol"] == symbol:
                text = (self.dir.parent / meta["path"]).read_text(encoding="utf-8")
                return [
                    (int(a), b) for a, b in (ln.split(",", 1) for ln in text.splitlines() if ln)
                ]
        return []


_OOS_TOKEN = object()


def _open_oos(root: Path, expected_manifest_sha256: str, token: object) -> CacheReader:
    """Used by oos_gate only (it passes the token it imports from here)."""
    r = CacheReader(root, "OOS", token)
    if r.manifest_sha256() != expected_manifest_sha256:
        raise CacheIntegrityError("oos manifest")
    r.verify()
    return r


def _oos_token() -> object:
    return _OOS_TOKEN
