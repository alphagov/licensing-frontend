import pytest
from common.enums.payment_providers import PaymentProviders
from common.models.authority_payment_account import AuthorityPaymentAccount
from conftest import TEST_PAYMENT_ACCOUNT

from citizen_frontend.services.payment_service import build_provider_params


@pytest.mark.parametrize(
    ("payment_provider", "expected_params"),
    [
        pytest.param(
            PaymentProviders.WORLDPAY.value,
            {"acctId": TEST_PAYMENT_ACCOUNT.provider_specific_code_A},
            id="worldpay",
        ),
        pytest.param(
            PaymentProviders.NORTHGATE.value,
            {
                "fundCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_A,
                "generalLedgerCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_B,
            },
            id="northgate",
        ),
        pytest.param(
            PaymentProviders.ACCESS_PAYSUITE.value,
            {
                "merchantCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_A,
                "fundCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_B,
                "fundCodeDescription": TEST_PAYMENT_ACCOUNT.provider_specific_code_D or TEST_PAYMENT_ACCOUNT.name,
                "generalLedgerCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_C,
            },
            id="access_paysuite",
        ),
        pytest.param(
            PaymentProviders.CIVICA.value,
            {
                "generalLedgerCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_A,
                "fundCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_C,
                "vatCode": TEST_PAYMENT_ACCOUNT.provider_specific_code_D,
            },
            id="civica",
        ),
    ],
)
def test_build_provider_params(payment_provider, expected_params):
    authority_payment_account = AuthorityPaymentAccount(
        payment_provider=payment_provider,
        accounts=[TEST_PAYMENT_ACCOUNT],
    )
    assert build_provider_params(authority_payment_account, TEST_PAYMENT_ACCOUNT) == expected_params
