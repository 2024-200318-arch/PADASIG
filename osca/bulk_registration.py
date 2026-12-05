"""Strict CSV validation and transactional bulk senior creation."""

import csv
import io
import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower
from django.utils import timezone

from accounts.forms import SeniorRecordDataForm
from accounts.models import AdministrativeAudit, BulkSeniorImport, Senior, SeniorInvitation
from accounts.registration import create_senior_account
from announcements.sms import normalize_mobile_number

CSV_COLUMNS = (
    "senior_id", "full_name", "date_of_birth", "barangay",
    "address", "email", "mobile_number",
)
PH_MOBILE = re.compile(r"^(?:\+63|0)9\d{9}$")


class BulkRegistrationError(ValidationError):
    def __init__(self, message, errors=None):
        super().__init__(message)
        self.row_errors = errors or []


def _error(row, field, message):
    return {"row": row, "field": field, "message": message}


def _normalized_mobile(value):
    return re.sub(r"[\s()\-]", "", value or "")


def parse_csv(upload):
    if not upload.name.lower().endswith(".csv"):
        raise BulkRegistrationError("Select a file with the .csv extension.")
    if upload.size > settings.BULK_REGISTRATION_MAX_BYTES:
        raise BulkRegistrationError("The CSV exceeds the maximum allowed file size.")
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise BulkRegistrationError("Upload a UTF-8 encoded CSV file.") from error
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
        raise BulkRegistrationError(
            "The CSV columns must exactly match the PADASIG template.",
            [_error(1, "columns", ",".join(CSV_COLUMNS))],
        )
    rows = []
    for row_number, source in enumerate(reader, start=2):
        if row_number - 1 > settings.BULK_REGISTRATION_MAX_ROWS:
            raise BulkRegistrationError(
                f"A single import may contain at most {settings.BULK_REGISTRATION_MAX_ROWS} records."
            )
        rows.append({key: (source.get(key) or "").strip() for key in CSV_COLUMNS})
    if not rows:
        raise BulkRegistrationError("The CSV does not contain any senior records.")
    return rows


def validate_rows(rows):
    errors = []
    cleaned_rows = []
    duplicate_rows = set()
    seen = {"senior_id": {}, "email": {}, "mobile_number": {}}

    for index, row in enumerate(rows, start=2):
        for field in CSV_COLUMNS:
            if not row.get(field):
                errors.append(_error(index, field, "This field is required."))

        mobile = _normalized_mobile(row.get("mobile_number", ""))
        if row.get("mobile_number") and not PH_MOBILE.fullmatch(mobile):
            errors.append(_error(index, "mobile_number", "Enter a Philippine mobile number such as 09171234567."))

        form_data = {
            "senior_id": row.get("senior_id", ""),
            "full_name": row.get("full_name", ""),
            "date_of_birth": row.get("date_of_birth", ""),
            "barangay": row.get("barangay", ""),
            "address_details": row.get("address", ""),
            "email": row.get("email", ""),
            "mobile_number": mobile,
        }
        form = SeniorRecordDataForm(form_data)
        if form.is_valid():
            cleaned = dict(form.cleaned_data)
            cleaned["date_of_birth"] = cleaned["date_of_birth"].isoformat()
            cleaned_rows.append(cleaned)
        else:
            for field, field_errors in form.errors.as_data().items():
                for field_error in field_errors:
                    errors.append(_error(index, field, " ".join(field_error.messages)))

        duplicate_values = {
            "senior_id": row.get("senior_id", ""),
            "email": row.get("email", "").casefold(),
            "mobile_number": normalize_mobile_number(mobile),
        }
        for field, value in duplicate_values.items():
            if not value:
                continue
            if value in seen[field]:
                duplicate_rows.update([index, seen[field][value]])
                errors.append(_error(index, field, f"Duplicates CSV row {seen[field][value]}."))
            else:
                seen[field][value] = index

    senior_ids = [row.get("senior_id", "") for row in rows if row.get("senior_id")]
    existing_ids = set(Senior.objects.filter(senior_id__in=senior_ids).values_list("senior_id", flat=True))
    existing_usernames = set(
        get_user_model().objects.filter(username__in=[f"senior_{value}" for value in senior_ids])
        .values_list("username", flat=True)
    )
    candidate_emails = {row.get("email", "").casefold() for row in rows if row.get("email")}
    existing_emails = set(
        get_user_model().objects.annotate(email_lower=Lower("email"))
        .filter(email_lower__in=candidate_emails)
        .values_list("email_lower", flat=True)
    )
    for index, row in enumerate(rows, start=2):
        if row.get("senior_id") in existing_ids or f"senior_{row.get('senior_id')}" in existing_usernames:
            errors.append(_error(index, "senior_id", "A senior account with this ID already exists."))
        if row.get("email", "").casefold() in existing_emails:
            errors.append(_error(index, "email", "An account already uses this email address."))

    invalid_rows = {entry["row"] for entry in errors if entry["row"] > 1}
    return cleaned_rows, errors, len(invalid_rows), len(duplicate_rows)


def create_validation_batch(*, actor, upload):
    expires = timezone.now() + timedelta(seconds=settings.BULK_REGISTRATION_DRAFT_TTL_SECONDS)
    try:
        rows = parse_csv(upload)
        cleaned, errors, invalid_count, duplicate_count = validate_rows(rows)
    except BulkRegistrationError as error:
        return BulkSeniorImport.objects.create(
            created_by=actor,
            status=BulkSeniorImport.Status.INVALID,
            source_filename=upload.name[:255],
            validation_errors=error.row_errors or [_error(1, "file", " ".join(error.messages))],
            invalid_records=1,
            expires_at=expires,
        )
    return BulkSeniorImport.objects.create(
        created_by=actor,
        status=BulkSeniorImport.Status.INVALID if errors else BulkSeniorImport.Status.VALIDATED,
        source_filename=upload.name[:255],
        total_records=len(rows),
        valid_records=max(0, len(rows) - invalid_count),
        invalid_records=invalid_count,
        duplicate_records=duplicate_count,
        validated_payload=[] if errors else cleaned,
        validation_errors=errors,
        expires_at=expires,
    )


@transaction.atomic
def create_accounts_from_batch(*, actor, batch_id):
    batch = BulkSeniorImport.objects.select_for_update().get(pk=batch_id, created_by=actor)
    if batch.status == BulkSeniorImport.Status.CREATED:
        return batch
    if batch.status != BulkSeniorImport.Status.VALIDATED or batch.expires_at <= timezone.now():
        raise BulkRegistrationError("This validated import is no longer available. Upload the CSV again.")

    rows = list(batch.validated_payload)
    _, errors, _, _ = validate_rows([
        {
            "senior_id": row["senior_id"], "full_name": row["full_name"],
            "date_of_birth": row["date_of_birth"], "barangay": row["barangay"],
            "address": row["address_details"], "email": row["email"],
            "mobile_number": row["mobile_number"],
        }
        for row in rows
    ])
    if errors:
        raise BulkRegistrationError("Account data changed after validation. Upload the CSV again.", errors)

    now = timezone.now()
    for row in rows:
        values = dict(row)
        senior = create_senior_account(
            actor=actor,
            data=values,
            password=None,
            audit_details={"batch_id": str(batch.pk), "source": "bulk_registration"},
        )
        SeniorInvitation.objects.create(
            batch=batch,
            senior=senior,
            email=values["email"],
            status=SeniorInvitation.Status.PENDING,
            attempts=0,
            max_attempts=settings.INVITATION_MAX_ATTEMPTS,
            next_attempt_at=now,
        )

    batch.status = BulkSeniorImport.Status.CREATED
    batch.completed_at = now
    batch.validated_payload = []
    batch.save(update_fields=["status", "completed_at", "validated_payload"])
    AdministrativeAudit.objects.create(
        actor=actor,
        action="bulk_senior_registration_completed",
        details={"batch_id": str(batch.pk), "accounts_created": len(rows)},
    )
    return batch


def retry_failed_invitations(batch):
    return batch.invitations.filter(status=SeniorInvitation.Status.FAILED).update(
        status=SeniorInvitation.Status.PENDING,
        attempts=0,
        next_attempt_at=timezone.now(),
        locked_at=None,
        lock_token=None,
        last_error="",
    )
