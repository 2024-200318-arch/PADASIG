from django import forms
from secrets import token_urlsafe

from .uploads import validate_image, validate_pdf
from .models import Announcement
from .services import BeneficiaryCSVValidationError, validate_beneficiary_csv


REPORT_SESSION_KEY = "announcement_csv_validation_reports"


def store_validation_report(request, error):
    if request is None:
        return ""
    token = token_urlsafe(18)
    reports = request.session.get(REPORT_SESSION_KEY, {})
    reports[token] = error.as_csv()
    request.session[REPORT_SESSION_KEY] = dict(list(reports.items())[-5:])
    request.session.modified = True
    return token


class AnnouncementAdminForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = "__all__"

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        self.validation_report_token = ""
        self.senior_ids = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        list_file = cleaned.get("list_file")
        if list_file and not cleaned.get("benefit"):
            self.add_error(
                "benefit",
                "Select a benefit program in Step 1 before continuing with a beneficiary CSV.",
            )
        if list_file and cleaned.get("post_type") != "main":
            self.add_error(
                "post_type",
                "Set Announcement type to Main in Step 1 before continuing with a beneficiary CSV.",
            )
        if cleaned.get("show_list_to_seniors") and not cleaned.get("pdf_file"):
            self.add_error("pdf_file", "Upload a redacted PDF before making the PDF visible to seniors.")
        if "list_file" in self.changed_data:
            if list_file:
                if not list_file.name.lower().endswith(".csv"):
                    self.add_error("list_file", "The private beneficiary list must be a .csv file.")
                    return cleaned
                try:
                    self.senior_ids = validate_beneficiary_csv(list_file)
                except BeneficiaryCSVValidationError as error:
                    self.validation_report_token = store_validation_report(self.request, error)
                    self.add_error("list_file", error)
            else:
                self.senior_ids = []
        return cleaned

    def clean_photo(self):
        value = self.cleaned_data.get("photo")
        return validate_image(value) if "photo" in self.files else value

    def clean_pdf_file(self):
        value = self.cleaned_data.get("pdf_file")
        return validate_pdf(value) if "pdf_file" in self.files else value
