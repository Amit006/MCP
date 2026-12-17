from typing import Any
from pydantic import BaseModel, Field
from app.tools.base import BaseTool


class WordCountInput(BaseModel):
    text: str = Field(..., description="The text to count words in")


class WordCountTool(BaseTool):
    name = "word_count"
    description = "Counts the number of words in a block of text."
    input_schema = WordCountInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        return {"word_count": len(input["text"].split())}
