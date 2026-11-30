"""Read-only workspace summaries shared by Django Admin and the OSCA portal."""
from pathlib import PurePosixPath
import re
from xml.etree import ElementTree

from django.core.cache import cache

try:
    from PIL import Image, ImageStat
except ImportError:  # A safe poster fallback still renders when Pillow is unavailable.
    Image = ImageStat = None

from accounts.models import Senior
from .models import (
    AnnouncementNotificationDispatch,
    AnnouncementRead,
    InclusionRecord,
)


POSTER_FALLBACK = "#22406E"
SVG_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _svg_poster_presentation(storage, name):
    """Read basic SVG geometry and its full-canvas background without rasterizing."""
    with storage.open(name, "rb") as source:
        root = ElementTree.fromstring(source.read())
    view_box = [float(value) for value in SVG_NUMBER.findall(root.get("viewBox", ""))]
    if len(view_box) == 4:
        width, height = view_box[2], view_box[3]
    else:
        width_values = SVG_NUMBER.findall(root.get("width", ""))
        height_values = SVG_NUMBER.findall(root.get("height", ""))
        width = float(width_values[0]) if width_values else 1
        height = float(height_values[0]) if height_values else 1
    background = POSTER_FALLBACK
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] != "rect":
            continue
        rect_width = SVG_NUMBER.findall(element.get("width", ""))
        rect_height = SVG_NUMBER.findall(element.get("height", ""))
        fill = element.get("fill", "")
        if rect_width and rect_height and float(rect_width[0]) >= width and float(rect_height[0]) >= height:
            if re.fullmatch(r"#[0-9a-fA-F]{3,8}", fill):
                background = fill
            break
    return {
        "edge": background,
        "top": background,
        "bottom": background,
        "width": round(width),
        "height": round(height),
        "is_wide": width / max(height, 1) >= 1.8,
        "filename": PurePosixPath(name).name,
    }


def _poster_presentation(announcement):
    """Return cached edge colours and geometry for a protected poster file."""
    fallback = {
        "edge": POSTER_FALLBACK,
        "top": POSTER_FALLBACK,
        "bottom": POSTER_FALLBACK,
        "width": 1,
        "height": 1,
        "is_wide": False,
    }
    if not announcement or not announcement.photo:
        return fallback
    try:
        storage = announcement.photo.storage
        name = announcement.photo.name
        modified = storage.get_modified_time(name).isoformat()
        cache_key = f"osca:poster-presentation:v2:{name}:{modified}"
        cached = cache.get(cache_key)
        if cached:
            return cached
        if PurePosixPath(name).suffix.lower() == ".svg":
            result = _svg_poster_presentation(storage, name)
        else:
            if Image is None:
                return fallback
            with storage.open(name, "rb") as source, Image.open(source) as image:
                rgb = image.convert("RGB")
                width, height = rgb.size
                sample_height = min(4, height)
                sample_width = min(4, width)

                def edge_colour(box):
                    mean = ImageStat.Stat(rgb.crop(box)).mean
                    return "#{:02X}{:02X}{:02X}".format(*(round(channel) for channel in mean[:3]))

                result = {
                    "edge": edge_colour((
                        0, 0, width, sample_height
                    )),
                    "top": edge_colour((0, 0, width, sample_height)),
                    "bottom": edge_colour((0, height - sample_height, width, height)),
                    "width": width,
                    "height": height,
                    "is_wide": width / max(height, 1) >= 1.8,
                    "filename": PurePosixPath(name).name,
                }
                # Cards use a contained image for square/portrait artwork. Average
                # the three exposed edges so the side fill belongs to the poster.
                strips = [
                    rgb.crop((0, 0, width, sample_height)),
                    rgb.crop((0, 0, sample_width, height)),
                    rgb.crop((width - sample_width, 0, width, height)),
                ]
                edge_pixels = []
                for strip in strips:
                    edge_pixels.extend(strip.getdata())
                if edge_pixels:
                    means = [
                        round(sum(pixel[channel] for pixel in edge_pixels) / len(edge_pixels))
                        for channel in range(3)
                    ]
                    result["edge"] = "#{:02X}{:02X}{:02X}".format(*means)
        cache.set(cache_key, result, 60 * 60 * 24)
        return result
    except (OSError, ValueError, AttributeError, ElementTree.ParseError):
        return fallback


def poster_presentation(announcement):
    """Public read-only wrapper for cached poster presentation metadata."""
    return _poster_presentation(announcement)


def announcement_insights(posts, selected_id=None, *, seniors=True, reads=True, inclusions=True):
    posts = posts.order_by("-publish_date", "-pk")
    selected_id = str(selected_id or "")
    selected = posts.filter(pk=selected_id).first() if selected_id.isdigit() and len(selected_id) < 19 else None
    selected = selected or posts.published().first()
    total = Senior.objects.count() if seniors else None
    read_count = AnnouncementRead.objects.filter(announcement=selected).values("senior_id").distinct().count() if reads and selected else (0 if reads else None)
    included = InclusionRecord.objects.filter(announcement=selected).count() if inclusions and selected else (0 if inclusions else None)
    metrics = []
    for key, label, value, radius in (
        ("reads", "Announcement reads", read_count, 63),
        ("inclusion", "Inclusion status", included, 47),
    ):
        available = value is not None and total is not None
        percent = round(value * 100 / total, 1) if available and total else 0
        visual_percent = min(100, max(0, percent))
        if 0 < visual_percent < 3:
            visual_percent = 3
        metrics.append({
            "key": key, "label": label,
            "value": value if available else None, "total": total,
            "percent": percent, "visual_percent": visual_percent,
            "radius": radius, "offset": 100 - visual_percent,
            "caption": f"{value} of {total} seniors" if available else "",
            "reason": "Your account does not have permission to view this metric.",
        })
    live_dispatch = (
        AnnouncementNotificationDispatch.objects.filter(
            announcement=selected,
            channel=AnnouncementNotificationDispatch.CHANNEL_SMS,
            mode=AnnouncementNotificationDispatch.MODE_LIVE,
        ).first()
        if selected else None
    )
    sms_total = live_dispatch.recipient_count if live_dispatch else None
    delivered = int((live_dispatch.status_counts or {}).get("delivered", 0)) if live_dispatch else None
    sms_available = live_dispatch is not None
    sms_percent = round(delivered * 100 / sms_total, 1) if sms_available and sms_total else 0
    sms_visual_percent = min(100, max(0, sms_percent))
    if 0 < sms_visual_percent < 3:
        sms_visual_percent = 3
    metrics.append({
        "key": "sms", "label": "SMS dispatch",
        "value": delivered if sms_available else None,
        "total": sms_total,
        "percent": sms_percent, "visual_percent": sms_visual_percent,
        "radius": 31, "offset": 100 - sms_visual_percent,
        "caption": (
            f"{delivered} of {sms_total} intended recipients delivered"
            if sms_available else ""
        ),
        "reason": (
            "Simulation records are excluded from live delivery analytics."
            if not live_dispatch else "TextBee has not confirmed any delivered messages yet."
        ),
        "status": live_dispatch.get_status_display() if live_dispatch else "Not tracked yet",
    })
    return {
        "insight_posts": posts,
        "selected_post": selected,
        "insight_metrics": metrics,
        "insight_poster": _poster_presentation(selected),
        "insight_beneficiary_count": included,
        "total_posts": posts.count(),
        "registered_seniors": total,
    }
