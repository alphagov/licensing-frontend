from django import forms


class CivicaResponseForm(forms.Form):
    ResponseCode = forms.CharField()
    ResponseDescription = forms.CharField(required=False)
    PaymentAuthorisationCode = forms.CharField(required=False)
    IncomeManagementReceiptNumber = forms.CharField(required=False)
    OriginatorsReference = forms.CharField(required=False)
    CallingApplicationTransactionReference = forms.CharField(required=False)
    PaymentAmount = forms.CharField(required=False)
