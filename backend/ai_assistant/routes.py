"""AI guidance assistant API (/api/ai). Every signed-in student, mentor and admin can use it, also
before their profile is complete (they may need help completing it). The user's id and role
always come from their token and account, never from the request body."""
import logging
import re

from flask import Blueprint, current_app, g, jsonify

from ai_assistant import guardrails
from ai_assistant.assistant import UserContext
from ai_assistant.errors import AssistantError, AssistantUnavailable
from auth_utils import is_profile_complete, roles_required
from models import Role
from routes.common import ApiError, json_body, register_error_handler

log = logging.getLogger(__name__)

ai_bp = Blueprint("ai_assistant", __name__, url_prefix="/api/ai")
register_error_handler(ai_bp)

ASSISTANT_ROLES = (Role.STUDENT, Role.MENTOR, Role.ADMIN)
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_PAGE = re.compile(r"^[a-z0-9-]{1,64}$")


@ai_bp.errorhandler(AssistantError)
def _assistant_error(e):
    # Only the public message is returned; details are in the server log.
    return jsonify({"message": e.message}), e.status


def _user_context(user):
    mentor = user.mentor if user.role == Role.MENTOR else None
    return UserContext(
        user_id=user.user_id,
        role=user.role,
        profile_complete=is_profile_complete(user),
        approval_status=mentor.approval_status if mentor else None,
    )


def _assistant():
    from ai_assistant import get_assistant
    if not current_app.config["AI_ENABLED"]:
        raise AssistantUnavailable("The AI assistant is turned off on this server.")
    return get_assistant(current_app)


def _optional_id(data, *keys):
    for key in keys:
        value = data.get(key)
        if value is not None:
            return value if isinstance(value, str) and _ID.match(value) else None
    return None


@ai_bp.post("/chat")
@roles_required(*ASSISTANT_ROLES, complete_profile=False)
def chat():
    """POST /api/ai/chat { message, conversationId?, page? } -> { conversationId, response, sources }

    page is the frontend route name (e.g. "find-mentors"); it only adds context and is ignored when
    it is not one of the user's own pages. An unknown or foreign conversationId starts a new conversation.
    """
    data = json_body()
    message = data.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ApiError("Please type a question.")
    limit = current_app.config["AI_MAX_MESSAGE_CHARS"]
    if len(message) > limit:
        raise ApiError(f"Your question is too long (at most {limit} characters).")

    page = data.get("page")
    page = page if isinstance(page, str) and _PAGE.match(page) else None
    conversation_id = _optional_id(data, "conversationId", "conversation_id")

    assistant = _assistant()
    if not current_app.extensions["ai_rate_limiter"].allow(g.user.user_id):
        raise ApiError("You're sending messages too quickly. Please wait a moment.", 429)

    if not guardrails.clean_message(message):
        raise ApiError("Please type a question.")
    reply = assistant.answer(_user_context(g.user), message, conversation_id, page)
    return jsonify(reply.to_json())


@ai_bp.delete("/chat/<conversation_id>")
@roles_required(*ASSISTANT_ROLES, complete_profile=False)
def clear_chat(conversation_id):
    """DELETE /api/ai/chat/:conversationId -> { message } (only the user's own conversation; idempotent)"""
    store = current_app.extensions.get("ai_conversations")
    if store is not None and _ID.match(conversation_id):
        store.delete(g.user.user_id, conversation_id)
    return jsonify({"message": "Conversation cleared"})


@ai_bp.get("/status")
@roles_required(*ASSISTANT_ROLES, complete_profile=False)
def status():
    """GET /api/ai/status -> { enabled, available } (available: the language model can answer now)"""
    if not current_app.config["AI_ENABLED"]:
        return jsonify({"enabled": False, "available": False})
    try:
        llm_status = _assistant().llm.status()
    except AssistantError:
        return jsonify({"enabled": True, "available": False})
    return jsonify({"enabled": True, "available": bool(llm_status["reachable"] and llm_status["modelAvailable"])})
