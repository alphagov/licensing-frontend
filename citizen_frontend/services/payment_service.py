import logging

from common.models.authority_payment_account import AuthorityPaymentAccount
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence
from common.models.licence_application import LicenceApplication, Service
from common.models.payment import Payment
from common.models.shared_models import PaymentAccount
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError

from citizen_frontend.exceptions import PaymentServiceError

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class PaymentService:
    def create_payment(
        self, licence: Licence, customisation: Customisation, application: LicenceApplication, callback_url
    ):
        try:
            authority_payment_account, payment_account = self.get_payment_accounts(application, customisation)
            payment_parameters = self.build_payment_parameters(
                application, authority_payment_account, customisation, licence, payment_account
            )
            logger.info("Creating new payment for application: %s", application.application_reference_number)
            return Payment.create_payment(
                application_ref=application.application_reference_number,
                amount=application.required_payment_amount,
                payment_account_id=application.authority,
                payment_provider=authority_payment_account.payment_provider.title(),
                payment_params=payment_parameters,
                callback_url=callback_url,
                send_test_payment=bool(authority_payment_account.send_test_payment),
            )
        except ValidationError as e:
            raise PaymentServiceError("Validation error when creating new payment") from e
        except DatabaseError as e:
            raise PaymentServiceError("Database error when creating new payment") from e
        except ObjectDoesNotExist as e:
            raise PaymentServiceError(str(e)) from e

    def get_payment_accounts(
        self, application: LicenceApplication, customisation: Customisation
    ) -> tuple[AuthorityPaymentAccount, PaymentAccount]:
        logger.info("Fetching authority payment accounts")
        authority_payment_account: AuthorityPaymentAccount | None = (
            AuthorityPaymentAccount.get_authority_payment_account_by_authority(application.authority)
        )
        if not authority_payment_account:
            raise ObjectDoesNotExist(f"No Authority Payment Account found for {application.authority}")

        payment_account_name = customisation.payment_account
        if not payment_account_name:
            service: Service | None = application.service
            raise ObjectDoesNotExist(
                f"No Payment Account has been set for interaction "
                f"{service.licence_code}, "
                f"{service.interaction_id}, "
                f"{service.interaction_sub_id}"
            )

        logger.info("Fetching matching payment account")
        payment_account: PaymentAccount | None = next(
            (account for account in (authority_payment_account.accounts or []) if account.name == payment_account_name),
            None,
        )
        if not payment_account:
            raise ObjectDoesNotExist(
                f"No Payment Account named {payment_account_name} for authority: {application.authority}"
            )

        return authority_payment_account, payment_account

    def build_payment_parameters(
        self,
        application: LicenceApplication,
        authority_payment_account,
        customisation: Customisation,
        licence: Licence,
        payment_account,
    ) -> dict:
        logger.info("Building payment parameters")
        provider_params = authority_payment_account.build_provider_params(payment_account)
        if not provider_params:
            raise ValueError(f"Unsupported payment provider: {authority_payment_account.payment_provider}")

        service: Service | None = application.service
        description = (
            f"{licence.name} ({service.licence_code}-{service.interaction_id:02d}-{service.interaction_sub_id:02d})"
        )

        base_params = {
            "description": description,
            "purchaseCode": customisation.purchase_code or "",
            "paymentAccountName": payment_account.name,
        }
        return base_params | provider_params
