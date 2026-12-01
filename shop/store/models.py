from django.conf import settings
from django.db import models, transaction
from django.db.models import Max
from django.utils import timezone


# ====================================================================
# Your existing tables in per_rec (managed=False -> Django never creates
# or alters them, it only reads/writes the rows).
# ====================================================================
class Product(models.Model):
    id = models.IntegerField(primary_key=True, db_column="product_id")
    name = models.CharField(max_length=255, db_column="product_name")
    category = models.CharField(max_length=100, db_column="Category")
    subcategory = models.CharField(max_length=100, db_column="Subcategory")
    brand = models.CharField(max_length=100, db_column="brand")
    price = models.DecimalField(max_digits=10,decimal_places=2,db_column="Price")
    rating = models.FloatField(db_column="Product_Rating")
    sentiment_score = models.FloatField(db_column="sentiment_score")

    class Meta:
        managed = False
        db_table = "product"

    def __str__(self):
        return self.name


class Customer(models.Model):
    """Table `user` (id, name, age, language, loation, create_at)."""
    id = models.IntegerField(primary_key=True)
    name = models.CharField(max_length=100)
    age = models.IntegerField(null=True, blank=True)
    language = models.CharField(max_length=50, null=True, blank=True)
    location = models.CharField(max_length=100, null=True, blank=True, db_column="location")
    created_at = models.DateTimeField(null=True, blank=True, db_column="create_at")

    class Meta:
        managed = False
        db_table = "user"

    def __str__(self):
        return self.name


def _split(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


class UserPreference(models.Model):
    """Table `user_preference`. fav_* hold comma separated lists, e.g. 'Books,Fashion'."""
    user_id = models.IntegerField(primary_key=True)
    fav_category = models.CharField(max_length=255, blank=True, default="")
    fav_subcategory = models.CharField(max_length=500, blank=True, default="")
    fav_brand = models.CharField(max_length=255, blank=True, default="")
    min_price = models.IntegerField(null=True, blank=True)
    max_price = models.IntegerField(null=True, blank=True)
    use_history = models.BooleanField(default=True)
    use_location = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = "user_preference"

    @property
    def categories(self):
        return _split(self.fav_category)

    @property
    def subcategories(self):
        return _split(self.fav_subcategory)

    @property
    def brands(self):
        return _split(self.fav_brand)


# ====================================================================
# Tables Django owns (store_*): login link + behaviour tracking.
# ====================================================================
class UserProfile(models.Model):
    """Links a Django login (auth_user) to a row of your `user` table."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    customer_id = models.IntegerField(null=True, blank=True, unique=True)

    @property
    def customer(self):
        return Customer.objects.filter(pk=self.customer_id).first() if self.customer_id else None

    @property
    def preference(self):
        return UserPreference.objects.filter(pk=self.customer_id).first() if self.customer_id else None

    @property
    def has_preferences(self):
        p = self.preference
        return bool(p and p.fav_category and p.fav_subcategory and p.fav_brand)

    def __str__(self):
        return f"Profile of {self.user}"


def get_link(user, age=25, language="", location=""):
    """Return the user's profile, creating their row in the `user` table on first use."""
    link, _ = UserProfile.objects.get_or_create(user=user)
    if link.customer_id is None:
        with transaction.atomic():
            next_id = (Customer.objects.aggregate(m=Max("id"))["m"] or 999) + 1
            Customer.objects.create(id=next_id, name=user.username[:100], age=age, language=language,
                                    location=location, created_at=timezone.now())
            link.customer_id = next_id
            link.save()
    return link


class SearchHistory(models.Model):
    """Every search a logged-in user makes is stored here."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="searches")
    query = models.CharField(max_length=255)
    category = models.CharField(max_length=100, blank=True)
    subcategory = models.CharField(max_length=100, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    avg_price = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "search history"

    def __str__(self):
        return f"{self.user}: {self.query}"


class ProductView(models.Model):
    """Every product page a logged-in user opens (a stronger signal than a search)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="views")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, db_constraint=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
