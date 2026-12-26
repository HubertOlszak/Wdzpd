from dj_rest_auth.views import LogoutView
from django.urls import include, path, re_path
from rest_framework.routers import SimpleRouter
from rest_framework.throttling import ScopedRateThrottle

from .admin_views import AdminUserViewSet
from .views import (
    GoogleLoginView,
    PasswordChangeView,
    UserDeleteView,
    UserExportView,
    UserView,
)

router = SimpleRouter()
router.register("users", AdminUserViewSet)

# Logowanie, wylogowanie, tokeny, reset i zmiana hasła, dane użytkownika.
# Rejestracja z aktywacją kluczem z e-maila. Logowanie i rejestracja kontem Google.
urlpatterns = [
    # Przed adresami biblioteki, bo zastępują jej widoki; ukośnik na końcu jest tam opcjonalny.
    # Wylogowanie liczy się według konta, żeby nie zabierało prób logowania z tego samego adresu.
    re_path(
        r"^auth/logout/?$",
        LogoutView.as_view(throttle_classes=[ScopedRateThrottle]),
        name="rest_logout",
    ),
    re_path(r"^auth/user/?$", UserView.as_view(), name="rest_user_details"),
    re_path(r"^auth/password/change/?$", PasswordChangeView.as_view(), name="rest_password_change"),
    path("auth/user/export/", UserExportView.as_view(), name="user_export"),
    path("auth/user/delete/", UserDeleteView.as_view(), name="user_delete"),
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    path("auth/google/", GoogleLoginView.as_view(), name="google_login"),
    # Konta w panelu administratora.
    *router.urls,
]
