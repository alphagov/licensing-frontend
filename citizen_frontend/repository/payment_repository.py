from common.enums.payment_status import PaymentStatuses
from common.models.payment import Payment, PaymentStatus
from common.models.shared_models import PaymentAmount


class PaymentRepository:
    def __innit__(self):
        self.model = Payment

    def create_new_payment(
        self,
        application_ref: str,
        amount: PaymentAmount,
        payment_account_id: str,
        payment_provider: str,
        payment_params: dict,
        callback_url: str,
        send_test_payment: bool,
    ):
        payment, created = Payment.objects.get_or_create(
            application_reference=application_ref,
            defaults={
                "amount": amount,
                "payment_account_id": payment_account_id,
                "payment_provider": payment_provider,
                "payment_parameters": payment_params,
                "payment_status": PaymentStatus(PaymentStatuses.CREATED.value),
                "request_url": "",
                "callback_url": callback_url,
                "is_test": send_test_payment,
                "civica_payment_query_check_count": 0,
            },
        )
        return payment


# TODO do end to end test, get to where you expect to get, and the object is in the db - see test_form_submission
