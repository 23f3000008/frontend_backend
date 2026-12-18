"""Settings of the AI guidance assistant.

Every value can be set in backend/.env (loaded by config.py) or as an environment variable.
`init_app` copies them into app.config without overriding values a config class already set,
so tests can change them through their own Config subclass.
"""
import os

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))  # backend/
KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge")


def _bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def defaults():
    """Read on every call so a changed environment (tests, CLI) is picked up."""
    return {
        # Master switch: false hides the assistant (the endpoints answer 503).
        "AI_ENABLED": _bool("AI_ENABLED", True),
        # Ollama server and the chat model it serves (pull it first: `ollama pull qwen3:4b`).
        "AI_OLLAMA_URL": os.getenv("AI_OLLAMA_URL", "http://localhost:11434").rstrip("/"),
        "AI_MODEL": os.getenv("AI_MODEL", "qwen3:4b"),
        # Empty: the model's own tuned default (Qwen3 thinking models should not run near-greedy).
        "AI_TEMPERATURE": float(os.getenv("AI_TEMPERATURE")) if os.getenv("AI_TEMPERATURE") else None,
        # 0 (default): no token limit, the model answers until it is done (AI_REQUEST_TIMEOUT still applies).
        # A positive number caps the answer; thinking models then get AI_THINKING_TOKENS on top.
        "AI_MAX_ANSWER_TOKENS": int(os.getenv("AI_MAX_ANSWER_TOKENS", "0")),
        # auto: let thinking models (like qwen3:4b, Qwen3-4B-2507) reason in Ollama's separate thinking field.
        "AI_THINK": os.getenv("AI_THINK", "auto"),
        "AI_THINKING_TOKENS": int(os.getenv("AI_THINKING_TOKENS", "6000")),  # extra budget for reasoning (only with a cap)
        # Must hold the prompt (~2-3k tokens) plus the whole answer budget, thinking included.
        "AI_CONTEXT_TOKENS": int(os.getenv("AI_CONTEXT_TOKENS", "12288")),
        "AI_REQUEST_TIMEOUT": float(os.getenv("AI_REQUEST_TIMEOUT", "120")),  # seconds; CPU inference is slow
        # Embeddings and vector store.
        "AI_EMBEDDING_MODEL": os.getenv("AI_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
        "AI_CHROMA_DIR": os.getenv("AI_CHROMA_DIR", os.path.join(BASE_DIR, "instance", "ai_index")),
        "AI_KNOWLEDGE_DIR": os.getenv("AI_KNOWLEDGE_DIR", KNOWLEDGE_DIR),
        # Retrieval.
        "AI_TOP_K": int(os.getenv("AI_TOP_K", "5")),
        "AI_MIN_RELEVANCE": float(os.getenv("AI_MIN_RELEVANCE", "0.55")),  # cosine similarity, 0..1
        "AI_CHUNK_CHARS": int(os.getenv("AI_CHUNK_CHARS", "1200")),
        "AI_CHUNK_OVERLAP": int(os.getenv("AI_CHUNK_OVERLAP", "200")),
        # Conversations (kept in server memory only).
        "AI_MAX_MESSAGE_CHARS": int(os.getenv("AI_MAX_MESSAGE_CHARS", "1000")),
        "AI_HISTORY_TURNS": int(os.getenv("AI_HISTORY_TURNS", "4")),  # earlier question/answer pairs sent to the model
        "AI_CONVERSATION_TTL_MINUTES": int(os.getenv("AI_CONVERSATION_TTL_MINUTES", "120")),
        "AI_MAX_CONVERSATIONS": int(os.getenv("AI_MAX_CONVERSATIONS", "1000")),
    }
