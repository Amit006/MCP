import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.auth.oauth2 import create_access_token


def make_app():
    from app.mcp.registry import ToolRegistry
    from app.mcp.router import create_mcp_router
    registry = ToolRegistry()
    app = FastAPI()
    app.include_router(create_mcp_router(registry))
    return app


def test_sse_requires_auth():
    app = make_app()
    client = TestClient(app)
    response = client.get("/sse")
    assert response.status_code == 401


def test_messages_requires_auth():
    app = make_app()
    client = TestClient(app)
    response = client.post("/messages", json={"tool": "echo", "input": {}})
    assert response.status_code == 401


def test_messages_unknown_tool_returns_404():
    app = make_app()
    token = create_access_token({"sub": "testuser"})
    client = TestClient(app, raise_server_exceptions=False)
    r = client.post("/messages", json={"tool": "ghost", "input": {}},
                    headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 404


def test_messages_calls_tool():
    from pydantic import BaseModel
    from app.tools.base import BaseTool
    from app.mcp.registry import ToolRegistry
    from app.mcp.router import create_mcp_router

    class PingInput(BaseModel):
        msg: str

    class PingTool(BaseTool):
        name = "ping"
        description = "ping"
        input_schema = PingInput
        async def run(self, input):
            return {"pong": input["msg"]}

    registry = ToolRegistry()
    registry.register(PingTool())
    app = FastAPI()
    app.include_router(create_mcp_router(registry))
    token = create_access_token({"sub": "testuser"})
    client = TestClient(app)
    r = client.post("/messages", json={"tool": "ping", "input": {"msg": "hello"}},
                    headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["result"]["pong"] == "hello"
