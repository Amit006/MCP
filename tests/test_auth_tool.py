import pytest


@pytest.mark.asyncio
async def test_auth_tool_issue():
    from app.tools.auth_tool import AuthTool
    tool = AuthTool()
    result = await tool.run({"action": "issue", "username": "alice", "token": ""})
    assert "token" in result
    assert result["token"].startswith("ey")


@pytest.mark.asyncio
async def test_auth_tool_validate_valid():
    from app.auth.oauth2 import create_access_token
    from app.tools.auth_tool import AuthTool
    token = create_access_token({"sub": "alice"})
    tool = AuthTool()
    result = await tool.run({"action": "validate", "username": "", "token": token})
    assert result["valid"] is True


@pytest.mark.asyncio
async def test_auth_tool_validate_invalid():
    from app.tools.auth_tool import AuthTool
    tool = AuthTool()
    result = await tool.run({"action": "validate", "username": "", "token": "bad.token"})
    assert result["valid"] is False
