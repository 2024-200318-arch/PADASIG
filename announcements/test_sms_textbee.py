import json
import socket
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Senior
from benefits.models import Benefit
from .dispatch import process_dispatch, queue_sms_dispatch, sync_dispatch
from .models import Announcement, AnnouncementNotificationDispatch
from .providers.textbee import TextBeeClient, TextBeeUncertainError
from .services import publish_announcement
from .sms import save_sms_batch


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TextBeeProviderTests(TestCase):
    @override_settings(
        TEXTBEE_API_KEY="private-test-key", TEXTBEE_DEVICE_ID="device-123",
        TEXTBEE_BASE_URL="https://api.textbee.dev/api/v1", SMS_REQUEST_TIMEOUT_SECONDS=3,
    )
    @patch("announcements.providers.textbee.urlopen")
    def test_send_uses_official_shape_without_exposing_credentials(self, mocked_open):
        mocked_open.return_value = FakeResponse({"data": {
            "success": True, "message": "queued", "smsBatchId": "batch-1",
            "recipientCount": 1,
        }})
        result = TextBeeClient().send_sms(["+639171234567"], "PADASIG test")
        request = mocked_open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, "https://api.textbee.dev/api/v1/gateway/send-sms")
        self.assertEqual(request.headers["X-api-key"], "private-test-key")
        self.assertEqual(body, {
            "recipients": ["+639171234567"], "message": "PADASIG test",
            "deviceId": "device-123",
        })
        self.assertEqual(result["batch_id"], "batch-1")

    @override_settings(TEXTBEE_API_KEY="secret", TEXTBEE_DEVICE_ID="device")
    @patch("announcements.providers.textbee.urlopen", side_effect=socket.timeout())
    def test_timeout_is_uncertain_and_never_contains_api_key(self, mocked_open):
        with self.assertRaises(TextBeeUncertainError) as raised:
            TextBeeClient().send_sms(["+639171234567"], "Message")
        self.assertNotIn("secret", str(raised.exception))


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SMSDispatchWorkflowTests(TestCase):
    def setUp(self):
        self.media = TemporaryDirectory()
        self.settings_override = override_settings(MEDIA_ROOT=self.media.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.media.cleanup)
        User = get_user_model()
        self.actor = User.objects.create_user("sms-admin", is_staff=True)
        self.actor.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="announcements",
            codename__in={"publish_announcement", "send_announcement_sms"},
        ))
        self.senior = Senior.objects.create(
            user=User.objects.create_user("sms-senior"), senior_id="10001",
            full_name="SMS Test Senior", mobile_number="0917 123 4567",
        )
        self.benefit = Benefit.objects.create(name="SMS Test Benefit")

    def draft(self):
        post = Announcement.objects.create(
            benefit=self.benefit, post_type="main", title="SMS test",
            body="Test details", publish_date=timezone.localdate(),
            list_file=SimpleUploadedFile(
                "beneficiaries.csv", b"senior_id\n10001\n", content_type="text/csv"
            ),
            created_by=self.actor,
        )
        save_sms_batch(post, self.actor, {
            "sms_enabled": "on", "sms_message": "PADASIG test message"
        }, ["10001"])
        return post

    @override_settings(SMS_ENABLED=False)
    def test_simulation_records_are_separate_and_make_no_provider_request(self):
        post = publish_announcement(self.draft(), self.actor)
        with patch("announcements.providers.textbee.urlopen") as provider:
            dispatch = queue_sms_dispatch(post, self.actor)
        provider.assert_not_called()
        self.assertEqual(dispatch.mode, dispatch.MODE_SIMULATION)
        self.assertEqual(dispatch.status, dispatch.Status.SIMULATED)
        self.assertEqual(dispatch.status_counts, {"simulated": 1})

    @override_settings(SMS_ENABLED=True)
    def test_live_requires_confirmation_and_is_idempotent(self):
        post = publish_announcement(self.draft(), self.actor)
        with self.assertRaisesMessage(ValidationError, "Confirm the live SMS"):
            queue_sms_dispatch(post, self.actor, confirmed=False)
        dispatch = queue_sms_dispatch(post, self.actor, confirmed=True)
        repeated = queue_sms_dispatch(post, self.actor, confirmed=True)
        self.assertEqual(dispatch.pk, repeated.pk)
        self.assertEqual(dispatch.status, dispatch.Status.QUEUED)
        self.assertEqual(AnnouncementNotificationDispatch.objects.count(), 1)

    @override_settings(SMS_ENABLED=True)
    def test_mocked_submission_and_delivery_sync(self):
        post = publish_announcement(self.draft(), self.actor)
        dispatch = queue_sms_dispatch(post, self.actor, confirmed=True)
        client = MagicMock()
        client.send_sms.return_value = {
            "batch_id": "batch-42", "recipient_count": 1, "message": "queued"
        }
        process_dispatch(dispatch.pk, client_factory=lambda: client)
        dispatch.refresh_from_db()
        self.assertEqual(dispatch.status, dispatch.Status.SUBMITTED)
        self.assertEqual(dispatch.provider_batch_id, "batch-42")
        client.send_sms.assert_called_once_with(["+639171234567"], "PADASIG test message")

        client.get_batch.return_value = {"data": {
            "status": "completed", "recipientCount": 1,
            "pendingCount": 0, "dispatchedCount": 0, "sentCount": 1,
            "deliveredCount": 1, "failureCount": 0, "unknownCount": 0,
        }}
        sync_dispatch(dispatch.pk, client_factory=lambda: client)
        dispatch.refresh_from_db()
        self.assertEqual(dispatch.status, dispatch.Status.COMPLETED)
        self.assertEqual(dispatch.status_counts["delivered"], 1)

    @override_settings(SMS_ENABLED=True)
    def test_uncertain_submission_is_not_queued_for_retry(self):
        post = publish_announcement(self.draft(), self.actor)
        dispatch = queue_sms_dispatch(post, self.actor, confirmed=True)
        client = MagicMock()
        client.send_sms.side_effect = TextBeeUncertainError("unknown")
        process_dispatch(dispatch.pk, client_factory=lambda: client)
        dispatch.refresh_from_db()
        self.assertEqual(dispatch.status, dispatch.Status.UNKNOWN)
        process_dispatch(dispatch.pk, client_factory=lambda: client)
        client.send_sms.assert_called_once()

    @override_settings(SMS_ENABLED=True)
    def test_removal_cancels_a_future_queued_dispatch(self):
        from .services import remove_announcement

        self.actor.user_permissions.add(Permission.objects.get(
            content_type__app_label="announcements", codename="remove_announcement"
        ))
        post = publish_announcement(self.draft(), self.actor)
        dispatch = queue_sms_dispatch(post, self.actor, confirmed=True)
        remove_announcement(post, self.actor)
        dispatch.refresh_from_db()
        self.assertEqual(dispatch.status, dispatch.Status.CANCELLED)
