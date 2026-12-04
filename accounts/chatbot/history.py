import hashlib
import json
import re

from django.core.cache import cache


SESSION_HISTORY_KEY = "chatbot_history"
SESSION_OPEN_KEY = "chatbot_is_open"
SESSION_MASCOT_KEY = "chatbot_mascot_welcomed"
SESSION_OWNER_KEY = "chatbot_senior_pk"
MAX_HISTORY_MESSAGES = 50
MAX_HISTORY_BYTES = 96 * 1024
PENDING_TIMEOUT_SECONDS = 300
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def _cache_namespace(session_key):
    return hashlib.sha256(session_key.encode()).hexdigest()[:24]


def _request_key(session_key, request_id):
    return f"padasig-chat-request:{_cache_namespace(session_key)}:{request_id}"


def _interrupted_key(session_key):
    return f"padasig-chat-interrupted:{_cache_namespace(session_key)}"


def valid_request_id(value):
    return isinstance(value, str) and bool(REQUEST_ID_PATTERN.fullmatch(value))


def begin_request(session_key, request_id, *, text, payload):
    key = _request_key(session_key, request_id)
    pending = {"status": "active", "text": text[:300], "payload": payload}
    if cache.add(key, pending, timeout=PENDING_TIMEOUT_SECONDS):
        return pending, True
    return cache.get(key) or pending, False


def complete_request(session_key, request_id, response):
    key = _request_key(session_key, request_id)
    state = cache.get(key) or {}
    if state.get("status") == "cancelled":
        return False
    cache.set(
        key,
        {"status": "completed", "response": response},
        timeout=PENDING_TIMEOUT_SECONDS,
    )
    return True


def cancel_request(session_key, request_id, *, text="", payload=None):
    key = _request_key(session_key, request_id)
    state = cache.get(key) or {}
    if state.get("status") == "completed":
        return False
    item = {
        "text": (state.get("text") or text)[:300],
        "payload": state.get("payload") or payload or {},
    }
    cache.set(key, {**item, "status": "cancelled"}, timeout=PENDING_TIMEOUT_SECONDS)
    interrupted_key = _interrupted_key(session_key)
    interrupted = cache.get(interrupted_key) or []
    if not any(existing.get("request_id") == request_id for existing in interrupted):
        interrupted.append({**item, "request_id": request_id})
        cache.set(interrupted_key, interrupted[-5:], timeout=PENDING_TIMEOUT_SECONDS)
    return True


class ChatbotSessionState:
    def __init__(self, session, *, senior_pk):
        self.session = session
        if self.session.get(SESSION_OWNER_KEY) != senior_pk:
            self.session.pop(SESSION_HISTORY_KEY, None)
            self.session.pop(SESSION_OPEN_KEY, None)
            self.session.pop(SESSION_MASCOT_KEY, None)
            self.session.pop("chatbot_announcement_id", None)
            self.session[SESSION_OWNER_KEY] = senior_pk

    @property
    def session_key(self):
        if not self.session.session_key:
            self.session.save()
        return self.session.session_key

    def snapshot(self):
        self._consume_interrupted()
        play_mascot = not self.session.get(SESSION_MASCOT_KEY, False)
        if play_mascot:
            self.session[SESSION_MASCOT_KEY] = True
        return {
            "success": True,
            "response_type": "state",
            "history": self.session.get(SESSION_HISTORY_KEY, []),
            "is_open": bool(self.session.get(SESSION_OPEN_KEY, False)),
            "play_mascot_animation": play_mascot,
        }

    def set_open(self, is_open):
        self.session[SESSION_OPEN_KEY] = bool(is_open)

    def clear(self):
        self.session.pop(SESSION_HISTORY_KEY, None)
        cache.delete(_interrupted_key(self.session_key))

    def record_exchange(self, *, user_text, payload, response):
        history = list(self.session.get(SESSION_HISTORY_KEY, []))
        history.extend([
            {"role": "user", "text": user_text[:300], "payload": payload},
            {"role": "assistant", "response": response},
        ])
        self.session[SESSION_HISTORY_KEY] = self._trim(history)

    def _consume_interrupted(self):
        key = _interrupted_key(self.session_key)
        interrupted = cache.get(key) or []
        if not interrupted:
            return
        history = list(self.session.get(SESSION_HISTORY_KEY, []))
        for item in interrupted:
            history.append({
                "role": "user",
                "text": item.get("text", "")[:300],
                "payload": item.get("payload") or {},
                "status": "interrupted",
            })
        self.session[SESSION_HISTORY_KEY] = self._trim(history)
        cache.delete(key)

    @staticmethod
    def _trim(history):
        history = history[-MAX_HISTORY_MESSAGES:]
        while history and len(json.dumps(history, ensure_ascii=False, separators=(",", ":")).encode()) > MAX_HISTORY_BYTES:
            history.pop(0)
        return history
