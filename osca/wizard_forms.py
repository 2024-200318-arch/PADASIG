from django import forms
from announcements.forms import AnnouncementAdminForm
from announcements.models import Announcement

FIELDS = ["title", "benefit", "post_type", "body", "publish_date", "photo",
          "payout_date", "payout_start_time", "payout_end_time", "venue", "amount",
          "deadline", "help_desk_note", "list_file", "pdf_file", "show_list_to_seniors"]


class DraftForm(AnnouncementAdminForm):
    class Meta:
        model = Announcement
        fields = FIELDS
        widgets = {
            "body": forms.Textarea(attrs={"rows": 6}),
            "help_desk_note": forms.Textarea(attrs={"rows": 3}),
            **{name: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}) for name in ("publish_date", "payout_date", "deadline")},
            **{name: forms.TimeInput(format="%H:%M", attrs={"type": "time"}) for name in ("payout_start_time", "payout_end_time")},
        }

    def __init__(self, *args, complete=False, strict_payout=False, **kwargs):
        self.strict_payout = strict_payout
        super().__init__(*args, **kwargs)
        self.fields['body'].required = complete
        self.fields['title'].label = 'Announcement title'
        self.fields['benefit'].label = 'Benefit program'
        self.fields['benefit'].empty_label = 'General announcement (no program)'
        self.fields['post_type'].label = 'Announcement type'
        self.fields['body'].label = 'Announcement content'
        self.fields['publish_date'].label = 'Publication date'
        self.fields['show_list_to_seniors'].label = 'Show the redacted PDF to seniors'

    def clean(self):
        cleaned = super().clean()
        instance = self.instance
        for name in ("payout_date", "payout_start_time", "payout_end_time", "venue", "amount"):
            if name in cleaned:
                setattr(instance, name, cleaned[name])
        errors = instance.payout_validation_errors(require_complete=self.strict_payout)
        for field, message in errors.items():
            if field not in self.errors:
                self.add_error(field, message)
        return cleaned
