from django.contrib.auth.models import User
from django.db import models


class Madhab(models.TextChoices):
    HANAFI = "hanafi", "Hanafi"
    MALIKI = "maliki", "Maliki"
    SHAFII = "shafii", "Shafi'i"
    HANBALI = "hanbali", "Hanbali"


class IngredientStatus(models.TextChoices):
    HALAL = "halal", "Halal"
    HARAM = "haram", "Haram"
    QUESTIONABLE = "questionable", "Questionable"
    HANAFI_HARAM = "hanafi_haram", "Haram (Hanafi only)"
    SHAFII_HARAM = "shafii_haram", "Haram (Shafi'i only)"
    MALIKI_HARAM = "maliki_haram", "Haram (Maliki only)"
    HANBALI_HARAM = "hanbali_haram", "Haram (Hanbali only)"


class Ingredient(models.Model):
    name = models.CharField(max_length=255, unique=True, db_index=True)
    aliases = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=IngredientStatus.choices)
    source = models.TextField(blank=True)
    source_url = models.URLField(blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.status})"

    def get_status_for_madhab(self, madhab: str) -> str:
        madhab_specific = {
            IngredientStatus.HANAFI_HARAM: Madhab.HANAFI,
            IngredientStatus.SHAFII_HARAM: Madhab.SHAFII,
            IngredientStatus.MALIKI_HARAM: Madhab.MALIKI,
            IngredientStatus.HANBALI_HARAM: Madhab.HANBALI,
        }
        if self.status in madhab_specific:
            return (
                IngredientStatus.HARAM
                if madhab == madhab_specific[self.status]
                else IngredientStatus.HALAL
            )
        return self.status


class AnalysisResult(models.Model):
    raw_text = models.TextField()
    barcode = models.CharField(max_length=50, blank=True)
    product_name = models.CharField(max_length=255, blank=True)
    madhab = models.CharField(
        max_length=10, choices=Madhab.choices, default=Madhab.HANAFI
    )
    overall_status = models.CharField(max_length=20, choices=IngredientStatus.choices)
    ingredient_results = models.JSONField(default=list)
    unknown_ingredients = models.JSONField(default=list)
    ai_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product_name or 'Manual'} — {self.overall_status} ({self.created_at:%Y-%m-%d})"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    madhab = models.CharField(
        max_length=10, choices=Madhab.choices, default=Madhab.HANAFI
    )
    country = models.CharField(max_length=100, blank=True, default="")
    total_scans = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} — {self.madhab}"


class VoteChoice(models.TextChoices):
    CONFIRMED_HALAL = "confirmed_halal", "Confirmed Halal"
    FOUND_ISSUE = "found_issue", "Found Issue"
    NOT_SURE = "not_sure", "Not Sure"


class ProductCommunityReport(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reports")
    barcode = models.CharField(max_length=50, db_index=True)
    product_name = models.CharField(max_length=255, blank=True)
    vote = models.CharField(max_length=20, choices=VoteChoice.choices)
    madhab = models.CharField(max_length=10, choices=Madhab.choices)
    country = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["user", "barcode"]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} — {self.barcode} — {self.vote}"


class ProductCommunityScore(models.Model):
    barcode = models.CharField(max_length=50, unique=True, db_index=True)
    product_name = models.CharField(max_length=255, blank=True)
    total_votes = models.PositiveIntegerField(default=0)
    confirmed_halal_count = models.PositiveIntegerField(default=0)
    found_issue_count = models.PositiveIntegerField(default=0)
    not_sure_count = models.PositiveIntegerField(default=0)
    community_verdict = models.CharField(max_length=20, default="unverified")
    last_updated = models.DateTimeField(auto_now=True)

    def recalculate(self):
        self.total_votes = (
            self.confirmed_halal_count + self.found_issue_count + self.not_sure_count
        )
        if self.total_votes == 0:
            self.community_verdict = "unverified"
        elif self.found_issue_count / self.total_votes >= 0.3:
            self.community_verdict = "haram"
        elif self.confirmed_halal_count / self.total_votes >= 0.7:
            self.community_verdict = "halal"
        else:
            self.community_verdict = "questionable"
        self.save()

    def __str__(self):
        return f"{self.barcode} — {self.community_verdict} ({self.total_votes} votes)"


class ProductSource(models.TextChoices):
    OPEN_FOOD_FACTS = "openfoodfacts", "Open Food Facts"
    AI_AGENT = "ai_agent", "AI Web Search Agent"
    MANUAL = "manual", "Manual Entry"


class CountryProduct(models.Model):
    barcode = models.CharField(max_length=100, db_index=True)
    country_code = models.CharField(
        max_length=2,
        blank=True,
        default="",
        help_text="ISO 3166-1 alpha-2 (e.g. KR, DE, US). Blank means global.",
    )
    product_name = models.CharField(max_length=500, blank=True)
    ingredients_text = models.TextField(blank=True)
    brand = models.CharField(max_length=200, blank=True)
    image_url = models.URLField(blank=True)
    source = models.CharField(
        max_length=20,
        choices=ProductSource.choices,
        default=ProductSource.OPEN_FOOD_FACTS,
    )
    low_confidence = models.BooleanField(default=False)
    last_fetched = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["barcode", "country_code"]
        ordering = ["-last_fetched"]
        indexes = [
            models.Index(fields=["barcode", "country_code"]),
        ]

    def __str__(self):
        cc = self.country_code or "GLOBAL"
        return f"{self.product_name or self.barcode} [{cc}] via {self.source}"
