from django.db.models import Count, Q
from django.views.generic import TemplateView

from claims.models import Claim
from core.mixins import ActiveAccountMixin
from items.matching import matches_for_user_lost_reports
from items.models import ItemReport
from notifications.models import Notification


class StudentDashboardView(ActiveAccountMixin, TemplateView):
    template_name = "dashboard/student.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_campus_admin:
            from django.shortcuts import redirect

            return redirect("dashboard:admin_home")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        reports = ItemReport.objects.filter(reporter=user)
        claims = Claim.objects.filter(claimant=user)
        context["stats"] = {
            "lost": reports.filter(item_type=ItemReport.ItemType.LOST).count(),
            "found": reports.filter(item_type=ItemReport.ItemType.FOUND).count(),
            "active_claims": claims.filter(status=Claim.Status.PENDING).count(),
            "recovered": reports.filter(status=ItemReport.Status.RECOVERED).count()
            + claims.filter(status=Claim.Status.APPROVED).count(),
        }
        context["recent_reports"] = reports.select_related("category", "location")[:5]
        context["recent_claims"] = claims.select_related("found_item")[:5]
        context["matches"] = matches_for_user_lost_reports(user)
        context["recent_listings"] = (
            ItemReport.objects.filter(
                item_type=ItemReport.ItemType.FOUND,
                status=ItemReport.Status.AVAILABLE,
            )
            .exclude(reporter=user)
            .select_related("category", "location")[:6]
        )
        context["latest_notifications"] = Notification.objects.filter(recipient=user)[:4]
        return context
