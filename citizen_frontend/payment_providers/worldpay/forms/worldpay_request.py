# TODO check data structure of acctId
from crispy_forms_gds.helper import FormHelper
from django import forms


class WorldPayRequestForm(forms.Form):
    cartId = forms.CharField()
    callBackPW = forms.CharField()
    amount = forms.CharField()
    currency = forms.CharField()
    signature = forms.CharField()
    desc = forms.CharField()
    authValidTo = forms.CharField()
    acctId = forms.JSONField()
    instId = forms.CharField()

    def __init__(self, *args, method=None, url=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_id = "test"
        if method:
            self.helper.form_method = method.lower()
        if url:
            self.helper.form_action = url
