#!/usr/bin/env python3
"""Generate names-only live-bot-map status.json (fail-closed)."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from feed_schema import (  # noqa: E402
    SCHEMA_VERSION,
    check_drop,
    sanitize_text,
    validate_feed,
)

AGENTS_ROOT = Path(
    os.environ.get("BOT_MAP_AGENTS_ROOT", "/home/box/agent-data/agents")
)
TZ_NAME = os.environ.get("BOT_MAP_TZ", "Asia/Shanghai")
TZ_ABBR = os.environ.get("BOT_MAP_TZ_ABBR", "北京时间")
INDEX_DB = os.environ.get("BOT_MAP_INDEX_DB")  # unset = skip overlay
HIDE = {
    x.strip().lower()
    for x in os.environ.get("BOT_MAP_HIDE", "").split(",")
    if x.strip()
}

AGENT_DIR_RE = re.compile(
    r"^(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$",
    re.I,
)


def now_tz() -> datetime:
    return datetime.now(ZoneInfo(TZ_NAME))


def to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo(TZ_NAME)).isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def discover_agent_dirs(root: Path) -> list[Path]:
    if not root.is_dir():
        raise RuntimeError(f"agents root missing or unreadable: {root}")
    out: list[Path] = []
    for p in sorted(root.iterdir()):
        if not p.is_dir():
            continue
        if not AGENT_DIR_RE.match(p.name):
            continue
        if not (p / "profile.json").is_file():
            continue
        out.append(p)
    return out


def public_id(folder_name: str) -> str:
    hex_only = folder_name.replace("-", "").lower()
    if len(hex_only) < 8 or any(c not in "0123456789abcdef" for c in hex_only):
        raise ValueError(f"bad agent folder {folder_name}")
    return hex_only[:8]


def load_clusters() -> tuple[list[dict], dict[str, str]]:
    data = load_json(ROOT / "clusters.json")
    clusters = data["clusters"]
    mapping: dict[str, str] = {}
    for c in clusters:
        for bid in c.get("bots") or []:
            mapping[str(bid).lower()] = c["key"]
    return clusters, mapping


def load_published_projects() -> list[dict]:
    allow = load_json(ROOT / "published_projects.json")
    published = set(allow.get("published") or [])
    if not published:
        return []
    catalog = load_json(ROOT / "projects.json")
    out = []
    for p in catalog.get("projects") or []:
        slug = p.get("slug")
        if slug in published:
            out.append(
                {
                    "slug": sanitize_text(str(slug), 40),
                    "name": sanitize_text(str(p.get("name") or slug), 60),
                }
            )
    return out


def maybe_index_overlay(_bots: list[dict]) -> None:
    """Optional presence check. If BOT_MAP_INDEX_DB is set but missing, refuse."""
    if INDEX_DB is None or INDEX_DB == "":
        return
    p = Path(INDEX_DB)
    if not p.is_file() or not os.access(p, os.R_OK):
        raise RuntimeError(
            f"BOT_MAP_INDEX_DB set but not readable: refuse incomplete scan"
        )
    try:
        import sqlite3

        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        tables = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        con.close()
        _ = tables
    except Exception as e:
        raise RuntimeError(f"index overlay failed closed: {e}") from e


def atomic_write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".status.", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main() -> int:
    out_path = Path(
        os.environ.get("BOT_MAP_OUT", str(ROOT / "state" / "status.json"))
    )
    prev = None
    if out_path.is_file():
        try:
            prev = load_json(out_path)
        except Exception:
            prev = None

    agents = discover_agent_dirs(AGENTS_ROOT)
    if not agents:
        raise SystemExit("refuse: zero agent folders with profile.json")

    clusters, cmap = load_clusters()
    cluster_meta = [
        {
            "key": sanitize_text(str(c["key"]), 32),
            "name": sanitize_text(str(c["name"]), 40),
            "color": str(c["color"]),
        }
        for c in clusters
    ]

    now = now_tz()
    bots: list[dict] = []
    seen: dict[str, str] = {}

    for d in agents:
        pid = public_id(d.name)
        if pid in HIDE:
            continue
        if pid in seen:
            raise SystemExit(
                f"refuse: duplicate canonical id {pid} ({seen[pid]} vs {d.name})"
            )
        seen[pid] = d.name
        try:
            profile = load_json(d / "profile.json")
        except Exception as e:
            raise SystemExit(f"refuse: unreadable profile for {pid}: {e}") from e
        # Public feed: name only (plus id/cluster for layout). Never emit role,
        # last_seen, activity, status, or routines.
        name = sanitize_text(str(profile.get("name") or pid), 40)
        if not name:
            name = pid
        cluster = cmap.get(pid, "other")
        bots.append({"id": pid, "name": name, "cluster": cluster})

    if not bots:
        raise SystemExit("refuse: zero bots after scan")

    maybe_index_overlay(bots)
    projects = load_published_projects()

    doc = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": to_iso(now),
        "timezone": TZ_NAME,
        "tz_abbr": TZ_ABBR,
        "bots": bots,
        "clusters": cluster_meta,
        "projects": projects,
        "ticker": [],
        "counts": {
            "bots": len(bots),
            "clusters": len(cluster_meta),
            "projects": len(projects),
        },
    }

    validate_feed(doc)
    check_drop(prev, doc)
    atomic_write_json(out_path, doc)
    print(f"OK wrote {out_path} bots={len(bots)} (names-only)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as e:
        print(f"FAIL: {e}", file=sys.stderr)
        raise SystemExit(1) from e
