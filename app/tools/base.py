from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel


class UpstreamError(RuntimeError):
    """An outside service the tool depends on failed; the message is safe to show."""


class BaseTool(ABC):
    name: str
    description: str
    input_schema: type[BaseModel]

    @abstractmethod
    async def run(self, input: dict[str, Any]) -> dict[str, Any]: ...

    def to_mcp_definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema.model_json_schema(),
        }
