"""Two users must never see each other's cached answers, whichever transport they use."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

import app.main as main
from app.auth.oauth2 import create_access_token
from app.core.semantic_cache import semantic_cache

PROMPT = {"prompt": "what is my refund status"}
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}


@pytest.fixture
def model(monkeypatch):
    """Real cache and tool; only the embedder and the chat model are replaced."""
    fake = AsyncMock()
    fake.ainvoke.side_effect = [
        SimpleNamespace(content=f"answer {i}", usage_metadata=None, response_metadata={}) for i in range(1, 10)
    ]
    monkeypatch.setattr("app.tools.llm_inference.llm", fake)
    monkeypatch.setattr(semantic_cache, "_embed", lambda _text: [1.0, 0.0])
    semantic_cache.enabled = True
    return fake


@pytest.fixture
def client(monkeypatch):
    # A session manager can only be run once, so give each test its own.
    monkeypatch.setattr(main, "_mcp_session_manager", StreamableHTTPSessionManager(app=main.mcp_server))
    with TestClient(main.app) as c:
        yield c


def bearer(user: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token({'sub': user})}"}


def call_api(client, user):
    r = client.post("/api/v1/tools/llm_inference", json=PROMPT, headers=bearer(user))
    return r.json()["result"]


def call_messages(client, user):
    r = client.post("/messages", json={"tool": "llm_inference", "input": PROMPT}, headers=bearer(user))
    return r.json()["result"]


def rpc(client, user, method, params, session=None, id_=1):
    headers = {**MCP_HEADERS, **bearer(user), **({"mcp-session-id": session} if session else {})}
    body = {"jsonrpc": "2.0", "method": method, "params": params}
    if id_ is not None:
        body["id"] = id_
    return client.post("/mcp", json=body, headers=headers)


def open_session(client, user):
    r = rpc(client, user, "initialize", {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"},
    })
    session = r.headers["mcp-session-id"]
    rpc(client, user, "notifications/initialized", {}, session, id_=None)
    return session


def call_mcp(client, user, session):
    r = rpc(client, user, "tools/call", {"name": "llm_inference", "arguments": PROMPT}, session, id_=2)
    data = next(line[5:] for line in r.text.splitlines() if line.startswith("data:") and "result" in line)
    return json.loads(json.loads(data)["result"]["content"][0]["text"])


@pytest.mark.parametrize("call", [call_api, call_messages])
def test_http_users_do_not_share_answers(client, model, call):
    assert call(client, "alice")["response"] == "answer 1"
    bob = call(client, "bob")
    assert (bob["cache_hit"], bob["response"]) == (False, "answer 2")
    again = call(client, "alice")
    assert (again["cache_hit"], again["response"]) == (True, "answer 1")


def test_mcp_users_do_not_share_answers(client, model):
    a, b = open_session(client, "alice"), open_session(client, "bob")
    call_mcp(client, "alice", a)
    assert call_mcp(client, "bob", b)["cache_hit"] is False
    assert call_mcp(client, "alice", a)["cache_hit"] is True


def test_mcp_identity_comes_from_each_request_not_the_session_opener(client, model):
    session = open_session(client, "alice")
    call_mcp(client, "alice", session)
    assert call_mcp(client, "bob", session)["cache_hit"] is False


def test_same_user_shares_answers_across_transports(client, model):
    call_api(client, "alice")
    assert call_mcp(client, "alice", open_session(client, "alice"))["cache_hit"] is True


def test_mcp_rejects_a_token_that_names_no_user(client):
    token = create_access_token({})
    r = client.post("/mcp", json={}, headers={**MCP_HEADERS, "Authorization": f"Bearer {token}"})
    assert r.status_code == 401
