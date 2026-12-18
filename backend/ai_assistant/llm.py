"""Chat client for a local Ollama server (https://ollama.com), using its /api/chat endpoint.

Thinking models: the `qwen3:4b` tag is Qwen3-4B-2507, a thinking-only model. Asked not to think
(`think: false`) it still reasons, just inline in the answer. So for models that have the
"thinking" capability the client asks for `think: true`: Ollama then returns the reasoning in a
separate field, which is discarded, and the answer alone. Reasoning tokens count against
`num_predict`, so those requests get an extra AI_THINKING_TOKENS budget.
AI_THINK=auto (default) decides from the model's capabilities; true / false force it.

Token limit: max_tokens <= 0 (AI_MAX_ANSWER_TOKENS=0, the default) sends `num_predict: -1`, so
Ollama generates until the model finishes. The request timeout is then the only bound.
"""
import logging
import threading

import requests

from ai_assistant.errors import GenerationError, LLMUnavailable, ModelUnavailable

log = logging.getLogger(__name__)


class OllamaClient:
    def __init__(self, base_url, model, temperature=None, max_tokens=0, context_tokens=12288, timeout=120,
                 think="auto", thinking_tokens=6000):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature  # None: the model's own (tuned) default
        self.max_tokens = max_tokens
        self.context_tokens = context_tokens
        self.timeout = timeout
        self.think = str(think).strip().lower()
        self.thinking_tokens = thinking_tokens
        self._capabilities = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ model capabilities

    def capabilities(self):
        """The model's capabilities from /api/show (cached once known)."""
        if self._capabilities is None:
            with self._lock:
                if self._capabilities is None:
                    try:
                        res = requests.post(f"{self.base_url}/api/show", json={"model": self.model}, timeout=10)
                        if res.status_code == 200:
                            self._capabilities = list(res.json().get("capabilities") or [])
                    except (requests.RequestException, ValueError):
                        pass  # unknown for now: asked again next time
        return self._capabilities or []

    def uses_thinking(self):
        if self.think in ("true", "1", "yes"):
            return True
        if self.think in ("false", "0", "no"):
            return False
        return "thinking" in self.capabilities()

    # ------------------------------------------------------------ chat

    def token_limit(self, thinking):
        """num_predict for Ollama: -1 means no limit."""
        if self.max_tokens <= 0:
            return -1
        return self.max_tokens + (self.thinking_tokens if thinking else 0)

    def chat(self, messages):
        """messages: [{role: system|user|assistant, content}] -> the answer text (without reasoning)."""
        thinking = self.uses_thinking()
        options = {
            "num_predict": self.token_limit(thinking),
            "num_ctx": self.context_tokens,
        }
        if self.temperature is not None:
            options["temperature"] = self.temperature
        payload = {"model": self.model, "messages": messages, "stream": False, "keep_alive": "30m", "options": options}
        if thinking:
            payload["think"] = True
        elif self.think in ("false", "0", "no"):
            payload["think"] = False

        try:
            res = requests.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
        except requests.ConnectionError as e:
            log.warning("Ollama is not reachable at %s: %s", self.base_url, e)
            raise LLMUnavailable() from e
        except requests.Timeout as e:
            log.warning("Ollama timed out after %ss", self.timeout)
            raise GenerationError("The assistant took too long to answer. Please try again.") from e
        except requests.RequestException as e:
            log.warning("Ollama request failed: %s", e)
            raise GenerationError() from e

        if res.status_code == 404 or (res.status_code >= 400 and "not found" in res.text.lower()):
            log.error("Ollama model %r is not available: %s", self.model, res.text[:300])
            raise ModelUnavailable()
        if res.status_code != 200:
            log.error("Ollama answered %s: %s", res.status_code, res.text[:300])
            raise GenerationError()
        try:
            body = res.json()
            content = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as e:
            log.error("Unexpected Ollama response: %s", res.text[:300])
            raise GenerationError() from e
        if not isinstance(content, str) or not content.strip():
            if body.get("done_reason") == "length":
                log.warning("Ollama used the whole token budget without answering (thinking=%s)", thinking)
                raise GenerationError("The assistant could not finish its answer. Please ask a shorter or more specific question.")
            raise GenerationError()
        return content

    def status(self):
        """{'reachable': bool, 'modelAvailable': bool} from Ollama's model list (quick check)."""
        try:
            res = requests.get(f"{self.base_url}/api/tags", timeout=3)
            res.raise_for_status()
            names = {m.get("name") for m in res.json().get("models", [])}
        except (requests.RequestException, ValueError):
            return {"reachable": False, "modelAvailable": False}
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        return {"reachable": True, "modelAvailable": self.model in names or wanted in names}
