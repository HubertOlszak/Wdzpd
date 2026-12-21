from django.urls import include, path

# Logowanie, wylogowanie, tokeny, reset i zmiana hasła, dane użytkownika.
# Rejestracja z aktywacją kluczem z e-maila.
urlpatterns = [
    path("auth/", include("dj_rest_auth.urls")),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
]
