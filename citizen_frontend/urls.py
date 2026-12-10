import json

from django.shortcuts import render
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie

from citizen_frontend.controllers.application_form_controller import generate_application_form
from citizen_frontend.controllers.application_uploaded import application_uploaded
from citizen_frontend.controllers.begin_application import begin_application_steps
from citizen_frontend.controllers.payment_licence_callback import payment_licence_callback
from citizen_frontend.repository.licence_repository import logger

from .controllers import pdf_form_controller
from .payment_providers.forms.mock_forms import MockWorldPayRequestForm


@ensure_csrf_cookie
def test_payment_render(request):
    try:
        payment = {
            "cartId": "cart_id",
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
    path(
        "<str:licence_slug>/<str:authority_slug>/<str:interaction_id>-<int:interaction_sub_id>",
        begin_application_steps,
        name="begin_application_steps",
    ),
    path(
        "<str:licence_slug>/<str:authority_slug>/<str:interaction_id>-<int:interaction_sub_id>/form",
        generate_application_form,
        name="submit",
    ),
    path(
        "forms/<str:authority_slug>/<str:licence_slug>/<str:licence_code>,<int:interaction_id>-<int:interaction_sub_id>",
        pdf_form_controller.generate_pdf_form,
        name="generate_form",
    ),
    path(
        "payment/licenceCallback",
        payment_licence_callback,
        name="payment_licence_callback",
    ),
    path(
        "uploaded",
        application_uploaded,
        name="application_uploaded",
    ),
    path(
        "test-payment",
        test_payment_render,
        name="test_payment",
    ),
]
