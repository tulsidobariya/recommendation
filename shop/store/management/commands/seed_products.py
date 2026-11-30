import csv
import random

from django.core.management.base import BaseCommand

from django.db.models import Max

from store.models import Product

# Prices/ratings/sentiment are kept inside the range recom_model.pkl was trained on
# (Price ~400-5000, Product_Rating ~2.2-4.7, sentiment_score ~0-0.9).
CATALOG = {
    "Electronics": {
        "Headphones": (["boAt", "JBL", "Sony", "Noise"], 500, 4900),
        "Smartwatches": (["Noise", "Fire-Boltt", "boAt", "Amazfit"], 1500, 5000),
        "Power Banks": (["Mi", "Ambrane", "Anker"], 600, 3000),
    },
    "Fashion": {
        "Shoes": (["Nike", "Adidas", "Puma", "Bata"], 800, 4900),
        "T-Shirts": (["Levis", "H&M", "Roadster", "Puma"], 400, 2000),
    },
    "Home & Kitchen": {
        "Mixers": (["Philips", "Prestige", "Bajaj"], 1500, 5000),
        "Cookware": (["Prestige", "Hawkins", "Tefal"], 500, 4000),
    },
    "Books": {
        "Fiction": (["Penguin", "HarperCollins", "Rupa"], 400, 900),
        "Self-Help": (["Penguin", "Jaico", "Rupa"], 400, 900),
    },
}
SERIES = ["Pro", "Lite", "Max", "Plus", "Classic", "Neo", "Air", "Ultra"]


class Command(BaseCommand):
    help = "Load demo products, or import your own with --csv products.csv " \
           "(columns: name,category,subcategory,brand,price,rating,sentiment_score)"

    def add_arguments(self, parser):
        parser.add_argument("--csv", help="Path to a CSV of products to import")
        parser.add_argument("--reset", action="store_true", help="Delete existing products first")

    def handle(self, *args, **opts):
        if opts["reset"]:
            Product.objects.all().delete()
        if opts["csv"]:
            with open(opts["csv"], newline="", encoding="utf-8") as f:
                nid = (Product.objects.aggregate(m=Max("id"))["m"] or 1999) + 1
                rows = [Product(
                    id=nid + i, name=r["name"], category=r["category"], subcategory=r["subcategory"], brand=r["brand"],
                    price=r["price"], rating=float(r["rating"]),
                    sentiment_score=float(r.get("sentiment_score") or 0),
                ) for i, r in enumerate(csv.DictReader(f))]
            Product.objects.bulk_create(rows)
            self.stdout.write(self.style.SUCCESS(f"Imported {len(rows)} products from CSV"))
            return

        if Product.objects.exists():
            self.stdout.write("Products already exist. Use --reset to reload demo data.")
            return
        rng = random.Random(42)
        items = []
        nid = 2000
        for cat, subs in CATALOG.items():
            for sub, (brands, lo, hi) in subs.items():
                for i in range(8):
                    brand = brands[i % len(brands)]
                    rating = round(rng.uniform(2.5, 4.7), 1)
                    sentiment = max(0.02, min(0.95, round((rating - 2.2) / 2.5 * 0.8 + rng.uniform(-0.15, 0.15), 2)))
                    nid += 1
                    items.append(Product(
                        id=nid, name=f"{brand} {sub} {SERIES[i % len(SERIES)]}",
                        category=cat, subcategory=sub, brand=brand,
                        price=round(rng.uniform(lo, hi), -1),
                        rating=rating, sentiment_score=sentiment,
                    ))
        Product.objects.bulk_create(items)
        self.stdout.write(self.style.SUCCESS(f"Created {len(items)} demo products"))
