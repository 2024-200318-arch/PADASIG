from django.urls import path
from . import views
from .chatbot.views import chatbot

app_name = "accounts"
urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.sign_in, name="login"),
    path("activate/<uidb64>/<str:token>/", views.activate_account, name="activate"),
    path("login/loading/", views.loading, name="loading"),
    path("setup/password/", views.password_setup, name="password"),
    path("setup/profile/", views.onboarding, name="onboarding"),
    path("setup/privacy/", views.consent, name="consent"),
    path("portal/", views.portal, name="portal"),
    path("portal/announcements/", views.announcements, name="announcements"),
    path("portal/documents/", views.documents, name="documents"),
    path("portal/announcements/<int:post_id>/viewed/", views.announcement_viewed, name="announcement_viewed"),
    path("portal/announcements/<int:post_id>/photo/", views.announcement_photo, name="announcement_photo"),
    path("portal/announcements/<int:post_id>/list/", views.announcement_list, name="announcement_list"),
    path("portal/announcements/<int:post_id>/requirements/<int:reference_id>/image/", views.requirement_reference, name="requirement_reference"),
    path("portal/profile/", views.profile, name="profile"),
    path("portal/profile/photo/", views.profile_picture, name="profile_picture"),
    path("portal/text-size/", views.text_size, name="text_size"),
    path("portal/chatbot/", chatbot, name="chatbot"),
    path("help/password/", views.password_help, name="help"),
    path("language/", views.language, name="language"),
    path("logout/", views.sign_out, name="logout"),
    path("session/status/", views.session_status, name="session_status"),
    path("session/touch/", views.session_touch, name="session_touch"),
]
