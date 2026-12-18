"""The guidance assistant: question -> role-filtered retrieval -> prompt -> Qwen3 (Ollama) -> answer.

It only reads the MentorConnect guides. It has no tools, never touches the database and cannot
change anything; at most it tells the user which page and button to use.
"""
import logging
import re
from dataclasses import dataclass

from ai_assistant import guardrails, prompts
from ai_assistant.errors import GenerationError

log = logging.getLogger(__name__)

_REFERS_TO_PAGE = re.compile(r"\b(this|current)\s+(page|screen|tab|section)\b|\bhere\b", re.I)


@dataclass(frozen=True)
class UserContext:
    """Who is asking, taken from the signed-in account on the server (never from the request body)."""
    user_id: int
    role: str  # student | mentor | admin
    profile_complete: bool = True
    approval_status: str = None  # mentors only: pending | approved | rejected


@dataclass
class Reply:
    conversation_id: str
    response: str
    sources: list
    kind: str  # answer | no_match | small_talk | refused | action_claim

    def to_json(self):
        return {"conversationId": self.conversation_id, "response": self.response, "sources": self.sources}


class GuidanceAssistant:
    def __init__(self, index, llm, store, top_k=5, min_relevance=0.55):
        self.index = index
        self.llm = llm
        self.store = store
        self.top_k = top_k
        self.min_relevance = min_relevance

    # ------------------------------------------------------------ retrieval

    def retrieve(self, user, question, history=(), page_title=None):
        """Relevant guide chunks for `user.role`. A follow-up ("what do I do after that?") is also
        searched together with the previous question, and "this page" questions with the page name."""
        queries = [question]
        if history:
            queries.append(f"{history[-1]['question']} {question}")
        if page_title and _REFERS_TO_PAGE.search(question):
            queries.append(f"{page_title}: {question}")
        best = {}
        for q in queries:
            for chunk in self.index.search(q, user.role, k=self.top_k, min_score=self.min_relevance):
                if chunk.id not in best or chunk.score > best[chunk.id].score:
                    best[chunk.id] = chunk
        return sorted(best.values(), key=lambda c: c.score, reverse=True)[: self.top_k]

    @staticmethod
    def sources(chunks):
        seen, out = set(), []
        for c in chunks:
            if c.source not in seen:
                seen.add(c.source)
                out.append({"title": c.title, "source": c.source})
        return out

    # ------------------------------------------------------------ answering

    def answer(self, user, message, conversation_id=None, page=None):
        conv = self.store.get_or_create(user.user_id, conversation_id)
        question = guardrails.clean_message(message)
        title = prompts.page_title(page, user.role)

        def done(text, kind, sources=()):
            # Only real answers become history for follow-ups: a refused injection attempt must never
            # reach the model later as an "earlier question", and fixed replies add nothing.
            if kind == "answer":
                conv.add(question, text)
            else:
                conv.touch()
            return Reply(conv.id, text, list(sources), kind)

        if guardrails.looks_like_injection(question):
            log.info("Assistant: refused a prompt-injection attempt (user %s)", user.user_id)
            return done(prompts.injection_reply(user.role), "refused")

        talk = guardrails.small_talk(question)
        if talk:
            reply = prompts.greeting_reply(user.role) if talk == "greeting" else prompts.thanks_reply(user.role)
            return done(reply, "small_talk")

        history = conv.history()
        chunks = self.retrieve(user, question, history, title)
        if not chunks:
            return done(prompts.not_found_reply(user.role), "no_match")

        messages = prompts.build_messages(user, question, chunks, history, title)
        text = guardrails.tidy_answer(guardrails.strip_thinking(self.llm.chat(messages)))
        if not text:
            raise GenerationError()
        if guardrails.claims_action(text):
            # The model said it did something it cannot do: never pass that on.
            log.warning("Assistant: replaced an answer that claimed to perform an action (user %s)", user.user_id)
            return done(prompts.action_claim_reply(user.role), "action_claim")
        return done(text, "answer", self.sources(chunks))
