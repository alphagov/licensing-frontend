import logging
from urllib.parse import urlencode

from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse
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
        form_data = MockWorldPayRequestForm(request.POST)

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
