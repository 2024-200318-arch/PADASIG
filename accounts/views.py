from django.conf import settings
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm
from django.db import transaction
from decimal import Decimal, InvalidOperation
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from announcements.models import Announcement, AnnouncementRead
import mimetypes
from .models import ChangeLog, PendingContactChange, Senior
from .security import authenticate_senior


def page(request, template, **context):
    senior = getattr(request, "senior", None)
    scale = float(senior.text_size) if senior else 100
    slider_position = round((scale - 90) * 10 if scale <= 100 else
                            100 + (scale - 100) * 100 / 15 if scale <= 115 else
                            200 + (scale - 115) * 100 / 15)
    context.update(lang=request.session.get("portal_language", "fil"), help_number=settings.HELP_DESK_NUMBER,
                   senior=senior, idle_seconds=settings.SENIOR_IDLE_SECONDS,
                   text_size=senior.text_size if senior else 100, slider_position=slider_position)
    return render(request, f"accounts/{template}.html", context)


def next_step(senior):
    if senior.must_change_password:
        return "accounts:password"
    return "accounts:consent" if senior.consent_accepted_at is None else "accounts:portal"


def announcement_items(senior, on_date=None):
    """One senior-safe representation reused by Dashboard, Announcements, and Documents."""
    on_date = on_date or timezone.localdate()
    posts = list(Announcement.objects.published(on_date).select_related("benefit"))
    post_ids = [post.pk for post in posts]
    records = {
        record.announcement_id: record
        for record in senior.inclusion_records.filter(announcement_id__in=post_ids)
    }
    read_ids = set(senior.announcement_reads.filter(announcement_id__in=post_ids)
                   .values_list("announcement_id", flat=True))
    items = []
    for post in posts:
        record = records.get(post.pk)
        items.append({
            "post": post,
            "record": record,
            "has_list": bool(post.list_file),
            "is_included": record is not None,
            "is_new": post.pk not in read_ids,
            "documents": [line.strip() for line in post.required_documents.splitlines() if line.strip()],
            "documents_short": [line.strip() for line in post.required_documents.splitlines() if line.strip()][:3],
            "proxy_documents": [line.strip() for line in post.proxy_requirements.splitlines() if line.strip()],
            "photo_url": reverse("accounts:announcement_photo", args=[post.pk]) if post.photo else "",
            "list_url": reverse("accounts:announcement_list", args=[post.pk])
            if post.pdf_file and post.show_list_to_seniors else "",
        })
    return sorted(items, key=lambda item: (item["post"].publish_date, item["post"].pk), reverse=True)


@require_GET
def home(request):
    return redirect("accounts:login")


@require_http_methods(["GET", "POST"])
def sign_in(request):
    if getattr(request, "senior", None):
        return redirect(next_step(request.senior))
    error = False
    if request.method == "POST":
        senior_id = request.POST.get("senior_id", "")[:100]
        password = request.POST.get("password", "")
        user = authenticate_senior(request, senior_id, password)
        if user:
            senior = user.senior
            language = request.session.get("portal_language", senior.preferred_language)
            login(request, user)
            request.session["portal_language"] = language
            request.session["senior_activity"] = timezone.now().timestamp()
            request.session["login_loading_pending"] = True
            destination = next_step(senior)
            return redirect("accounts:loading" if destination == "accounts:portal" else destination)
        error = True
    return page(request, "login", error=error, expired="expired" in request.GET)


@require_http_methods(["GET", "POST"])
def password_setup(request):
    if not request.senior.must_change_password:
        return redirect(next_step(request.senior))
    form = SetPasswordForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # Recheck under locks: concurrent staff resets must invalidate this form.
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            senior = Senior.objects.select_for_update().get(pk=request.senior.pk)
            if user.password != request.user.password:
                logout(request)
                return redirect("accounts:login")
            if not senior.must_change_password:
                return redirect(next_step(senior))
            if user.check_password(form.cleaned_data["new_password1"]):
                form.add_error("new_password1", "Gumamit ng ibang password. / Choose a different password.")
            else:
                form.user = user
                form.save()
                Senior.objects.filter(pk=senior.pk).update(must_change_password=False)
                ChangeLog.objects.create(senior=senior, action="first_time_password_changed")
                request.user = user
                update_session_auth_hash(request, user)
                return redirect("accounts:consent")
    return page(request, "password", form=form)


@require_http_methods(["GET", "POST"])
def consent(request):
    if request.senior.consent_accepted_at:
        return redirect("accounts:portal")
    if request.method == "POST":
        with transaction.atomic():
            senior = Senior.objects.select_for_update().get(pk=request.senior.pk)
            if senior.must_change_password:
                return redirect("accounts:password")
            if senior.consent_accepted_at is None:
                senior.consent_accepted_at = timezone.now()
                senior.save(update_fields=["consent_accepted_at"])
                ChangeLog.objects.create(senior=senior, action="privacy_notice_accepted", details={"version": "development-draft-1"})
        return redirect("accounts:loading" if request.session.get("login_loading_pending") else "accounts:portal")
    return page(request, "consent")


@require_GET
def loading(request):
    if not request.session.pop("login_loading_pending", False):
        return redirect("accounts:portal")
    return render(request, "accounts/loading.html")


@require_GET
def portal(request):
    today = timezone.localdate()
    all_announcements = announcement_items(request.senior, today)
    dashboard_benefit = None
    for item in all_announcements:
        post = item["post"]
        if post.post_type != "main" or not post.benefit_id or not item["has_list"]:
            continue
        dashboard_benefit = item
        break
    return page(request, "portal", dashboard_benefit=dashboard_benefit,
                announcement_items=all_announcements, demo=settings.DEBUG,
                settings_destination="portal")


@require_GET
def announcements(request):
    return page(request, "announcements", announcement_items=announcement_items(request.senior),
                settings_destination="announcements")


@require_GET
def documents(request):
    items = [item for item in announcement_items(request.senior)
             if item["documents"] or item["proxy_documents"]]
    return page(request, "documents", document_items=items, settings_destination="documents")


@require_POST
def announcement_viewed(request, post_id):
    post = get_object_or_404(Announcement.objects.published(), pk=post_id)
    read, _ = AnnouncementRead.objects.get_or_create(senior=request.senior, announcement=post)
    return JsonResponse({"viewed": True, "read_at": read.read_at.isoformat()})


def _published_post(post_id):
    return get_object_or_404(Announcement.objects.published(), pk=post_id)


@require_GET
def announcement_photo(request, post_id):
    post = _published_post(post_id)
    if not post.photo:
        raise Http404
    content_type = mimetypes.guess_type(post.photo.name)[0] or "application/octet-stream"
    return FileResponse(post.photo.open("rb"), content_type=content_type)


@require_GET
def announcement_list(request, post_id):
    post = _published_post(post_id)
    if not post.show_list_to_seniors or not post.pdf_file:
        raise Http404
    response = FileResponse(post.pdf_file.open("rb"), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="qualified-seniors-{post.pk}.pdf"'
    return response


@require_http_methods(["GET", "POST"])
def profile(request):
    error = ""
    saved = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "address":
            address = request.POST.get("address_details", "").strip()
            if len(address) > 500:
                error = "Masyadong mahaba ang address. / Address is too long."
            else:
                request.senior.address_details = address
                request.senior.save(update_fields=["address_details"])
                ChangeLog.objects.create(senior=request.senior, action="address_updated")
                saved = "Na-save ang address. / Address saved."
        elif action == "mobile":
            number = request.POST.get("mobile_number", "").strip()
            password = request.POST.get("current_password", "")
            if not request.user.check_password(password):
                error = "Maling password. / Incorrect password."
            elif not number or len(number) > 30 or not all(c.isdigit() or c in "+ -" for c in number) or sum(c.isdigit() for c in number) < 7:
                error = "Ilagay ang wastong contact number. / Enter a valid contact number."
            else:
                with transaction.atomic():
                    pending = PendingContactChange.objects.select_for_update().filter(
                        senior=request.senior, field_name="mobile", status="pending"
                    ).first()
                    if pending:
                        error = "May hinihintay nang pag-verify ng OSCA. / A request is already pending."
                    elif number == request.senior.mobile_number:
                        error = "Ito na ang rehistradong numero. / This is already your registered number."
                    else:
                        PendingContactChange.objects.create(
                            senior=request.senior, field_name="mobile",
                            old_value=request.senior.mobile_number, new_value=number,
                        )
                        ChangeLog.objects.create(senior=request.senior, action="mobile_change_requested")
                        saved = "Naghihintay ng pag-verify ng OSCA. / Pending OSCA verification."
        else:
            error = "Hindi nakilala ang kahilingan. / Unknown request."
    pending_mobile = request.senior.contact_changes.filter(field_name="mobile", status="pending").first()
    return page(request, "profile", error=error, saved=saved, pending_mobile=pending_mobile,
                settings_destination="profile", recent_mobile=request.senior.contact_changes.filter(field_name="mobile").order_by("-requested_at").first())


@require_POST
def text_size(request):
    value = request.POST.get("text_size")
    legacy = {"normal": Decimal("100"), "large": Decimal("115"), "xlarge": Decimal("130")}
    try:
        scale = legacy[value] if value in legacy else Decimal(value)
    except (TypeError, InvalidOperation):
        scale = None
    if scale is not None and scale.is_finite() and 90 <= scale <= 130 and scale.as_tuple().exponent >= -2:
        request.senior.text_size = scale
        request.senior.save(update_fields=["text_size"])
    destination = request.POST.get("destination", "portal")
    if destination not in {"portal", "profile", "announcements", "documents"}:
        destination = "portal"
    return redirect(f"accounts:{destination}")


@require_GET
def password_help(request):
    return page(request, "help")


@require_POST
def language(request):
    value = request.POST.get("language")
    if value in {"fil", "en"}:
        request.session["portal_language"] = value
    # Named destinations only: never redirect to an arbitrary submitted URL.
    destination = request.POST.get("destination", "login")
    if destination not in {"login", "password", "consent", "portal", "profile", "announcements", "documents", "help"}:
        destination = "login"
    return redirect(f"accounts:{destination}")


@require_POST
def sign_out(request):
    language = request.session.get("portal_language", "fil")
    logout(request)
    request.session["portal_language"] = language
    return redirect("accounts:login")


@require_GET
def session_status(request):
    remaining = settings.SENIOR_IDLE_SECONDS - (timezone.now().timestamp() - request.session["senior_activity"])
    return JsonResponse({"remaining": max(0, int(remaining))})


@require_POST
def session_touch(request):
    request.session["senior_activity"] = timezone.now().timestamp()
    return JsonResponse({"remaining": settings.SENIOR_IDLE_SECONDS})
