"""Append-only, hash-chained audit ledger for connector decisions."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:  # POSIX hosts; this project targets macOS/Linux.
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

_GENESIS = "0" * 64
_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _LOCKS_GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[key] = lock
        return lock


def canonical_digest(value: Any) -> str:
    """Stable SHA-256 digest of a JSON-serialisable value."""
    try:
        raw = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
        )
    except (TypeError, ValueError):
        raw = repr(value)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _record_hash(record: dict[str, Any]) -> str:
    material = {k: v for k, v in record.items() if k != "hash"}
    raw = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class AuditLog:
    """A JSONL ledger where each record commits to its predecessor."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path).expanduser()

    def _ensure_parent(self) -> None:
        parent = self.path.parent
        if not parent.exists():
            parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(parent, 0o700)
            except OSError:  # pragma: no cover - best effort on unusual filesystems
                pass

    def _read_text_locked(self) -> str | None:
        """Read the ledger under the same lock writers use (best effort cross-process)."""
        with _lock_for(self.path):
            if not self.path.exists():
                return None
            with open(self.path, "r", encoding="utf-8") as handle:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_SH)
                try:
                    return handle.read()
                finally:
                    if fcntl is not None:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def append(
        self,
        *,
        principal: str,
        role: str,
        capability: str,
        permission: str | None,
        decision: str,
        reason: str,
        params_digest: str | None,
        result_digest: str | None,
        duration_ms: float,
        trace_id: str,
    ) -> dict[str, Any]:
        if decision not in {"allow", "deny", "error"}:
            raise ValueError("decision must be allow, deny or error")
        self._ensure_parent()
        with _lock_for(self.path):
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                os.chmod(self.path, 0o600)
                with os.fdopen(fd, "r+", encoding="utf-8") as handle:
                    if fcntl is not None:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                    handle.seek(0)
                    lines = [line for line in handle.read().splitlines() if line.strip()]
                    seq = 1
                    prev_hash = _GENESIS
                    if lines:
                        last = json.loads(lines[-1])
                        seq = int(last["seq"]) + 1
                        prev_hash = str(last["hash"])
                    record: dict[str, Any] = {
                        "seq": seq,
                        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "principal": principal,
                        "role": role,
                        "capability": capability,
                        "permission": permission,
                        "decision": decision,
                        "reason": reason,
                        "params_digest": params_digest,
                        "result_digest": result_digest,
                        "duration_ms": round(max(duration_ms, 0.0), 3),
                        "trace_id": trace_id,
                        "prev_hash": prev_hash,
                    }
                    record["hash"] = _record_hash(record)
                    handle.seek(0, os.SEEK_END)
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                    if fcntl is not None:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                    return record
            except Exception:
                # os.fdopen owns the descriptor once entered; if it failed before
                # entering, close is handled by the OS on process exit.
                raise

    def verify(self) -> dict[str, Any]:
        """Verify sequence continuity, predecessor links and record digests."""
        text = self._read_text_locked()
        if text is None:
            return {"ok": True, "count": 0, "first_bad_seq": None, "error": None}
        lines = text.splitlines()
        expected_seq = 1
        previous = _GENESIS
        for index, line in enumerate(lines, start=1):
            if not line.strip():
                return {"ok": False, "count": index - 1, "first_bad_seq": expected_seq, "error": "blank line"}
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return {"ok": False, "count": index - 1, "first_bad_seq": expected_seq, "error": "malformed JSON"}
            if not isinstance(record, dict):
                return {"ok": False, "count": index - 1, "first_bad_seq": expected_seq, "error": "record is not an object"}
            seq = record.get("seq")
            if seq != expected_seq:
                return {"ok": False, "count": index - 1, "first_bad_seq": seq if isinstance(seq, int) else expected_seq, "error": "sequence gap"}
            if record.get("prev_hash") != previous:
                return {"ok": False, "count": index - 1, "first_bad_seq": seq, "error": "previous hash mismatch"}
            claimed = record.get("hash")
            if not isinstance(claimed, str) or claimed != _record_hash(record):
                return {"ok": False, "count": index - 1, "first_bad_seq": seq, "error": "record hash mismatch"}
            previous = claimed
            expected_seq += 1
        return {"ok": True, "count": expected_seq - 1, "first_bad_seq": None, "error": None}

    def recent(
        self,
        limit: int = 20,
        *,
        decision: str | None = None,
        capability: str | None = None,
        principal: str | None = None,
    ) -> list[dict[str, Any]]:
        text = self._read_text_locked()
        if text is None:
            return []
        entries: list[dict[str, Any]] = []
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if decision and entry.get("decision") != decision:
                continue
            if capability and entry.get("capability") != capability:
                continue
            if principal and entry.get("principal") != principal:
                continue
            entries.append(entry)
        return entries[-max(limit, 0):] if limit else []
