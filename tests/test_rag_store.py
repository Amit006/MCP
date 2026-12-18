import sys
import types
from unittest.mock import MagicMock, Mock, patch

from langchain_core.documents import Document

from app.rag.store import RAGStore


def test_embeddings_are_created_on_first_index_and_reused():
    embedding_factory = Mock()
    fake_huggingface = types.ModuleType("langchain_huggingface")
    fake_huggingface.HuggingFaceEmbeddings = embedding_factory
    faiss_index = MagicMock()

    with patch.dict(sys.modules, {"langchain_huggingface": fake_huggingface}), \
         patch("app.rag.store.FAISS.from_documents", return_value=faiss_index) as create_index, \
         patch("app.rag.store.BM25Retriever.from_documents"):
        store = RAGStore()
        embedding_factory.assert_not_called()

        first_doc = Document(page_content="first document")
        store.add_documents([first_doc])

        embedding_factory.assert_called_once_with(model_name="all-MiniLM-L6-v2")
        create_index.assert_called_once_with([first_doc], embedding_factory.return_value)

        store.add_documents([Document(page_content="second document")])
        embedding_factory.assert_called_once()


def test_warm_up_initializes_embeddings_and_faiss():
    store = RAGStore()
    with patch.object(store, "_get_embeddings") as get_embeddings, \
         patch("app.rag.store.import_module") as import_module:
        store.warm_up()

    get_embeddings.assert_called_once_with()
    import_module.assert_called_once_with("faiss")
