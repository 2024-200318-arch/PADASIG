from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import redirect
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
        context.update(announcement_insights(
            posts, self.request.GET.get("insight"),
            seniors=user.has_perm("accounts.view_senior"),
            reads=user.has_perm("announcements.view_announcementread"),
            inclusions=can_view_inclusions,
        ))
        search = self.request.GET.get("q", "")[:200].strip()
        sort = self.request.GET.get("sort", "newest")
        ordering = {"newest": ("-publish_date", "-pk"), "oldest": ("publish_date", "pk"), "title": ("title", "-pk")}
        if sort not in ordering:
            sort = "newest"
        rows = posts.select_related("benefit")
        if can_view_inclusions:
            rows = rows.annotate(beneficiary_count=Count("inclusion_records"))
        if search:
            rows = rows.filter(Q(title__icontains=search) | Q(benefit__name__icontains=search) | Q(body__icontains=search))
        page_obj = Paginator(rows.order_by(*ordering[sort]), 10).get_page(
            self.request.GET.get("page")
        )
        for post in page_obj:
            post.removal_version = post.updated_at.isoformat()
        context.update({
            "page_obj": page_obj,
            "search": search, "sort": sort, "can_view_posts": can_view_posts,
            "can_view_inclusions": can_view_inclusions,
            "role_names": "Administrator" if user.is_superuser else ", ".join(user.groups.filter(name__in=ROLES).values_list("name", flat=True)),
        })
        return context
