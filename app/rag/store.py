import asyncio
import hashlib
from importlib import import_module

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_community.retrievers import BM25Retriever
from langchain_community.vectorstores import FAISS
from langgraph.store.memory import InMemoryStore

DOC_NAMESPACE = ("rag", "documents")


class RAGStore:
    def __init__(self):
        self.memory_store = InMemoryStore()
        self.document_store: list[Document] = []
        self._embeddings: Embeddings | None = None
        self._faiss_store: FAISS | None = None
        self._bm25_retriever: BM25Retriever | None = None
        self._lock = asyncio.Lock()

    def _get_embeddings(self) -> Embeddings:
        if self._embeddings is None:
            from langchain_huggingface import HuggingFaceEmbeddings

            self._embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        return self._embeddings

    def warm_up(self) -> None:
        self._get_embeddings()
        import_module("faiss")

    def is_empty(self) -> bool:
        return self._faiss_store is None

    def add_documents(self, docs: list[Document]) -> None:
        if not docs:
            return
        for doc in docs:
            key = hashlib.md5(doc.page_content.encode()).hexdigest()
            self.memory_store.put(DOC_NAMESPACE, key, {
                "page_content": doc.page_content,
                "metadata": doc.metadata,
            })
        self.document_store.extend(docs)
        if self._faiss_store is None:
            self._faiss_store = FAISS.from_documents(docs, self._get_embeddings())
        else:
            self._faiss_store.add_documents(docs)
        self._bm25_retriever = BM25Retriever.from_documents(self.document_store, k=6)

    def rrf_merge(self, ranked_lists: list[list[Document]], k: int = 60) -> list[Document]:
        scores: dict[str, tuple[float, Document]] = {}
        for ranked in ranked_lists:
            for rank, doc in enumerate(ranked, start=1):
                key = hashlib.md5(doc.page_content.encode()).hexdigest()
                prev_score, _ = scores.get(key, (0.0, doc))
                scores[key] = (prev_score + 1.0 / (k + rank), doc)
        return [doc for _, doc in sorted(scores.values(), key=lambda x: x[0], reverse=True)]


rag_store = RAGStore()
