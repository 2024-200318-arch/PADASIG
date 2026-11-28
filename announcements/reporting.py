"""Read-only workspace summaries shared by Django Admin and the OSCA portal."""
from accounts.models import Senior
from .models import AnnouncementRead, InclusionRecord


def announcement_insights(posts, selected_id=None, *, seniors=True, reads=True, inclusions=True):
    posts = posts.order_by("-publish_date", "-pk")
    selected_id = str(selected_id or "")
    selected = posts.filter(pk=selected_id).first() if selected_id.isdigit() and len(selected_id) < 19 else None
    selected = selected or posts.published().first()
    total = Senior.objects.count() if seniors else None
    read_count = AnnouncementRead.objects.filter(announcement=selected).values("senior_id").distinct().count() if reads and selected else (0 if reads else None)
    included = InclusionRecord.objects.filter(announcement=selected).count() if inclusions and selected else (0 if inclusions else None)
    metrics = []
    for label, value, color, radius in (
        ("Announcement Reads", read_count, "#2878ea", 88),
        ("SMS Dispatch", None, "#218743", 66),
        ("Inclusion Status", included, "#d83459", 44),
    ):
        available = value is not None and total is not None
        metrics.append({
            "label": label, "value": value if available else None, "total": total,
            "percent": round(value * 100 / total, 1) if available and total else 0,
            "color": color, "radius": radius,
            "offset": 100 - (round(value * 100 / total, 1) if available and total else 0),
            "reason": "Delivery results and intended recipient counts are not recorded yet." if label == "SMS Dispatch" else "Your account does not have permission to view this metric.",
        })
    return {"insight_posts": posts, "selected_post": selected, "insight_metrics": metrics,
            "total_posts": posts.count(), "registered_seniors": total}
