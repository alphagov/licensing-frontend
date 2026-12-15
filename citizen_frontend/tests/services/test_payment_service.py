from copy import deepcopy

import pytest
from conftest import (
    TEST_AUTHORITY_PAYMENT_ACCOUNT,
    TEST_CUSTOMISATION_FIXED_FEE,
    TEST_LICENCE_APPLICATION,
    TEST_PAYMENT_ACCOUNT,
)
from django.core.exceptions import ObjectDoesNotExist

from citizen_frontend.services.payment_service import PaymentService


def test_get_payment_accounts_returns_matching_account(mock_get_authority_payment_account_by_authority):
    mock_get_authority_payment_account_by_authority.return_value = TEST_AUTHORITY_PAYMENT_ACCOUNT
    auth_pay_acc, pay_acc = PaymentService().get_payment_accounts(
        TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE
    )

    assert auth_pay_acc == TEST_AUTHORITY_PAYMENT_ACCOUNT
    assert pay_acc == TEST_PAYMENT_ACCOUNT


def test_get_payment_accounts_raises_exception_when_no_authority_payment_account_found(
    mock_get_authority_payment_account_by_authority,
):
    mock_get_authority_payment_account_by_authority.return_value = None
    with pytest.raises(ObjectDoesNotExist) as e:
        PaymentService().get_payment_accounts(TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE)

    assert e.value.args[0] == f"No Authority Payment Account found for {TEST_LICENCE_APPLICATION.authority}"


@pytest.mark.parametrize("accounts", [None, []], ids=["none", "empty_list"])
def test_get_payment_accounts_raises_exception_when_no_payment_account_found(
    mock_get_authority_payment_account_by_authority, accounts
):
    auth_pay_acc = deepcopy(TEST_AUTHORITY_PAYMENT_ACCOUNT)
    auth_pay_acc.accounts = accounts
    mock_get_authority_payment_account_by_authority.return_value = auth_pay_acc
    with pytest.raises(ObjectDoesNotExist) as e:
        PaymentService().get_payment_accounts(TEST_LICENCE_APPLICATION, TEST_CUSTOMISATION_FIXED_FEE)

    assert e.value.args[0] == (
        f"No Payment Account named {TEST_CUSTOMISATION_FIXED_FEE.payment_account} "
        f"for authority: {TEST_LICENCE_APPLICATION.authority}"
    )
