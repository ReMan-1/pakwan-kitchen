from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("menu/", views.menu_view, name="menu"),
    path("menu/category/<slug:slug>/", views.category_products_view, name="category"),
    path("brands/", views.brands_view, name="brands"),
    path("brands/<slug:slug>/", views.brand_detail_view, name="brand_detail"),
    path("products/<int:pk>/", views.product_detail_view, name="product_detail"),
    path("search/", views.search_view, name="search"),
    path("search/suggestions/", views.search_suggestions_view, name="search_suggestions"),
    path("price-comparison/", views.price_comparison_view, name="price_comparison"),
    path("offers/", views.offers_view, name="offers"),
    path("contact/", views.contact_view, name="contact"),
]
