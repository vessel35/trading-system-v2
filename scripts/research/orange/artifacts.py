"""Result file serialization (plan section 6.20) and atomic writes."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
from enum import Enum
from pathlib import Path
from typing import Any

from .config import MAX_GATE_JSON_BYTES, MAX_RESULT_BYTES


class ResultTooLargeError(Exception):
    pass


def fmt(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Enum):
        return v.name
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        return repr(0.0 if v == 0.0 else v)
    return str(v)


def tsv(header: list[str], rows: list[list[object]]) -> bytes:
    lines = ["\t".join(header)] + ["\t".join(fmt(x) for x in r) for r in rows]
    return ("\n".join(lines) + "\n").encode("utf-8")


def gz(data: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0, filename="") as g:
        g.write(data)
    return buf.getvalue()


def _clean(o: Any) -> Any:
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return "nan" if math.isnan(o) else ("inf" if o > 0 else "-inf")
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def json_bytes(obj: Any) -> bytes:
    return (
        json.dumps(_clean(obj), sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
        + "\n"
    ).encode("utf-8")


def write_atomic(path: Path, data: bytes, gate_json: bool = False) -> str:
    limit = MAX_GATE_JSON_BYTES if gate_json else MAX_RESULT_BYTES
    if len(data) > limit:
        raise ResultTooLargeError(path.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.rename(path)
    return hashlib.sha256(data).hexdigest()
