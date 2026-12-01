"""Premium gating for AI quiz generation."""
import pytest

TEXT_PAYLOAD = {
    "text": "Photosynthesis is the process by which green plants convert sunlight into "
    "chemical energy, producing glucose and oxygen from carbon dioxide and water. " * 2,
    "question_count": 5,
}


@pytest.mark.asyncio
async def test_free_user_cannot_generate_quiz(client, auth_headers):
    response = await client.post(
        "/api/quiz/generate/text",
        json=TEXT_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "SUBSCRIPTION_REQUIRED"
    assert detail["recoverable"] is True


@pytest.mark.asyncio
async def test_anonymous_user_cannot_generate_quiz(client):
    response = await client.post("/api/quiz/generate/text", json=TEXT_PAYLOAD)

    assert response.status_code == 401
