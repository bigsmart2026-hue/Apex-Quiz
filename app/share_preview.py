"""Server-rendered metadata for public share links."""
import base64
import json
import re
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

MAX_ENCODED_LENGTH = 8000
INDEX_HTML = Path(__file__).resolve().parents[1] / "dist" / "index.html"
_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")
_HTML_SPACE = re.compile(r"\s+")


def decode_share_payload(encoded: str) -> dict[str, Any] | None:
    """Decode a client-generated share payload, returning None when invalid."""
    if not encoded or not isinstance(encoded, str):
        return None
    if len(encoded) > MAX_ENCODED_LENGTH or not _B64URL.fullmatch(encoded):
        return None
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    if payload.get("v") != 1 or payload.get("kind") not in {"quiz", "arena"}:
        return None
    return payload


def _clean_text(value: Any, limit: int) -> str:
    text = _HTML_SPACE.sub(" ", str(value or "")).strip()
    return text[:limit].strip()


def _number(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def build_share_metadata(payload: dict[str, Any] | None) -> dict[str, str]:
    """Build the title and description used by link-preview crawlers."""
    if not payload:
        return {
            "title": "Shared Result · Apex Quiz",
            "description": "View a shared Apex Quiz result.",
        }

    is_arena = payload.get("kind") == "arena"
    title = _clean_text(
        payload.get("title") or ("Arena Battle" if is_arena else "Quiz Result"),
        120,
    )
    nickname = _clean_text(payload.get("nickname"), 48)
    score = _number(payload.get("score"))
    total = _number(payload.get("total"))
    accuracy = max(0, min(100, _number(payload.get("accuracy"))))

    if is_arena:
        standings = payload.get("standings")
        winner = standings[0] if isinstance(standings, list) and standings else {}
        if not isinstance(winner, dict):
            winner = {}
        champion = _clean_text(
            winner.get("display_name") or nickname or "The champion",
            80,
        )
        nickname = _clean_text(nickname or winner.get("nickname"), 48)
        description = (
            f"{champion} won \"{title}\" with {score} pts on Apex Arena."
        )
        if nickname:
            description += f" Naija name: {nickname}."
        return {
            "title": f"{title} · Apex Arena",
            "description": description[:200],
        }

    player = nickname or "A player"
    description = (
        f"{player} scored {score}/{total} ({accuracy}%) in \"{title}\" on Apex Quiz."
    )
    return {
        "title": f"{title} · Apex Quiz",
        "description": description[:200],
    }


def _set_meta(html: str, attribute: str, key: str, content: str) -> tuple[str, int]:
    pattern = re.compile(
        rf"<meta\b(?=[^>]*\b{attribute}\s*=\s*[\"']{re.escape(key)}[\"'])[^>]*>",
        re.IGNORECASE,
    )
    escaped = escape(content, quote=True)

    def replace(match: re.Match[str]) -> str:
        tag = match.group(0)
        if re.search(r"\bcontent\s*=", tag, re.IGNORECASE):
            return re.sub(
                r"(\bcontent\s*=\s*[\"'])[^\"']*([\"'])",
                lambda m: f"{m.group(1)}{escaped}{m.group(2)}",
                tag,
                count=1,
                flags=re.IGNORECASE,
            )
        stripped = tag.rstrip()
        if stripped.endswith("/>"):
            return f"{stripped[:-2].rstrip()} content=\"{escaped}\" />"
        return f"{stripped[:-1].rstrip()} content=\"{escaped}\">"

    return pattern.subn(replace, html, count=1)


def build_share_page(
    index_html: str,
    payload: dict[str, Any] | None,
    page_url: str,
    image_url: str,
) -> str:
    """Inject result-specific metadata into the built SPA shell."""
    metadata = build_share_metadata(payload)
    title = escape(metadata["title"], quote=True)
    description = escape(metadata["description"], quote=True)
    page = escape(page_url, quote=True)
    image = escape(image_url, quote=True)

    html, title_count = re.subn(
        r"<title>.*?</title>",
        f"<title>{title}</title>",
        index_html,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )

    extras: list[str] = []
    if title_count == 0:
        extras.append(f"<title>{title}</title>")
    tags = [
        ("name", "description", metadata["description"]),
        ("property", "og:title", metadata["title"]),
        ("property", "og:description", metadata["description"]),
        ("property", "og:image", image_url),
        ("property", "og:image:alt", "Apex Quiz golden winged A emblem"),
        ("property", "og:image:width", "512"),
        ("property", "og:image:height", "512"),
        ("property", "og:url", page_url),
        ("property", "og:type", "website"),
        ("property", "og:site_name", "Apex Quiz"),
        ("name", "twitter:card", "summary"),
        ("name", "twitter:title", metadata["title"]),
        ("name", "twitter:description", metadata["description"]),
        ("name", "twitter:image", image_url),
    ]
    for attribute, key, content in tags:
        html, count = _set_meta(html, attribute, key, content)
        if count == 0:
            extras.append(
                f'<meta {attribute}="{escape(key, quote=True)}" '
                f'content="{escape(content, quote=True)}" />'
            )

    extras.append(f'<link rel="canonical" href="{page}" />')
    block = "\n    ".join(extras)
    if "</head>" in html:
        html = html.replace("</head>", f"    {block}\n  </head>", 1)
    else:
        html = f"{block}\n{html}"
    return html


@lru_cache(maxsize=1)
def get_index_html() -> str | None:
    try:
        return INDEX_HTML.read_text(encoding="utf-8")
    except OSError:
        return None


def public_base_url(scheme: str, host: str | None, fallback: str) -> str:
    if host:
        return f"{scheme}://{host}".rstrip("/")
    return fallback.rstrip("/")
