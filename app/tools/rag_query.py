from typing import Any
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.rag.pipeline import query_graph
from app.rag.store import rag_store


class RagQueryInput(BaseModel):
    query: str = Field(..., description="The question to answer from the document store")
    top_k: int = Field(5, description="Number of chunks to retrieve")


class RagQueryTool(BaseTool):
    name = "rag_query"
    description = "Query the RAG document store with a question. Returns an answer with source citations."
    input_schema = RagQueryInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        if rag_store.is_empty():
            return {"error": "index_empty", "message": "No documents ingested yet"}
        try:
            result = await query_graph.ainvoke({
                "query": input["query"],
                "retrieved_chunks": [],
                "answer": "",
            })
            sources = list({
                chunk.metadata.get("source", "unknown")
                for chunk in result.get("retrieved_chunks", [])
            })
            return {"answer": result["answer"], "sources": sources}
        except Exception as e:
            return {"error": str(e)}
