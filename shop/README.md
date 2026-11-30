# ShopSmart – Django store with ML recommendations

An Amazon-style store: users search, every search/product view is saved in the database,
and `recom_model.pkl` (RandomForestRegressor) ranks products for that specific user.

## Run it
```bash
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations store
python manage.py migrate
python manage.py seed_products          # demo data   (or: --csv your_products.csv)
python manage.py createsuperuser        # optional, for /admin
python manage.py runserver
```
Open http://127.0.0.1:8000 → create an account → search "headphones" → see recommendations change.

## How it works
1. `views.search` finds products and calls `recommender.record_search()` → saved in `SearchHistory`
   (query + dominant category/subcategory/brand + average price of the results).
2. Opening a product saves a `ProductView` (counts 2x a search).
3. `recommender.build_profile()` turns that history + the user's age/budget into a profile.
4. For each product the 9 model features are built **for that user**:
   `Price, Product_Rating, sentiment_score, cat_match, subcat_match, brand_match, in_budget, price_gap, age`.
5. The model scores them; the score is blended with the user's interest affinity
   (`PERSONALIZATION_WEIGHT` in settings.py, 0 = model only, 1 = history only).

## Things to check against your training notebook
The pickle holds only the model and feature names, so these definitions are my best guess.
Edit `product_features()` in `store/recommender.py` if your notebook differs:
- `cat_match / subcat_match / brand_match`: 1 if the product is in the user's top-2 of that kind
- `in_budget`: price <= user budget (or 1.25x their average interest price)
- `price_gap`: absolute difference between price and the user's average interest price
- Keep products in the training range (Price ~400-5000, rating ~2.2-4.7, sentiment ~0-0.9).
- The model uses scikit-learn 1.6.1 – keep that version.
- Feature importance: rating 41%, price 25%, sentiment 16%, age 13%; the three match features
  are under 1% together, which is why the blend with user history is needed.
