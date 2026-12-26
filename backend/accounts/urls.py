from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .admin_views import AdminUserViewSet
from .views import GoogleLoginView

router = SimpleRouter()
router.register("users", AdminUserViewSet)

# Logowanie, wylogowanie, tokeny, reset i zmiana hasła, dane użytkownika.
# Rejestracja z aktywacją kluczem z e-maila. Logowanie i rejestracja kontem Google.
urlpatterns = [
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    path("auth/google/", GoogleLoginView.as_view(), name="google_login"),
    # Konta w panelu administratora.
    *router.urls,
]
