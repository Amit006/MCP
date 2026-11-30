import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from app.auth.oauth2 import create_access_token
from app.tools.base import BaseTool
from app.mcp.registry import ToolRegistry


class PingInput(BaseModel):
    msg: str


class PingTool(BaseTool):
    name = "ping"
    description = "Ping test"
    input_schema = PingInput

    async def run(self, input):
        return {"pong": input["msg"]}


def make_app():
    from app.api.router import create_api_router
    registry = ToolRegistry()
    registry.register(PingTool())
    app = FastAPI()
    app.include_router(create_api_router(registry))
    return app


def auth_header():
    token = create_access_token({"sub": "testuser"})
    return {"Authorization": f"Bearer {token}"}


def test_list_tools():
    app = make_app()
    client = TestClient(app)
    r = client.get("/api/v1/tools", headers=auth_header())
    assert r.status_code == 200
    tools = r.json()["tools"]
    assert any(t["name"] == "ping" for t in tools)


def test_call_tool():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/ping", json={"msg": "hello"}, headers=auth_header())
    assert r.status_code == 200
    assert r.json()["result"]["pong"] == "hello"


def test_call_unknown_tool():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/unknown", json={}, headers=auth_header())
    assert r.status_code == 404


def test_call_tool_requires_auth():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/ping", json={"msg": "hello"})
    assert r.status_code == 401
