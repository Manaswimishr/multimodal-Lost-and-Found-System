import logging

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from core.mixins import ActiveAccountMixin
from core.validators import validate_image_upload
from notifications.services import notify

from .ai import extract_attributes, title_from_attributes
from .forms import ItemFilterForm, ItemReportForm, SimilarSearchForm
from .matching import find_matches_for, schedule_match_enrichment, search_similar_found
from .models import ItemReport

logger = logging.getLogger(__name__)


def notify_possible_matches(report):
    matches = find_matches_for(report, limit=5, min_score=45)
    for match in matches:
        other = match["report"]
        notify(
            other.reporter,
            "Possible match found",
            (
                f'"{report.display_title}" looks similar to your report "{other.display_title}". '
                "This is a possible match, not a guarantee."
            ),
            related_report=report,
        )
        notify(
            report.reporter,
            "Possible match found",
            (
                f'We found a possible match for "{report.display_title}": "{other.display_title}". '
                "Review the details before claiming."
            ),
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
            schedule_match_enrichment(report.pk)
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
            report = form.save(reporter=request.user)
            schedule_match_enrichment(report.pk)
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
            f'Your {report.get_item_type_display().lower()} report "{report.display_title}" was withdrawn.',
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


class ExtractAttributesView(ActiveAccountMixin, View):
    def post(self, request):
        image = request.FILES.get("image")
        if not image:
            return JsonResponse({"attributes": None})
        try:
            validate_image_upload(image)
        except ValidationError as exc:
            message = exc.messages[0] if getattr(exc, "messages", None) else "That image could not be used."
            return JsonResponse({"attributes": None, "error": message})
        try:
            attributes = extract_attributes(image)
        except Exception:
            logger.exception("Image extraction failed.")
            attributes = None
        if attributes and not attributes.get("title"):
            attributes = dict(attributes)
            attributes["title"] = title_from_attributes(attributes)
        return JsonResponse({"attributes": attributes})


class SimilarSearchView(View):
    template_name = "items/search.html"

    def get(self, request):
        return render(request, self.template_name, {"form": SimilarSearchForm(), "results": None})

    def post(self, request):
        form = SimilarSearchForm(request.POST, request.FILES)
        results = []
        unavailable = False
        if form.is_valid():
            vector = self._query_vector(form.cleaned_data)
            if vector is None:
                unavailable = True
            else:
                results = search_similar_found(vector, limit=5)
        return render(
            request,
            self.template_name,
            {"form": form, "results": results, "unavailable": unavailable, "searched": form.is_valid()},
        )

    def _query_vector(self, data):
        from .embeddings import embed_image_file, embed_text

        vectors = []
        try:
            if data.get("image"):
                image_vector = embed_image_file(data["image"])
                if image_vector:
                    vectors.append(image_vector)
            if data.get("description"):
                text_vector = embed_text(data["description"])
                if text_vector:
                    vectors.append(text_vector)
        except Exception:
            logger.exception("Similar-item search failed.")
            return None
        if not vectors:
            return None
        if len(vectors) == 1:
            return vectors[0]
        length = min(len(vector) for vector in vectors)
        return [sum(vector[index] for vector in vectors) / len(vectors) for index in range(length)]
