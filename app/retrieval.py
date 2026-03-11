from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings


@dataclass
class PolicyRetriever:
    vectorstore: FAISS

    def retrieve(self, query: str, k: int = 4) -> str:
        """
        Performs semantic search over airline policy text.
        Returns concatenated policy passages.
        """
        docs = self.vectorstore.similarity_search(query, k=k)
        return "\n\n".join(d.page_content for d in docs)


def build_policy_retriever(_: Optional[str] = None) -> PolicyRetriever:
    """
    Builds an in-memory FAISS retriever over policies.md.
    Designed for demo-scale usage.
    """
    text = Path("data/policies.md").read_text(encoding="utf-8")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=900,
        chunk_overlap=150,
    )
    chunks = splitter.split_text(text)

    embeddings = HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )

    store = FAISS.from_texts(chunks, embedding=embeddings)
    return PolicyRetriever(store)
