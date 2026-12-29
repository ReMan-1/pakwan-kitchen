from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    # cart
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/", views.cart_add_view, name="cart_add"),
    path("cart/update/", views.cart_update_view, name="cart_update"),
    path("cart/remove/", views.cart_remove_view, name="cart_remove"),
    path("cart/clear/", views.cart_clear_view, name="cart_clear"),
    path("cart/promo/", views.promo_apply_view, name="promo_apply"),
    path("cart/promo/clear/", views.promo_clear_view, name="promo_clear"),
    # checkout
    path("checkout/", views.checkout_view, name="checkout"),
    path("checkout/success/<str:number>/", views.checkout_success_view, name="checkout_success"),
    path("slots/", views.slots_json_view, name="slots_json"),
    # my orders / tracking
    path("orders/", views.my_orders_view, name="my_orders"),
    path("orders/<str:number>/", views.order_tracking_view, name="tracking"),
    path("orders/<str:number>/again/", views.order_again_view, name="order_again"),
    path("orders/<str:number>/cancel/", views.cancel_order_view, name="cancel_order"),
    path("orders/<str:number>/status/", views.order_status_json_view, name="status_json"),
    path("orders/<str:number>/review/<int:item_pk>/", views.review_submit_view, name="review_submit"),
    path("orders/<str:number>/receipt/", views.print_receipt_view, name="print_receipt"),
    # wishlist
    path("wishlist/", views.wishlist_list_view, name="wishlist"),
    path("wishlist/add/<int:pk>/", views.wishlist_add_view, name="wishlist_add"),
    path("wishlist/remove/<int:pk>/", views.wishlist_remove_view, name="wishlist_remove"),
    path("wishlist/add-quick/", views.wishlist_add_quick_view, name="wishlist_add_quick"),
    # payments — eSewa v2
    path("orders/payments/esewa/initiate/<str:number>/", views.esewa_initiate_view, name="esewa_initiate"),
    path("orders/payments/esewa/verify/", views.esewa_verify_view, name="esewa_verify"),
    # payments — Khalti
    path("orders/payments/khalti/initiate/<str:number>/", views.khalti_initiate_view, name="khalti_initiate"),
    path("orders/payments/khalti/return/", views.khalti_return_view, name="khalti_return"),
    path("payments/failed/<str:number>/", views.payment_failed_view, name="payment_failed"),
    # Demo payment gateway
path("payments/demo/<str:number>/", views.demo_payment_view, name="demo_payment"),
path("payments/demo/<str:number>/confirm/", views.demo_payment_confirm_view, name="demo_payment_confirm"),
]
