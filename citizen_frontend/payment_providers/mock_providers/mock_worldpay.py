import json
import logging
from copy import deepcopy
from urllib.parse import urlencode

from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from citizen_frontend.payment_providers.worldpay.forms.worldpay_request import WorldPayRequestForm
from citizen_frontend.payment_providers.worldpay.forms.worldpay_response import WorldPayResponseForm

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


SUCCESSFUL_PAYMENT_REQUEST = {
    "cartId": "12345",
    "callBackPW": "supersecret",
    "amount": "10",
    "currency": "GBP",
    "signature": "MD5 signature created from various variables",
    "desc": "description or purchase code",
    "authValidTo": "string time tha auth is valid to",
    "acctId": json.dumps({"details": "from", "payment": "parameters"}),
    "instId": "merchant id on payment account",
}

FAILED_PAYMENT_REQUEST = deepcopy(SUCCESSFUL_PAYMENT_REQUEST)
FAILED_PAYMENT_REQUEST["cartId"] = "67890"

NON_MATCHING_PASSWORD_PAYMENT_REQUEST = deepcopy(SUCCESSFUL_PAYMENT_REQUEST)
NON_MATCHING_PASSWORD_PAYMENT_REQUEST["cartId"] = "11111"
NON_MATCHING_PASSWORD_PAYMENT_REQUEST["callBackPW"] = "not matching"
NON_MATCHING_PASSWORD_PAYMENT_REQUEST["signature"] = "not matching"

SUCCESS_REQUEST_FORM = WorldPayRequestForm(SUCCESSFUL_PAYMENT_REQUEST)
FAILED_REQUEST_FORM = WorldPayRequestForm(FAILED_PAYMENT_REQUEST)
NON_MATCHING_REQUEST_FORM = WorldPayRequestForm(NON_MATCHING_PASSWORD_PAYMENT_REQUEST)


def create_response(data: dict):
    mock_response = {
        "cartId": data["cartId"],
        "instId": data["instId"],
        "amount": data["amount"],
        "transId": "UUID",
        "callBackPW": data["callBackPW"],
        "transStatus": "Y",
    }
    if data["cartId"] == "12345":
        mock_response["transStatus"] = "Y"
    if data["cartId"] == "67890":
        # "C" represents a failed payment, no transID is included in a failed response
        mock_response["transStatus"] = "C"
        mock_response.pop("transId")

    return WorldPayResponseForm(mock_response)


@csrf_exempt
@require_POST
def handle_payment(request):
    try:
        form_data = WorldPayRequestForm(request.POST)

        if form_data.is_valid():
            response_form = create_response(form_data.cleaned_data)

            if response_form.is_valid():
                callback_url = reverse("worldpayCallback")
                query_string = urlencode(response_form.cleaned_data)
                url = f"{callback_url}?{query_string}"
                return HttpResponseRedirect(url, status=307)

        else:
            logger.error(form_data.errors)
            return JsonResponse(status=400, data="Invalid request", safe=False)
    except Exception as ex:
        logger.error(ex)
        return JsonResponse(status=500, data="An error occurred handling payment request", safe=False)
