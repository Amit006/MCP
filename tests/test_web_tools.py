"""Free LangChain lookup tools. No test here touches the network."""
import json
import os
import subprocess
import sys
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.router import create_api_router
from app.auth.oauth2 import create_access_token
from app.mcp.registry import ToolRegistry
from app.tools import web_tools
from app.tools.web_tools import WebLookupTool, register_web_tools

NAMES = {"wikipedia", "wikidata", "arxiv", "pubmed", "stack_exchange", "duckduckgo_search"}


class FakeWrapper:
    def __init__(self, answer="found it"):
        self.answer = answer

    def run(self, query):
        if isinstance(self.answer, Exception):
            raise self.answer
        return f"{self.answer}: {query}"


def tool(build):
    return WebLookupTool("demo", "Demo Site", "Finds things.", build)


def test_all_free_tools_are_offered_with_unique_names():
    tools = register_web_tools()
    assert len(tools) == len(NAMES)
    assert {t.name for t in tools} == NAMES


def test_definition_tells_the_client_the_query_leaves_the_server():
    definition = tool(FakeWrapper).to_mcp_definition()
    assert "Demo Site" in definition["description"]
    assert definition["inputSchema"]["required"] == ["query"]


async def test_run_returns_result_with_its_source():
    assert await tool(FakeWrapper).run({"query": "cats"}) == {"source": "Demo Site", "result": "found it: cats"}


@pytest.mark.parametrize("query", ["", "x" * 301])
async def test_bad_queries_are_rejected_before_any_lookup(query):
    def build():
        raise AssertionError("must not be called")

    with pytest.raises(ValidationError):
        await tool(build).run({"query": query})


async def test_slow_site_times_out(monkeypatch):
    monkeypatch.setattr(web_tools, "TIMEOUT_SECONDS", 0.05)

    class Slow:
        def run(self, query):
            time.sleep(0.5)

    with pytest.raises(RuntimeError, match="Demo Site did not answer"):
        await tool(Slow).run({"query": "cats"})


async def test_site_failure_names_the_site():
    with pytest.raises(RuntimeError, match="Demo Site lookup failed: boom"):
        await tool(lambda: FakeWrapper(ValueError("boom"))).run({"query": "cats"})


@pytest.mark.parametrize("name", sorted(NAMES))
def test_each_real_wrapper_can_be_built(name):
    pytest.importorskip("wikipedia", reason="needs the 'web' extra")
    built = next(t for t in register_web_tools() if t.name == name)
    assert callable(built._build().run)


@pytest.mark.parametrize("flag, expected", [("true", True), ("false", False), ("", False)])
def test_server_offers_web_tools_only_when_switched_on(flag, expected):
    code = "from app.main import registry; print([t['name'] for t in registry.list_tools()])"
    env = {**os.environ, "MCP_WEB_TOOLS": flag}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert ("'wikipedia'" in out.stdout) is expected


async def test_rate_limit_page_gives_a_clear_message():
    # A throttled site replies with plain text, which the wrappers fail to parse as JSON.
    with pytest.raises(RuntimeError, match="Demo Site refused the request.*try again in a minute"):
        await tool(lambda: FakeWrapper(json.JSONDecodeError("Expecting value", "", 0))).run({"query": "cats"})


def test_http_api_reports_a_failed_site_as_502_with_the_reason():
    registry = ToolRegistry()
    registry.register(tool(lambda: FakeWrapper(ValueError("boom"))))
    app = FastAPI()
    app.include_router(create_api_router(registry))
    headers = {"Authorization": f"Bearer {create_access_token({'sub': 'alice'})}"}
    r = TestClient(app, raise_server_exceptions=False).post("/api/v1/tools/demo", json={"query": "cats"}, headers=headers)
    assert (r.status_code, r.json()["detail"]) == (502, "Demo Site lookup failed: boom")
