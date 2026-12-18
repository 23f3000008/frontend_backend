"""Errors of the assistant. Each one carries a message that is safe to show to the user
and the HTTP status the API answers with; internal details only go to the server log."""


class AssistantError(Exception):
    status = 500
    public_message = "The assistant could not answer right now. Please try again."

    def __init__(self, message=None):
        super().__init__(message or self.public_message)
        self.message = message or self.public_message


class AssistantUnavailable(AssistantError):
    """The assistant is switched off or its packages are not installed."""
    status = 503
    public_message = "The AI assistant is not available right now."


class LLMUnavailable(AssistantError):
    """Ollama cannot be reached."""
    status = 503
    public_message = "The AI assistant is offline right now. Please try again later."


class ModelUnavailable(AssistantError):
    """Ollama is running but the configured model is not pulled."""
    status = 503
    public_message = "The AI assistant's language model is not available on the server."


class GenerationError(AssistantError):
    """Ollama failed or timed out while generating."""
    status = 502
    public_message = "The assistant could not generate an answer. Please try again."


class RetrievalError(AssistantError):
    """The knowledge base could not be built or searched."""
    status = 500
    public_message = "The assistant's knowledge base is not available right now. Please try again later."
