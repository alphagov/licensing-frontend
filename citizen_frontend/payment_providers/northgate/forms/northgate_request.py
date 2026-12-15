from django import forms


class NorthgateRequestForm(forms.Form):
    amount = forms.CharField()
    returnurl = forms.CharField()
    returntext = forms.CharField()
    ignoreconfirmation = forms.CharField(initial="true")
    data = forms.CharField()
    payforbasketmode = forms.CharField(initial="true")
    recordxml = forms.CharField()
