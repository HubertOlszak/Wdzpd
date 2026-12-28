from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

from core.views import HealthView

# Każdy moduł ma własny urls.py; tu tylko dopisujemy go do listy.
api_v1 = [
    path("", include("accounts.urls")),
    path("", include("dictionaries.urls")),
    path("", include("organizations.urls")),
    path("", include("events.urls")),
    path("", include("signups.urls")),
    path("", include("recommendations.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health", HealthView.as_view(), name="health"),
    path("api/v1/", include(api_v1)),
    path(
        "api/schema/",
        SpectacularAPIView.as_view(permission_classes=[AllowAny]),
        name="schema",
    ),
    path(
        "docs",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny]),
        name="docs",
    ),
]

# Tylko loga i tylko przy DEBUG; na serwerze pliki wystawi reverse proxy. Reszta MEDIA_ROOT
# (np. PDF-y potwierdzeń) nie jest publiczna.
urlpatterns += static(
    f"{settings.MEDIA_URL}organizations/logos/",
    document_root=settings.MEDIA_ROOT / "organizations" / "logos",
)
