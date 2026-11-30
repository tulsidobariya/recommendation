from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Product


class SignupForm(UserCreationForm):
    """Step 1: username first, then password, age, language and city."""
    age = forms.IntegerField(min_value=10, max_value=100, initial=25)
    language = forms.CharField(max_length=50, required=False)
    location = forms.CharField(max_length=100, required=False, label="City")
    field_order = ["username", "password1", "password2", "age", "language", "location"]

    class Meta:
        model = User
        fields = ("username",)


def _distinct(field):
    qs = (Product.objects.exclude(**{field: ""}).order_by(field).values_list(field, flat=True).distinct())
    return [(v, v) for v in qs if v]


class PreferenceForm(forms.Form):
    """Step 2: favourite categories, subcategories, brands, price range and two switches."""
    fav_category = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple, label="Favourite categories")
    fav_subcategory = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple, label="Favourite subcategories")
    fav_brand = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple, label="Favourite brands")
    min_price = forms.IntegerField(min_value=0, initial=0, label="Minimum price")
    max_price = forms.IntegerField(min_value=0, initial=5000, label="Maximum price")
    use_history = forms.BooleanField(required=False, initial=True,
                                     label="Use my search and browsing history to improve recommendations")
    use_location = forms.BooleanField(required=False, initial=False,
                                      label="Use my location (city) for recommendations")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fav_category"].choices = _distinct("category")
        self.fields["fav_subcategory"].choices = _distinct("subcategory")
        self.fields["fav_brand"].choices = _distinct("brand")

    def clean(self):
        data = super().clean()
        lo, hi = data.get("min_price"), data.get("max_price")
        if lo is not None and hi is not None and lo > hi:
            self.add_error("max_price", "Maximum price must be at least the minimum price.")
        return data
