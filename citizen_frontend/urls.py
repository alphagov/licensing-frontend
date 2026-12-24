from django.http.response import HttpResponse
from django.urls import path

from citizen_frontend.controllers.application_form_controller import generate_application_form
from citizen_frontend.controllers.application_uploaded import application_uploaded
from citizen_frontend.controllers.begin_application import begin_application_steps
from citizen_frontend.controllers.payment_licence_callback import payment_licence_callback

from .controllers import pdf_form_controller


def start_payment(request, payment_id):
    return HttpResponse("Hello World")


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
    path("start-payment/<str:payment_id>", start_payment, name="start_payment"),
]
