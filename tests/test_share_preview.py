"""Tests for server-rendered share-link metadata."""
import base64
import json

import pytest

import app.main as main_module
from app.share_preview import (
    build_share_metadata,
    build_share_page,
    decode_share_payload,
)


def encode_payload(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


INDEX_HTML = """<!doctype html>
<html>
  <head>
    <meta name="description" content="Old description" />
    <meta property="og:title" content="Apex Quiz" />
    <meta property="og:description" content="Old OG description" />
    <meta property="og:image" content="/logo-emblem-512.png" />
    <title>Apex Quiz</title>
  </head>
  <body><div id="root"></div></body>
</html>
"""


def test_decode_share_payload_round_trip():
    payload = {"v": 1, "kind": "quiz", "title": "Science", "score": 8}
    assert decode_share_payload(encode_payload(payload)) == payload


@pytest.mark.parametrize(
    "encoded",
    [
        "",
        "not base64!",
        "abc",
        encode_payload({"v": 2, "kind": "quiz"}),
        encode_payload({"v": 1, "kind": "unknown"}),
        "a" * 8001,
    ],
)
def test_decode_share_payload_rejects_invalid_values(encoded):
    assert decode_share_payload(encoded) is None


def test_build_share_metadata_for_quiz():
    metadata = build_share_metadata(
        {
            "v": 1,
            "kind": "quiz",
            "title": "Science",
            "nickname": "Sharp Guy",
            "score": 8,
            "total": 10,
            "accuracy": 80,
        }
    )
    assert metadata["title"] == "Science · Apex Quiz"
    assert "Sharp Guy scored 8/10 (80%)" in metadata["description"]


def test_build_share_metadata_for_arena_uses_winner():
    metadata = build_share_metadata(
        {
            "v": 1,
            "kind": "arena",
            "title": "Friday Battle",
            "score": 950,
            "nickname": "Area Father",
            "standings": [
                {
                    "display_name": "Ada",
                    "nickname": "Area Father",
                    "score": 950,
                }
            ],
        }
    )
    assert metadata["title"] == "Friday Battle · Apex Arena"
    assert metadata["description"].startswith("Ada won \"Friday Battle\" with 950 pts")


def test_build_share_page_replaces_and_adds_metadata():
    html = build_share_page(
        INDEX_HTML,
        {
            "v": 1,
            "kind": "quiz",
            "title": "Science & <Fun>",
            "nickname": "Sharp Guy",
            "score": 9,
            "total": 10,
            "accuracy": 90,
        },
        "https://quiz.example/share/payload",
        "https://quiz.example/logo-emblem-512.png",
    )
    assert "<title>Science &amp; &lt;Fun&gt; · Apex Quiz</title>" in html
    assert 'content="Science &amp; &lt;Fun&gt; · Apex Quiz"' in html
    assert 'property="og:url" content="https://quiz.example/share/payload"' in html
    assert 'property="og:image" content="https://quiz.example/logo-emblem-512.png"' in html
    assert 'name="twitter:card" content="summary"' in html
    assert '<link rel="canonical" href="https://quiz.example/share/payload" />' in html
    assert html.count("<title>") == 1


@pytest.mark.asyncio
async def test_share_route_renders_personalized_metadata(client, monkeypatch):
    payload = encode_payload(
        {
            "v": 1,
            "kind": "quiz",
            "title": "Science",
            "nickname": "Sharp Guy",
            "score": 8,
            "total": 10,
            "accuracy": 80,
        }
    )
    monkeypatch.setattr(main_module, "get_index_html", lambda: INDEX_HTML)

    response = await client.get(f"/share/{payload}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Science · Apex Quiz</title>" in response.text
    assert "Sharp Guy scored 8/10 (80%)" in response.text
    assert f'property="og:url" content="http://test/share/{payload}"' in response.text


@pytest.mark.asyncio
async def test_share_route_falls_back_without_frontend_build(client, monkeypatch):
    monkeypatch.setattr(main_module, "get_index_html", lambda: None)

    response = await client.get("/share/anything")

    assert response.status_code == 503
    assert "Shared result unavailable" in response.text
