"""Small, dependency-free TextBee API adapter.

TextBee accepts a batch for processing; a successful POST is not proof of
delivery. Delivery state is read separately from the batch status endpoint.
"""
import json
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings


class TextBeeError(Exception):
    code = "provider_error"


class TextBeeConfigurationError(TextBeeError):
    code = "configuration_error"


class TextBeeRejectedError(TextBeeError):
    code = "provider_rejected"

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class TextBeeUncertainError(TextBeeError):
    """The request may have reached the provider and must not be retried blindly."""
    code = "outcome_unknown"


def _safe_provider_message(payload, fallback):
    if not isinstance(payload, dict):
        return fallback
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    message = data.get("message") or payload.get("message")
    return str(message)[:500] if message else fallback


class TextBeeClient:
    def __init__(self, *, api_key=None, device_id=None, base_url=None, timeout=None):
        self.api_key = settings.TEXTBEE_API_KEY if api_key is None else api_key
        self.device_id = settings.TEXTBEE_DEVICE_ID if device_id is None else device_id
        self.base_url = (base_url or settings.TEXTBEE_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.SMS_REQUEST_TIMEOUT_SECONDS
        if not self.api_key or not self.device_id:
            raise TextBeeConfigurationError(
                "TextBee credentials are not configured on the server."
            )

    def _request(self, method, path, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            method=method,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
            },
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                decoded = response.read().decode("utf-8")
                return json.loads(decoded) if decoded else {}
        except HTTPError as error:
            try:
                payload = json.loads(error.read().decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                payload = {}
            raise TextBeeRejectedError(
                _safe_provider_message(payload, f"TextBee rejected the request ({error.code})."),
                status_code=error.code,
            ) from error
        except (TimeoutError, socket.timeout, URLError, OSError) as error:
            raise TextBeeUncertainError(
                "The TextBee request outcome is unknown. It was not retried automatically."
            ) from error
        except (ValueError, UnicodeDecodeError) as error:
            raise TextBeeRejectedError("TextBee returned an invalid response.") from error

    def send_sms(self, recipients, message):
        result = self._request("POST", "/gateway/send-sms", {
            "recipients": list(recipients),
            "message": message,
            "deviceId": self.device_id,
        })
        data = result.get("data", {}) if isinstance(result, dict) else {}
        if not data.get("success") or not data.get("smsBatchId"):
            raise TextBeeRejectedError(
                _safe_provider_message(result, "TextBee did not accept the SMS batch.")
            )
        return {
            "batch_id": str(data["smsBatchId"]),
            "recipient_count": int(data.get("recipientCount") or len(recipients)),
            "message": str(data.get("message") or ""),
        }

    def get_batch(self, batch_id):
        device = quote(self.device_id, safe="")
        batch = quote(str(batch_id), safe="")
        return self._request(
            "GET", f"/gateway/devices/{device}/sms-batch/{batch}"
        )
