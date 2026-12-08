#!/usr/bin/env python3
"""JSON Schema + validators for live-bot-map status.json (fail-closed, names-only public)."""
from __future__ import annotations

import re
from typing import Any

SCHEMA_VERSION = 1

# Personal / owner identifiers must never appear in any public string field.
_PERSONAL = re.compile(
    r"(席本野|奔野\s*席|奔野席|Benye\s*Xi|benyexi)",
    re.I,
)

_FORBIDDEN = re.compile(
    r"(https?://|www\.|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|/(?:home|Users|workspace|var|tmp|etc)/"
    r"|(?:api[_-]?key|token|secret|password|bearer)\s*[:=]"
    r"|sk-[A-Za-z0-9]{10,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r")",
    re.I,
)

_ID_RE = re.compile(r"^[0-9a-f]{8}$")

# Public bot objects may only carry these keys.
BOT_ALLOWED_KEYS = frozenset({"id", "name", "cluster"})
# Keys that must never appear on a public bot (fail-closed).
BOT_FORBIDDEN_KEYS = frozenset(
    {
        "role",
        "last_seen",
        "activity",
        "status",
        "routines",
        "path",
        "url",
        "email",
        "command",
        "prompt",
        "token",
        "full_id",
        "description",
        "doing",
    }
)


def _is_iso(s: Any) -> bool:
    if not isinstance(s, str) or len(s) < 10:
        return False
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}T", s))


def sanitize_text(s: str, max_len: int = 80) -> str:
    """Strip URLs/emails/paths/personal names and truncate for public feed."""
    if not s:
        return ""
    t = s.replace("\n", " ").replace("\r", " ").strip()
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\S+@\S+\.\S+", "", t)
    t = re.sub(r"/(?:home|Users|workspace|var|tmp|etc)/\S*", "", t)
    t = _PERSONAL.sub("", t)
    t = re.sub(r"\s+", " ", t).strip(" -–—|·")
    if len(t) > max_len:
        t = t[: max_len - 1].rstrip() + "…"
    return t


def assert_clean_string(label: str, value: Any) -> None:
    if value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f"{label} must be string")
    if _FORBIDDEN.search(value):
        raise ValueError(f"{label} contains forbidden pattern")
    if _PERSONAL.search(value):
        raise ValueError(f"{label} contains personal name")


def validate_feed(doc: dict[str, Any]) -> None:
    if not isinstance(doc, dict):
        raise ValueError("feed must be object")
    if doc.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("schema_version mismatch")
    for k in ("generated_at", "timezone", "tz_abbr"):
        if not isinstance(doc.get(k), str) or not doc[k]:
            raise ValueError(f"missing {k}")
    assert_clean_string("timezone", doc["timezone"])
    assert_clean_string("tz_abbr", doc["tz_abbr"])
    if not _is_iso(doc["generated_at"]):
        raise ValueError("generated_at not ISO")

    bots = doc.get("bots")
    if not isinstance(bots, list) or len(bots) == 0:
        raise ValueError("bots must be non-empty list")

    seen_ids: set[str] = set()
    for i, b in enumerate(bots):
        if not isinstance(b, dict):
            raise ValueError(f"bots[{i}] not object")
        extra = set(b.keys()) - BOT_ALLOWED_KEYS
        if extra:
            raise ValueError(f"bots[{i}] has non-public keys: {sorted(extra)}")
        for bad in BOT_FORBIDDEN_KEYS:
            if bad in b:
                raise ValueError(f"bots[{i}] has forbidden key {bad}")
        bid = b.get("id")
        if not isinstance(bid, str) or not _ID_RE.match(bid):
            raise ValueError(f"bots[{i}].id invalid")
        if bid in seen_ids:
            raise ValueError(f"duplicate bot id {bid}")
        seen_ids.add(bid)
        for field in ("name", "cluster"):
            if not isinstance(b.get(field), str) or not b[field]:
                raise ValueError(f"bots[{i}].{field} missing")
            assert_clean_string(f"bots[{i}].{field}", b[field])

    clusters = doc.get("clusters")
    if not isinstance(clusters, list) or not clusters:
        raise ValueError("clusters required")
    for c in clusters:
        if not isinstance(c, dict):
            raise ValueError("cluster not object")
        for field in ("key", "name", "color"):
            if not isinstance(c.get(field), str) or not c[field]:
                raise ValueError(f"cluster missing {field}")
            assert_clean_string(f"cluster.{field}", c[field])

    projects = doc.get("projects", [])
    if not isinstance(projects, list):
        raise ValueError("projects must be list")
    for p in projects:
        if not isinstance(p, dict):
            raise ValueError("project not object")
        for field in ("slug", "name"):
            assert_clean_string(f"project.{field}", p.get(field, ""))

    ticker = doc.get("ticker", [])
    if not isinstance(ticker, list):
        raise ValueError("ticker must be list")
    # Privacy: public ticker must stay empty (no activity stream).
    if ticker:
        raise ValueError("ticker must be empty for public feed")

    counts = doc.get("counts")
    if not isinstance(counts, dict) or not isinstance(counts.get("bots"), int):
        raise ValueError("counts.bots required")
    if counts["bots"] != len(bots):
        raise ValueError("counts.bots mismatch")
    # No live/activity-derived counts in public feed.
    if "live" in counts:
        raise ValueError("counts.live must not appear in public feed")
    for ck in ("clusters", "projects"):
        if ck in counts and not isinstance(counts[ck], int):
            raise ValueError(f"counts.{ck} must be int")


def check_drop(prev: dict[str, Any] | None, new: dict[str, Any]) -> None:
    if not prev:
        return
    try:
        old_n = int(prev.get("counts", {}).get("bots") or len(prev.get("bots") or []))
    except Exception:
        return
    new_n = len(new["bots"])
    if old_n >= 4 and new_n < old_n * 0.5:
        raise ValueError(f"bot count drop >50%: {old_n} -> {new_n}")
