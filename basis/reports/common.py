"""Shared helpers for markdown reports."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence


def fmt_int(n) -> str:
    try:
        return f"{int(n):,}"
    except (TypeError, ValueError):
        return "—"


def md_escape(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def md_table(headers: Sequence[str], rows: Iterable[Sequence]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md_escape(c) for c in r) + " |")
    return out


def check(name: str, ok: bool, details: str = "", warn_only: bool = False) -> tuple[str, str, str]:
    mark = "✅ pass" if ok else ("⚠️ warning" if warn_only else "❌ fail")
    return (name, mark, details)


def write_report(path: Path, lines: list[str]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    path.write_text("\n".join(lines + ["", f"_Generated {stamp} by Basis._", ""]), encoding="utf-8")
    return path
