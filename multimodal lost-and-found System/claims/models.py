from django.conf import settings
from django.db import models


class Claim(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    claimant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="claims",
    )
    found_item = models.ForeignKey(
        "items.ItemReport",
        on_delete=models.CASCADE,
        related_name="claims",
        limit_choices_to={"item_type": "found"},
    )
    reason = models.TextField(help_text="Why this item belongs to you.")
    private_evidence = models.TextField(
        help_text="A unique identifying detail that is not publicly visible."
    )
    additional_info = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    verification_probability = models.PositiveSmallIntegerField(null=True, blank=True)
    verification_reasons = models.JSONField(null=True, blank=True)
    admin_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_claims",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["claimant", "found_item"],
                name="unique_claim_per_user_item",
            )
        ]

    def __str__(self):
        return f"Claim by {self.claimant} on {self.found_item.display_title}"
