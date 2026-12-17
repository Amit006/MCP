from fastapi.testclient import TestClient
from app.auth.oauth2 import create_access_token


def test_mcp_http_requires_auth_then_allows_a_valid_token():
    # Both checks share one TestClient context: StreamableHTTPSessionManager
    # is a module-level singleton whose .run() can only be entered once per
    # instance, and a real server process only enters its lifespan once too.
    from app.main import app
    with TestClient(app) as client:
        r = client.get("/mcp")
        assert r.status_code == 401

        token = create_access_token({"sub": "testuser"})
        r2 = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"},
                },
            },
        )
        assert r2.status_code == 200
        assert "anthropic-mcp-hub" in r2.text
