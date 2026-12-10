import logging

import requests
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from citizen_frontend.payment_providers.forms.mock_forms import MockWorldPayRequestForm, MockWorldPayResponseForm

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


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

    return MockWorldPayResponseForm(mock_response)


@csrf_exempt
@require_POST
def handle_payment(request):
    try:
        # callback_url = "http://" + request.get_host() + reverse("worldpayCallback")

        form_data = MockWorldPayRequestForm(request.POST)

        if form_data.is_valid():
            response_form = create_response(form_data.cleaned_data)

            if response_form.is_valid():
                requests.post("http://localhost:8000/fake/payment/worldpayCallback", data=response_form.cleaned_data)

            return JsonResponse(
                status=200,
                data="made call to callback url http://localhost:8000/fake/payment/worldpayCallback",
                safe=False,
            )

        else:
            logger.error(form_data.errors)
            return JsonResponse(status=400, data="Invalid request", safe=False)
    except Exception as ex:
        logger.error(ex)
        return JsonResponse(status=500, data="Hitting exception from button click!", safe=False)
