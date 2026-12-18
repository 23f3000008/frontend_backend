"""Text embeddings with Sentence Transformers (default model: BAAI/bge-small-en-v1.5).

The model is loaded on first use (the first time the index is built or a question is asked),
not when the app starts, so the rest of MentorConnect starts fast and works without it.
"""
import threading

from ai_assistant.errors import AssistantUnavailable

# BGE models retrieve better when short queries carry this instruction; passages are embedded as-is.
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class SentenceTransformerEmbedder:
    def __init__(self, model_name):
        self.model_name = model_name
        self._model = None
        self._lock = threading.Lock()

    @property
    def name(self):
        return self.model_name

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from sentence_transformers import SentenceTransformer
                    except ImportError as e:
                        raise AssistantUnavailable(
                            "The AI assistant is not installed on the server (pip install -r requirements-ai.txt)"
                        ) from e
                    self._model = SentenceTransformer(self.model_name)
        return self._model

    def _encode(self, texts):
        vectors = self._load().encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
        return [v.tolist() for v in vectors]

    def embed_documents(self, texts):
        return self._encode(texts)

    def embed_query(self, text):
        prefix = BGE_QUERY_INSTRUCTION if "bge" in self.model_name.lower() else ""
        return self._encode([prefix + text])[0]
