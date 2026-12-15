from django import forms


class AccessPaysuiteRequestForm(forms.Form):
    portal_id = forms.CharField()
    hash = forms.CharField()
    portalReq = forms.CharField()
    schemaId = forms.CharField(initial="APPXML_V2")
