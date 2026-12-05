from django.conf import settings
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.db import transaction
from decimal import Decimal, InvalidOperation
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from announcements.models import Announcement, AnnouncementRead, AnnouncementRequirementImage
import mimetypes
from .models import ChangeLog, Senior, SeniorInvitation
from .profile_pictures import validated_profile_picture
from .security import authenticate_senior, senior_setup_destination
from .chatbot.history import browser_state_scope, reset_chatbot_session


def page(request, template, **context):
    senior = getattr(request, "senior", None)
    default_language = senior.preferred_language if senior else "en"
    scale = float(senior.text_size) if senior else 100
    slider_position = round((scale - 90) * 10 if scale <= 100 else
                            100 + (scale - 100) * 100 / 15 if scale <= 115 else
                            200 + (scale - 115) * 100 / 15)
    context.update(lang=request.session.get("portal_language", default_language), help_number=settings.HELP_DESK_NUMBER,
                   senior=senior, idle_seconds=settings.SENIOR_IDLE_SECONDS,
                   text_size=senior.text_size if senior else 100, slider_position=slider_position,
                   profile_picture_notice=request.session.pop("profile_picture_notice", ""))
    if senior and request.session.session_key:
        context["chatbot_browser_scope"] = browser_state_scope(request.session.session_key)
    return render(request, f"accounts/{template}.html", context)


def _save_profile_picture(senior, upload):
    picture = validated_profile_picture(upload)
    storage = senior.profile_picture.storage
    old_name = senior.profile_picture.name
    senior.profile_picture.save(picture.name, picture, save=False)
    senior.save(update_fields=["profile_picture"])
    new_name = senior.profile_picture.name
    if old_name and old_name != new_name:
        transaction.on_commit(lambda: storage.delete(old_name))


def announcement_items(senior, on_date=None):
    """One senior-safe representation reused by Dashboard, Announcements, and Documents."""
    on_date = on_date or timezone.localdate()
    posts = list(Announcement.objects.published(on_date).select_related("benefit")
                 .prefetch_related("requirement_images"))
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
        document_names = [line.strip() for line in post.required_documents.splitlines() if line.strip()]
        proxy_document_names = [line.strip() for line in post.proxy_requirements.splitlines() if line.strip()]
        references = {
            (reference.audience, reference.requirement_text): reference
            for reference in post.requirement_images.all()
        }

        def requirement_items(names, audience):
            return [{
                "name": name,
                "reference_url": reverse(
                    "accounts:requirement_reference",
                    args=[post.pk, references[(audience, name)].pk],
                ) if (audience, name) in references else "",
            } for name in names]

        items.append({
            "post": post,
            "record": record,
            "has_list": bool(post.list_file),
            "is_included": record is not None,
            "is_new": post.pk not in read_ids,
            "documents": document_names,
            "documents_short": document_names[:3],
            "proxy_documents": proxy_document_names,
            "document_requirements": requirement_items(document_names, "senior"),
            "proxy_document_requirements": requirement_items(proxy_document_names, "proxy"),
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
        return redirect(senior_setup_destination(request.senior))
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
            destination = senior_setup_destination(senior)
            return redirect("accounts:loading" if destination == "accounts:portal" else destination)
        error = True
    return page(request, "login", error=error, expired="expired" in request.GET)


@require_http_methods(["GET", "POST"])
def activate_account(request, uidb64, token):
    try:
        user_id = force_str(urlsafe_base64_decode(uidb64))
        user = get_user_model().objects.select_related("senior").get(pk=user_id)
    except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
        user = None
    valid = bool(user and default_token_generator.check_token(user, token))
    form = SetPasswordForm(user, request.POST or None) if valid else None
    if request.method == "POST" and valid and form.is_valid():
        with transaction.atomic():
            locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
            if not default_token_generator.check_token(locked_user, token):
                return render(request, "accounts/activation.html", {"invalid": True}, status=400)
            form.user = locked_user
            form.save()
            senior = Senior.objects.select_for_update().get(user=locked_user)
            senior.must_change_password = False
            senior.save(update_fields=["must_change_password"])
            SeniorInvitation.objects.filter(senior=senior, activated_at__isnull=True).update(
                activated_at=timezone.now()
            )
            ChangeLog.objects.create(senior=senior, action="invitation_activated")
        login(request, locked_user, backend="accounts.backends.SeniorIDBackend")
        request.session["portal_language"] = senior.preferred_language
        request.session["senior_activity"] = timezone.now().timestamp()
        return redirect("accounts:onboarding")
    return render(request, "accounts/activation.html", {
        "form": form,
        "invalid": not valid,
        "lang": "en",
    }, status=400 if not valid else 200)


@require_http_methods(["GET", "POST"])
def password_setup(request):
    if not request.senior.must_change_password:
        return redirect(senior_setup_destination(request.senior))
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
                return redirect(senior_setup_destination(senior))
            if user.check_password(form.cleaned_data["new_password1"]):
                form.add_error("new_password1", "Gumamit ng ibang password. / Choose a different password.")
            else:
                form.user = user
                form.save()
                Senior.objects.filter(pk=senior.pk).update(must_change_password=False)
                ChangeLog.objects.create(senior=senior, action="first_time_password_changed")
                request.user = user
                update_session_auth_hash(request, user)
                senior.must_change_password = False
                return redirect(senior_setup_destination(senior))
    return page(request, "password", form=form)


@require_http_methods(["GET", "POST"])
def onboarding(request):
    if request.senior.onboarding_completed_at is not None:
        return redirect(senior_setup_destination(request.senior))

    error = ""
    address = request.POST.get("address_details", request.senior.address_details).strip()
    if request.method == "POST":
        photo = request.FILES.get("profile_picture")
        skip_photo = request.POST.get("skip_photo") == "1"
        if not address:
            error = "Kailangan ang tirahang address. / Residential address is required."
        elif len(address) > 500:
            error = "Masyadong mahaba ang address. / Address is too long."
        elif not photo and not request.senior.profile_picture and not skip_photo:
            error = "Magdagdag ng larawan o piliin ang Laktawan muna. / Add a photo or choose Skip photo."
        else:
            try:
                with transaction.atomic():
                    senior = Senior.objects.select_for_update().get(pk=request.senior.pk)
                    if senior.must_change_password:
                        return redirect("accounts:password")
                    senior.address_details = address
                    senior.save(update_fields=["address_details"])
                    if photo:
                        _save_profile_picture(senior, photo)
                    senior.onboarding_completed_at = timezone.now()
                    senior.save(update_fields=["onboarding_completed_at"])
                    ChangeLog.objects.create(
                        senior=senior,
                        action="profile_setup_completed",
                        details={"photo_added": bool(photo), "photo_skipped": bool(skip_photo and not photo)},
                    )
                request.senior = senior
                return redirect(senior_setup_destination(senior))
            except ValidationError as exc:
                error = " ".join(exc.messages)
    return page(request, "onboarding", error=error, address=address, suppress_chatbox=True)


@require_http_methods(["GET", "POST"])
def consent(request):
    if request.senior.onboarding_completed_at is None:
        return redirect("accounts:onboarding")
    if request.senior.consent_accepted_at:
        return redirect(senior_setup_destination(request.senior))
    if request.method == "POST":
        if request.senior.must_change_password:
            return redirect("accounts:password")
        if request.POST.get("consent_agreed") != "1":
            return page(request, "consent", consent_error=True)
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


@require_GET
def requirement_reference(request, post_id, reference_id):
    post = _published_post(post_id)
    reference = get_object_or_404(
        AnnouncementRequirementImage, pk=reference_id, announcement=post
    )
    source = (
        post.required_documents
        if reference.audience == "senior"
        else post.proxy_requirements
    )
    current_requirements = {line.strip() for line in source.splitlines() if line.strip()}
    if reference.requirement_text not in current_requirements:
        raise Http404
    extension = reference.image.name.rsplit(".", 1)[-1].lower()
    content_types = {
        "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
    }
    content_type = content_types.get(extension)
    if not content_type:
        raise Http404
    response = FileResponse(reference.image.open("rb"), content_type=content_type)
    response["Content-Disposition"] = f'inline; filename="requirement-reference-{reference.pk}.{extension}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_http_methods(["GET", "POST"])
def profile(request):
    error = ""
    saved = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action != "address":
            error = "Address lamang ang maaaring baguhin dito. / Only the address can be changed here."
        else:
            address = request.POST.get("address_details", "").strip()
            if len(address) > 500:
                error = "Masyadong mahaba ang address. / Address is too long."
            else:
                request.senior.address_details = address
                request.senior.save(update_fields=["address_details"])
                ChangeLog.objects.create(senior=request.senior, action="address_updated")
                saved = "Na-save ang address. / Address saved."
    return page(request, "profile", error=error, saved=saved,
                settings_destination="profile", recent_mobile=request.senior.contact_changes.filter(field_name="mobile").order_by("-requested_at").first())


@require_http_methods(["GET", "POST"])
def profile_picture(request):
    senior = request.senior
    if request.method == "GET":
        if not senior.profile_picture:
            raise Http404
        extension = senior.profile_picture.name.rsplit(".", 1)[-1].lower()
        content_type = "image/png" if extension == "png" else "image/jpeg"
        response = FileResponse(senior.profile_picture.open("rb"), content_type=content_type)
        response["Content-Disposition"] = 'inline; filename="profile-picture"'
        response["X-Content-Type-Options"] = "nosniff"
        return response

    try:
        with transaction.atomic():
            senior = Senior.objects.select_for_update().get(pk=senior.pk)
            _save_profile_picture(senior, request.FILES.get("profile_picture"))
            ChangeLog.objects.create(senior=senior, action="profile_picture_updated")
        request.session["profile_picture_notice"] = "Na-update ang larawan. / Profile picture updated."
    except ValidationError as exc:
        request.session["profile_picture_notice"] = " ".join(exc.messages)
    destination = request.POST.get("destination", "profile")
    if destination not in {"portal", "profile"}:
        destination = "profile"
    return redirect(f"accounts:{destination}")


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
        if getattr(request, "senior", None) and request.senior.preferred_language != value:
            request.senior.preferred_language = value
            request.senior.save(update_fields=["preferred_language"])
    # Named destinations only: never redirect to an arbitrary submitted URL.
    destination = request.POST.get("destination", "login")
    if destination not in {"login", "password", "onboarding", "consent", "portal", "profile", "announcements", "documents", "help"}:
        destination = "login"
    return redirect(f"accounts:{destination}")


@require_POST
def sign_out(request):
    language = request.session.get("portal_language", "en")
    reset_chatbot_session(request.session)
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
