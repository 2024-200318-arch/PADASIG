from django.contrib import admin
from django.urls import include, path

urlpatterns = [path("osca/", include("osca.urls")), path("admin/", admin.site.urls), path("", include("accounts.urls"))]
admin.site.site_header = "PADASIG Administration"
admin.site.site_title = "PADASIG"
admin.site.index_title = "OSCA workspace"
admin.site.index_template = "admin/padasig_index.html"
# Beneficiary PDFs remain private. There is no self-registration route.
