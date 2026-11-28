from django.contrib.admin import AdminSite


class PadasigAdminSite(AdminSite):
    """Expose only the approved OSCA navigation without unregistering models."""

    def has_permission(self, request):
        from accounts.administration import is_administrator
        return is_administrator(request.user) and not request.user.must_change_staff_password

    navigation = (
        ("announcements", ("Announcement", "InclusionRecord", "AnnouncementRead")),
        ("accounts", ("Senior", "ChangeLog")),
    )

    def get_app_list(self, request, app_label=None):
        app_dict = self._build_app_dict(request, app_label)
        visible_apps = []

        for configured_label, model_order in self.navigation:
            app = app_dict.get(configured_label)
            if app is None:
                continue

            for model in app["models"]:
                if model["object_name"] == "ChangeLog":
                    model["name"] = "Activity Logs"
            models_by_name = {
                model["object_name"]: model for model in app["models"]
            }
            app["models"] = [
                models_by_name[model_name]
                for model_name in model_order
                if model_name in models_by_name
            ]
            if app["models"]:
                visible_apps.append(app)

        return visible_apps
