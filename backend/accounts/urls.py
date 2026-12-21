from django.urls import include, path

from .views import GoogleLoginView

# Logowanie, wylogowanie, tokeny, reset i zmiana hasła, dane użytkownika.
# Rejestracja z aktywacją kluczem z e-maila. Logowanie i rejestracja kontem Google.
urlpatterns = [
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    path("auth/google/", GoogleLoginView.as_view(), name="google_login"),
]
