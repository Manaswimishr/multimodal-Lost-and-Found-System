from django import forms

from accounts.forms import StyledFormMixin

from .models import Claim


class ClaimForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Claim
        fields = ["reason", "private_evidence", "additional_info"]
        labels = {
            "reason": "Why do you believe this item belongs to you?",
            "private_evidence": "Describe a unique identifying detail that is not publicly visible",
            "additional_info": "Additional evidence or information",
        }
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "private_evidence": forms.Textarea(attrs={"rows": 3}),
            "additional_info": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["additional_info"].required = False
        self._style_fields()


class ClaimReviewForm(StyledFormMixin, forms.Form):
    admin_note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Internal moderation note",
    )
    decision = forms.ChoiceField(
        choices=[("approved", "Approve claim"), ("rejected", "Reject claim")],
        widget=forms.RadioSelect,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_fields()
        self.fields["decision"].widget.attrs["class"] = "form-check-input"
