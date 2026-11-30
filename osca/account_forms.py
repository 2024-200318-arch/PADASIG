from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import Senior


class SeniorRecordForm(forms.ModelForm):
    email = forms.EmailField(required=False)
    class Meta:
        model = Senior
        fields = ['senior_id','full_name','date_of_birth','barangay','address_details','email','mobile_number']
        widgets = {'date_of_birth': forms.DateInput(format='%Y-%m-%d', attrs={'type':'date'}), 'address_details':forms.Textarea(attrs={'rows':3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ['date_of_birth','barangay','address_details']:
            self.fields[name].required = True
        widget_attrs = {
            'senior_id': {'autocomplete': 'off', 'inputmode': 'numeric'},
            'full_name': {'autocomplete': 'name'},
            'date_of_birth': {'autocomplete': 'bday'},
            'barangay': {'autocomplete': 'address-level3'},
            'address_details': {'autocomplete': 'street-address'},
            'email': {'autocomplete': 'email', 'placeholder': 'name@example.com'},
            'mobile_number': {
                'autocomplete': 'tel',
                'inputmode': 'tel',
                'placeholder': '09XX-XXX-XXXX',
            },
        }
        for name, attrs in widget_attrs.items():
            self.fields[name].widget.attrs.update(attrs)
        if self.instance.pk:
            self.fields['email'].initial = self.instance.user.email
            self.fields['senior_id'].disabled = True

    def clean_date_of_birth(self):
        value = self.cleaned_data['date_of_birth']
        if value and value > timezone.localdate():
            raise forms.ValidationError('Date of birth cannot be in the future.')
        return value

    def clean_mobile_number(self):
        value = self.cleaned_data['mobile_number'].strip()
        if value and (len(value) > 30 or any(c not in '+0123456789 -()' for c in value) or sum(c.isdigit() for c in value) < 7):
            raise forms.ValidationError('Enter a valid contact number, or leave it blank.')
        return value


class StaffRecordForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ['username','first_name','last_name','email']


class ActivityFilterForm(forms.Form):
    q = forms.CharField(required=False, label='Senior ID or full name', max_length=200)
    senior = forms.CharField(required=False, label='Exact Senior ID', max_length=5)
    action = forms.ChoiceField(required=False, choices=[('','All actions')])
    start = forms.DateField(required=False, widget=forms.DateInput(attrs={'type':'date'}), label='From')
    end = forms.DateField(required=False, widget=forms.DateInput(attrs={'type':'date'}), label='Through')
    def clean(self):
        data = super().clean()
        if data.get('start') and data.get('end') and data['start'] > data['end']:
            raise forms.ValidationError('The end date must be on or after the start date.')
        return data
