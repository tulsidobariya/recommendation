"""
Recommendation engine built around recom_model.pkl
(RandomForestRegressor, features: Price, Product_Rating, sentiment_score,
cat_match, subcat_match, brand_match, in_budget, price_gap, age).

For every candidate product we build those 9 features *relative to the current user*
(from their search + view history), let the model score it, then blend that score with a
direct "affinity" score from the user's history so that personal interests matter.
"""
from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd

SEARCH_WEIGHT = 1   # one search counts as 1 interest point
VIEW_WEIGHT = 2     # opening a product page counts as 2
FAV_WEIGHT = 3      # favourites chosen at signup count as 3
TOP_N_MATCH = 2     # a product "matches" if its category/subcat/brand is in the user's top-N


# --------------------------------------------------------------------------- model
@lru_cache(maxsize=1)
def load_bundle():
    """Load the model once per process. Only load pickles you trust."""
    import joblib
    from django.conf import settings
    bundle = joblib.load(settings.RECOM_MODEL_PATH)
    return bundle["model"], list(bundle["features"])


# ------------------------------------------------------------ pure logic (no Django)
def _top_keys(counter, n=TOP_N_MATCH):
    return {k for k, _ in counter.most_common(n) if k}


def _share(counter, key):
    """0..1 : how strong this key is compared with the user's strongest interest."""
    if not counter or not key:
        return 0.0
    top = counter.most_common(1)[0][1]
    return counter.get(key, 0) / top if top else 0.0


def make_profile(cats, subcats, brands, prices, age, budget, default_price):
    avg_price = float(np.mean(prices)) if prices else float(default_price)
    if budget is None:
        budget = avg_price * 1.25 if prices else float("inf")
    return {
        "cats": cats, "subcats": subcats, "brands": brands,
        "top_cats": _top_keys(cats), "top_subcats": _top_keys(subcats), "top_brands": _top_keys(brands),
        "avg_price": avg_price, "budget": float(budget), "age": age,
    }


def product_features(p, profile):
    price = float(p["price"])
    return {
        "Price": price,
        "Product_Rating": float(p["rating"]),
        "sentiment_score": float(p["sentiment_score"]),
        "cat_match": int(p["category"] in profile["top_cats"]),
        "subcat_match": int(p["subcategory"] in profile["top_subcats"]),
        "brand_match": int(p["brand"] in profile["top_brands"]),
        "in_budget": int(price <= profile["budget"]),
        "price_gap": abs(price - profile["avg_price"]),
        "age": profile["age"],
    }


def affinity(p, profile):
    return (0.5 * _share(profile["cats"], p["category"])
            + 0.3 * _share(profile["subcats"], p["subcategory"])
            + 0.2 * _share(profile["brands"], p["brand"]))


def rank(products, profile, model, feature_names, weight, limit):
    if not products:
        return []
    frame = pd.DataFrame([product_features(p, profile) for p in products])[feature_names]
    pred = model.predict(frame)
    lo, hi = float(pred.min()), float(pred.max())
    norm = (pred - lo) / (hi - lo) if hi > lo else np.full_like(pred, 0.5)
    aff = np.array([affinity(p, profile) for p in products])
    final = (1 - weight) * norm + weight * aff
    out = []
    for i in np.argsort(-final)[:limit]:
        item = dict(products[i])
        item["score"] = int(round(final[i] * 100))
        item["model_score"] = round(float(pred[i]), 3)
        out.append(item)
    return out


# ------------------------------------------------------------------- Django glue
def build_profile(user):
    from django.db.models import Avg
    from .models import Product, ProductView, SearchHistory, get_link

    default_price = Product.objects.aggregate(a=Avg("price"))["a"] or 0
    if user is None or not user.is_authenticated:
        return make_profile(Counter(), Counter(), Counter(), [], 30, None, default_price)

    link = get_link(user)
    customer, pref = link.customer, link.preference
    age = customer.age if customer and customer.age else 30
    cats, subcats, brands, prices = Counter(), Counter(), Counter(), []
    fav_cats, fav_subs, fav_brands = set(), set(), set()
    budget = None

    if pref:
        # what the user told us at signup (table user_preference)
        fav_cats, fav_subs, fav_brands = set(pref.categories), set(pref.subcategories), set(pref.brands)
        for c in fav_cats:
            cats[c] += FAV_WEIGHT
        for c in fav_subs:
            subcats[c] += FAV_WEIGHT
        for b in fav_brands:
            brands[b] += FAV_WEIGHT
        if pref.min_price is not None and pref.max_price:
            prices.append((float(pref.min_price) + float(pref.max_price)) / 2)
        if pref.max_price:
            budget = float(pref.max_price)

    if pref is None or pref.use_history:
        for srch in SearchHistory.objects.filter(user=user)[:50]:
            cats[srch.category] += SEARCH_WEIGHT
            subcats[srch.subcategory] += SEARCH_WEIGHT
            brands[srch.brand] += SEARCH_WEIGHT
            if srch.avg_price:
                prices.append(srch.avg_price)
        for v in ProductView.objects.filter(user=user).select_related("product")[:50]:
            pr = v.product
            cats[pr.category] += VIEW_WEIGHT
            subcats[pr.subcategory] += VIEW_WEIGHT
            brands[pr.brand] += VIEW_WEIGHT
            prices.append(float(pr.price))

    for counter in (cats, subcats, brands):
        counter.pop("", None)

    profile = make_profile(cats, subcats, brands, prices, age, budget, default_price)
    # every favourite counts as a "match", not only the top-2
    profile["top_cats"] |= fav_cats
    profile["top_subcats"] |= fav_subs
    profile["top_brands"] |= fav_brands
    return profile


def recommend_for_user(user, limit=8, exclude_ids=()):
    from django.conf import settings
    from .models import Product

    model, feature_names = load_bundle()
    profile = build_profile(user)
    candidates = list(
        Product.objects.exclude(pk__in=list(exclude_ids))
        .values("id", "name", "category", "subcategory", "brand", "price", "rating", "sentiment_score")
    )
    has_history = bool(profile["cats"])
    weight = settings.PERSONALIZATION_WEIGHT if has_history else 0.0
    return rank(candidates, profile, model, feature_names, weight, limit), has_history


def record_search(user, query, results):
    """Save a search (and what it was about) to the database."""
    from .models import SearchHistory
    rows = list(results[:20])
    if rows:
        top = lambda f: Counter(getattr(r, f) for r in rows).most_common(1)[0][0]
        SearchHistory.objects.create(
            user=user, query=query[:255],
            category=top("category"), subcategory=top("subcategory"), brand=top("brand"),
            avg_price=float(np.mean([float(r.price) for r in rows])),
        )
    else:
        SearchHistory.objects.create(user=user, query=query[:255])
