from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import RedirectView, TemplateView
from announcements.models import Announcement
from announcements.reporting import announcement_insights
from .access import OSCAMemberRequiredMixin, ROLES, can_access_portal
from .forms import OSCAAuthenticationForm


@method_decorator(never_cache, name="dispatch")
class StaffLoginView(LoginView):
    template_name = "osca/login.html"
    authentication_form = OSCAAuthenticationForm

    def get_default_redirect_url(self):
        return reverse_lazy("osca:announcements")

    def get_success_url(self):
        # Staff sign-in always lands in its own workspace, never on a senior route.
        return self.get_default_redirect_url()

    def get(self, request, *args, **kwargs):
        if can_access_portal(request.user):
            return redirect("osca:announcements")
        return super().get(request, *args, **kwargs)

    def form_valid(self, form):
        # The first authenticated destination consumes this one-use flag.
        self.request.session["osca_login_loading_pending"] = True
        return super().form_valid(form)


class StaffLogoutView(OSCAMemberRequiredMixin, LogoutView):
    next_page = reverse_lazy("osca:login")


@method_decorator(never_cache, name="dispatch")
class StaffPasswordView(OSCAMemberRequiredMixin, PasswordChangeView):
    template_name = "osca/password.html"
    success_url = reverse_lazy("osca:password_done")

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.user.must_change_staff_password = False
        self.request.user.save(update_fields=['must_change_staff_password'])
        from accounts.administration import audit
        audit(self.request.user, self.request.user, 'password_changed')
        return response


@method_decorator(never_cache, name="dispatch")
class StaffPasswordDoneView(OSCAMemberRequiredMixin, TemplateView):
    template_name = "osca/password_done.html"


class PortalRootView(OSCAMemberRequiredMixin, RedirectView):
    """Keep legacy OSCA bookmarks working without retaining a duplicate page."""
    pattern_name = "osca:announcements"
    permanent = False


@method_decorator(never_cache, name="dispatch")
class DashboardView(OSCAMemberRequiredMixin, TemplateView):
    template_name = "osca/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        can_view_posts = user.has_perm("announcements.view_announcement")
        can_view_inclusions = user.has_perm("announcements.view_inclusionrecord")
        posts = (
            Announcement.objects.filter(removed_at__isnull=True)
            if can_view_posts else Announcement.objects.none()
        )
        insight_context = announcement_insights(
            posts, self.request.GET.get("insight"),
            seniors=user.has_perm("accounts.view_senior"),
            reads=user.has_perm("announcements.view_announcementread"),
            inclusions=can_view_inclusions,
        )
        context.update(insight_context)
        search = self.request.GET.get("q", "")[:200].strip()
        sort = self.request.GET.get("sort", "newest")
        status = self.request.GET.get("status", "all")
        valid_statuses = {
            "all", Announcement.WorkflowState.PUBLISHED,
            Announcement.WorkflowState.DRAFT, Announcement.WorkflowState.ARCHIVED,
        }
        if status not in valid_statuses:
            status = "all"
        ordering = {"newest": ("-publish_date", "-pk"), "oldest": ("publish_date", "pk"), "title": ("title", "-pk")}
        if sort not in ordering:
            sort = "newest"
        status_counts = {
            state: total for state, total in posts.values_list("workflow_state")
            .annotate(total=Count("pk"))
        }
        rows = posts.select_related("benefit")
        if can_view_inclusions:
            rows = rows.annotate(beneficiary_count=Count("inclusion_records"))
        if search:
            rows = rows.filter(Q(title__icontains=search) | Q(benefit__name__icontains=search) | Q(body__icontains=search))
        if status != "all":
            rows = rows.filter(workflow_state=status)
        page_obj = Paginator(rows.order_by(*ordering[sort]), 10).get_page(
            self.request.GET.get("page")
        )
        for post in page_obj:
            post.removal_version = post.updated_at.isoformat()
        context.update({
            "page_obj": page_obj,
            "search": search, "sort": sort, "status_filter": status,
            "published_count": status_counts.get(Announcement.WorkflowState.PUBLISHED, 0),
            "draft_count": status_counts.get(Announcement.WorkflowState.DRAFT, 0),
            "archived_count": status_counts.get(Announcement.WorkflowState.ARCHIVED, 0),
            "can_view_posts": can_view_posts,
            "can_view_inclusions": can_view_inclusions,
            "role_names": "Administrator" if user.is_superuser else ", ".join(user.groups.filter(name__in=ROLES).values_list("name", flat=True)),
        })
        return context


@method_decorator(never_cache, name="dispatch")
class AnnouncementInsightsView(OSCAMemberRequiredMixin, TemplateView):
    """Return the selected announcement's Insights fragment for progressive enhancement."""

    def get(self, request, *args, **kwargs):
        user = request.user
        if not user.has_perm("announcements.view_announcement"):
            return JsonResponse(
                {"error": "You do not have permission to view announcement insights."},
                status=403,
            )
        posts = Announcement.objects.filter(removed_at__isnull=True)
        context = announcement_insights(
            posts,
            request.GET.get("insight"),
            seniors=user.has_perm("accounts.view_senior"),
            reads=user.has_perm("announcements.view_announcementread"),
            inclusions=user.has_perm("announcements.view_inclusionrecord"),
        )
        selected = context["selected_post"]
        return JsonResponse({
            "html": render_to_string(
                "osca/components/insight_content.html",
                context,
                request=request,
            ),
            "selected_id": selected.pk if selected else None,
            "selected_label": (
                f"{selected.title} · {selected.get_workflow_state_display()}"
                if selected else "Latest published announcement"
            ),
        })
