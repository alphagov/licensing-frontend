import logging

from common.models.department import Department
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence
from common.models.licence_application import LicenceApplication
from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache

import citizen_frontend.repository.interaction_customisation_repository as interaction_customisation_repository
import citizen_frontend.services.licence_lookup_service as licence_lookup_service
from citizen_frontend.exceptions import DepartmentError, LicenceLookupError, PaymentServiceError
from citizen_frontend.repository.licence_application_repository import LicenceApplicationRepository
from citizen_frontend.services.payment_service import PaymentService

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@never_cache
def application_uploaded(request):
    try:
        application_ref = request.GET.get("id")

        if application_ref is None:
            logger.error("No application id found")
            raise Http404("No application reference number found")

        application_refs = request.session.get("applicationReferenceNumbers", [])
        if application_ref not in application_refs:
            logger.error("Application id not in session")
            raise Http404("Application reference number not found in session")

        application, licence, authority, interaction, customisation = get_details(application_ref)
        if customisation is None:
            logger.error("Customisation could not be found")
            raise Http404("Customisation could not be found")

        if not customisation.is_fee_required:
            page_context = licence_submission_success_page(application, licence, authority, customisation)
            return render(request, "citizen_frontend/licence_submission_success_page.html", page_context)

        if application.required_payment_amount and application.required_payment_amount.pence > 0:
            callback_url = (
                request.build_absolute_uri(reverse("payment_licence_callback"))
                + "?id="
                + application.application_reference_number
            )
            payment = PaymentService().create_payment(licence, customisation, application, callback_url)
            return render(
                request,
                "citizen_frontend/licence_application_prepayment_page.html",
                context={
                    "licence_name": licence.name,
                    "authority": authority,
                    "payment": payment,
                    "published_customisation": customisation,
                    "step": "3",
                },
            )
        else:
            page_context = mock_provide_fee_context()
            return render(request, "citizen_frontend/licence_application_provide_fee_amount_page.html", page_context)
    except DepartmentError as e:
        logger.exception(e)
        raise Http404("Unable to get Authority department details") from e
    # TODO do we want this to return 404 or find a way to allow the page to render without department info?
    #  Currently unhandled, throws 500.
    except LicenceLookupError as e:
        logger.exception(e)
        raise Http404("Licence, Authority, or Interaction not found") from e
    except PaymentServiceError:
        logger.exception("Unable to create new payment for licence")
        return render(
            request=request,
            template_name="citizen_frontend/error.html",
            context={"message": "Unable to create new payment for licence"},
            status=500,
        )


def get_details(application_ref):
    application_repo = LicenceApplicationRepository()
    application = application_repo.get_application_from_id(application_ref)
    licence, authority, interaction, _ = licence_lookup_service.get_licence_interaction_context(
        application.authority,
        application.licence,
        application.service.interaction_id,
        application.service.interaction_sub_id,
    )
    customisation = interaction_customisation_repository.find_published_customisation(
        application.authority,
        application.service.licence_code,
        application.service.interaction_id,
        application.service.interaction_sub_id,
    )
    return application, licence, authority, interaction, customisation


def licence_submission_success_page(
    application: LicenceApplication, licence: Licence, authority, customisation: Customisation
):
    has_supporting_documents = True if customisation.supporting_document_definitions else False
    all_supporting_documents_required = (
        has_supporting_documents and customisation.all_supporting_documents_are_mandatory
    )
    processing_days = customisation.format_processing_days
    department = get_department(customisation)

    context = {
        "licence_name": licence.name,
        "authority": authority,
        "published_customisation": customisation,
        "application": application,
        "has_supporting_documents": has_supporting_documents,
        "all_supporting_documents_required": all_supporting_documents_required,
        "processing_days": processing_days,
        "is_paid": False,
        "department": department,
        "step": "4" if customisation.is_fee_required else "3",
    }
    if application.expected_processing_date:
        formatted_expected_processing_date = application.expected_processing_date.strftime("%d %B %Y")
        context.update(
            {
                "expected_processing_date": formatted_expected_processing_date,
            }
        )
    return context


def get_department(customisation: Customisation):
    try:
        department = Department.get_department_by_id(customisation.department)
        return department
    except ObjectDoesNotExist as e:
        raise DepartmentError("Department not found") from e
    except DatabaseError as e:
        raise DepartmentError("Database error when fetching department details") from e


def mock_provide_fee_context():
    pass
