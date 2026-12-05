"""Collect loopback HTTP and query metrics against the disposable seeded DB."""

import json
import os
import time
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.conf import settings
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Senior
from announcements.models import Announcement


def main():
    if settings.DATABASES["default"]["NAME"] != "padasig_qa":
        raise RuntimeError("This check requires the seeded disposable padasig_qa database.")
    client = Client(HTTP_HOST="127.0.0.1")
    client.force_login(Senior.objects.get(user__username="demo_senior_10001").user)
    session = client.session
    session["senior_activity"] = timezone.now().timestamp()
    session.save()
    metrics = []
    for path in ("/portal/", "/portal/announcements/", "/portal/documents/", "/portal/profile/"):
        started = time.perf_counter()
        with CaptureQueriesContext(connection) as queries:
            result = client.get(path)
        metrics.append({
            "path": path, "status": result.status_code, "queries": len(queries),
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        })
    records = {
        "published_posts": Announcement.objects.published().count(),
        "senior_accounts": Senior.objects.count(),
        "requests": metrics,
    }
    Path("TESTING/evidence/seeded-metrics.json").write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main()
