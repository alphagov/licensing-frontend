from django import forms

# TODO add widget hidden form input to form fields?


class AccessPaysuiteResponseForm(forms.Form):
    hash = forms.CharField()
    status = forms.CharField()
