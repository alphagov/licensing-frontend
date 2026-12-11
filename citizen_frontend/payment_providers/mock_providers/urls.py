import json
import logging

from django.shortcuts import render
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie

from citizen_frontend.payment_providers.forms.mock_forms import MockWorldPayRequestForm
from citizen_frontend.payment_providers.mock_providers import mock_worldpay, mock_worldpay_callback
from citizen_frontend.payment_providers.mock_providers.access_paysuite import mock_access_paysuite
from citizen_frontend.payment_providers.mock_providers.civica import mock_civica
from citizen_frontend.payment_providers.mock_providers.northgate import mock_northgate

logger = logging.getLogger(__name__)


@ensure_csrf_cookie
def test_payment_render(request):
    try:
        payment = {
            "cartId": "12345",
            "callBackPW": "password",
            "amount": "10",
            "currency": "pounds",
            "signature": "signature",
            "desc": "description",
            "authValidTo": "Tomorrow",
            "acctId": json.dumps({"test": "dict"}),
            "instId": "id",
        }

        form = MockWorldPayRequestForm(payment, method="POST", url="http://localhost:8000/fake/payment/worldpay")
        return render(
            request, "citizen_frontend/generic_payment.html", {"form": form, "action": form.helper.form_action}
        )
    except Exception as e:
        logger.error(e)
        raise e


urlpatterns = [
    path("payment/worldpay", mock_worldpay.handle_payment, name="worldpay"),
    path("payment/worldpayCallback", mock_worldpay_callback.callback, name="worldpayCallback"),
    path("payment/northgate-success", mock_northgate.handle_payment, name="northgate_success"),
    path("payment/northgate-failure", mock_northgate.handle_payment, name="northgate_failure"),
    path("payment/northgate-cancel", mock_northgate.handle_payment, name="northgate_cancel"),
    path("payment/northgate-error", mock_northgate.handle_payment, name="northgate_error"),
    path("payment/northgateCallback", mock_northgate.callback, name="northgateCallback"),
    path("payment/access-paysuite-success", mock_access_paysuite.handle_payment, name="access_paysuite_success"),
    path(
        "payment/access-paysuite-known-failure",
        mock_access_paysuite.handle_payment,
        name="access_paysuite_known_failure",
    ),
    path(
        "payment/access-paysuite-unknown-failure",
        mock_access_paysuite.handle_payment,
        name="access_paysuite_unknown_failure",
    ),
    path(
        "payment/access-paysuite-card-declined",
        mock_access_paysuite.handle_payment,
        name="access_paysuite_card_declined",
    ),
    path("payment/accessPaysuiteCallback", mock_access_paysuite.call_back, name="accessPaysuiteCallback"),
    path("payment/civica-success", mock_civica.handle_payment, name="civica_success"),
    path("payment/civica-failure", mock_civica.handle_payment, name="civica_failure"),
    path("payment/civica-goback", mock_civica.handle_payment, name="civica_goback"),
    path("payment/civicaCallback", mock_civica.callback, name="civicaCallback"),
    path(
        "test-payment",
        test_payment_render,
        name="test_payment",
    ),
]
