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
        self.version = 0  # goes up whenever the documents change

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
        self.version += 1
        self.document_store.extend(docs)
        if self._faiss_store is None:
            self._faiss_store = FAISS.from_documents(docs, self._get_embeddings())
        else:
            self._faiss_store.add_documents(docs)
        self._bm25_retriever = BM25Retriever.from_documents(self.document_store, k=6)

    def replace_document(self, doc_id: str, docs: list[Document]) -> None:
        """Add the chunks of a document, dropping any earlier version of it."""
        old = [d for d in self.document_store if d.metadata.get("doc_id") == doc_id]
        old_vector_ids = []
        if old and self._faiss_store is not None:
            old_vector_ids = [
                i
                for i in self._faiss_store.index_to_docstore_id.values()
                if self._faiss_store.docstore.search(i).metadata.get("doc_id") == doc_id
            ]
        # Add first: if embedding fails, the earlier version stays searchable.
        self.add_documents(docs)
        if not old:
            return
        new_keys = {hashlib.md5(d.page_content.encode()).hexdigest() for d in docs}
        for doc in old:
            key = hashlib.md5(doc.page_content.encode()).hexdigest()
            if key not in new_keys:
                self.memory_store.delete(DOC_NAMESPACE, key)
        self.document_store = [d for d in self.document_store if not any(d is o for o in old)]
        if not self.document_store:
            self._faiss_store = self._bm25_retriever = None
            return
        if old_vector_ids:
            self._faiss_store.delete(old_vector_ids)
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
