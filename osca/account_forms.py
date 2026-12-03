from django import forms
from django.contrib.auth import get_user_model
from accounts.forms import SeniorRecordDataForm


class SeniorRecordForm(SeniorRecordDataForm):
    pass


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
