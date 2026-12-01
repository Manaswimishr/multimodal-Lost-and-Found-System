from django import forms

from core.validators import validate_image_upload
from accounts.forms import StyledFormMixin

from .models import Category, ItemReport, Location


class ItemReportForm(StyledFormMixin, forms.ModelForm):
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
        self.fields["brand"].required = False
        self.fields["color"].required = False
        self.fields["approximate_time"].required = False
        self.fields["image"].required = False
        self.fields["additional_notes"].required = False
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
        if commit:
            report.save()
        return report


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
        self._style_fields()
