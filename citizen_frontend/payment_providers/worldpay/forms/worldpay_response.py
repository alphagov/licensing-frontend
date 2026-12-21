from django import forms


class WorldPayResponseForm(forms.Form):
    cartId = forms.CharField()
    instId = forms.CharField()
    amount = forms.CharField()
    callBackPW = forms.CharField()
    transStatus = forms.CharField()
    transId = forms.CharField(required=False)
