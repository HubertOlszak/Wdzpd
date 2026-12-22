from rest_framework.routers import SimpleRouter

from .views import CategoryViewSet, SkillViewSet

router = SimpleRouter()
router.register("skills", SkillViewSet)
router.register("categories", CategoryViewSet)

urlpatterns = router.urls
