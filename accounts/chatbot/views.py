import json
import logging
import math
import uuid

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .gemini import GeminiIntentClassifier
from .history import (
    ChatbotSessionState,
    MASCOT_PAGES,
    begin_request,
    cancel_request,
    complete_request,
    valid_request_id,
)
from .intents import IntentResult, SUPPORTED_INTENTS, detect_local_intents
from .privacy import safe_for_external_classification
from .rate_limit import endpoint_allowed, gemini_allowed
from .service import ChatbotResponseService


logger = logging.getLogger(__name__)


def _error(message, status=400):
    return JsonResponse({"success": False, "message": message}, status=status)


@require_POST
def chatbot(request):
    if request.content_type != "application/json":
        return _error("Send the chatbot request as JSON.", status=415)
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("The chatbot request could not be read.")
    if not isinstance(payload, dict):
        return _error("The chatbot request must be an object.")

    action = payload.get("action")
    page = payload.get("page", "")
    if action in ("state", "complete_mascot", "complete_prompt") and (
        not isinstance(page, str) or (page and page not in MASCOT_PAGES)
    ):
        return _error("The chatbot page is invalid.")
    state = ChatbotSessionState(request.session, senior_pk=request.senior.pk)
    if action == "state":
        return JsonResponse(state.snapshot(page))
    if action == "set_open":
        if not isinstance(payload.get("is_open"), bool):
            return _error("The chatbot open state must be true or false.")
        state.set_open(payload["is_open"])
        return JsonResponse({"success": True})
    if action == "set_scroll":
        scroll_top = payload.get("scroll_top")
        if type(scroll_top) not in (int, float) or (
            isinstance(scroll_top, float) and not math.isfinite(scroll_top)
        ):
            return _error("The chatbot scroll position must be a number.")
        state.set_scroll(scroll_top)
        return JsonResponse({"success": True})
    if action == "complete_mascot":
        if not state.complete_mascot_animation(page):
            return _error("The chatbot page is invalid.")
        return JsonResponse({"success": True})
    if action == "complete_prompt":
        if not state.complete_prompt_animation(page):
            return _error("The chatbot page is invalid.")
        return JsonResponse({"success": True})
    if action == "cancel":
        request_id = payload.get("request_id")
        if not valid_request_id(request_id):
            return _error("The chatbot request identifier is invalid.")
        retry_data = payload.get("payload", {})
        if not isinstance(retry_data, dict):
            return _error("The retry payload must be an object.")
        retry_payload = _retry_payload(retry_data)
        cancel_request(
            state.session_key,
            request_id,
            text=_user_label(payload, retry_payload),
            payload=retry_payload,
        )
        return JsonResponse({"success": True, "cancelled": True})

    language = request.session.get("portal_language", request.senior.preferred_language)
    service_session = {}
    if request.session.get("chatbot_announcement_id"):
        service_session["chatbot_announcement_id"] = request.session["chatbot_announcement_id"]
    service = ChatbotResponseService(senior=request.senior, session=service_session, language=language)
    if action == "clear":
        state.clear()
        service.clear()
        request.session.pop("chatbot_announcement_id", None)
        return JsonResponse(service.welcome())

    if not endpoint_allowed(request.senior.pk):
        return _error("Please wait a moment before sending another question.", status=429)

    explicit_intent = payload.get("intent")
    message = payload.get("message", "")
    if explicit_intent:
        if not isinstance(explicit_intent, str) or explicit_intent not in SUPPORTED_INTENTS or explicit_intent == "unsupported":
            return _error("That chatbot option is not supported.")
        result = IntentResult((explicit_intent,))
    else:
        if not isinstance(message, str):
            return _error("The question must be text.")
        message = message.strip()
        if not message:
            return _error("Please enter a question.")
        if len(message) > 300:
            return _error("Please keep the question under 300 characters.")
        result = detect_local_intents(message)

    retry_payload = _retry_payload(payload)
    user_label = _user_label(payload, retry_payload)
    request_id = payload.get("request_id")
    if not valid_request_id(request_id):
        request_id = str(uuid.uuid4())
    pending, request_started = begin_request(
        state.session_key,
        request_id,
        text=user_label,
        payload=retry_payload,
    )
    if pending.get("status") == "completed":
        return JsonResponse(pending["response"])
    if pending.get("status") == "cancelled":
        return JsonResponse({"success": False, "cancelled": True}, status=409)
    if not request_started:
        return _error("That question is already being processed.", status=409)

    response_data = None
    if result is None:
        if not safe_for_external_classification(message):
            response_data = service.privacy_rephrase()
        else:
            classifier = GeminiIntentClassifier()
            if classifier.available and gemini_allowed(request.senior.pk):
                classification = classifier.classify(message)
            else:
                classification = None
            if classification is None:
                response_data = service.fallback(classification_source="offline")
            else:
                logger.info("Gemini intent classification completed without storing message content")
                if classification.requires_clarification:
                    response_data = service.clarification()
                    response_data["classification_source"] = "gemini"
                else:
                    result = IntentResult(classification.intents, source="gemini")

    if response_data is None:
        response_data = service.clarification() if result.requires_clarification else service.build(
            result.intents, classification_source=result.source
        )
    if not complete_request(state.session_key, request_id, response_data):
        return JsonResponse({"success": False, "cancelled": True}, status=409)
    if service_session.get("chatbot_announcement_id"):
        request.session["chatbot_announcement_id"] = service_session["chatbot_announcement_id"]
    else:
        request.session.pop("chatbot_announcement_id", None)
    state.record_exchange(user_text=user_label, payload=retry_payload, response=response_data)
    return JsonResponse(response_data)


def _retry_payload(payload):
    if isinstance(payload.get("message"), str):
        return {"message": payload["message"].strip()[:300]}
    if isinstance(payload.get("intent"), str):
        return {"intent": payload["intent"][:80]}
    return {}


def _user_label(payload, retry_payload):
    label = payload.get("user_label")
    if isinstance(label, str) and label.strip():
        return label.strip()[:300]
    return retry_payload.get("message") or retry_payload.get("intent", "")

