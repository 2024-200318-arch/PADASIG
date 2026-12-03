from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.db import transaction
from django.utils import timezone
from .models import Senior


class SeniorRecordDataForm(forms.ModelForm):
    """Shared server-side validation for manual and bulk senior registration."""

    email = forms.EmailField(required=False)

    class Meta:
        model = Senior
        fields = [
            "senior_id", "full_name", "date_of_birth", "barangay",
            "address_details", "email", "mobile_number",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "address_details": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ["date_of_birth", "barangay", "address_details"]:
            self.fields[name].required = True
        widget_attrs = {
            "senior_id": {"autocomplete": "off", "inputmode": "numeric"},
            "full_name": {"autocomplete": "name"},
            "date_of_birth": {"autocomplete": "bday"},
            "barangay": {"autocomplete": "address-level3"},
            "address_details": {"autocomplete": "street-address"},
            "email": {"autocomplete": "email", "placeholder": "name@example.com"},
            "mobile_number": {
                "autocomplete": "tel", "inputmode": "tel",
                "placeholder": "09XX-XXX-XXXX",
            },
        }
        for name, attrs in widget_attrs.items():
            self.fields[name].widget.attrs.update(attrs)
        if self.instance.pk:
            self.fields["email"].initial = self.instance.user.email
            self.fields["senior_id"].disabled = True

    def clean_date_of_birth(self):
        value = self.cleaned_data["date_of_birth"]
        if value and value > timezone.localdate():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return value

    def clean_mobile_number(self):
        value = self.cleaned_data["mobile_number"].strip()
        if value and (
            len(value) > 30
            or any(character not in "+0123456789 -()" for character in value)
            or sum(character.isdigit() for character in value) < 7
        ):
            raise forms.ValidationError("Enter a valid contact number, or leave it blank.")
        return value


class SeniorCreationForm(forms.ModelForm):
    initial_password = forms.CharField(widget=forms.PasswordInput, help_text="Give this temporary password to the senior in person. It is stored hashed.")

    class Meta:
        model = Senior
        exclude = ["user", "must_change_password", "onboarding_completed_at", "profile_picture", "consent_accepted_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if settings.DEBUG and settings.INITIAL_SENIOR_PASSWORD:
            self.fields["initial_password"].initial = settings.INITIAL_SENIOR_PASSWORD
            self.fields["initial_password"].widget = forms.PasswordInput(render_value=True)

    def clean_initial_password(self):
        password = self.cleaned_data["initial_password"]
        password_validation.validate_password(password)
        return password

    def save(self, commit=True):
        senior = super().save(commit=False)
        if commit:
            with transaction.atomic():
                self.create_user(senior)
                senior.save()
                self.save_m2m()
        return senior

    def create_user(self, senior):
        senior.user = get_user_model().objects.create_user(
            username=f"senior_{senior.senior_id}", password=self.cleaned_data["initial_password"],
        )
        senior.must_change_password = True
        senior.onboarding_completed_at = None
        senior.consent_accepted_at = None
