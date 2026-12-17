from typing import Any, Literal
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.core.config import settings
from langchain_neo4j import Neo4jGraph


class Neo4jMemoryInput(BaseModel):
    action: Literal["store", "retrieve"] = Field(
        ..., description="'store' to save memory, 'retrieve' to recall"
    )
    content: str = Field(..., description="Memory content to store, or search term to retrieve")
    user_id: str = Field(..., description="User identifier scoping the memory")


class Neo4jMemoryTool(BaseTool):
    name = "neo4j_memory"
    description = "Store or retrieve long-term memory in Neo4j knowledge graph, scoped per user."
    input_schema = Neo4jMemoryInput

    def __init__(self) -> None:
        self._graph: Neo4jGraph | None = None

    def _get_graph(self) -> Neo4jGraph:
        if self._graph is None:
            # Only assign on success: a failed connection must not be cached,
            # so the next call retries instead of staying degraded forever.
            self._graph = Neo4jGraph(
                url=settings.neo4j_uri,
                username=settings.neo4j_username,
                password=settings.neo4j_password,
            )
        return self._graph

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            graph = self._get_graph()
            if input["action"] == "store":
                graph.query(
                    "MERGE (u:User {id: $user_id}) "
                    "CREATE (m:Memory {content: $content, timestamp: timestamp()}) "
                    "MERGE (u)-[:HAS_MEMORY]->(m)",
                    {"user_id": input["user_id"], "content": input["content"]},
                )
                return {"result": f"Memory stored for user {input['user_id']}"}
            else:
                records = graph.query(
                    "MATCH (u:User {id: $user_id})-[:HAS_MEMORY]->(m:Memory) "
                    "WHERE m.content CONTAINS $search "
                    "RETURN m.content ORDER BY m.timestamp DESC LIMIT 10",
                    {"user_id": input["user_id"], "search": input["content"]},
                )
                memories = [r["m.content"] for r in records]
                return {"result": "\n".join(memories) if memories else "No memories found"}
        except Exception as e:
            return {"error": f"Neo4j unavailable: {e}"}
