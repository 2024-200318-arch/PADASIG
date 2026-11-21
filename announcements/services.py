import csv
import io
import re

from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Senior
from .models import InclusionRecord


SENIOR_ID_RE = re.compile(r"^\d{5}$")
MAX_LIST_BYTES = 2 * 1024 * 1024


def parse_senior_ids(file_object):
    """Read a private UTF-8 CSV and return unique five-digit Senior IDs."""
    if getattr(file_object, "size", 0) > MAX_LIST_BYTES:
        raise ValidationError("The beneficiary CSV must be 2 MB or smaller.")
    file_object.seek(0)
    raw = file_object.read()
    file_object.seek(0)
    if isinstance(raw, str):
        text = raw
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValidationError("The beneficiary CSV must use UTF-8 encoding.") from error
    reader = csv.DictReader(io.StringIO(text))
    headers = {str(header).strip().lower(): header for header in (reader.fieldnames or [])}
    source_header = headers.get("senior_id")
    if source_header is None:
        raise ValidationError("The beneficiary CSV must contain a senior_id column.")
    senior_ids = []
    seen = set()
    for row_number, row in enumerate(reader, start=2):
        senior_id = (row.get(source_header) or "").strip()
        if not SENIOR_ID_RE.fullmatch(senior_id):
            raise ValidationError(f"Row {row_number} must contain a five-digit senior_id.")
        if senior_id not in seen:
            seen.add(senior_id)
            senior_ids.append(senior_id)
    if not senior_ids:
        raise ValidationError("The beneficiary CSV does not contain any Senior IDs.")
    return senior_ids


def validate_registered_seniors(senior_ids):
    registered = set(Senior.objects.filter(senior_id__in=senior_ids).values_list("senior_id", flat=True))
    missing_count = len(set(senior_ids) - registered)
    if missing_count:
        raise ValidationError(f"{missing_count} Senior ID(s) in the CSV are not registered in PADASIG.")


def sync_inclusion_records(announcement, senior_ids, updated_by):
    """Make record existence exactly match the uploaded private list."""
    senior_ids = list(dict.fromkeys(senior_ids))
    validate_registered_seniors(senior_ids)
    seniors = list(Senior.objects.filter(senior_id__in=senior_ids))
    InclusionRecord.objects.filter(announcement=announcement).exclude(senior__in=seniors).delete()
    existing_senior_pks = set(InclusionRecord.objects.filter(
        announcement=announcement, senior__in=seniors
    ).values_list("senior_id", flat=True))
    InclusionRecord.objects.bulk_create([
        InclusionRecord(senior=senior, announcement=announcement, updated_by=updated_by)
        for senior in seniors if senior.pk not in existing_senior_pks
    ])
    InclusionRecord.objects.filter(announcement=announcement, senior__in=seniors).update(
        updated_by=updated_by, updated_at=timezone.now()
    )
