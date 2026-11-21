from django import forms
from django.core.exceptions import ValidationError

from .models import Announcement
from .services import parse_senior_ids, validate_registered_seniors


class AnnouncementAdminForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        list_file = cleaned.get("list_file")
        if list_file and (cleaned.get("post_type") != "main" or not cleaned.get("benefit")):
            self.add_error("list_file", "A beneficiary CSV requires a main post with a benefit program.")
        if cleaned.get("show_list_to_seniors") and not cleaned.get("pdf_file"):
            self.add_error("pdf_file", "Upload a redacted PDF before making the PDF visible to seniors.")
        if "list_file" in self.changed_data:
            if list_file:
                if not list_file.name.lower().endswith(".csv"):
                    self.add_error("list_file", "The private beneficiary list must be a .csv file.")
                    return cleaned
                try:
                    self.senior_ids = parse_senior_ids(list_file)
                    validate_registered_seniors(self.senior_ids)
                except ValidationError as error:
                    self.add_error("list_file", error)
            else:
                self.senior_ids = []
        return cleaned
