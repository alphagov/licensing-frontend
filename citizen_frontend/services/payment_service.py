from common.models.interaction_customisation import Customisation
from common.models.licence import Licence
from common.models.licence_application import LicenceApplication


def create_new_payment(licence: Licence, customisation: Customisation, application: LicenceApplication):
    pass

    # new_payment = Payment(
    #     payment_id = "",
    #     application_reference = application.application_reference_number,
    #     amount = application.required_payment_amount,
    #     payment_account_id = application.authority,
    #     payment_provider=,
    #     payment_parameters=,
    #     payment_status=,
    #     amount_paid_in_pence=,
    #     receipt=,
    #     transaction_id=,
    #     error_details=,
    #     request_url=,
    #     callback_url=,
    #     is_test=,
    #     created_at=,
    #     civica_payment_query_check_count=,
    # )
    #
