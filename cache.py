import gzip
import json
import os
import tempfile
from typing import Any


def _ensure_parent(path: str) -> None:
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def load_json_gz(path: str, default: Any):
    """Load a JSON document from a gzip file, returning default on any failure."""
    if not path or not os.path.exists(path):
        return default
    try:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, ValueError, TypeError):
        return default
    return data if data is not None else default


def save_json_gz(path: str, data: Any) -> None:
    """Atomically write JSON to a gzip file."""
    if not path:
        return
    _ensure_parent(path)
    directory = os.path.dirname(path) or "."
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(
            prefix=os.path.basename(path) + ".tmp.",
            suffix=".gz",
            dir=directory,
        )
        with os.fdopen(fd, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb") as archive:
            archive.write(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            )
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            try:
                os.unlink(temporary)
            except OSError:
                pass
