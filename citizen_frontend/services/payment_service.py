from common.enums.payment_providers import PaymentProviders
from common.models.authority_payment_account import AuthorityPaymentAccount
from common.models.interaction_customisation import Customisation
from common.models.licence import Licence
from common.models.licence_application import LicenceApplication, Service
from common.models.payment import Payment
from common.models.shared_models import PaymentAccount
from django.core.exceptions import ObjectDoesNotExist


def create_payment(licence: Licence, customisation: Customisation, application: LicenceApplication, callback_url):
    authority_payment_account, payment_account = get_payment_accounts(application, customisation)
    payment_parameters = build_payment_parameters(
        application, authority_payment_account, customisation, licence, payment_account
    )
    return Payment().create_payment(
        application_ref=application.application_reference_number,
        amount=application.required_payment_amount,
        payment_account_id=application.authority,
        payment_provider=authority_payment_account.payment_provider.title(),
        payment_params=payment_parameters,
        callback_url=callback_url,
        send_test_payment=bool(authority_payment_account.send_test_payment),
    )


def get_payment_accounts(
    application: LicenceApplication, customisation: Customisation
) -> tuple[AuthorityPaymentAccount, PaymentAccount]:
    authority_payment_account: AuthorityPaymentAccount | None = (
        AuthorityPaymentAccount().get_authority_payment_account_by_authority(application.authority)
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
    application: LicenceApplication,
    authority_payment_account,
    customisation: Customisation,
    licence: Licence,
    payment_account,
) -> dict:
    provider_params = build_provider_params(authority_payment_account, payment_account)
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
