import hashlib
from typing import Any
from pydantic import BaseModel, Field
from app.core.semantic_cache import semantic_cache
from app.tools.base import BaseTool
from app.rag.pipeline import ingest_graph
from app.rag.store import rag_store


class RagIngestInput(BaseModel):
    text: str = Field(..., description="The document text to ingest")
    metadata: dict = Field(default_factory=dict, description="Metadata like source, author, date")


class RagIngestTool(BaseTool):
    name = "rag_ingest"
    description = "Ingest a document into the RAG store. Chunks and indexes the text for future queries."
    input_schema = RagIngestInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            result = await ingest_graph.ainvoke({
                "raw_text": input["text"],
                "metadata": input.get("metadata", {}),
                "chunks": [],
            })
            chunks = result["chunks"]
            # The same source means a new version of the same document.
            source = input.get("metadata", {}).get("source")
            doc_id = str(source) if source else hashlib.md5(input["text"].encode()).hexdigest()[:12]
            for chunk in chunks:
                chunk.metadata["doc_id"] = doc_id
            rag_store.replace_document(doc_id, chunks)
            invalidated = semantic_cache.invalidate_by_doc(doc_id)
            return {"doc_id": doc_id, "chunks": len(chunks), "invalidated": invalidated}
        except Exception as e:
            return {"error": str(e)}
