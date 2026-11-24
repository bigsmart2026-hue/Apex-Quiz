"""Tests for the Paystack bank listing helper."""
import pytest

import app.services.paystack as paystack


@pytest.mark.asyncio
async def test_list_banks_forwards_filters_and_follows_cursor(monkeypatch):
    """All filters are sent and every cursor page is collected."""
    calls = []

    async def fake_request(method, path, **kwargs):
        calls.append((method, path, dict(kwargs.get("params") or {})))
        if len(calls) == 1:
            return {
                "status": True,
                "data": [{"code": "001"}],
                "meta": {"next": "cursor-2"},
            }
        return {
            "status": True,
            "data": [{"code": "002"}],
            "meta": {"next": None},
        }

    monkeypatch.setattr(paystack, "_request", fake_request)

    banks = await paystack.list_banks(
        country="nigeria",
        currency="NGN",
        bank_type="nuban",
        pay_with_bank_transfer=True,
    )

    assert [bank["code"] for bank in banks] == ["001", "002"]

    first_params = calls[0][2]
    assert first_params["country"] == "nigeria"
    assert first_params["currency"] == "NGN"
    assert first_params["type"] == "nuban"
    assert first_params["pay_with_bank_transfer"] is True
    assert first_params["use_cursor"] is True
    assert first_params["perPage"] == 100

    assert calls[1][2]["next"] == "cursor-2"
    assert calls[0][0] == "GET"
    assert calls[0][1] == "/bank"
