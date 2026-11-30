from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("search/", views.search, name="search"),
    path("product/<int:pk>/", views.product_detail, name="product_detail"),
    path("signup/", views.signup, name="signup"),
    path("preferences/", views.preferences, name="preferences"),
]
