"""Read-only route assertions with fictional identifiers on Django's test database."""

from uuid import UUID

from django.contrib import admin
from django.test import Client, SimpleTestCase
from django.urls import URLPattern, URLResolver, reverse

from accounts.urls import urlpatterns as senior_urls
from osca.urls import urlpatterns as staff_urls


PUBLIC = {
    "accounts": {"home", "login", "activate", "help", "language", "logout"},
    "osca": {"login"},
}
PARAMETERS = {
    "pk": 1, "post_id": 1, "reference_id": 1, "announcement_id": 1,
    "batch_id": UUID(int=1), "kind": "senior", "action": "deactivate",
    "field": "list_file", "token": "qa-fictional", "object_id": "1",
    "app_label": "accounts",
}


class AnonymousRoutes(SimpleTestCase):
    pass


def route_check(namespace, pattern):
    def check(self):
        arguments = {key: PARAMETERS[key] for key in pattern.pattern.converters}
        if pattern.name == "app_list":
            arguments["app_label"] = "accounts"
        url = reverse(f"{namespace}:{pattern.name}", kwargs=arguments)
        response = Client().get(url)
        self.assertIn(response.status_code, {302, 401, 403, 405}, url)
        if response.status_code == 302 and pattern.name != "administrative_history":
            self.assertIn("login", response.url, url)

    return check


def admin_patterns(patterns):
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from admin_patterns(pattern.url_patterns)
        elif isinstance(pattern, URLPattern) and pattern.name:
            yield pattern


for namespace, routes in (
    ("accounts", senior_urls), ("osca", staff_urls), ("admin", admin_patterns(admin.site.get_urls()))
):
    for route in routes:
        if route.name in PUBLIC.get(namespace, {"login", "logout"}):
            continue
        if not hasattr(route.pattern, "converters"):
            continue
        if set(route.pattern.converters) - PARAMETERS.keys():
            continue
        setattr(AnonymousRoutes, f"test_{namespace}_{route.name}", route_check(namespace, route))
