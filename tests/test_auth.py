"""Test authentication endpoints."""
import pytest
from httpx import AsyncClient

from app.api.routes import auth as auth_routes


class TestAuth:
    """Authentication tests."""

    @pytest.mark.asyncio
    async def test_security_headers_are_present(self, client: AsyncClient):
        """Browser hardening headers are applied to responses."""
        response = await client.get("/api/health")

        assert response.status_code == 200
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["cross-origin-opener-policy"] == "same-origin-allow-popups"
    
    @pytest.mark.asyncio
    async def test_register(self, client: AsyncClient):
        """Test user registration."""
        response = await client.post("/api/auth/register", json={
            "email": "newuser@example.com",
            "password": "password123",
            "full_name": "New User"
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]
        assert "refresh_token" in data["data"]
        assert data["data"]["user"]["email"] == "newuser@example.com"
    
    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, client: AsyncClient, test_user):
        """Test registration with existing email."""
        response = await client.post("/api/auth/register", json={
            "email": "test@example.com",
            "password": "password123",
        })
        
        assert response.status_code == 400
        data = response.json()
        assert data["detail"]["code"] == "INVALID_REQUEST"
    
    @pytest.mark.asyncio
    async def test_login(self, client: AsyncClient, test_user):
        """Test user login."""
        response = await client.post("/api/auth/login", data={
            "username": "test@example.com",
            "password": "testpassword123"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]
        assert data["data"]["user"]["email"] == "test@example.com"
    
    @pytest.mark.asyncio
    async def test_login_invalid_credentials(self, client: AsyncClient, test_user):
        """Test login with wrong password."""
        response = await client.post("/api/auth/login", data={
            "username": "test@example.com",
            "password": "wrongpassword"
        })
        
        assert response.status_code == 401
        data = response.json()
        assert data["detail"]["code"] == "INVALID_TOKEN"
    
    @pytest.mark.asyncio
    async def test_refresh_token(self, client: AsyncClient, test_user, auth_headers):
        """Test token refresh."""
        # First login to get refresh token
        login_response = await client.post("/api/auth/login", data={
            "username": "test@example.com",
            "password": "testpassword123"
        })
        refresh_token = login_response.json()["data"]["refresh_token"]
        
        response = await client.post("/api/auth/refresh", json={
            "refresh_token": refresh_token
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]
    
    @pytest.mark.asyncio
    async def test_get_me(self, client: AsyncClient, auth_headers):
        """Get current user info."""
        response = await client.get("/api/auth/me", headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["email"] == "test@example.com"
    
    @pytest.mark.asyncio
    async def test_get_me_unauthorized(self, client: AsyncClient):
        """Get current user without auth."""
        response = await client.get("/api/auth/me")
        
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_subscription_status_free(self, client: AsyncClient, auth_headers):
        """Get subscription status for free user."""
        response = await client.get("/api/auth/subscription", headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["tier"] == "free"
        assert data["data"]["is_paid"] is False
        assert data["data"]["question_limit"] == 10
    
    @pytest.mark.asyncio
    async def test_subscription_status_premium(self, client: AsyncClient, premium_auth_headers):
        """Get subscription status for premium user."""
        response = await client.get("/api/auth/subscription", headers=premium_auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["tier"] == "premium"
        assert data["data"]["is_paid"] is True
        assert data["data"]["question_limit"] == 50

    @pytest.mark.asyncio
    async def test_firebase_login_creates_linked_user(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ):
        """A verified Firebase token provisions a local account."""
        async def fake_verify(_id_token: str):
            return {
                "sub": "firebase-new-user",
                "email": "firebase-new@example.com",
                "email_verified": True,
                "name": "Firebase New",
            }

        monkeypatch.setattr(auth_routes, "verify_firebase_id_token", fake_verify)

        response = await client.post(
            "/api/auth/firebase", json={"id_token": "x" * 40}
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["user"]["email"] == "firebase-new@example.com"
        assert data["access_token"]

    @pytest.mark.asyncio
    async def test_firebase_login_does_not_adopt_linked_email(
        self, client: AsyncClient, test_user, db_session, monkeypatch: pytest.MonkeyPatch
    ):
        """A different Firebase UID cannot take over a linked local email."""
        test_user.firebase_uid = "already-linked-uid"
        db_session.add(test_user)
        await db_session.commit()

        async def fake_verify(_id_token: str):
            return {
                "sub": "different-firebase-uid",
                "email": "test@example.com",
                "email_verified": True,
            }

        monkeypatch.setattr(auth_routes, "verify_firebase_id_token", fake_verify)

        response = await client.post(
            "/api/auth/firebase", json={"id_token": "x" * 40}
        )

        assert response.status_code == 409

    @pytest.mark.asyncio
    async def test_firebase_login_requires_email(
        self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ):
        """A verified token without an email is rejected."""
        async def fake_verify(_id_token: str):
            return {"sub": "firebase-no-email", "email_verified": True}

        monkeypatch.setattr(auth_routes, "verify_firebase_id_token", fake_verify)

        response = await client.post(
            "/api/auth/firebase", json={"id_token": "x" * 40}
        )

        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_logout_revokes_existing_tokens(
        self, client: AsyncClient, auth_headers
    ):
        """Logout invalidates tokens issued before the token-version bump."""
        response = await client.post("/api/auth/logout", headers=auth_headers)
        assert response.status_code == 200

        response = await client.get("/api/auth/me", headers=auth_headers)
        assert response.status_code == 401