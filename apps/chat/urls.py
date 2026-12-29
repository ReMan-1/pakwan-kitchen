from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("start/", views.start_view, name="start"),
    path("message/", views.message_view, name="message"),
]
