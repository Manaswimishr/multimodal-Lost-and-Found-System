from django import forms

from core.validators import validate_image_upload
from accounts.forms import StyledFormMixin

from .models import Category, ItemReport, Location


class ItemReportForm(StyledFormMixin, forms.ModelForm):
    ai_attributes_payload = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = ItemReport
        fields = [
            "title",
            "category",
            "description",
            "incident_date",
            "approximate_time",
            "location",
            "color",
            "brand",
            "identifying_details",
            "image",
            "additional_notes",
        ]
        widgets = {
            "incident_date": forms.DateInput(attrs={"type": "date"}),
            "approximate_time": forms.TimeInput(attrs={"type": "time"}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "identifying_details": forms.Textarea(attrs={"rows": 3}),
            "additional_notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, item_type=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_type = item_type
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["location"].queryset = Location.objects.filter(is_active=True)
        for name in (
            "title",
            "category",
            "description",
            "incident_date",
            "location",
            "identifying_details",
            "brand",
            "color",
            "approximate_time",
            "image",
            "additional_notes",
        ):
            self.fields[name].required = False
        self.fields["category"].empty_label = "Uncategorized"
        self.fields["location"].empty_label = "Location not specified"
        if item_type == ItemReport.ItemType.LOST:
            self.fields["incident_date"].label = "Date lost"
            self.fields["approximate_time"].label = "Approximate time lost"
            self.fields["location"].label = "Location where it was lost"
            self.fields["identifying_details"].label = "Unique identifying details"
            self.fields["identifying_details"].help_text = (
                "Kept private and used only to verify claims."
            )
        else:
            self.fields["incident_date"].label = "Date found"
            self.fields["approximate_time"].label = "Approximate time found"
            self.fields["location"].label = "Location where it was found"
            self.fields["identifying_details"].label = "Distinguishing details"
            self.fields["identifying_details"].help_text = (
                "Not shown on the public listing. Used to verify owners."
            )
        self._style_fields()

    def clean_image(self):
        image = self.cleaned_data.get("image")
        validate_image_upload(image)
        return image

    def _blank(self, name):
        value = self.cleaned_data.get(name)
        if isinstance(value, str):
            value = value.strip()
        return value or None

    def clean_title(self):
        return self._blank("title")

    def clean_description(self):
        return self._blank("description")

    def clean_identifying_details(self):
        return self._blank("identifying_details")

    def clean(self):
        cleaned = super().clean()
        title = (cleaned.get("title") or "").strip() if isinstance(cleaned.get("title"), str) else cleaned.get("title")
        description = cleaned.get("description")
        image = cleaned.get("image")
        has_existing_image = bool(getattr(self.instance, "pk", None) and self.instance.image)
        if not title and not description and not image and not has_existing_image:
            raise forms.ValidationError("Provide at least an image, a title, or a description.")
        return cleaned

    def save(self, reporter, commit=True):
        report = super().save(commit=False)
        report.reporter = reporter
        if self.item_type:
            report.item_type = self.item_type
        if not report.status:
            report.status = (
                ItemReport.Status.ACTIVE
                if report.item_type == ItemReport.ItemType.LOST
                else ItemReport.Status.AVAILABLE
            )
        payload = self.cleaned_data.get("ai_attributes_payload")
        if payload and not report.ai_attributes:
            from items.ai import sanitize_attributes
            from items.models import Category

            names = list(Category.objects.filter(is_active=True).values_list("name", flat=True))
            parsed = sanitize_attributes(payload, category_names=names)
            if parsed:
                report.ai_attributes = parsed
        if commit:
            report.save()
        return report


class SimilarSearchForm(forms.Form):
    description = forms.CharField(
        required=False,
        label="Description",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Describe the lost item"}),
    )
    image = forms.ImageField(required=False, label="Photo")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["description"].widget.attrs["class"] = "form-control"
        self.fields["image"].widget.attrs["class"] = "form-control"

    def clean_image(self):
        image = self.cleaned_data.get("image")
        validate_image_upload(image)
        return image

    def clean(self):
        cleaned = super().clean()
        description = (cleaned.get("description") or "").strip()
        cleaned["description"] = description
        if not description and not cleaned.get("image"):
            raise forms.ValidationError("Upload a photo or enter a description.")
        return cleaned


class ItemFilterForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    category = forms.ModelChoiceField(queryset=Category.objects.none(), required=False)
    location = forms.ModelChoiceField(queryset=Location.objects.none(), required=False)
    status = forms.ChoiceField(required=False)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["location"].queryset = Location.objects.filter(is_active=True)
        self.fields["status"].choices = [("", "All statuses")] + list(ItemReport.Status.choices)
        for field in self.fields.values():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css
        self.fields["q"].widget.attrs["placeholder"] = "Search by name or description"


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class LocationForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Location
        fields = ["name", "description", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()


class AdminItemStatusForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = ItemReport
        fields = ["title", "category", "description", "incident_date", "location", "color", "brand", "status"]
        widgets = {"incident_date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("title", "category", "description", "incident_date", "location", "color", "brand"):
            self.fields[name].required = False
        self.fields["category"].empty_label = "Uncategorized"
        self.fields["location"].empty_label = "Location not specified"
        self._style_fields()
