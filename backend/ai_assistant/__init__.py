"""AI guidance assistant for MentorConnect (RAG over the app's own guides, answered by Qwen3 via Ollama).

    init_app(app)        registers /api/ai/* and the `flask --app app ai-index` command
    get_assistant(app)   the app's GuidanceAssistant, created on first use

The heavy pieces (Sentence Transformers, ChromaDB, the embedding model) are only imported and
loaded on the first question, so the rest of the app starts and runs without them.
"""
import threading

import click

from ai_assistant.config import defaults
from ai_assistant.conversations import ConversationStore, RateLimiter

_build_lock = threading.Lock()


def init_app(app):
    for key, value in defaults().items():
        app.config.setdefault(key, value)
    app.extensions["ai_conversations"] = ConversationStore(
        max_turns=app.config["AI_HISTORY_TURNS"],
        ttl_seconds=app.config["AI_CONVERSATION_TTL_MINUTES"] * 60,
        max_conversations=app.config["AI_MAX_CONVERSATIONS"],
    )
    app.extensions["ai_rate_limiter"] = RateLimiter(limit=20, window=60)

    from ai_assistant.routes import ai_bp
    app.register_blueprint(ai_bp)

    @app.cli.command("ai-index")
    @click.option("--force", is_flag=True, help="Rebuild even if the guides have not changed.")
    def ai_index_command(force):
        """Build (or refresh) the AI assistant's knowledge index from ai_assistant/knowledge/."""
        index = build_index(app)
        count = index.build(force=force)
        print(f"Knowledge index ready: {count} chunks in {app.config['AI_CHROMA_DIR']}")


def build_index(app):
    from ai_assistant.embeddings import SentenceTransformerEmbedder
    from ai_assistant.rag import KnowledgeIndex
    cfg = app.config
    return KnowledgeIndex(
        persist_dir=cfg["AI_CHROMA_DIR"],
        knowledge_dir=cfg["AI_KNOWLEDGE_DIR"],
        embedder=SentenceTransformerEmbedder(cfg["AI_EMBEDDING_MODEL"]),
        chunk_chars=cfg["AI_CHUNK_CHARS"],
        chunk_overlap=cfg["AI_CHUNK_OVERLAP"],
    )


def get_assistant(app):
    """The app's assistant. Tests (or other setups) may put their own in app.extensions['ai_assistant']."""
    assistant = app.extensions.get("ai_assistant")
    if assistant is None:
        with _build_lock:
            assistant = app.extensions.get("ai_assistant")
            if assistant is None:
                from ai_assistant.assistant import GuidanceAssistant
                from ai_assistant.llm import OllamaClient
                cfg = app.config
                assistant = GuidanceAssistant(
                    index=build_index(app),
                    llm=OllamaClient(
                        cfg["AI_OLLAMA_URL"], cfg["AI_MODEL"], temperature=cfg["AI_TEMPERATURE"],
                        max_tokens=cfg["AI_MAX_ANSWER_TOKENS"], context_tokens=cfg["AI_CONTEXT_TOKENS"],
                        timeout=cfg["AI_REQUEST_TIMEOUT"], think=cfg["AI_THINK"],
                        thinking_tokens=cfg["AI_THINKING_TOKENS"],
                    ),
                    store=app.extensions["ai_conversations"],
                    top_k=cfg["AI_TOP_K"],
                    min_relevance=cfg["AI_MIN_RELEVANCE"],
                )
                app.extensions["ai_assistant"] = assistant
    return assistant
