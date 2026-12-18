"""Vector index of the knowledge base (ChromaDB) and role-filtered semantic search.

The index lives in AI_CHROMA_DIR (default backend/instance/ai_index). It stores a fingerprint of
the guides, the chunking settings and the embedding model; when any of them changes, the next
search (or `flask --app app ai-index`) rebuilds it, so editing a guide never leaves a stale index.
"""
import logging
import threading
from dataclasses import dataclass

from ai_assistant.errors import AssistantError, AssistantUnavailable, RetrievalError
from ai_assistant.knowledge_base import ROLES, chunk_documents, fingerprint, load_documents

log = logging.getLogger(__name__)

COLLECTION = "mentorconnect_guide"


@dataclass
class RetrievedChunk:
    id: str
    text: str
    score: float  # cosine similarity, higher is more relevant
    metadata: dict

    @property
    def source(self):
        return self.metadata.get("source", "")

    @property
    def title(self):
        return self.metadata.get("title", "")


class KnowledgeIndex:
    def __init__(self, persist_dir, knowledge_dir, embedder, chunk_chars=1200, chunk_overlap=200):
        self.persist_dir = persist_dir
        self.knowledge_dir = knowledge_dir
        self.embedder = embedder
        self.chunk_chars = chunk_chars
        self.chunk_overlap = chunk_overlap
        self._client = None
        self._collection = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ building

    def _chroma(self):
        if self._client is None:
            try:
                import chromadb
                from chromadb.config import Settings
            except ImportError as e:
                raise AssistantUnavailable(
                    "The AI assistant is not installed on the server (pip install -r requirements-ai.txt)"
                ) from e
            # Telemetry off: nothing about the knowledge base or the questions leaves the server.
            self._client = chromadb.PersistentClient(
                path=self.persist_dir, settings=Settings(anonymized_telemetry=False)
            )
        return self._client

    def _chunks(self):
        docs = load_documents(self.knowledge_dir)
        return chunk_documents(docs, self.chunk_chars, self.chunk_overlap)

    def _fingerprint(self, chunks):
        return fingerprint(chunks, self.embedder.name, self.chunk_chars, self.chunk_overlap)

    def build(self, force=False):
        """(Re)build the index if the guides changed (or always with force). Returns the chunk count."""
        with self._lock:
            client = self._chroma()
            chunks = self._chunks()
            fp = self._fingerprint(chunks)
            try:
                existing = client.get_collection(COLLECTION, embedding_function=None)
            except Exception:  # noqa: BLE001 - chroma raises different errors for "missing" across versions
                existing = None
            if existing is not None and not force and (existing.metadata or {}).get("fingerprint") == fp:
                self._collection = existing
                return existing.count()
            if existing is not None:
                client.delete_collection(COLLECTION)
            log.info("Building the assistant knowledge index (%d chunks)", len(chunks))
            collection = client.create_collection(
                COLLECTION, metadata={"hnsw:space": "cosine", "fingerprint": fp}, embedding_function=None
            )
            if chunks:
                collection.add(
                    ids=[c.id for c in chunks],
                    documents=[c.text for c in chunks],
                    metadatas=[c.metadata for c in chunks],
                    embeddings=self.embedder.embed_documents([c.text for c in chunks]),
                )
            self._collection = collection
            return len(chunks)

    def ensure_ready(self):
        if self._collection is None:
            self.build()
        return self._collection

    # ------------------------------------------------------------ searching

    def search(self, query, role, k=5, min_score=0.0):
        """Chunks readable by `role`, most relevant first. Guides of other roles are never returned:
        the role filter runs inside the vector store, not after the search."""
        if role not in ROLES:
            raise ValueError(f"Unknown role {role!r}")
        try:
            collection = self.ensure_ready()
            if collection.count() == 0:
                return []
            result = collection.query(
                query_embeddings=[self.embedder.embed_query(query)],
                n_results=k,
                where={f"role_{role}": True},
                include=["documents", "metadatas", "distances"],
            )
        except AssistantError:
            raise
        except Exception as e:  # noqa: BLE001 - any vector store / embedding failure
            log.exception("Knowledge base search failed")
            raise RetrievalError() from e

        found = []
        for cid, text, meta, dist in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            score = 1.0 - float(dist)  # cosine distance -> similarity
            # Defence in depth: never pass on a chunk that is not meant for this role.
            if score >= min_score and meta.get(f"role_{role}") is True:
                found.append(RetrievedChunk(id=cid, text=text, score=round(score, 4), metadata=meta))
        return found
