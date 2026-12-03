import json
import logging

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .gemini import GeminiIntentClassifier
from .intents import IntentResult, SUPPORTED_INTENTS, detect_local_intents
from .privacy import safe_for_external_classification
from .rate_limit import endpoint_allowed, gemini_allowed
from .service import ChatbotResponseService


logger = logging.getLogger(__name__)


def _error(message, status=400):
    return JsonResponse({"success": False, "message": message}, status=status)


@require_POST
def chatbot(request):
    if not endpoint_allowed(request.senior.pk):
        return _error("Please wait a moment before sending another question.", status=429)
    if request.content_type != "application/json":
        return _error("Send the chatbot request as JSON.", status=415)
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error("The chatbot request could not be read.")
    if not isinstance(payload, dict):
        return _error("The chatbot request must be an object.")

    language = request.session.get("portal_language", request.senior.preferred_language)
    service = ChatbotResponseService(senior=request.senior, session=request.session, language=language)
    if payload.get("action") == "clear":
        service.clear()
        return JsonResponse(service.welcome())

    explicit_intent = payload.get("intent")
    message = payload.get("message", "")
    if explicit_intent:
        if explicit_intent not in SUPPORTED_INTENTS or explicit_intent == "unsupported":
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

    if result is None:
        if not safe_for_external_classification(message):
            return JsonResponse(service.privacy_rephrase())
        if gemini_allowed(request.senior.pk):
            classification = GeminiIntentClassifier().classify(message)
        else:
            classification = None
        if classification is None:
            return JsonResponse(service.fallback(classification_source="offline"))
        logger.info("Gemini intent classification completed without storing message content")
        if classification.requires_clarification:
            response = service.clarification()
            response["classification_source"] = "gemini"
            return JsonResponse(response)
        result = IntentResult(classification.intents, source="gemini")

    if result.requires_clarification:
        return JsonResponse(service.clarification())
    return JsonResponse(service.build(result.intents, classification_source=result.source))

