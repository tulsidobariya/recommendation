from django.contrib import admin
from .models import Customer, Product, ProductView, SearchHistory, UserPreference, UserProfile

for m in (Product, Customer, UserPreference, UserProfile, SearchHistory, ProductView):
    admin.site.register(m)
