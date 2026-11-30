from pydantic import BaseModel
from typing import Any


class ToolCallResponse(BaseModel):
    tool: str
    result: Any


class ToolListResponse(BaseModel):
    tools: list[dict]
