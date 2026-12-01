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
    title = models.CharField(max_length=160)
    item_type = models.CharField(max_length=10, choices=ItemType.choices)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="reports")
    description = models.TextField()
    incident_date = models.DateField()
    approximate_time = models.TimeField(blank=True, null=True)
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="reports")
    color = models.CharField(max_length=60, blank=True)
    brand = models.CharField(max_length=80, blank=True)
    identifying_details = models.TextField(
        help_text="Private details used to verify ownership. Not shown publicly."
    )
    image = models.ImageField(upload_to="items/%Y/%m/", blank=True, null=True)
    additional_notes = models.TextField(blank=True)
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
        return f"{self.get_item_type_display()}: {self.title}"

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
        super().save(*args, **kwargs)
