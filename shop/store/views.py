from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import PreferenceForm, SignupForm
from .models import Product, ProductView, SearchHistory, UserPreference, get_link
from .recommender import recommend_for_user, record_search


def home(request):
    pref = None
    if request.user.is_authenticated:
        link = get_link(request.user)
        if not link.has_preferences:             # onboarding not finished yet
            return redirect("preferences")
        pref = link.preference
    recs, personalized = recommend_for_user(request.user, limit=8)    
    recent = []
    if request.user.is_authenticated:
        recent = list(SearchHistory.objects.filter(user=request.user).values_list("query", flat=True)[:5])
    return render(request, "store/home.html", {
        "recs": recs, "personalized": personalized, "recent": recent, "pref": pref,
    })


def search(request):
    q = request.GET.get("q", "").strip()
    results = Product.objects.none()
    if q:
        results = Product.objects.all()
        for term in q.split():  # every word must match somewhere
            results = results.filter(
                Q(name__icontains=term) | Q(category__icontains=term)
                | Q(subcategory__icontains=term) | Q(brand__icontains=term)
            )
        results = results.order_by("-rating")
        if request.user.is_authenticated:
            record_search(request.user, q, results)   # <- stored in DB, used for recommendations
    recs, personalized = recommend_for_user(request.user, limit=8, exclude_ids=[p.pk for p in results[:50]])
    return render(request, "store/search.html", {
        "q": q, "results": results[:50], "recs": recs, "personalized": personalized,
    })


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.user.is_authenticated:
        ProductView.objects.create(user=request.user, product=product)
    recs, personalized = recommend_for_user(request.user, limit=4, exclude_ids=[product.pk])
    return render(request, "store/product_detail.html", {"product": product, "recs": recs})


def signup(request):
    """Step 1: creates the login AND a row in your `user` table."""
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        get_link(user, age=form.cleaned_data["age",""], language=form.cleaned_data.get("language", ""),
                 location=form.cleaned_data.get("location", ""))
        login(request, user)
        return redirect("preferences")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def preferences(request):
    """Step 2: saves into your `user_preference` table."""
    link = get_link(request.user)
    pref = link.preference
    initial = {}
    if pref:
        initial = {
            "fav_category": pref.categories, "fav_subcategory": pref.subcategories, "fav_brand": pref.brands,
            "min_price": pref.min_price, "max_price": pref.max_price,
            "use_history": pref.use_history, "use_location": pref.use_location,
        }
    form = PreferenceForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        pref = pref or UserPreference(user_id=link.customer_id)
        pref.fav_category = ",".join(d["fav_category"])
        pref.fav_subcategory = ",".join(d["fav_subcategory"])
        pref.fav_brand = ",".join(d["fav_brand"])
        pref.min_price, pref.max_price = d["min_price"], d["max_price"]
        pref.use_history, pref.use_location = d["use_history"], d["use_location"]
        pref.save()
        messages.success(request, "Thanks! Your recommendations are ready.")
        return redirect("home")
    combos = list(Product.objects.values("category", "subcategory", "brand").distinct())
    return render(request, "store/preferences.html", {"form": form, "catalog": {"combos": combos}})
