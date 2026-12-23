from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import EventSignupsView, SignupViewSet

router = SimpleRouter()
router.register("signups", SignupViewSet)

urlpatterns = [
    path("events/<int:event_id>/signups/", EventSignupsView.as_view()),
    *router.urls,
]
