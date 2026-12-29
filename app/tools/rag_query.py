import json
from typing import Any
from pydantic import BaseModel, Field
from app.core.config import settings
from app.core.identity import current_user_id
from app.core.semantic_cache import semantic_cache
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
        # Private to a user, and apart from llm_inference answers.
        model_name = settings.ollama_model if settings.llm_provider == "ollama" else "claude-haiku-5-5"
        namespace = json.dumps(["rag", current_user_id.get(), model_name])
        hit = semantic_cache.lookup(input["query"], namespace)
        if hit:
            return {**hit.value, "cache_hit": True, "similarity": hit.similarity}
        version = rag_store.version
        try:
            result = await query_graph.ainvoke({
                "query": input["query"],
                "retrieved_chunks": [],
                "answer": "",
            })
            chunks = result.get("retrieved_chunks", [])
            sources = list({chunk.metadata.get("source", "unknown") for chunk in chunks})
            answer = {"answer": result["answer"], "sources": sources}
            doc_ids = tuple({c.metadata["doc_id"] for c in chunks if "doc_id" in c.metadata})
            # An answer written while documents changed may already be stale.
            if doc_ids and rag_store.version == version:
                semantic_cache.store(input["query"], answer, namespace, doc_ids=doc_ids)
            return {**answer, "cache_hit": False}
        except Exception as e:
            return {"error": str(e)}
