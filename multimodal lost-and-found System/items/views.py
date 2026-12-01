from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from core.mixins import ActiveAccountMixin
from notifications.services import notify

from .forms import ItemFilterForm, ItemReportForm
from .matching import find_matches_for
from .models import ItemReport


def notify_possible_matches(report):
    matches = find_matches_for(report, limit=5, min_score=45)
    for match in matches:
        other = match["report"]
        notify(
            other.reporter,
            "Possible match found",
            f'"{report.title}" looks similar to your report "{other.title}". This is a possible match, not a guarantee.',
            related_report=report,
        )
        notify(
            report.reporter,
            "Possible match found",
            f'We found a possible match for "{report.title}": "{other.title}". Review the details before claiming.',
            related_report=other,
        )


class BrowseItemsView(ListView):
    template_name = "items/browse.html"
    context_object_name = "items"
    paginate_by = 9

    def get_queryset(self):
        qs = (
            ItemReport.objects.filter(item_type=ItemReport.ItemType.FOUND)
            .select_related("category", "location", "reporter")
            .exclude(status=ItemReport.Status.WITHDRAWN)
        )
        self.filter_form = ItemFilterForm(self.request.GET or None)
        if self.filter_form.is_valid():
            data = self.filter_form.cleaned_data
            if data.get("q"):
                q = data["q"]
                qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(color__icontains=q))
            if data.get("category"):
                qs = qs.filter(category=data["category"])
            if data.get("location"):
                qs = qs.filter(location=data["location"])
            if data.get("status"):
                qs = qs.filter(status=data["status"])
            if data.get("date_from"):
                qs = qs.filter(incident_date__gte=data["date_from"])
            if data.get("date_to"):
                qs = qs.filter(incident_date__lte=data["date_to"])
        return qs.order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        context["has_filters"] = any(self.request.GET.get(key) for key in ["q", "category", "location", "status", "date_from", "date_to"])
        return context


class ItemDetailView(DetailView):
    model = ItemReport
    template_name = "items/detail.html"
    context_object_name = "item"

    def get_queryset(self):
        return ItemReport.objects.select_related("category", "location", "reporter")

    def get_object(self, queryset=None):
        item = super().get_object(queryset)
        user = self.request.user
        if item.status == ItemReport.Status.WITHDRAWN:
            if not user.is_authenticated or (user != item.reporter and not user.is_campus_admin):
                raise Http404()
        return item

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        item = self.object
        user = self.request.user
        context["can_edit"] = user.is_authenticated and user == item.reporter and item.is_open
        context["can_claim"] = (
            user.is_authenticated
            and item.can_be_claimed
            and user != item.reporter
        )
        if user.is_authenticated:
            context["existing_claim"] = item.claims.filter(claimant=user).first()
        else:
            context["existing_claim"] = None
        context["show_private"] = user.is_authenticated and (
            user == item.reporter or user.is_campus_admin
        )
        context["matches"] = find_matches_for(item) if user.is_authenticated else []
        return context


class ReportCreateView(ActiveAccountMixin, View):
    template_name = "items/report_form.html"

    def get_item_type(self):
        kind = self.kwargs["kind"]
        if kind == "lost":
            return ItemReport.ItemType.LOST
        if kind == "found":
            return ItemReport.ItemType.FOUND
        raise Http404()

    def get(self, request, *args, **kwargs):
        item_type = self.get_item_type()
        form = ItemReportForm(item_type=item_type)
        return render(request, self.template_name, {"form": form, "item_type": item_type})

    def post(self, request, *args, **kwargs):
        item_type = self.get_item_type()
        form = ItemReportForm(request.POST, request.FILES, item_type=item_type)
        if form.is_valid():
            report = form.save(reporter=request.user)
            notify_possible_matches(report)
            messages.success(request, "Your report has been submitted.")
            return redirect(report.get_absolute_url())
        return render(request, self.template_name, {"form": form, "item_type": item_type})


class ReportEditView(ActiveAccountMixin, View):
    template_name = "items/report_form.html"

    def get_report(self, request, pk):
        report = get_object_or_404(ItemReport, pk=pk, reporter=request.user)
        if not report.is_open:
            messages.error(request, "Only active reports can be edited.")
            return None
        return report

    def get(self, request, pk):
        report = self.get_report(request, pk)
        if report is None:
            return redirect("items:my_reports")
        form = ItemReportForm(instance=report, item_type=report.item_type)
        return render(
            request,
            self.template_name,
            {"form": form, "item_type": report.item_type, "editing": True, "item": report},
        )

    def post(self, request, pk):
        report = self.get_report(request, pk)
        if report is None:
            return redirect("items:my_reports")
        form = ItemReportForm(request.POST, request.FILES, instance=report, item_type=report.item_type)
        if form.is_valid():
            form.save(reporter=request.user)
            messages.success(request, "Your report has been updated.")
            return redirect(report.get_absolute_url())
        return render(
            request,
            self.template_name,
            {"form": form, "item_type": report.item_type, "editing": True, "item": report},
        )


class ReportWithdrawView(ActiveAccountMixin, View):
    def post(self, request, pk):
        report = get_object_or_404(ItemReport, pk=pk, reporter=request.user)
        if not report.is_open:
            messages.error(request, "This report can no longer be withdrawn.")
            return redirect(report.get_absolute_url())
        report.status = ItemReport.Status.WITHDRAWN
        report.save(update_fields=["status", "updated_at"])
        notify(
            request.user,
            "Report withdrawn",
            f'Your {report.get_item_type_display().lower()} report "{report.title}" was withdrawn.',
            related_report=report,
        )
        messages.success(request, "The report has been withdrawn.")
        return redirect("items:my_reports")


class MyReportsView(ActiveAccountMixin, TemplateView):
    template_name = "items/my_reports.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        reports = ItemReport.objects.filter(reporter=self.request.user).select_related(
            "category", "location"
        )
        context["lost_reports"] = reports.filter(item_type=ItemReport.ItemType.LOST)
        context["found_reports"] = reports.filter(item_type=ItemReport.ItemType.FOUND)
        context["tab"] = self.request.GET.get("tab", "lost")
        return context
