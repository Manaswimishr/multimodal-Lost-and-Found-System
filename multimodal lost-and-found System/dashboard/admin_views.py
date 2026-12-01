import csv
import json

from django.contrib import messages
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView, UpdateView

from accounts.models import User
from claims.forms import ClaimReviewForm
from claims.models import Claim
from claims.views import apply_claim_decision
from core.mixins import AdminRequiredMixin
from items.forms import AdminItemStatusForm, CategoryForm, LocationForm
from items.matching import admin_match_rows, schedule_match_enrichment
from items.models import Category, ItemReport, Location, MatchSuggestion
from notifications.models import Notification
from notifications.services import notify


class AdminHomeView(AdminRequiredMixin, TemplateView):
    template_name = "admin_panel/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["stats"] = {
            "users": User.objects.filter(role=User.Role.STUDENT).count(),
            "lost": ItemReport.objects.filter(item_type=ItemReport.ItemType.LOST).count(),
            "found": ItemReport.objects.filter(item_type=ItemReport.ItemType.FOUND).count(),
            "pending_claims": Claim.objects.filter(status=Claim.Status.PENDING).count(),
            "recovered": ItemReport.objects.filter(status=ItemReport.Status.RECOVERED).count(),
            "active": ItemReport.objects.filter(
                status__in=[ItemReport.Status.ACTIVE, ItemReport.Status.AVAILABLE]
            ).count(),
        }
        category_data = list(
            ItemReport.objects.values("category__name").annotate(total=Count("id")).order_by("-total")
        )
        location_data = list(
            ItemReport.objects.values("location__name").annotate(total=Count("id")).order_by("-total")[:8]
        )
        monthly = list(
            ItemReport.objects.filter(status=ItemReport.Status.RECOVERED)
            .annotate(month=TruncMonth("updated_at"))
            .values("month")
            .annotate(total=Count("id"))
            .order_by("month")
        )
        context["chart_lost_found"] = json.dumps({
            "lost": context["stats"]["lost"],
            "found": context["stats"]["found"],
        })
        context["chart_categories"] = json.dumps({
            "labels": [row["category__name"] or "Uncategorized" for row in category_data],
            "values": [row["total"] for row in category_data],
        })
        context["chart_locations"] = json.dumps({
            "labels": [row["location__name"] or "Location not specified" for row in location_data],
            "values": [row["total"] for row in location_data],
        })
        context["chart_monthly"] = json.dumps({
            "labels": [row["month"].strftime("%b %Y") if row["month"] else "" for row in monthly],
            "values": [row["total"] for row in monthly],
        })
        context["pending_claims"] = Claim.objects.filter(status=Claim.Status.PENDING).select_related(
            "claimant", "found_item"
        )[:6]
        context["match_suggestions"] = MatchSuggestion.objects.select_related(
            "lost_report", "found_report"
        ).order_by("-ai_probability", "-created_at")[:5]
        return context


class AdminReportListView(AdminRequiredMixin, ListView):
    template_name = "admin_panel/reports.html"
    context_object_name = "reports"
    paginate_by = 12

    def get_queryset(self):
        qs = ItemReport.objects.select_related("reporter", "category", "location")
        self.q = self.request.GET.get("q", "").strip()
        self.status = self.request.GET.get("status", "")
        self.item_type = self.request.GET.get("item_type", "")
        self.category = self.request.GET.get("category", "")
        self.location = self.request.GET.get("location", "")
        if self.q:
            qs = qs.filter(
                Q(title__icontains=self.q)
                | Q(description__icontains=self.q)
                | Q(reporter__full_name__icontains=self.q)
            )
        if self.status:
            qs = qs.filter(status=self.status)
        if self.item_type:
            qs = qs.filter(item_type=self.item_type)
        if self.category:
            qs = qs.filter(category_id=self.category)
        if self.location:
            qs = qs.filter(location_id=self.location)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            {
                "q": self.q,
                "status": self.status,
                "item_type": self.item_type,
                "categories": Category.objects.all(),
                "locations": Location.objects.all(),
                "statuses": ItemReport.Status.choices,
            }
        )
        return context


class AdminReportDetailView(AdminRequiredMixin, View):
    template_name = "admin_panel/report_detail.html"

    def _render(self, request, item, form):
        return render(
            request,
            self.template_name,
            {
                "item": item,
                "form": form,
                "claims": item.claims.select_related("claimant"),
                "match_rows": admin_match_rows(item),
            },
        )

    def get(self, request, pk):
        item = get_object_or_404(
            ItemReport.objects.select_related("reporter", "category", "location"), pk=pk
        )
        return self._render(request, item, AdminItemStatusForm(instance=item))

    def post(self, request, pk):
        item = get_object_or_404(ItemReport, pk=pk)
        action = request.POST.get("action")
        if action == "delete":
            title = item.display_title
            reporter = item.reporter
            item.delete()
            notify(reporter, "Report removed", f'An administrator removed the report "{title}".')
            messages.success(request, "The report was removed.")
            return redirect("dashboard:admin_reports")
        if action == "recover":
            item.status = ItemReport.Status.RECOVERED
            item.save(update_fields=["status", "updated_at"])
            notify(
                item.reporter,
                "Item marked recovered",
                f'"{item.display_title}" was marked as recovered.',
                related_report=item,
            )
            messages.success(request, "Item marked as recovered.")
            return redirect("dashboard:admin_report_detail", pk=item.pk)
        form = AdminItemStatusForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            schedule_match_enrichment(item.pk)
            notify(
                item.reporter,
                "Report status updated",
                f'The status of "{item.display_title}" is now {item.get_status_display()}.',
                related_report=item,
            )
            messages.success(request, "Report updated.")
            return redirect("dashboard:admin_report_detail", pk=item.pk)
        return self._render(request, item, form)


class AdminClaimListView(AdminRequiredMixin, ListView):
    template_name = "admin_panel/claims.html"
    context_object_name = "claims"
    paginate_by = 12

    def get_queryset(self):
        qs = Claim.objects.select_related("claimant", "found_item")
        status = self.request.GET.get("status")
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status"] = self.request.GET.get("status", "")
        return context


class AdminClaimDetailView(AdminRequiredMixin, View):
    template_name = "admin_panel/claim_detail.html"

    def get(self, request, pk):
        claim = get_object_or_404(
            Claim.objects.select_related("claimant", "found_item", "found_item__reporter"), pk=pk
        )
        form = ClaimReviewForm(initial={"admin_note": claim.admin_note})
        return render(request, self.template_name, {"claim": claim, "form": form})

    def post(self, request, pk):
        claim = get_object_or_404(Claim, pk=pk)
        form = ClaimReviewForm(request.POST)
        if form.is_valid():
            if claim.claimant_id == request.user.id:
                messages.error(request, "You cannot review your own claim.")
                return redirect("dashboard:admin_claim_detail", pk=claim.pk)
            decision = form.cleaned_data["decision"]
            apply_claim_decision(claim, request.user, decision, form.cleaned_data.get("admin_note", ""))
            messages.success(request, "Claim review saved.")
            return redirect("dashboard:admin_claim_detail", pk=claim.pk)
        return render(request, self.template_name, {"claim": claim, "form": form})


class AdminUserListView(AdminRequiredMixin, ListView):
    template_name = "admin_panel/users.html"
    context_object_name = "users"
    paginate_by = 15

    def get_queryset(self):
        qs = User.objects.all()
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(full_name__icontains=q) | Q(email__icontains=q) | Q(student_id__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["q"] = self.request.GET.get("q", "")
        return context


class AdminUserDetailView(AdminRequiredMixin, DetailView):
    model = User
    template_name = "admin_panel/user_detail.html"
    context_object_name = "profile_user"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["reports"] = self.object.item_reports.select_related("category")[:20]
        context["claims"] = self.object.claims.select_related("found_item")[:20]
        return context


class AdminUserToggleView(AdminRequiredMixin, View):
    def post(self, request, pk):
        profile = get_object_or_404(User, pk=pk)
        if profile.is_campus_admin:
            messages.error(request, "Administrator accounts cannot be deactivated here.")
            return redirect("dashboard:admin_user_detail", pk=profile.pk)
        profile.is_account_active = not profile.is_account_active
        profile.is_active = profile.is_account_active
        profile.save(update_fields=["is_account_active", "is_active"])
        state = "activated" if profile.is_account_active else "deactivated"
        messages.success(request, f"Account {state}.")
        return redirect("dashboard:admin_user_detail", pk=profile.pk)


class AdminCategoryListView(AdminRequiredMixin, View):
    template_name = "admin_panel/categories.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {"categories": Category.objects.all(), "form": CategoryForm()},
        )

    def post(self, request):
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Category added.")
            return redirect("dashboard:admin_categories")
        return render(
            request,
            self.template_name,
            {"categories": Category.objects.all(), "form": form},
        )


class AdminCategoryEditView(AdminRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = "admin_panel/category_form.html"
    success_url = "/staff/categories/"

    def form_valid(self, form):
        messages.success(self.request, "Category updated.")
        return super().form_valid(form)


class AdminLocationListView(AdminRequiredMixin, View):
    template_name = "admin_panel/locations.html"

    def get(self, request):
        return render(
            request,
            self.template_name,
            {"locations": Location.objects.all(), "form": LocationForm()},
        )

    def post(self, request):
        form = LocationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Location added.")
            return redirect("dashboard:admin_locations")
        return render(
            request,
            self.template_name,
            {"locations": Location.objects.all(), "form": form},
        )


class AdminLocationEditView(AdminRequiredMixin, UpdateView):
    model = Location
    form_class = LocationForm
    template_name = "admin_panel/location_form.html"
    success_url = "/staff/locations/"

    def form_valid(self, form):
        messages.success(self.request, "Location updated.")
        return super().form_valid(form)


class AdminAnalyticsView(AdminRequiredMixin, TemplateView):
    template_name = "admin_panel/analytics.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        date_from = self.request.GET.get("date_from")
        date_to = self.request.GET.get("date_to")
        reports = ItemReport.objects.all()
        claims = Claim.objects.all()
        if date_from:
            reports = reports.filter(created_at__date__gte=date_from)
            claims = claims.filter(created_at__date__gte=date_from)
        if date_to:
            reports = reports.filter(created_at__date__lte=date_to)
            claims = claims.filter(created_at__date__lte=date_to)

        lost = reports.filter(item_type=ItemReport.ItemType.LOST).count()
        found = reports.filter(item_type=ItemReport.ItemType.FOUND).count()
        recovered = reports.filter(status=ItemReport.Status.RECOVERED).count()
        pending = claims.filter(status=Claim.Status.PENDING).count()
        total = lost + found
        recovery_rate = round((recovered / total) * 100, 1) if total else 0
        context.update(
            {
                "date_from": date_from or "",
                "date_to": date_to or "",
                "lost": lost,
                "found": found,
                "recovered": recovered,
                "pending": pending,
                "recovery_rate": recovery_rate,
                "top_categories": reports.values("category__name")
                .annotate(total=Count("id"))
                .order_by("-total")[:8],
                "top_locations": reports.values("location__name")
                .annotate(total=Count("id"))
                .order_by("-total")[:8],
                "monthly_reports": reports.annotate(month=TruncMonth("created_at"))
                .values("month")
                .annotate(total=Count("id"))
                .order_by("month"),
                "monthly_recoveries": ItemReport.objects.filter(status=ItemReport.Status.RECOVERED)
                .annotate(month=TruncMonth("updated_at"))
                .values("month")
                .annotate(total=Count("id"))
                .order_by("month"),
                "match_suggestions": MatchSuggestion.objects.select_related("lost_report", "found_report").order_by(
                    "-ai_probability", "-created_at"
                )[:8],
            }
        )
        return context


class AdminAnalyticsExportView(AdminRequiredMixin, View):
    def get(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="multimodal-lost-and-found-analytics.csv"'
        writer = csv.writer(response)
        writer.writerow(["Type", "Title", "Category", "Location", "Status", "Date", "Reporter"])
        for report in ItemReport.objects.select_related("category", "location", "reporter"):
            writer.writerow(
                [
                    report.get_item_type_display(),
                    report.display_title,
                    report.display_category,
                    report.display_location,
                    report.get_status_display(),
                    report.display_date,
                    report.reporter.email,
                ]
            )
        return response


class AdminNotificationListView(AdminRequiredMixin, ListView):
    template_name = "admin_panel/notifications.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)
