"""Rider dashboard URLs — mounted at /delivery/."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.rider_home, name="rider_home"),
    path("runs/<int:pk>/action/", views.rider_action, name="rider_action"),
    path("position/", views.rider_position, name="rider_position"),
]
