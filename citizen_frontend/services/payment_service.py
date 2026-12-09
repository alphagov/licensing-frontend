from common.enums.payment_providers import PaymentProviders
from common.models.authority_payment_account import AuthorityPaymentAccount
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence
from common.models.licence_application import LicenceApplication
from common.models.shared_models import PaymentAccount

from citizen_frontend.repository.payment_repository import PaymentRepository


def new_payment(licence: Licence, customisation: Customisation, application: LicenceApplication, callback_url):
    authority_payment_account = AuthorityPaymentAccount().get_authority_payment_account_by_authority(
        application.authority
    )
    if not authority_payment_account:
        raise Exception(f"No Authority Payment Account found for {application.authority}")

    payment_account_name = customisation.payment_account
    if not payment_account_name:
        raise Exception(
            f"No Payment Account has been set for interaction "
            f"{application.service.licence_code}, "
            f"{application.service.interaction_id}, "
            f"{application.service.interaction_sub_id}"
        )

    payment_account = next(
        (account for account in (authority_payment_account.accounts or []) if account.name == payment_account_name),
        None,
    )
    if not payment_account:
        raise Exception(f"No Payment Account named {payment_account_name} for authority: {application.authority}")

    service = application.service
    description = (
        f"{licence.name} ({service.licence_code}-{service.interaction_id:02d}-{service.interaction_sub_id:02d})"
    )

    provider_params = build_provider_params(authority_payment_account, payment_account)
    if not provider_params:
        raise ValueError(f"Unsupported payment provider: {authority_payment_account.payment_provider}")

    base_params = {
        "description": description,
        "purchaseCode": customisation.purchase_code or "",
        "paymentAccountName": payment_account_name,
    }

    payment_parameters = base_params | provider_params
    return PaymentRepository().create_new_payment(
        application.application_reference_number,
        application.required_payment_amount,
        application.authority,
        authority_payment_account.payment_provider.title(),
        payment_parameters,
        callback_url,
        authority_payment_account.send_test_payment
        if authority_payment_account.send_test_payment is not None
        else False,
    )


def build_provider_params(auth_account: AuthorityPaymentAccount, account: PaymentAccount):
    provider = (auth_account.payment_provider or "").strip().lower()
    provider_params = {
        PaymentProviders.WORLDPAY.value.lower(): {"acctId": account.provider_specific_code_A},
        PaymentProviders.NORTHGATE.value.lower(): {
            "fundCode": account.provider_specific_code_A,
            "generalLedgerCode": account.provider_specific_code_B,
        },
        PaymentProviders.ACCESS_PAYSUITE.value.lower(): {
            "merchantCode": account.provider_specific_code_A,
            "fundCode": account.provider_specific_code_B,
            "fundCodeDescription": account.provider_specific_code_D or account.name,
            "generalLedgerCode": account.provider_specific_code_C,
        },
        PaymentProviders.CIVICA.value.lower(): {
            "generalLedgerCode": account.provider_specific_code_A,
            "fundCode": account.provider_specific_code_C,
            "vatCode": account.provider_specific_code_D,
        },
    }
    return provider_params.get(provider)
