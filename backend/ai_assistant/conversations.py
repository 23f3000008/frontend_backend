"""Short-lived conversation memory, kept in the server's memory only.

A conversation stores the user's id (to check ownership) and the last few question/answer
pairs, nothing else: no names, emails or other profile data. Conversations expire after
AI_CONVERSATION_TTL_MINUTES without activity, and are lost when the server restarts.
With several server processes each keeps its own memory; a lost conversation simply starts over.
"""
import secrets
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field

MAX_ANSWER_CHARS_IN_HISTORY = 1500


@dataclass
class Conversation:
    id: str
    user_id: int
    turns: deque
    updated: float = field(default_factory=time.monotonic)

    def add(self, question, answer):
        self.turns.append({"question": question, "answer": answer[:MAX_ANSWER_CHARS_IN_HISTORY]})
        self.updated = time.monotonic()

    def touch(self):
        self.updated = time.monotonic()

    def history(self):
        return list(self.turns)


class ConversationStore:
    def __init__(self, max_turns=4, ttl_seconds=7200, max_conversations=1000):
        self.max_turns = max_turns
        self.ttl = ttl_seconds
        self.max_conversations = max_conversations
        self._items = OrderedDict()  # least recently used first
        self._lock = threading.Lock()

    def _expired(self, conv, now):
        return now - conv.updated > self.ttl

    def get_or_create(self, user_id, conversation_id=None):
        """The user's conversation with that id, or a new one. Another user's id (or an expired or
        unknown one) silently starts a new conversation, so ids never expose someone else's history."""
        now = time.monotonic()
        with self._lock:
            conv = self._items.get(conversation_id) if conversation_id else None
            if conv and (conv.user_id != user_id or self._expired(conv, now)):
                if conv.user_id == user_id:
                    del self._items[conversation_id]
                conv = None
            if conv is None:
                conv = Conversation(id=secrets.token_urlsafe(16), user_id=user_id, turns=deque(maxlen=self.max_turns))
                self._items[conv.id] = conv
                self._evict(now)
            self._items.move_to_end(conv.id)
            return conv

    def delete(self, user_id, conversation_id):
        with self._lock:
            conv = self._items.get(conversation_id)
            if conv and conv.user_id == user_id:
                del self._items[conversation_id]
                return True
            return False

    def _evict(self, now):
        for cid in [cid for cid, c in self._items.items() if self._expired(c, now)]:
            del self._items[cid]
        while len(self._items) > self.max_conversations:
            self._items.popitem(last=False)

    def __len__(self):
        return len(self._items)


class RateLimiter:
    """At most `limit` messages per user in a sliding window of `window` seconds."""

    def __init__(self, limit=20, window=60):
        self.limit = limit
        self.window = window
        self._hits = {}
        self._lock = threading.Lock()

    def allow(self, user_id):
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(user_id, deque())
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True
