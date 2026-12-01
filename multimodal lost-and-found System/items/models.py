from django.conf import settings
from django.db import models
from django.urls import reverse


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Location(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ItemReport(models.Model):
    class ItemType(models.TextChoices):
        LOST = "lost", "Lost"
        FOUND = "found", "Found"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        AVAILABLE = "available", "Available"
        CLAIMED = "claimed", "Claimed"
        RECOVERED = "recovered", "Recovered"
        WITHDRAWN = "withdrawn", "Withdrawn"
        CLOSED = "closed", "Closed"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="item_reports",
    )
    title = models.CharField(max_length=160, null=True, blank=True)
    item_type = models.CharField(max_length=10, choices=ItemType.choices)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="reports",
        null=True,
        blank=True,
    )
    description = models.TextField(null=True, blank=True)
    incident_date = models.DateField(null=True, blank=True)
    approximate_time = models.TimeField(blank=True, null=True)
    location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name="reports",
        null=True,
        blank=True,
    )
    color = models.CharField(max_length=60, blank=True)
    brand = models.CharField(max_length=80, blank=True)
    identifying_details = models.TextField(
        null=True,
        blank=True,
        help_text="Private details used to verify ownership. Not shown publicly.",
    )
    image = models.ImageField(upload_to="items/%Y/%m/", blank=True, null=True)
    additional_notes = models.TextField(blank=True)
    ai_attributes = models.JSONField(null=True, blank=True)
    embedding = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["item_type", "status"]),
            models.Index(fields=["title"]),
            models.Index(fields=["incident_date"]),
        ]

    def __str__(self):
        return f"{self.get_item_type_display()}: {self.display_title}"

    @property
    def display_title(self):
        return self.title or "Untitled item"

    @property
    def display_category(self):
        return self.category.name if self.category_id else "Uncategorized"

    @property
    def display_location(self):
        return self.location.name if self.location_id else "Location not specified"

    @property
    def display_date(self):
        if not self.incident_date:
            return "Date unknown"
        return self.incident_date.strftime("%b %d, %Y")

    @property
    def display_description(self):
        return self.description or "No description provided."

    def get_absolute_url(self):
        return reverse("items:detail", args=[self.pk])

    @property
    def is_lost(self):
        return self.item_type == self.ItemType.LOST

    @property
    def is_found(self):
        return self.item_type == self.ItemType.FOUND

    @property
    def is_open(self):
        return self.status in {self.Status.ACTIVE, self.Status.AVAILABLE}

    @property
    def can_be_claimed(self):
        return self.is_found and self.status == self.Status.AVAILABLE

    @property
    def public_description(self):
        return self.description

    def save(self, *args, **kwargs):
        if not self.status:
            self.status = (
                self.Status.ACTIVE if self.item_type == self.ItemType.LOST else self.Status.AVAILABLE
            )
        if kwargs.get("update_fields") is None:
            self._normalize_blanks()
            self._apply_ai_defaults()
        super().save(*args, **kwargs)

    def _normalize_blanks(self):
        for field_name in ("title", "description", "identifying_details"):
            value = getattr(self, field_name)
            if isinstance(value, str) and not value.strip():
                setattr(self, field_name, None)

    def _apply_ai_defaults(self):
        from items.ai import apply_attributes, extract_attributes
        from items.embeddings import embed_report

        if self.image and not self.ai_attributes:
            extracted = extract_attributes(self.image)
            if extracted:
                self.ai_attributes = extracted
        if self.ai_attributes:
            apply_attributes(self, self.ai_attributes)
        try:
            vector = embed_report(self)
        except Exception:
            vector = None
        if vector is not None:
            self.embedding = vector


class MatchSuggestion(models.Model):
    lost_report = models.ForeignKey(
        ItemReport,
        on_delete=models.CASCADE,
        related_name="lost_suggestions",
    )
    found_report = models.ForeignKey(
        ItemReport,
        on_delete=models.CASCADE,
        related_name="found_suggestions",
    )
    rule_score = models.IntegerField(default=0)
    clip_similarity = models.FloatField(null=True, blank=True)
    ai_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    reasons = models.JSONField(default=list, blank=True)
    lost_updated_at = models.DateTimeField()
    found_updated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lost_report", "found_report"],
                name="unique_match_suggestion_pair",
            )
        ]
        ordering = ["-ai_probability", "-created_at"]

    def __str__(self):
        return f"{self.lost_report.display_title} ↔ {self.found_report.display_title}"
