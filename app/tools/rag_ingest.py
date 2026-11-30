import hashlib
from typing import Any
from pydantic import BaseModel, Field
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
            rag_store.add_documents(chunks)
            doc_id = hashlib.md5(input["text"][:100].encode()).hexdigest()[:12]
            return {"doc_id": doc_id, "chunks": len(chunks)}
        except Exception as e:
            return {"error": str(e)}
