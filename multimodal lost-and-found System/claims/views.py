from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView

from core.mixins import ActiveAccountMixin
from items.models import ItemReport
from notifications.services import notify

from .forms import ClaimForm
from .models import Claim


class MyClaimsView(ActiveAccountMixin, ListView):
    template_name = "claims/my_claims.html"
    context_object_name = "claims"

    def get_queryset(self):
        return (
            Claim.objects.filter(claimant=self.request.user)
            .select_related("found_item", "found_item__category", "found_item__location")
        )


class ClaimDetailView(ActiveAccountMixin, DetailView):
    template_name = "claims/detail.html"
    context_object_name = "claim"

    def get_queryset(self):
        qs = Claim.objects.select_related("found_item", "claimant", "reviewed_by")
        if self.request.user.is_campus_admin:
            return qs
        return qs.filter(claimant=self.request.user)


class ClaimCreateView(ActiveAccountMixin, View):
    template_name = "claims/claim_form.html"

    def get_item(self, pk):
        return get_object_or_404(
            ItemReport,
            pk=pk,
            item_type=ItemReport.ItemType.FOUND,
        )

    def dispatch(self, request, *args, **kwargs):
        self.item = self.get_item(kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def _cannot_claim(self, request):
        if self.item.reporter_id == request.user.id:
            messages.error(request, "You cannot claim an item you reported as found.")
            return True
        if not self.item.can_be_claimed:
            messages.error(request, "This item is not available for claims.")
            return True
        if Claim.objects.filter(claimant=request.user, found_item=self.item).exists():
            messages.info(request, "You already submitted a claim for this item.")
            return True
        return False

    def get(self, request, pk):
        if self._cannot_claim(request):
            return redirect(self.item.get_absolute_url())
        form = ClaimForm()
        return render(request, self.template_name, {"form": form, "item": self.item})

    def post(self, request, pk):
        if self._cannot_claim(request):
            return redirect(self.item.get_absolute_url())
        form = ClaimForm(request.POST)
        if form.is_valid():
            claim = form.save(commit=False)
            claim.claimant = request.user
            claim.found_item = self.item
            claim.status = Claim.Status.PENDING
            claim.save()
            from items.ai import schedule_claim_verification

            schedule_claim_verification(claim.pk)
            notify(
                self.item.reporter,
                "A claim was submitted",
                f'{request.user.display_name} submitted a claim for "{self.item.display_title}". An administrator will review it.',
                related_report=self.item,
                related_claim=claim,
            )
            notify(
                request.user,
                "Claim submitted",
                f'Your claim for "{self.item.display_title}" is pending administrator review.',
                related_report=self.item,
                related_claim=claim,
            )
            messages.success(request, "Your claim has been submitted for review.")
            return redirect("claims:detail", pk=claim.pk)
        return render(request, self.template_name, {"form": form, "item": self.item})


def apply_claim_decision(claim, admin_user, decision, admin_note=""):
    if claim.status != Claim.Status.PENDING:
        return False
    claim.admin_note = admin_note
    claim.reviewed_by = admin_user
    claim.reviewed_at = timezone.now()
    item = claim.found_item
    if decision == Claim.Status.APPROVED:
        claim.status = Claim.Status.APPROVED
        item.status = ItemReport.Status.CLAIMED
        item.save(update_fields=["status", "updated_at"])
        Claim.objects.filter(found_item=item, status=Claim.Status.PENDING).exclude(pk=claim.pk).update(
            status=Claim.Status.REJECTED,
            admin_note="Automatically closed because another claim was approved.",
            reviewed_by=admin_user,
            reviewed_at=timezone.now(),
        )
        notify(
            claim.claimant,
            "Claim approved",
            f'Your claim for "{item.display_title}" was approved. Campus staff will help complete recovery.',
            related_report=item,
            related_claim=claim,
        )
        notify(
            item.reporter,
            "Item claimed",
            f'A claim for "{item.display_title}" was approved. The listing is now marked as claimed.',
            related_report=item,
            related_claim=claim,
        )
        for other in Claim.objects.filter(found_item=item).exclude(pk=claim.pk):
            notify(
                other.claimant,
                "Claim update",
                f'Another claim for "{item.display_title}" was approved, so your claim was closed.',
                related_report=item,
                related_claim=other,
            )
    else:
        claim.status = Claim.Status.REJECTED
        notify(
            claim.claimant,
            "Claim not approved",
            f'Your claim for "{item.display_title}" was not approved. You may review the listing or contact campus support.',
            related_report=item,
            related_claim=claim,
        )
    claim.save()
    notify(
        item.reporter,
        "Report status updated",
        f'The status of "{item.display_title}" is now {item.get_status_display()}.',
        related_report=item,
        related_claim=claim,
    )
    return True
