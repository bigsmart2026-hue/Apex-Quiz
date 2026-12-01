"""Tests for the Paystack transaction helper."""
import pytest

import app.services.paystack as paystack


@pytest.mark.asyncio
async def test_initialize_requests_all_channels_without_plan(monkeypatch):
    """Checkout is a one-time payment so bank transfer (and MFBs) can appear."""
    captured = {}

    async def fake_request(method, path, **kwargs):
        captured.update(kwargs.get("json") or {})
        return {"status": True, "data": {"authorization_url": "https://checkout"}}

    monkeypatch.setattr(paystack, "_request", fake_request)

    await paystack.initialize_transaction(
        email="user@example.com",
        callback_url="https://example.com/payment/callback",
        metadata={"user_id": "1"},
    )

    assert "plan" not in captured
    assert captured["channels"] == list(paystack.CHECKOUT_CHANNELS)
    assert "bank_transfer" in captured["channels"]
    # Direct-debit bank lists only show a few mandate-enabled banks.
    assert "bank" not in captured["channels"]


def test_allowed_callback_url_accepts_request_origin():
    """Preview/mobile hosts are trusted in addition to configured origins."""
    url = "https://apex-quiz-self.vercel.app/payment/callback"

    with pytest.raises(paystack.PaystackError):
        paystack.allowed_callback_url(url, "http://localhost:5175/payment/callback")

    assert (
        paystack.allowed_callback_url(
            url,
            "http://localhost:5175/payment/callback",
            extra_origins=["https://apex-quiz-self.vercel.app"],
        )
        == url
    )


@pytest.mark.asyncio
async def test_initialize_only_sends_plan_when_requested(monkeypatch):
    """A recurring checkout keeps the explicit plan."""
    captured = {}

    async def fake_request(method, path, **kwargs):
        captured.update(kwargs.get("json") or {})
        return {"status": True, "data": {}}

    monkeypatch.setattr(paystack, "_request", fake_request)

    await paystack.initialize_transaction(
        email="user@example.com",
        callback_url="https://example.com/payment/callback",
        metadata={},
        plan="PLN_test",
    )

    assert captured["plan"] == "PLN_test"
