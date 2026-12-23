from rest_framework.routers import SimpleRouter

from .views import SignupViewSet

router = SimpleRouter()
router.register("signups", SignupViewSet)

urlpatterns = router.urls
