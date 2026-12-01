from common.models.payment import Payment
from common.models.shared_models import PaymentAmount


class PaymentRepository:
    def __innit__(self):
        self.model = Payment

    def create_new_payment(
        application_ref: str,
        amount: PaymentAmount,
        payment_account_id: str,
        payment_provider: str,
        payment_params: dict,
        callback_url: str,
        send_test_payment: bool,
        payment_redirect: str,
    ):
        pass

        # TODO Check payments repository for existing payment for application_ref and return if exists,
        #  else add new payment
        # new_payment = Payment(
        #     payment_id="",
        #     application_reference=application_ref,
        #     amount=amount,
        #     payment_account_id=payment_account_id,
        #     payment_provider=payment_provider,
        #     payment_parameters=payment_params,
        #     payment_status=PaymentStatuses.CREATED,
        #     # amount_paid_in_pence=,
        #     # receipt=,
        #     # transaction_id=,
        #     # error_details=,
        #     request_url="",
        #     callback_url=callback_url,
        #     is_test=send_test_payment,
        #     civica_payment_query_check_count=0,
        # )
        # TODO What is this: val withUrl = payment.copy(requestUrl = urlProvider.frontend(payment_redirect(payment.id)))
