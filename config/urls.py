"""Root URL configuration for PAKWAN."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.defaults import page_not_found, permission_denied, server_error

handler403 = permission_denied
handler404 = page_not_found
handler500 = server_error

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.catalog.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("", include("apps.orders.urls")),
    path("kitchen/", include("apps.dashboard.urls")),
    path("delivery/", include("apps.dashboard.rider_urls")),
    path("manage/", include("apps.dashboard.admin_urls")),
    path("api/", include("apps.api.urls")),
    path("chat/", include("apps.chat.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
