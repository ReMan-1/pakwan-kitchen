"""Kitchen dashboard URLs — mounted at /kitchen/."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.kitchen_queue, name="kitchen_queue"),
    path("queue/data/", views.kitchen_queue_data, name="kitchen_queue_data"),
    path("orders/<int:pk>/action/", views.kitchen_order_action, name="kitchen_order_action"),
    path("orders/<int:pk>/assign/", views.kitchen_order_assign, name="kitchen_order_assign"),
    path("inventory/", views.kitchen_inventory, name="kitchen_inventory"),
    path("delivery-map/", views.kitchen_delivery_map, name="kitchen_delivery_map"),
]
