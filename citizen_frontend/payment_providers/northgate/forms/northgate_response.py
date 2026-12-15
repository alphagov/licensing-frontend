from django import forms


class NorthgateResponseForm(forms.Form):
    transactiontype = forms.CharField(required=False)
    amount = forms.CharField(required=False)
    administrationcharge = forms.CharField(required=False)
    data = forms.CharField()
    merchantnumber = forms.CharField(required=False)
    authorisationcode = forms.CharField(required=False)
    date = forms.CharField(required=False)
    merchantid = forms.CharField(required=False)
    serviceprocessed = forms.CharField()
    receiptnumber = forms.CharField(required=False)
    hash = forms.CharField()
    authorisationstatus = forms.CharField(required=False)
    reason = forms.CharField(required=False)
    error = forms.CharField(required=False)
