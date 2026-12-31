from django.urls import path
from django.views.generic.base import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenRefreshView

from . import api_views, auth_views, community_views, views

web_urlpatterns = [
    path("", views.index, name="index"),
    path("ingredients/", views.ingredients_page, name="ingredients"),
    path("result/<int:pk>/", views.result_detail, name="result_detail"),
    path(
        "login/",
        TemplateView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path(
        "register/",
        TemplateView.as_view(template_name="registration/register.html"),
        name="register",
    ),
    path(
        "profile/",
        TemplateView.as_view(template_name="core/profile.html"),
        name="profile",
    ),
]

api_urlpatterns = [
    path("api/health/", api_views.api_health, name="api_health"),
    path("api/ingredients/", api_views.api_ingredients, name="api_ingredients"),
    path("api/analyze/text/", api_views.api_analyze_text, name="api_analyze_text"),
    path(
        "api/analyze/barcode/",
        api_views.api_analyze_barcode,
        name="api_analyze_barcode",
    ),
    path("api/analyze/image/", api_views.api_analyze_image, name="api_analyze_image"),
    path("api/results/", api_views.api_results, name="api_results"),
    path(
        "api/results/<int:pk>/",
        api_views.api_result_detail,
        name="api_result_detail",
    ),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/auth/register/", auth_views.register, name="api_register"),
    path("api/auth/login/", auth_views.login, name="api_login"),
    path(
        "api/auth/token/refresh/",
        TokenRefreshView.as_view(),
        name="api_token_refresh",
    ),
    path("api/auth/profile/", auth_views.profile, name="api_profile"),
    path(
        "api/auth/profile/update/",
        auth_views.update_profile,
        name="api_update_profile",
    ),
    path(
        "api/community/report/",
        community_views.submit_report,
        name="community_report",
    ),
    path(
        "api/community/score/<str:barcode>/",
        community_views.get_score,
        name="community_score",
    ),
    path(
        "api/community/my-vote/<str:barcode>/",
        community_views.my_vote,
        name="community_my_vote",
    ),
]

urlpatterns = web_urlpatterns + api_urlpatterns
