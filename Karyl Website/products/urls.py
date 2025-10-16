from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TechnologyViewSet, directory

router = DefaultRouter()
router.register(r'technologies', TechnologyViewSet, basename='technology')

urlpatterns = [
    path('api/', include(router.urls)),
    path('', directory, name='products_directory'),
]


