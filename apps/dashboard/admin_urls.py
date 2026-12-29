"""Management console URLs — mounted at /manage/."""
from django.urls import path

from . import views

urlpatterns = [
    path("", views.manage_overview, name="manage_overview"),
    # orders
    path("orders/", views.manage_orders, name="manage_orders"),
    path("orders/<int:pk>/", views.manage_order_detail, name="manage_order_detail"),
    path("orders/<int:pk>/transition/", views.manage_order_transition, name="manage_order_transition"),
    # dispatch
    path("dispatch/", views.dispatch_board, name="dispatch_board"),
    path("dispatch/positions/", views.dispatch_positions, name="dispatch_positions"),
    path("dispatch/orders/<int:pk>/assign/", views.dispatch_assign, name="dispatch_assign"),
    # brands
    path("brands/", views.manage_brands, name="manage_brands"),
    path("brands/new/", views.manage_brand_create, name="manage_brand_create"),
    path("brands/<int:pk>/edit/", views.manage_brand_edit, name="manage_brand_edit"),
    path("brands/<int:pk>/toggle/", views.manage_brand_toggle, name="manage_brand_toggle"),
    # products
    path("products/", views.manage_products, name="manage_products"),
    path("products/new/", views.manage_product_create, name="manage_product_create"),
    path("products/<int:pk>/edit/", views.manage_product_edit, name="manage_product_edit"),
    path("products/<int:pk>/toggle/", views.manage_product_toggle, name="manage_product_toggle"),
    # promotions
    path("promotions/", views.manage_promotions, name="manage_promotions"),
    path("promotions/new/", views.manage_promotion_create, name="manage_promotion_create"),
    path("promotions/<int:pk>/edit/", views.manage_promotion_edit, name="manage_promotion_edit"),
    path("promotions/<int:pk>/toggle/", views.manage_promotion_toggle, name="manage_promotion_toggle"),
    # inventory
    path("inventory/", views.manage_inventory, name="manage_inventory"),
    # delivery slots
    path("slots/", views.manage_slots, name="manage_slots"),
    path("slots/<int:pk>/toggle/", views.manage_slot_toggle, name="manage_slot_toggle"),
    # customers & staff
    path("customers/", views.manage_customers, name="manage_customers"),
    path("staff/", views.manage_staff, name="manage_staff"),
    path("staff/<int:pk>/role/", views.manage_staff_role, name="manage_staff_role"),
    path("staff/<int:pk>/toggle/", views.manage_staff_toggle, name="manage_staff_toggle"),
    # reviews & messages
    path("reviews/", views.manage_reviews, name="manage_reviews"),
    path("reviews/<int:pk>/toggle/", views.manage_review_toggle, name="manage_review_toggle"),
    path("reviews/<int:pk>/delete/", views.manage_review_delete, name="manage_review_delete"),
    path("messages/", views.manage_messages, name="manage_messages"),
    path("messages/<int:pk>/toggle/", views.manage_message_toggle, name="manage_message_toggle"),
    # reporting
    path("report/", views.manage_report, name="manage_report"),
    path("report/csv/", views.manage_report_csv, name="manage_report_csv"),
]
