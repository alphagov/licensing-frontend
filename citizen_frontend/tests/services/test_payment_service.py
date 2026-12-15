from copy import deepcopy

import pytest
from common.enums.payment_providers import PaymentProviders
from common.models.authority_payment_account import AuthorityPaymentAccount
from conftest import (
    TEST_AUTHORITY_PAYMENT_ACCOUNT,
    TEST_CUSTOMISATION_FIXED_FEE,
    TEST_LICENCE_APPLICATION,
    TEST_PAYMENT_ACCOUNT,
)
from django.core.exceptions import ObjectDoesNotExist

from citizen_frontend.services.payment_service import build_provider_params, get_payment_accounts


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


def test_get_payment_accounts_returns_matching_account(mock_get_authority_payment_account_by_authority):
    mock_get_authority_payment_account_by_authority.return_value = TEST_AUTHORITY_PAYMENT_ACCOUNT
    auth_pay_acc, pay_acc = get_payment_accounts(TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE)

    assert auth_pay_acc == TEST_AUTHORITY_PAYMENT_ACCOUNT
    assert pay_acc == TEST_PAYMENT_ACCOUNT


def test_get_payment_accounts_raises_exception_when_no_authority_payment_account_found(
    mock_get_authority_payment_account_by_authority,
):
    mock_get_authority_payment_account_by_authority.return_value = None
    with pytest.raises(ObjectDoesNotExist) as e:
        get_payment_accounts(TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE)

    assert e.value.args[0] == f"No Authority Payment Account found for {TEST_LICENCE_APPLICATION.authority}"


@pytest.mark.parametrize("accounts", [None, []], ids=["none", "empty_list"])
def test_get_payment_accounts_raises_exception_when_no_payment_account_found(
    mock_get_authority_payment_account_by_authority, accounts
):
    auth_pay_acc = deepcopy(TEST_AUTHORITY_PAYMENT_ACCOUNT)
    auth_pay_acc.accounts = accounts
    mock_get_authority_payment_account_by_authority.return_value = auth_pay_acc
    with pytest.raises(ObjectDoesNotExist) as e:
        get_payment_accounts(TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE)

    assert e.value.args[0] == (
        f"No Payment Account named {TEST_CUSTOMISATION_FIXED_FEE.payment_account} "
        f"for authority: {TEST_LICENCE_APPLICATION.authority}"
    )
