from typing import Any
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import StateGraph, START, END
from langgraph.store.base import BaseStore
from typing import TypedDict

from app.core.anthropic_client import llm
from app.rag.store import rag_store


class IngestionState(TypedDict):
    raw_text: str
    metadata: dict[str, Any]
    chunks: list[Document]


class QueryState(TypedDict):
    query: str
    retrieved_chunks: list[Document]
    answer: str


async def chunk_node(state: IngestionState) -> dict:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    doc = Document(page_content=state["raw_text"], metadata=state["metadata"])
    chunks = splitter.split_documents([doc])
    return {"chunks": chunks}


async def retrieve_node(state: QueryState, store: BaseStore) -> dict:
    if rag_store.is_empty() or rag_store._bm25_retriever is None:
        return {"retrieved_chunks": []}
    bm25_hits = rag_store._bm25_retriever.invoke(state["query"])
    if rag_store._faiss_store is not None:
        faiss_hits = rag_store._faiss_store.similarity_search(state["query"], 6)
        retrieved = rag_store.rrf_merge([bm25_hits, faiss_hits])
    else:
        retrieved = bm25_hits
    return {"retrieved_chunks": retrieved[:5]}


async def generate_node(state: QueryState) -> dict:
    if not state["retrieved_chunks"]:
        return {"answer": "No documents available. Please ingest documents first."}
    context = "\n\n---\n\n".join(
        f"[Chunk {i+1} | source: {doc.metadata.get('source', 'unknown')}]\n{doc.page_content}"
        for i, doc in enumerate(state["retrieved_chunks"])
    )
    messages = [
        SystemMessage(content=(
            "Answer the user's question using ONLY the context chunks below. "
            "Cite chunk numbers like [Chunk 2]. "
            "If the answer is not in the context, say: "
            "'I don't know — the provided context does not cover this.'"
        )),
        HumanMessage(content=f"Context:\n{context}\n\nQuestion: {state['query']}"),
    ]
    response = await llm.ainvoke(messages)
    content = response.content
    if isinstance(content, list):
        answer = " ".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        answer = str(content)
    return {"answer": answer}


def _build_ingest_graph():
    g = StateGraph(IngestionState)
    g.add_node("chunk", chunk_node)
    g.add_edge(START, "chunk")
    g.add_edge("chunk", END)
    return g.compile(store=rag_store.memory_store)


def _build_query_graph():
    g = StateGraph(QueryState)
    g.add_node("retrieve", retrieve_node)
    g.add_node("generate", generate_node)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "generate")
    g.add_edge("generate", END)
    return g.compile(store=rag_store.memory_store)


ingest_graph = _build_ingest_graph()
query_graph = _build_query_graph()
