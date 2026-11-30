"""Provider-neutral SMS batch preparation.

This module creates simulation-only recipient snapshots. It deliberately does
not import or write AnnouncementNotificationDispatch and cannot send messages.
"""
from collections import Counter
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.formats import date_format, time_format

from accounts.models import Senior
from .models import AnnouncementSMSBatch, AnnouncementSMSRecipient


GSM_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM_EXTENDED = set("^{}\\[~]|€")


def normalize_mobile_number(value):
    value = (value or "").strip()
    if not re.fullmatch(r"[+\d\s().-]*", value):
        return ""
    compact = "".join(character for character in value if character.isdigit() or character == "+")
    if compact.startswith("+") and compact.count("+") == 1:
        digits = compact[1:]
    elif "+" not in compact:
        digits = compact
    else:
        return ""
    if len(digits) == 11 and digits.startswith("09"):
        digits = "63" + digits[1:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "63" + digits
    if len(digits) != 12 or not digits.startswith("639"):
        return ""
    return "+" + digits


def sms_metrics(message):
    message = message or ""
    gsm = all(character in GSM_BASIC or character in GSM_EXTENDED for character in message)
    units = sum(2 if character in GSM_EXTENDED else 1 for character in message) if gsm else len(message)
    single, multipart = (160, 153) if gsm else (70, 67)
    segments = 0 if not units else 1 if units <= single else (units + multipart - 1) // multipart
    return {
        "characters": len(message), "segments": segments,
        "encoding": "GSM-7" if gsm else "Unicode",
    }


def default_sms_message(announcement):
    title = announcement.title.strip() or "isang bagong anunsyo"
    message = f"PADASIG: May bagong anunsyo: {title}."
    payout = []
    if announcement.payout_date:
        payout.append(date_format(announcement.payout_date, "M j, Y"))
    if announcement.payout_start_time and announcement.payout_end_time:
        payout.append(
            f"{time_format(announcement.payout_start_time, 'g:i A')}–"
            f"{time_format(announcement.payout_end_time, 'g:i A')}"
        )
    if announcement.venue.strip():
        payout.append(announcement.venue.strip())
    if payout:
        message += " Payout: " + ", ".join(payout) + "."
    return message + " Mag-login sa PADASIG Portal para sa buong detalye."


def recipient_rows(senior_ids):
    seniors = Senior.objects.filter(senior_id__in=senior_ids).in_bulk(field_name="senior_id")
    rows = []
    for senior_id in senior_ids:
        senior = seniors[senior_id]
        contact = senior.mobile_number.strip()
        normalized = normalize_mobile_number(contact)
        status = (
            AnnouncementSMSRecipient.Status.MISSING if not contact
            else AnnouncementSMSRecipient.Status.INVALID if not normalized
            else AnnouncementSMSRecipient.Status.READY
        )
        rows.append({
            "senior": senior, "senior_id_snapshot": senior.senior_id,
            "full_name": senior.full_name, "contact_number": contact,
            "normalized_number": normalized, "status": status,
        })
    duplicates = {
        number for number, count in Counter(
            row["normalized_number"] for row in rows if row["normalized_number"]
        ).items() if count > 1
    }
    for row in rows:
        if row["normalized_number"] in duplicates:
            row["status"] = AnnouncementSMSRecipient.Status.DUPLICATE
    return rows


def batch_summary(batch):
    if not batch:
        return {"total": 0, "valid": 0, "invalid": 0, "missing": 0, "duplicate": 0}
    counts = Counter(batch.recipients.values_list("status", flat=True))
    total = sum(counts.values())
    valid = counts[AnnouncementSMSRecipient.Status.READY]
    return {
        "total": total, "valid": valid, "invalid": total - valid,
        "missing": counts[AnnouncementSMSRecipient.Status.MISSING],
        "duplicate": counts[AnnouncementSMSRecipient.Status.DUPLICATE],
    }


@transaction.atomic
def save_sms_batch(announcement, actor, data, senior_ids):
    enabled = data.get("sms_enabled") == "on"
    message = str(data.get("sms_message", "")).strip()
    if enabled and not message:
        raise ValidationError({"sms_message": "Enter an SMS message or disable SMS notifications."})
    if len(message) > 1000:
        raise ValidationError({"sms_message": "Keep the SMS message to 1,000 characters or fewer."})
    mode = (
        AnnouncementSMSBatch.MODE_LIVE
        if settings.SMS_ENABLED else AnnouncementSMSBatch.MODE_SIMULATION
    )
    batch, created = AnnouncementSMSBatch.objects.select_for_update().get_or_create(
        announcement=announcement,
        defaults={
            "enabled": enabled, "message": message, "mode": mode,
            "created_by": actor, "updated_by": actor,
        },
    )
    if not created:
        batch.enabled, batch.message, batch.mode, batch.updated_by = enabled, message, mode, actor
        batch.save(update_fields=["enabled", "message", "mode", "updated_by", "updated_at"])
    rows = recipient_rows(senior_ids or [])
    batch.recipients.all().delete()
    AnnouncementSMSRecipient.objects.bulk_create([
        AnnouncementSMSRecipient(batch=batch, **row) for row in rows
    ])
    return batch


@transaction.atomic
def refresh_sms_recipients(announcement, senior_ids):
    try:
        batch = AnnouncementSMSBatch.objects.select_for_update().get(announcement=announcement)
    except AnnouncementSMSBatch.DoesNotExist:
        return None
    rows = recipient_rows(senior_ids or [])
    batch.recipients.all().delete()
    AnnouncementSMSRecipient.objects.bulk_create([
        AnnouncementSMSRecipient(batch=batch, **row) for row in rows
    ])
    return batch


def sms_payload(announcement):
    try:
        batch = announcement.sms_batch
    except AnnouncementSMSBatch.DoesNotExist:
        batch = None
    message = batch.message if batch else ""
    return {
        "mode": "live" if settings.SMS_ENABLED else "simulation",
        "mode_label": "Live Mode" if settings.SMS_ENABLED else "Simulation Mode",
        "provider": "TextBee" if settings.SMS_PROVIDER == "textbee" else settings.SMS_PROVIDER,
        "enabled": bool(batch and batch.enabled),
        "message": message, "default_message": default_sms_message(announcement),
        "metrics": sms_metrics(message), "summary": batch_summary(batch),
    }


def copy_sms_batch(source, revision, actor, senior_ids):
    try:
        source_batch = source.sms_batch
    except AnnouncementSMSBatch.DoesNotExist:
        return None
    return save_sms_batch(
        revision, actor,
        # Revisions never inherit dispatch authorization. Staff must explicitly
        # enable SMS again for the revised announcement.
        {"sms_enabled": "", "sms_message": source_batch.message},
        senior_ids,
    )
