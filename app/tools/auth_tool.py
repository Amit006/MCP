from typing import Any, Literal
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.auth.oauth2 import create_access_token, decode_token


class AuthToolInput(BaseModel):
    action: Literal["issue", "validate"] = Field(
        ..., description="'issue' creates a token, 'validate' checks one"
    )
    username: str = Field("", description="Username — required for 'issue'")
    token: str = Field("", description="Token string — required for 'validate'")


class AuthTool(BaseTool):
    name = "auth_tool"
    description = "Issue or validate JWT access tokens."
    input_schema = AuthToolInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            if input["action"] == "issue":
                token = create_access_token({"sub": input["username"]})
                return {"token": token}
            else:
                payload = decode_token(input["token"])
                return {"valid": True, "sub": payload.get("sub")}
        except Exception:
            return {"valid": False}
